import { useLayoutEffect, useRef, useState, type Ref } from 'react'
import { TAKES } from './attach'

export const Arrow = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M5.500 11.500L12 5l6.500 6.500" /></svg>
)
const Clip = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20.500 11.500l-8.400 8.400a5.400 5.400 0 0 1-7.700-7.700l8.700-8.700a3.600 3.600 0 0 1 5.100 5.100l-8.600 8.600a1.800 1.800 0 0 1-2.600-2.600l7.900-7.800" /></svg>
)

interface Props {
  box: React.RefObject<HTMLTextAreaElement | null>
  text: string
  onText: (text: string) => void
  onSend: () => void
  label: string
  rows?: number
  placeholder?: string
  disabled?: boolean
  blocked?: boolean
  focus?: boolean
  /** Files that go along with the message. With `onFiles` they can be attached, dropped or pasted */
  files?: File[]
  onFiles?: (files: File[]) => void
  /** Lies in the empty box */
  behind?: React.ReactNode
  /** Left of the send button, under the text. Without it the button stands beside the text */
  below?: React.ReactNode
}

/** The box to write in, on the home page, in the planning chat and for the assistant. It grows with the text. */
export function Composer({ box, text, onText, onSend, label, rows = 1, placeholder, disabled, blocked, focus, files = [], onFiles, behind, below }: Props) {
  const [over, setOver] = useState(false)
  const pick = useRef<HTMLInputElement>(null)
  useLayoutEffect(() => {
    const b = box.current
    if (!b) return
    b.style.height = 'auto'
    b.style.height = `${b.scrollHeight}px`
  }, [text, box, placeholder])
  const add = (more: File[]) => { if (more.length && !disabled) { onFiles?.([...files, ...more.filter((f) => !files.some((x) => x.name === f.name && x.size === f.size))]); box.current?.focus() } }
  const can = !disabled && !blocked && (!!text.trim() || files.length > 0)
  const send = <button className="send" aria-label="Send" title="Send" disabled={!can}><Arrow /></button>
  const clip = onFiles && <>
    <button type="button" className="clip" aria-label="Attach files" title="Attach files: Excel, RIS, EndNote, Word, PDF" disabled={disabled} onClick={() => pick.current?.click()}><Clip /></button>
    <input ref={pick} type="file" multiple hidden accept={TAKES} aria-label="Files to attach" onChange={(e) => { const f = [...(e.target.files ?? [])]; e.target.value = ''; add(f) }} />
  </>
  const drop = onFiles && {
    onDragOver: (e: React.DragEvent) => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); setOver(true) } },
    onDragLeave: () => setOver(false),
    onDrop: (e: React.DragEvent) => { if (e.dataTransfer.files.length) { e.preventDefault(); setOver(false); add([...e.dataTransfer.files]) } },
  }
  return (
    <form className={below === undefined ? 'composer slim' : 'composer'} data-clip={!!onFiles || undefined} data-over={over || undefined} {...drop} onSubmit={(e) => { e.preventDefault(); if (can) onSend() }} onClick={(e) => { if (e.target === e.currentTarget) box.current?.focus() }}>
      {files.length > 0 && <ul className="attached">{files.map((f) => <li key={f.name + f.size}><span>{f.name}</span><button type="button" aria-label={`Leave out ${f.name}`} disabled={disabled} onClick={() => onFiles?.(files.filter((x) => x !== f))}>×</button></li>)}</ul>}
      {below === undefined && clip}
      <div className="write">
        <textarea
          ref={box as Ref<HTMLTextAreaElement>} autoFocus={focus} rows={rows} value={text} disabled={disabled} aria-label={label} placeholder={placeholder}
          onChange={(e) => onText(e.target.value)}
          onPaste={(e) => { const f = [...e.clipboardData.files]; if (onFiles && f.length && !e.clipboardData.getData('text')) { e.preventDefault(); add(f) } }}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form?.requestSubmit() } }}
        />
        {!text && !files.length && behind}
      </div>
      {below === undefined ? send : <div className="row">{clip}<span className="grow">{below}</span>{send}</div>}
    </form>
  )
}
