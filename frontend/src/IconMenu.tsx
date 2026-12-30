import { useEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

const ICON = {
  find: <><circle cx="11" cy="11" r="6" /><path d="m15.500 15.500 4.500 4.500" /></>,
  filter: <path d="M4 6h16M7 12h10M10 18h4" />,
  columns: <><rect x="4" y="5" width="16" height="14" rx="2" /><path d="M9.500 5v14M14.500 5v14" /></>,
  save: <path d="M7 4h10v16l-5-4-5 4z" />,
  export: <path d="M12 4v11M8 11l4 4 4-4M5 19h14" />,
  more: <path d="M6 12h.010M12 12h.010M18 12h.010" strokeWidth="2.600" />,
  add: <path d="M12 5v14M5 12h14" />,
  open: <path d="M10 5H5v14h14v-5M14 5h5v5M19 5l-8 8" />,
}
export type IconName = keyof typeof ICON
export const ToolIcon = ({ name }: { name: IconName }) => <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICON[name]}</svg>

/** An icon that opens a small menu. It closes after a choice, except when the choices are ticks. */
export function IconMenu({ icon, label, on, primary, children }: { icon: IconName; label: string; on?: boolean; primary?: boolean; children: ReactNode }) {
  const [at, setAt] = useState<{ top: number; right: number } | null>(null)
  const open = !!at
  const box = useRef<HTMLDivElement>(null)
  const pop = useRef<HTMLDivElement>(null)
  const setOpen = (on: boolean) => {
    if (!on) return setAt(null)
    const r = box.current!.getBoundingClientRect()
    setAt({ top: r.bottom + 4, right: Math.max(8, innerWidth - r.right) })
  }
  useEffect(() => {
    if (!open) return
    // The menu sits on the page itself, above the dimmed page, so it is outside the box
    const away = (e: PointerEvent) => { const t = e.target as Node; if (!box.current?.contains(t) && !pop.current?.contains(t)) setAt(null) }
    // Before the page hears it, which would close the open paper
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); setAt(null); box.current?.querySelector('button')?.focus() } }
    addEventListener('pointerdown', away)
    addEventListener('keydown', key, true)
    return () => { removeEventListener('pointerdown', away); removeEventListener('keydown', key, true) }
  }, [open])
  return (
    <div className="icon-menu" ref={box}>
      <button className={primary ? 'tool primary' : 'tool'} data-on={on || undefined} aria-label={label} title={label} aria-expanded={open} onClick={() => setOpen(!open)}><ToolIcon name={icon} /></button>
      {at && createPortal(<div ref={pop} className="pop icon-pop" role="group" aria-label={label} style={at} onClick={(e) => { if ((e.target as HTMLElement).closest('button, a')) setAt(null) }}>{children}</div>, document.body)}
    </div>
  )
}
