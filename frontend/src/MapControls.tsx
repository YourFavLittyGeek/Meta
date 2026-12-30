import { useEffect, useRef, useState } from 'react'

export interface Idea { name: string; color: string; count: number }
/** One line of the settings. With `on` it is a switch, or one of several when the group has `one`. */
export interface Setting { name: string; on?: boolean; off?: string; run: () => void }
export interface Group { name: string; one?: boolean; items: Setting[] }

const PLAIN = '#c9d4f0'
export const Light = ({ color, state }: { color?: string; state?: boolean }) => <i className="light" data-off={state === false || undefined} style={{ '--c': color ?? PLAIN } as React.CSSProperties} />

/** The star at the bottom left. It opens the ideas, and the settings turn over in the same place. */
export function StarMenu({ ideas, idea, total, groups, help, open, setOpen, onIdea }: {
  ideas: Idea[]; idea: number; total: number; groups: Group[]; help: string; open: boolean; setOpen: (open: boolean) => void; onIdea: (k: number) => void
}) {
  const [settings, setSettings] = useState(ideas.length === 0)
  const [pinned, setPinned] = useState(false) // opened with a click, so it stays when the mouse leaves
  const leaving = useRef(0)
  const now = ideas[idea]
  useEffect(() => { if (!open) { setPinned(false); setSettings(ideas.length === 0) } }, [open, ideas.length])
  useEffect(() => () => clearTimeout(leaving.current), [])
  const go = (k: number) => { setOpen(false); onIdea(k) }
  return (
    <div className="sky-hub" onPointerEnter={(e) => { clearTimeout(leaving.current); if (e.pointerType === 'mouse') setOpen(true) }}
      onPointerLeave={(e) => { if (e.pointerType === 'mouse' && !pinned) leaving.current = window.setTimeout(() => setOpen(false), 320) }}>
      {open && (
        <div className="sky-menu" id="sky-menu">
          {!settings ? (
            <div key="ideas">
              <ul>
                {ideas.map((t, k) => <li key={t.name}><button aria-current={k === idea || undefined} style={{ color: t.color }} onClick={() => go(k)}><Light color={t.color} />{t.name}<small>{t.count}</small></button></li>)}
                <li><button onClick={() => go(-1)}><Light />Show everything<small>{total}</small></button></li>
              </ul>
              <button className="map-turn" onClick={() => { setPinned(true); setSettings(true) }}>Map settings ›</button>
            </div>
          ) : (
            <div key="settings">
              {groups.map((g) => (
                <section key={g.name} role={g.one ? 'radiogroup' : 'group'} aria-label={g.name}>
                  <h2>{g.name}</h2>
                  <ul>{g.items.map((s) => (
                    <li key={s.name}><button disabled={!!s.off} title={s.off} role={g.one ? 'radio' : undefined} aria-checked={g.one ? s.on : undefined} aria-pressed={!g.one && s.on !== undefined ? s.on : undefined}
                      onClick={() => { setPinned(true); s.run() }}><Light state={s.on} />{s.name}</button></li>
                  ))}</ul>
                </section>
              ))}
              <p>{help}</p>
              {ideas.length > 0 && <button className="map-turn" onClick={() => setSettings(false)}>‹ Ideas</button>}
            </div>
          )}
        </div>
      )}
      <button className="sky-star" aria-expanded={open} aria-controls="sky-menu" style={{ '--c': now?.color ?? PLAIN } as React.CSSProperties}
        onClick={() => { if (open && pinned) return setOpen(false); setPinned(true); setOpen(true) }}>
        <svg width="26" height="26" viewBox="-13 -13 26 26" aria-hidden="true"><path d="M0-12C.7-3 3-.7 12 0 3 .7 .7 3 0 12-.7 3-3 .7-12 0-3-.7-.7-3 0-12z" fill="currentColor" /></svg>
        <b>{now?.name ?? (ideas.length ? 'Ideas' : 'Map settings')}</b>
      </button>
    </div>
  )
}

/** The years as a band of faint stars, one for each paper, and a thin light at the chosen year */
export function Years({ papers, from, to, year, playing, onYear, onPlay }: {
  papers: { year: number; color: string }[]; from: number; to: number; year: number; playing: boolean; onYear: (y: number) => void; onPlay: () => void
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const el = canvas.current!
    const draw = () => {
      const dpr = Math.min(2, devicePixelRatio || 1)
      const [w, h] = [el.clientWidth, el.clientHeight]
      el.width = w * dpr; el.height = h * dpr
      const c = el.getContext('2d')!
      c.scale(dpr, dpr)
      // The first and last years stand at the ends of the band, on the same line as the papers and the play button
      const edge = 46
      const at = (y: number) => edge + ((y - from) / Math.max(1, to - from)) * (w - 2 * edge)
      const wide = Math.min(40, (w - 2 * edge) / Math.max(1, to - from))
      const middle = h / 2
      papers.forEach((p, i) => {
        // The same place each time, and different for every paper
        const n = Math.imul(i + 1, 2654435761) >>> 0
        const [x, y, z] = [(n % 997) / 997 - 0.5, ((n >>> 9) % 991) / 991 - 0.5, ((n >>> 5) % 983) / 983 - 0.5]
        const later = p.year > year
        c.globalAlpha = later ? 0.13 : 0.75
        c.fillStyle = later ? '#9aa3b8' : p.color
        c.beginPath(); c.arc(at(p.year) + x * wide * 0.95, middle + (y + z * 0.5) * 16, 0.6 + (n % 7) * 0.08, 0, 6.3); c.fill()
      })
      c.globalAlpha = 1
      const x = at(year)
      const light = c.createLinearGradient(0, middle - 14, 0, middle + 14)
      light.addColorStop(0, 'rgba(220,230,255,0)'); light.addColorStop(0.5, 'rgba(220,230,255,.85)'); light.addColorStop(1, 'rgba(220,230,255,0)')
      c.fillStyle = light; c.fillRect(x - 0.5, middle - 14, 1, 28)
      c.font = '12px "IBM Plex Sans", sans-serif'; c.textBaseline = 'middle'
      const end = (y: number, left: boolean) => {
        c.fillStyle = y === year ? '#e6ebfa' : '#96a1be'
        c.textAlign = left ? 'left' : 'right'
        c.fillText(String(y), left ? 4 : w - 4, middle)
      }
      end(from, true); end(to, false)
      if (year !== from && year !== to) {
        c.fillStyle = '#e6ebfa'; c.textAlign = 'center'; c.textBaseline = 'bottom'
        c.fillText(String(year), Math.min(Math.max(x, edge + 12), w - edge - 12), middle - 15)
      }
    }
    const size = new ResizeObserver(draw)
    size.observe(el)
    return () => size.disconnect()
  }, [papers, from, to, year])
  return (
    <div className="sky-years">
      <button aria-label={playing ? 'Stop' : 'Play the years'} onClick={onPlay}><svg width="11" height="11" viewBox="0 0 16 16" aria-hidden="true"><path d={playing ? 'M4 2v12M12 2v12' : 'M3 1.500 14 8 3 14.500z'} /></svg></button>
      <div><canvas ref={canvas} /><input type="range" aria-label="Show papers up to this year" min={from} max={to} value={year} onChange={(e) => onYear(+e.target.value)} /></div>
    </div>
  )
}
