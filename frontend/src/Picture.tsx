import { useState } from 'react'
import { api, message } from './api'
import { IconMenu, ToolIcon } from './IconMenu'
import { askAbout } from './History'

const WIDTH = 3600 // enough for a full page at 500 dots per inch
const MOST_PIXELS = 60_000_000

async function load(url: string) {
  const answer = await fetch(url)
  if (!answer.ok) throw new Error('The picture could not be loaded.')
  const svg = new DOMParser().parseFromString(await answer.text(), 'image/svg+xml').documentElement
  const [w, h] = (svg.getAttribute('viewBox') ?? '').split(/[\s,]+/).slice(2).map(Number)
  if (!w || !h) throw new Error('The picture could not be read.')
  return { svg, w, h }
}

const SIZES = [[0, 'Largest'], [89, 'One column, 89 mm'], [183, 'Two columns, 183 mm']] as const
const PAGE = 247 // mm, about the height of the text on a journal page

/** What a reader would see on paper: the smallest letters, text on text, and the height. */
async function onPaper(url: string, mm: number) {
  const { svg, w, h } = await load(url)
  const box = document.createElement('div')
  box.style.cssText = `position:fixed;left:0;top:0;width:${w}px;visibility:hidden;pointer-events:none`
  svg.setAttribute('width', String(w))
  svg.setAttribute('height', String(h))
  box.append(document.importNode(svg, true))
  document.body.append(box)
  try {
    const texts = [...box.querySelectorAll('text')].filter((t) => t.textContent?.trim())
    const smallest = Math.min(...texts.map((t) => parseFloat(getComputedStyle(t).fontSize)))
    const at = texts.map((t) => t.getBoundingClientRect())
    let over = 0
    at.forEach((a, i) => at.slice(i + 1).forEach((b) => {
      const wide = Math.min(a.right, b.right) - Math.max(a.left, b.left), high = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top)
      if (wide > 2 && high > 0.35 * Math.min(a.height, b.height)) over++
    }))
    return { points: texts.length ? (smallest * mm * 72) / 25.4 / w : null, over, height: (h * mm) / w }
  } finally {
    box.remove()
  }
}
type Paper = Awaited<ReturnType<typeof onPaper>>

/** Draws an SVG as a sharp PNG on white. With a width in mm it has 600 dots per inch at that width. */
export async function drawPng(url: string, mm = 0): Promise<Blob> {
  const { svg, w, h } = await load(url)
  const scale = Math.min((mm ? (mm / 25.4) * 600 : WIDTH) / w, Math.sqrt(MOST_PIXELS / (w * h)), 16000 / h)
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(w * scale)
  canvas.height = Math.round(h * scale)
  // Drawn at its full size, not made larger afterwards
  svg.setAttribute('width', String(canvas.width))
  svg.setAttribute('height', String(canvas.height))
  const address = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], { type: 'image/svg+xml' }))
  try {
    const image = new Image()
    image.src = address
    await image.decode()
    const c = canvas.getContext('2d')!
    c.fillStyle = '#fff'
    c.fillRect(0, 0, canvas.width, canvas.height)
    c.drawImage(image, 0, 0, canvas.width, canvas.height)
    return await new Promise((done, fail) => canvas.toBlob((b) => (b ? done(b) : fail(new Error('The picture could not be saved.'))), 'image/png'))
  } finally {
    URL.revokeObjectURL(address)
  }
}

export type Format = 'png' | 'pdf' | 'jpg' | 'tiff'
const FORMATS: [Format, string, string][] = [['pdf', 'PDF', 'One page, 500 dots per inch'], ['png', 'PNG', 'For Word and PowerPoint'], ['jpg', 'JPG', 'Small file, for the web and email'], ['tiff', 'TIFF', '500 dots per inch, for journals']]

/** A file of numbers that goes in the same menu: its label, address and what it is for. */
export type DataFile = { label: string; url: string; file: string; about: string }
export const dataFiles = (file: (name: string) => string, stem: string): DataFile[] => [
  { label: 'Excel', url: file(`${stem}.xlsx`), file: `${stem}.xlsx`, about: 'Every number, with the pooled result' },
  { label: 'CSV', url: file(`${stem}.csv`), file: `${stem}.csv`, about: 'For R, SPSS, Stata or any program' },
  { label: 'R script', url: file(`${stem}.R`), file: `${stem}.R`, about: 'R calculates it again' },
]

const Item = ({ label, about }: { label: string; about?: string }) => <><b>{label}</b>{about && <span className="muted">{about}</span>}</>

/** A file to save: what it is called in the menu, its address and its file name. */
export type SaveFile = { label: string; url: string; file?: string; about?: string }

/** The round Save icon for files that are not pictures: one file saves at once, more open a small menu. */
export function SaveFiles({ what, files, onSave }: { what: string; files: SaveFile[]; onSave?: () => void }) {
  if (files.length === 1) {
    const f = files[0]
    const label = `Save ${what} as ${f.label}`
    return <a className="icon-button" href={f.url} download={f.file ?? true} aria-label={label} title={label} onClick={onSave}><ToolIcon name="export" /></a>
  }
  return (
    <IconMenu label={`Save ${what}`} icon="export" round>
      {files.map((f) => <a key={f.label} className="save-item" href={f.url} download={f.file ?? true} onClick={onSave}><Item label={f.label} about={f.about} /></a>)}
    </IconMenu>
  )
}

/** The R code behind a result or a picture, to read, copy, save or ask Murph about. */
export function RCode({ url, name, label = 'R code', round }: { url: string; name: string; label?: string; round?: boolean }) {
  const [code, setCode] = useState<string | null>(null)
  const [open, setOpen] = useState(false)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)
  const toggle = () => {
    setOpen(!open)
    if (code === null && !open) fetch(url).then((a) => (a.ok ? a.text() : Promise.reject(new Error('The R code could not be made.')))).then(setCode, (e) => setError(message(e)))
  }
  const copy = () => void navigator.clipboard?.writeText(code ?? '').then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500) })
  return (
    <>
      <button type="button" className={round ? 'icon-button' : 'r-code-button'} aria-expanded={open} onClick={toggle} aria-label={round ? label : undefined} title={round ? label : undefined}>
        <svg width={round ? 17 : 14} height={round ? 17 : 14} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m8 7-5 5 5 5M16 7l5 5-5 5" /></svg>{!round && label}
      </button>
      {open && (
        <div className="r-code" role="region" aria-label={`R code: ${name}`}>
          <div className="row r-code-bar">
            <span className="muted grow">R with the package metafor. It repeats the calculation from the numbers of the studies.</span>
            <button type="button" disabled={!code} onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
            <a className="icon-button" href={url} download={`${plain(name)}.R`} aria-label="Save as an R script" title="Save as an R script"><ToolIcon name="export" /></a>
            <button type="button" disabled={!code} onClick={() => askAbout(`explain the R code behind ${name}, line by line, and say which formula each part uses.`)}>Ask Murph about it</button>
          </div>
          {error ? <p className="error" role="alert">{error}</p> : <pre tabIndex={0}><code>{code ?? 'Writing the code…'}</code></pre>}
        </div>
      )}
    </>
  )
}

/** One Save as button with one menu, the same on every figure: pictures first, then the numbers. */
export function SaveMenu({ url, name, data = [], code }: { url?: string; name: string; data?: DataFile[]; code?: string }) {
  const [busy, setBusy] = useState<Format | null>(null)
  const [error, setError] = useState('')
  const [mm, setMm] = useState(0)
  const [paper, setPaper] = useState<Paper | null>(null)
  const resize = (to: number) => {
    setMm(to)
    setPaper(null)
    if (url && to) void onPaper(url, to).then(setPaper, (e) => setError(message(e)))
  }
  const save = async (format: Format) => {
    if (!url) return
    setBusy(format)
    setError('')
    try {
      await savePicture(await drawPng(url, mm), name, format, mm)
    } catch (e) {
      setError(message(e))
    }
    setBusy(null)
  }
  return (
    <>
      <div className="row save-row">
        <IconMenu label={busy ? 'Drawing the picture…' : 'Save as'} icon="export" round>
          {url && <>
            <h2>Picture</h2>
            <label className="save-size">Size in print <select value={mm} onChange={(e) => resize(Number(e.target.value))}>{SIZES.map(([n, label]) => <option key={n} value={n}>{label}</option>)}</select></label>
            {mm > 0 && <div className="save-check" role="status">{paper ? <PaperCheck paper={paper} mm={mm} /> : 'Checking…'}</div>}
            {FORMATS.map(([id, label, about]) => <button key={id} className="save-item" disabled={!!busy} onClick={() => void save(id)}><Item label={label} about={mm && id !== 'jpg' ? `${mm} mm wide, 600 dots per inch` : about} /></button>)}
            <a className="save-item" href={url} download={`${plain(name)}.svg`}><Item label="SVG" about="Stays sharp at every size" /></a>
          </>}
          {data.length > 0 && <>
            <h2>Numbers</h2>
            {data.map((d) => <a key={d.label} className="save-item" href={d.url} download={d.file}><Item label={d.label} about={d.about} /></a>)}
          </>}
        </IconMenu>
        {code && <RCode url={code} name={name} round />}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}

function PaperCheck({ paper, mm }: { paper: Paper; mm: number }) {
  const tiny = paper.points !== null && paper.points < 5, small = paper.points !== null && paper.points < 7
  const doubts = [
    small && `The smallest letters are ${paper.points!.toFixed(1)} points. ${tiny ? 'That is too small to read in print' : 'You can read that, but some journals want 7 or more'}.${mm < 183 ? ' Try two columns.' : ''}`,
    paper.over > 0 && `Text may touch other text in ${paper.over} ${paper.over === 1 ? 'place' : 'places'}. Look at the picture.`,
    paper.height > PAGE && `It is ${Math.round(paper.height)} mm high, more than most journal pages.`,
  ].filter(Boolean)
  return <>{doubts.length ? doubts.map((d) => <p className="warn" key={String(d)}>{d}</p>) : <p>Good: letters of {paper.points?.toFixed(1)} points or more, and no text on text.</p>}<p className="muted">Journals differ. Check their own rules.</p></>
}

const plain = (name: string) => name.replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '').toLowerCase().slice(0, 80) || 'picture'

export function saveFrom(url: string, name: string) {
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.append(link)
  link.click()
  link.remove()
}

/** Goes through Murph's own address, because the app window cannot save a file that exists only in the page. */
export async function savePicture(picture: Blob, name: string, format: Format = 'png', mm = 0) {
  const { id } = await api.keepPicture(picture)
  saveFrom(api.pictureUrl(id, `${plain(name)}.${format}`, mm), `${plain(name)}.${format}`)
}

export const SavePicture = ({ url, name }: { url: string; name: string }) => <SaveMenu url={url} name={name} />

/** A figure with one Save as menu. `data` adds the files of numbers behind it. */
export const Picture = ({ url, name, alt, data, code }: { url: string; name: string; alt: string; data?: DataFile[]; code?: string }) => (
  <div className="figure"><img src={url} alt={alt} /><SaveMenu url={url} name={name} data={data} code={code} /></div>
)
