import { useState } from 'react'
import { api, message } from './api'

const WIDTH = 3600 // enough for a full page at 500 dots per inch
const MOST_PIXELS = 60_000_000

/** Draws an SVG as a sharp PNG on white, which Word, PowerPoint and most journals accept. */
export async function drawPng(url: string): Promise<Blob> {
  const answer = await fetch(url)
  if (!answer.ok) throw new Error('The picture could not be loaded.')
  const svg = new DOMParser().parseFromString(await answer.text(), 'image/svg+xml').documentElement
  const [w, h] = (svg.getAttribute('viewBox') ?? '').split(/[\s,]+/).slice(2).map(Number)
  if (!w || !h) throw new Error('The picture could not be read.')
  const scale = Math.min(WIDTH / w, Math.sqrt(MOST_PIXELS / (w * h)), 16000 / h)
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

export type Format = 'png' | 'pdf' | 'tiff'
const FORMATS: [Format, string, string][] = [['png', 'PNG', 'For Word and PowerPoint'], ['pdf', 'PDF', '500 dots per inch, one page'], ['tiff', 'TIFF', '500 dots per inch, for journals that ask for TIFF']]

const plain = (name: string) => name.replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '').toLowerCase().slice(0, 80) || 'picture'

export function saveFrom(url: string, name: string) {
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.append(link)
  link.click()
  link.remove()
}

/** Goes through DALIL's own address, because the app window cannot save a file that exists only in the page. */
export async function savePicture(picture: Blob, name: string, format: Format = 'png') {
  const { id } = await api.keepPicture(picture)
  saveFrom(api.pictureUrl(id, `${plain(name)}.${format}`), `${plain(name)}.${format}`)
}

export function SavePicture({ url, name }: { url: string; name: string }) {
  const [busy, setBusy] = useState<Format | null>(null)
  const [error, setError] = useState('')
  const save = async (format: Format) => {
    setBusy(format)
    setError('')
    try {
      await savePicture(await drawPng(url), name, format)
    } catch (e) {
      setError(message(e))
    }
    setBusy(null)
  }
  return (
    <>
      <div className="row">
        <span className="muted">Save as</span>
        {FORMATS.map(([id, label, about]) => <button key={id} disabled={!!busy} title={about} aria-label={`Save as ${label}`} onClick={() => void save(id)}>{busy === id ? 'Drawing…' : label}</button>)}
        <a className="button" title="Stays sharp at every size. For journals and drawing programs" href={url} download={`${plain(name)}.svg`} aria-label="Save as SVG">SVG</a>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}

/** A figure with its two downloads. */
export const Picture = ({ url, name, alt }: { url: string; name: string; alt: string }) => (
  <div className="figure"><img src={url} alt={alt} /><SavePicture url={url} name={name} /></div>
)
