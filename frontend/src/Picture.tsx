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
export async function savePicture(picture: Blob, name: string) {
  const { id } = await api.keepPicture(picture)
  saveFrom(api.pictureUrl(id, plain(name)), `${plain(name)}.png`)
}

export function SavePicture({ url, name }: { url: string; name: string }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const save = async () => {
    setBusy(true)
    setError('')
    try {
      await savePicture(await drawPng(url), name)
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  return (
    <>
      <div className="row">
        <button disabled={busy} title="For Word and PowerPoint" onClick={() => void save()}>{busy ? 'Drawing…' : 'Save as PNG'}</button>
        <a className="button" title="Stays sharp at every size. For journals and drawing programs" href={url} download={`${plain(name)}.svg`}>Save as SVG</a>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}

/** A figure with its two downloads. */
export const Picture = ({ url, name, alt }: { url: string; name: string; alt: string }) => (
  <div className="figure"><img src={url} alt={alt} /><SavePicture url={url} name={name} /></div>
)
