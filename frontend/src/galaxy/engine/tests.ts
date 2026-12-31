/** Diagnostic tests: two hills, a cut-off, and what a result means for one person. */
import { cutoff } from '../sums.ts'
import { times } from './random.ts'

export type Hills = { well: [number, number]; ill: [number, number] }
/** Everything that follows from a cut-off and from how common the illness is */
export function result(sens: number, spec: number, prev: number, N = 1000) {
  const ill = N * prev, tp = ill * sens, fn = ill - tp, tn = (N - ill) * spec, fp = N - ill - tn
  return { tp, fn, tn, fp, ppv: tp + fp > 0 ? tp / (tp + fp) : NaN, npv: tn + fn > 0 ? tn / (tn + fn) : NaN, plus: spec < 1 ? sens / (1 - spec) : Infinity, minus: spec > 0 ? (1 - sens) / spec : Infinity, right: (tp + tn) / N, youden: sens + spec - 1 }
}
export const at = (h: Hills, cut: number) => cutoff(cut, h.well, h.ill)
export const roc = (h: Hills, from: number, to: number) => times(161, (i) => { const cut = to + ((from - to) * i) / 160, r = at(h, cut); return [1 - r.spec, r.sens, cut] as [number, number, number] })
/** Odds after = odds before × likelihood ratio */
export const after = (before: number, lr: number) => { if (before <= 0) return 0; if (before >= 1 || lr === Infinity) return 1; const o = (before / (1 - before)) * lr; return o / (1 + o) }
