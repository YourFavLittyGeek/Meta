/** What the learner has seen, tried, finished and understood. Kept in this browser, and beside the library so that every window knows it. */
import { api } from '../api'
import { recall, remember } from '../store'

const DONE = 'galaxy-done', LAST = 'galaxy-last', NOTES = 'galaxy-notes'
/** `ok`: the newest try was right at once. `step`: how often it was right in a row after a mistake. `due`: when to ask again, 0 for never. */
export type Try = { ok: boolean; step: number; due: number; at: number }
export type Notes = { seen: Record<string, number>; did: Record<string, number>; of: Record<string, number>; asked: Record<string, Try> }
export type Level = 'new' | 'viewed' | 'practised' | 'completed' | 'understood'
export const LEVELS: Record<Level, [string, string]> = {
  new: ['Not opened', ''], viewed: ['Opened', 'You looked at it.'], practised: ['Practised', 'You tried something yourself.'],
  completed: ['Completed', 'You went through all of it.'], understood: ['Understood', 'You answered all its questions right at the first try, the last time you were asked.'],
}
const DAY = 86400000, WAIT = [1, 3, 7, 21, 60]

export const finished = () => new Set(recall(DONE).split(' ').filter(Boolean))
export const lastPlace = () => recall(LAST)
export function notes(): Notes {
  const empty = { seen: {}, did: {}, of: {}, asked: {} }
  try { const n = JSON.parse(recall(NOTES) || '{}'); return { ...empty, ...n } } catch { return empty }
}
/** The newer entry wins, so two windows cannot undo each other */
export function merge(a: Notes, b: Partial<Notes>): Notes {
  const top = (x: Record<string, number>, y: Record<string, number> = {}) => { const o = { ...x }; for (const [k, v] of Object.entries(y)) o[k] = Math.max(o[k] ?? 0, v); return o }
  const asked = { ...a.asked }
  for (const [k, v] of Object.entries(b.asked ?? {})) if (!asked[k] || v.at > asked[k].at) asked[k] = v
  return { seen: top(a.seen, b.seen), did: top(a.did, b.did), of: top(a.of, b.of), asked }
}
const listeners = new Set<() => void>()
export const onProgress = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f) } }
const tell = () => listeners.forEach((f) => f())

let timer: ReturnType<typeof setTimeout> | undefined
/** Sends what is new, and takes what other windows have learned */
export async function share(first = false) {
  try {
    const kept = await api.shareLessons({ done: [...finished()], notes: notes(), ...(first ? {} : { last: recall(LAST) }) })
    remember(DONE, [...new Set([...finished(), ...kept.done])].join(' '))
    if (kept.notes) remember(NOTES, JSON.stringify(merge(notes(), kept.notes)))
    if (kept.last && !recall(LAST)) remember(LAST, kept.last)
    tell()
  } catch {
    // This browser still remembers it
  }
}
function keep(change: (n: Notes) => void) {
  const n = notes(); change(n); remember(NOTES, JSON.stringify(n)); tell()
  clearTimeout(timer); timer = setTimeout(() => void share(), 700)
}
export const saw = (id: string) => { remember(LAST, id); keep((n) => { n.seen[id] = Date.now() }) }
export const practised = (id: string) => { if (!notes().did[id]) keep((n) => { n.did[id] = Date.now() }) }
export const complete = (id: string, questions: number) => { remember(DONE, [...finished().add(id)].join(' ')); keep((n) => { n.of[id] = questions }) }
/** `right`: at the first try. A mistake comes back soon, then later and later. */
export function answered(question: string, right: boolean, now = Date.now()) {
  keep((n) => { n.asked[question] = next(n.asked[question], right, now) })
}
export function next(old: Try | undefined, right: boolean, now: number): Try {
  if (!right) return { ok: false, step: 0, due: now, at: now }
  if (!old || (!old.due && old.ok)) return { ok: true, step: 0, due: 0, at: now } // never a problem, so it is not asked again
  const step = Math.min(old.ok ? old.step + 1 : 0, WAIT.length)
  return { ok: true, step, due: step === WAIT.length ? 0 : now + WAIT[step] * DAY, at: now }
}
export function level(id: string, n = notes(), done = finished()): Level {
  const tries = Object.entries(n.asked).filter(([k]) => k.startsWith(`${id}?`))
  if (done.has(id)) return tries.length && tries.length >= (n.of[id] ?? 1) && tries.every(([, t]) => t.ok) ? 'understood' : 'completed'
  return n.did[id] || tries.length ? 'practised' : n.seen[id] ? 'viewed' : 'new'
}
/** Questions to look at again now: the last answer was wrong, or it was wrong once and its time has come */
export const due = (n = notes(), now = Date.now()) => Object.entries(n.asked).filter(([, t]) => t.due && t.due <= now).sort((a, b) => a[1].due - b[1].due).map(([k]) => k)
export const wrong = (n = notes()) => Object.entries(n.asked).filter(([, t]) => !t.ok).map(([k]) => k)
