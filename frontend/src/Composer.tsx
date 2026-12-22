import { useLayoutEffect, type Ref } from 'react'

export const Arrow = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M5.500 11.500L12 5l6.500 6.500" /></svg>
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
  /** Lies in the empty box */
  behind?: React.ReactNode
  /** Left of the send button, under the text. Without it the button stands beside the text */
  below?: React.ReactNode
}

/** The box to write in, on the home page, in the planning chat and for the assistant. It grows with the text. */
export function Composer({ box, text, onText, onSend, label, rows = 1, placeholder, disabled, blocked, focus, behind, below }: Props) {
  useLayoutEffect(() => {
    const b = box.current
    if (!b) return
    b.style.height = 'auto'
    b.style.height = `${b.scrollHeight}px`
  }, [text, box, placeholder])
  const send = <button className="send" aria-label="Send" title="Send" disabled={disabled || blocked || !text.trim()}><Arrow /></button>
  return (
    <form className={below === undefined ? 'composer slim' : 'composer'} onSubmit={(e) => { e.preventDefault(); if (!disabled && !blocked && text.trim()) onSend() }} onClick={(e) => { if (e.target === e.currentTarget) box.current?.focus() }}>
      <div className="write">
        <textarea
          ref={box as Ref<HTMLTextAreaElement>} autoFocus={focus} rows={rows} value={text} disabled={disabled} aria-label={label} placeholder={placeholder}
          onChange={(e) => onText(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form?.requestSubmit() } }}
        />
        {!text && behind}
      </div>
      {below === undefined ? send : <div className="row"><span className="grow">{below}</span>{send}</div>}
    </form>
  )
}
