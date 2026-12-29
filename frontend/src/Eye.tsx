import { useEffect, useRef, useState } from 'react'
import { api, type AdviceData, type AdviceItem, type Project } from './api'
import { adviceHere, Tip } from './Advice'
import { Close } from './icons'
import { useActed } from './seen'
import { recall, remember } from './store'

const POPPED = 'eye-popped'
const today = () => new Date().toDateString()
/** A warning opens by itself once a day at most */
const popped = (key: string) => { try { const s = JSON.parse(recall(POPPED) || '{}'); return s.day === today() && s.keys.includes(key) } catch { return false } }
const pop = (key: string) => {
  let keys: string[] = []
  try { const s = JSON.parse(recall(POPPED) || '{}'); if (s.day === today()) keys = s.keys } catch { /* unreadable: start again */ }
  remember(POPPED, JSON.stringify({ day: today(), keys: [...keys, key].slice(-200) }))
}
const typing = () => !!document.activeElement?.closest('input:not([type=checkbox], [type=radio]), textarea, select, [contenteditable]')
const covered = () => !!document.querySelector('[role=alertdialog], dialog[open], .reader')

export type State = 'calm' | 'tips' | 'warn' | 'busy' | 'off'

/** Whether the AI really answers. While it does not, it is asked again, because it can be starting. */
export function useAi(again: unknown) {
  const [ai, setAi] = useState({ ready: true, problem: '' })
  useEffect(() => {
    let live = true
    const look = () => void api.aiCheck().then((a) => { if (live) setAi((b) => (a.ready === b.ready && a.problem === b.problem ? b : a)) }, () => {})
    look()
    addEventListener('focus', look)
    const timer = ai.problem ? setInterval(look, 8000) : 0
    return () => { live = false; removeEventListener('focus', look); clearInterval(timer) }
  }, [ai.problem, again])
  return ai
}

/** What is worth showing now, the most important first: what was just done, what is wrong, this page, and ideas of the AI. */
export function useTips(project: Project | null, data: AdviceData | null, view: string, item: string | null) {
  const acted = useActed()
  const [just, setJust] = useState<AdviceItem | null>(null)
  const pid = project?.id
  const quiet = !data || data.mode === 'quiet'
  useEffect(() => {
    if (!pid || quiet || acted === '{}') return setJust(null)
    let live = true
    const timer = setTimeout(() => void api.look(pid, { view, item, screen: JSON.parse(acted) }).then((r) => live && setJust(r.item), () => {}), 300)
    return () => { live = false; clearTimeout(timer) }
  }, [pid, quiet, view, acted, data?.hidden])
  if (!data || quiet) return []
  const all = [...(just ? [just] : []), ...data.items.filter((i) => i.must), ...adviceHere(data, view, item), ...data.items.filter((i) => i.ai)]
  return all.filter((i, n) => all.findIndex((x) => x.id === i.id) === n)
}

/** The iris in small. It looks towards the pointer. */
function Iris({ state, count }: { state: State; count: number }) {
  const eye = useRef<HTMLSpanElement>(null)
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let frame = 0
    const move = (e: PointerEvent) => {
      if (frame) return
      frame = requestAnimationFrame(() => {
        frame = 0
        const b = eye.current?.getBoundingClientRect()
        if (!b) return
        const x = e.clientX - b.left - b.width / 2, y = e.clientY - b.top - b.height / 2, far = Math.hypot(x, y) || 1, by = Math.min(3, far / 60)
        eye.current!.style.setProperty('--look', `${(x / far) * by}px ${(y / far) * by}px`)
      })
    }
    addEventListener('pointermove', move, { passive: true })
    return () => { removeEventListener('pointermove', move); cancelAnimationFrame(frame) }
  }, [])
  return (
    <>
      <span className="iris" ref={eye} data-state={state} aria-hidden="true"><i className="threads" /><i className="pupil" /></span>
      {count > 0 && <b className="count" key={count} aria-hidden="true">{count > 9 ? '9+' : count}</b>}
    </>
  )
}

/** The eye with its bubble. Pointing at it or reaching it with the keyboard shows the bubble, a click goes on. */
export function Floating({ state, count, name, onClick, open, setOpen, away, children }: {
  state: State; count: number; name: string; onClick: () => void; open: boolean; setOpen: (open: boolean) => void; away?: boolean; children: React.ReactNode
}) {
  const timer = useRef(0)
  const later = (to: boolean, ms: number) => { clearTimeout(timer.current); timer.current = window.setTimeout(() => setOpen(to), ms) }
  useEffect(() => () => clearTimeout(timer.current), [])
  if (away) return null
  return (
    <div className="floating" data-state={state}
      onPointerEnter={(e) => { if (e.pointerType === 'mouse') { if (open) clearTimeout(timer.current); else later(true, 250) } }}
      onPointerLeave={(e) => { if (e.pointerType === 'mouse' && !e.currentTarget.contains(document.activeElement)) later(false, 500) }}
      onKeyDown={(e) => { if (e.key === 'Escape') setOpen(false) }}
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) later(false, 200) }}>
      <div aria-live="polite">{open && <div className="bubble"><button className="icon close" aria-label="Close" onClick={() => { clearTimeout(timer.current); setOpen(false) }}><Close /></button>{children}</div>}</div>
      <button className="the-eye" aria-label={name} onFocus={(e) => { if (e.currentTarget.matches(':focus-visible')) later(true, 0) }} onClick={() => { clearTimeout(timer.current); setOpen(false); onClick() }}><Iris state={state} count={count} /></button>
    </div>
  )
}

export function Eye({ project, view, item, data, setData, tips, ai, away, onAsk, reload }: {
  project: Project; view: string; item: string | null; data: AdviceData | null; setData: (d: AdviceData) => void; tips: AdviceItem[]; ai: { ready: boolean; problem: string }
  /** The chat is in sight and takes over */
  away: boolean; onAsk: (tip: AdviceItem | null, explain: boolean) => void; reload: () => void
}) {
  const [open, setOpen] = useState(false)
  const [at, setAt] = useState<string | null>(null) // the warning that opened by itself
  const used = useRef('') // a page opens one by itself, so that closing it does not bring the next
  const off = !ai.ready || !!ai.problem
  const first = tips.find((t) => t.id === at) ?? tips[0]
  const warning = tips.find((t) => t.must && !popped(`${project.id}|${t.id}`))
  const just = !!warning?.id.startsWith('said:')
  useEffect(() => {
    if (!warning || away || (used.current === view && !just)) return
    const timer = setInterval(() => {
      if (typing() || covered() || document.hidden) return
      clearInterval(timer)
      used.current = view
      pop(`${project.id}|${warning.id}`)
      setAt(warning.id)
      setOpen(true)
    }, just ? 300 : 1200)
    return () => clearInterval(timer)
  }, [warning?.id, away, view, project.id])
  useEffect(() => { setOpen(false); setAt(null) }, [view])
  useEffect(() => { if (!open) setAt(null) }, [open])
  const busy = !!data?.job.running
  const state: State = tips.some((t) => t.must) ? 'warn' : busy ? 'busy' : off ? 'off' : tips.length ? 'tips' : 'calm'
  const many = tips.length, said = many ? `${many} ${many === 1 ? 'tip' : 'tips'}` : busy ? 'DALIL is working' : off ? 'The AI is not ready' : 'Nothing to say now'
  return (
    <Floating state={state} count={many} name={`Ask DALIL. ${said}.`} open={open} setOpen={setOpen} away={away} onClick={() => onAsk(first ?? null, false)}>
      {first ? (
        <>
          <Tip key={first.id} project={project} tip={first} data={data!} setData={setData} reload={reload} here={view} onMore={() => { setOpen(false); onAsk(first, true) }} onDone={() => setOpen(false)} />
          {many > 1 && <button className="link" onClick={() => { setOpen(false); onAsk(first, false) }}>{many - 1} more</button>}
        </>
      ) : <p className="muted">{busy ? `${data!.job.step || 'Working'}…` : data?.mode === 'quiet' ? 'Quiet: I only answer when you ask.' : 'Nothing to fix on this page. Click to ask me something.'}</p>}
      {busy && first && <p className="muted">{data!.job.step || 'Working'}…</p>}
      {off && <p className="muted">{ai.ready ? ai.problem : 'There is no AI yet. These tips work without one.'} <a href="#/settings" onClick={() => sessionStorage.setItem('settings-tab', 'AI')}>{ai.ready ? 'Open Settings' : 'Set up the AI'}</a></p>}
    </Floating>
  )
}

/** Outside a project: how much waits in all of them, and whether the AI runs. */
export function AwayEye({ waiting, area }: { waiting: number; area: string }) {
  const [open, setOpen] = useState(false)
  const ai = useAi(area)
  const off = !ai.ready || !!ai.problem
  useEffect(() => setOpen(false), [area])
  const said = waiting ? `${waiting} ${waiting === 1 ? 'thing needs' : 'things need'} you in your projects.` : 'Nothing waits for you.'
  return (
    <Floating state={off ? 'off' : waiting ? 'tips' : 'calm'} count={waiting} name={`DALIL. ${said}`} open={open} setOpen={setOpen} onClick={() => { location.hash = waiting ? '#/today' : '#/' }}>
      <p>{said}</p>
      <p className="muted">{waiting ? 'Click to see what.' : 'Click to ask or to plan a review.'}</p>
      {off && <p className="muted">{ai.ready ? ai.problem : 'There is no AI yet.'} <a href="#/settings" onClick={() => sessionStorage.setItem('settings-tab', 'AI')}>{ai.ready ? 'Open Settings' : 'Set up the AI'}</a></p>}
    </Floating>
  )
}
