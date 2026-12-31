/** The missing studies: trials are done, and a filter decides which of them you get to read. */
import { area, egger } from '../sums.ts'
import { rand, times } from './random.ts'

export type Paper = { y: number; se: number; seen: boolean }
/** `filter` 0 to 1: how many trials without a significant good result stay in the drawer. `small` adds a real extra effect in small trials. */
export function world(k: number, effect: number, tau: number, filter: number, small: number, seed: number): Paper[] {
  const r = rand(seed)
  return times(k, () => { const se = 0.08 + 0.42 * r.next() ** 0.8, y = effect + small * (se - 0.08) + tau * r.normal() + se * r.normal(); return { y, se, seen: 1 - area(y / se) < 0.025 || r.next() >= filter } })
}
/** How often Egger's test rings (p < 0.10) in `many` meta-analyses with exactly n published studies. The risk goes down by 14% (log 0.15). */
export function alarms(filter: number, n: number, many: number): number {
  // Only about one study in nine is clearly good by itself, so make enough of them: too few would keep only the lucky worlds.
  const need = Math.ceil((2 * n) / (0.1 + 0.9 * (1 - filter))) + 30
  let hit = 0
  for (let i = 0; i < many; i++) { let s: Paper[] = [], more = need; while (s.length < n) { s = world(more, 0.15, 0.05, filter, 0, 100 + i).filter((p) => p.seen); more *= 2 } if (egger(s.slice(0, n)).p < 0.1) hit++ }
  return hit / many
}
