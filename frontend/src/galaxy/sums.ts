/** The sums behind the boards. They are real, so a dragged dot changes the true answer. */
export const sum = (a: number[]) => a.reduce((s, v) => s + v, 0)
export const mean = (a: number[]) => sum(a) / a.length
export const quantile = (a: number[], q: number) => {
  const s = [...a].sort((x, y) => x - y), at = (s.length - 1) * q, low = Math.floor(at)
  return s[low] + (at - low) * ((s[low + 1] ?? s[low]) - s[low])
}
export const sd = (a: number[]) => { const m = mean(a); return Math.sqrt(sum(a.map((v) => (v - m) ** 2)) / (a.length - 1)) }

const lgamma = (x: number) => {
  let y = x, s = 1.000000000190015
  const t = x + 5.5 - (x + 0.5) * Math.log(x + 5.5)
  for (const c of [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 0.001208650973866179, -0.000005395239384953]) s += c / ++y
  return -t + Math.log((2.5066282746310005 * s) / x)
}
function beta(a: number, b: number, x: number): number {
  if (x <= 0) return 0
  if (x >= 1) return 1
  if (x >= (a + 1) / (a + b + 2)) return 1 - beta(b, a, 1 - x)
  let c = 1, d = 1 / (1 - ((a + b) * x) / (a + 1)), h = d
  for (let m = 1; m < 300; m++) {
    let n = (m * (b - m) * x) / ((a + 2 * m - 1) * (a + 2 * m))
    d = 1 / (1 + n * d); c = 1 + n / c; h *= d * c
    n = (-(a + m) * (a + b + m) * x) / ((a + 2 * m) * (a + 2 * m + 1))
    d = 1 / (1 + n * d); c = 1 + n / c; h *= d * c
    if (Math.abs(d * c - 1) < 1e-12) break
  }
  return (Math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x)) * h) / a
}
/** Two-sided p from t */
export const pT = (t: number, df: number) => beta(df / 2, 0.5, df / (df + t * t))
export const pZ = (z: number) => pT(z, 1e7)
/** Area of the bell to the left of z */
export const area = (z: number) => (z < 0 ? pZ(z) / 2 : 1 - pZ(z) / 2)
const solve = (f: (x: number) => number) => { let a = 0, b = 200; for (let i = 0; i < 80; i++) { const m = (a + b) / 2; if (f(m) > 0) a = m; else b = m } return (a + b) / 2 }
export const t95 = (df: number) => solve((t) => pT(t, df) - 0.05)

/** Two-sided and one-sided p from counting, for things that happen or don't: k of n, when the chance is q */
export function pCount(k: number, n: number, q: number, side: 'two' | 'right' | 'left') {
  const each = Array.from({ length: n + 1 }, (_, i) => Math.exp(lgamma(n + 1) - lgamma(i + 1) - lgamma(n - i + 1) + i * Math.log(q) + (n - i) * Math.log(1 - q)))
  return Math.min(1, sum(each.filter((v, i) => (side === 'right' ? i >= k : side === 'left' ? i <= k : v <= each[k] * (1 + 1e-7)))))
}
/** Fisher's exact test, two-sided: all tables with the same totals that are as unlikely as this one, or less likely */
export function fisher(a: number, n: number, b: number, m: number) {
  const k = a + b, pick = (x: number, y: number) => lgamma(x + 1) - lgamma(y + 1) - lgamma(x - y + 1)
  const each = Array.from({ length: Math.min(n, k) - Math.max(0, k - m) + 1 }, (_, i) => { const j = i + Math.max(0, k - m); return Math.exp(pick(n, j) + pick(m, k - j) - pick(n + m, k)) })
  return Math.min(1, sum(each.filter((v) => v <= each[a - Math.max(0, k - m)] * (1 + 1e-7))))
}
/** p from chi² */
export function pChi(x: number, df: number) {
  if (x <= 0) return 1
  const a = df / 2, h = x / 2, first = Math.exp(a * Math.log(h) - h - lgamma(a + 1))
  if (h > 500) return 0
  let term = first, total = first
  for (let i = 1; i < 2000 && term > total * 1e-14; i++) { term *= h / (a + i); total += term }
  return Math.max(0, 1 - total)
}

/** Two bells together: what you thought before, and the data. Each counts by how sure it is. */
export function update(before: [number, number], data: [number, number]): [number, number] {
  const w = 1 / before[1] ** 2 + 1 / data[1] ** 2
  return [(before[0] / before[1] ** 2 + data[0] / data[1] ** 2) / w, Math.sqrt(1 / w)]
}
/** Two bells and a cut-off: ill people found, healthy people cleared, and the area under the curve */
export const cutoff = (cut: number, [wm, ws]: number[], [sm, ss]: number[]) => ({ sens: 1 - area((cut - sm) / ss), spec: area((cut - wm) / ws), auc: area((sm - wm) / Math.hypot(ws, ss)) })
/** The height of a drawn line at one place */
export function readLine(l: { pts: [number, number][]; step?: boolean }, v: number) {
  const i = l.pts.filter((p) => p[0] <= v).length - 1, a = l.pts[Math.max(0, i)], z = l.pts[i + 1]
  return l.step || !z ? a[1] : a[1] + ((v - a[0]) / (z[0] - a[0])) * (z[1] - a[1])
}
/** How many of 100 lie below z, without pretending that it's nobody or everybody */
export const below = (z: number) => { const q = area(z) * 100; return q < 1 ? 'Fewer than 1' : q > 99 ? 'More than 99' : num(q, 0) }

export type Study = { y: number; se: number }
/** Pools the studies: common effect, or random effects with REML */
export function pool(s: Study[], model: 'fixed' | 'random') {
  const w0 = s.map((q) => 1 / q.se ** 2), m0 = sum(s.map((q, i) => w0[i] * q.y)) / sum(w0), k = s.length
  const Q = sum(s.map((q, i) => w0[i] * (q.y - m0) ** 2)), i2 = k > 1 && Q > 0 ? Math.max(0, (Q - (k - 1)) / Q) : 0
  let tau2 = 0
  if (k > 1) for (let i = 0; i < 300; i++) {
    const w = s.map((q) => 1 / (q.se ** 2 + tau2)), W = sum(w), m = sum(s.map((q, j) => w[j] * q.y)) / W
    const next = Math.max(0, sum(s.map((q, j) => w[j] ** 2 * ((q.y - m) ** 2 - q.se ** 2))) / sum(w.map((v) => v * v)) + 1 / W)
    if (Math.abs(next - tau2) < 1e-10) break
    tau2 = next
  }
  const w = s.map((q) => 1 / (q.se ** 2 + (model === 'random' ? tau2 : 0))), W = sum(w), y = sum(s.map((q, i) => w[i] * q.y)) / W, se = Math.sqrt(1 / W)
  // The formula of the Cochrane Handbook, 10.10.4.3 (t with k - 1 degrees of freedom)
  const wide = k > 2 ? t95(k - 1) * Math.sqrt(tau2 + se * se) : NaN
  return { y, se, low: y - 1.96 * se, high: y + 1.96 * se, weights: w.map((v) => v / W), Q, pQ: k > 1 ? pChi(Q, k - 1) : NaN, i2, tau2, pi: [y - wide, y + wide], p: pZ(y / se) }
}
/** A straight line through points. With weights, heavy points pull more; p and r are for lines without weights. */
export function line(x: number[], y: number[], w = x.map(() => 1)) {
  const W = sum(w), mx = sum(x.map((v, i) => w[i] * v)) / W, my = sum(y.map((v, i) => w[i] * v)) / W, sxx = sum(x.map((v, i) => w[i] * (v - mx) ** 2)), b = sum(x.map((v, i) => w[i] * (v - mx) * (y[i] - my))) / sxx, a = my - b * mx
  const left = sum(x.map((v, i) => (y[i] - a - b * v) ** 2)), sse = Math.sqrt((left / (x.length - 2)) * (1 / x.length + (mx * mx) / sxx))
  const r = b * Math.sqrt(sxx / sum(y.map((v) => (v - my) ** 2)))
  return { a, b, r, p: pT(a / sse, x.length - 2) }
}
/** Egger's test: the effect over its standard error, against precision */
export const egger = (s: Study[]) => line(s.map((q) => 1 / q.se), s.map((q) => q.y / q.se))
/** Trim and fill (Duval and Tweedie, estimator L0): the made-up twins, and the pooled result with them */
export function trimFill(s: Study[]) {
  const flip = egger(s).a < 0 ? -1 : 1, all = s.map((q) => ({ y: flip * q.y, se: q.se })).sort((a, b) => a.y - b.y), n = all.length
  let k = 0, mid = 0
  for (let i = 0; i < 100; i++) {
    mid = pool(all.slice(0, n - k), 'random').y
    const far = all.map((q) => Math.abs(q.y - mid)), up = sum(all.map((q, j) => (q.y > mid ? 1 + far.filter((v) => v < far[j]).length + (far.filter((v) => v === far[j]).length - 1) / 2 : 0)))
    const next = Math.max(0, Math.round((4 * up - n * (n + 1)) / (2 * n - 1)))
    if (next === k) break
    k = next
  }
  const made = k ? all.slice(n - k).map((q) => ({ y: flip * (2 * mid - q.y), se: q.se })) : []
  return { made, mid: flip * mid, before: pool(s, 'random').y, after: pool([...s, ...made], 'random').y }
}
export const showP = (p: number) => (!Number.isFinite(p) ? 'not possible here' : p < 0.001 ? 'p < 0.001' : `p = ${p.toFixed(p < 0.1 ? 3 : 2)}`)
export const num = (v: number, d = 1) => (Math.abs(v) < 0.5 * 10 ** -d ? 0 : v).toFixed(d).replace('-', '−')

/** Yes or no in two groups: a of n against b of m */
export function compare(a: number, n: number, b: number, m = 0): [string, string, string][] {
  if (!m) return []
  const A = a / n, B = b / m, q = (a + b) / (n + m), se = Math.sqrt(q * (1 - q) * (1 / n + 1 / m))
  return [
    ['rr', 'Risk ratio', b ? num(A / B, 2) : 'not possible: nobody in the second group'],
    ['or', 'Odds ratio', a < n && b ? num((a * (m - b)) / ((n - a) * b), 2) : 'not possible with a zero'],
    ['rd', 'Risk difference', `${num((A - B) * 100, 0)} in 100`],
    ['nnt', A > B ? 'Number needed to harm' : 'Number needed to treat', A === B ? 'no difference' : `${Math.ceil(Math.abs(1 / (A - B)) - 1e-9)}`],
    ['p', 'Chi² test', se ? showP(pZ((A - B) / se)) : 'nothing to test'],
    ['fisher', 'Fisher’s test', se ? showP(fisher(a, n, b, m)) : 'nothing to test'],
  ]
}
/** Small sums with sliders */
export const SUMS: Record<string, (v: number[]) => [string, string, string][]> = {
  se: ([s, n]) => [['se', 'Standard error', num(s / Math.sqrt(n), 1)], ['ci', '95% confidence interval, about', `± ${num((1.96 * s) / Math.sqrt(n), 1)}`]],
  smd: ([d, s]) => [['smd', 'SMD', num(d / s, 2)]],
  nnt: ([a, b]) => [['rd', 'Difference', `${num(Math.abs(a - b), 0)} in 100`], ['nnt', a > b ? 'Number needed to harm' : 'Number needed to treat', a === b ? 'no difference' : `${Math.ceil(100 / Math.abs(a - b) - 1e-9)}`]],
  ppv: ([prev, sens, spec]) => { const ill = prev * 10, tp = (ill * sens) / 100, fp = ((1000 - ill) * (100 - spec)) / 100; return [['tp', 'Ill, test positive', num(tp, 0)], ['fp', 'Healthy, test positive', num(fp, 0)], ['ppv', 'Positive test: really ill', `${num((100 * tp) / (tp + fp || 1), 0)}%`]] },
  many: ([n]) => [['any', 'Chance of a false alarm somewhere', `${num((1 - 0.95 ** n) * 100, 0)}%`]],
  power: ([n, d]) => { const q = d * Math.sqrt(n / 2); return [['power', 'Power: chance to see it', `${num((area(q - 1.96) + area(-q - 1.96)) * 100, 0)}%`]] },
  thousand: ([base, rr]) => (base * rr > 1000
    ? [['with', 'With the treatment', 'not possible'], ['diff', 'Why', 'this risk and this ratio would give more than 1,000 in 1,000']]
    : [['with', 'With the treatment', `${num(base * rr, 0)} in 1,000`], ['diff', 'Difference', rr === 1 ? 'none' : `${num(Math.abs(base * rr - base), 0)} ${rr < 1 ? 'fewer' : 'more'} per 1,000`]]),
  deff: ([m, icc, n]) => { const d = 1 + (m - 1) * icc; return [['deff', 'Design effect', num(d, 1)], ['n', 'People that really count', `${num(n / d, 0)} of ${n}`]] },
  rate: ([e, t]) => [['rate', 'Rate', `${num(e / t, 2)} for each person-year`], ['per100', 'The same, for 100 person-years', num((e / t) * 100, 0)]],
  // With yes or no and two people, agreement P leaves luck only between (1 - (1 - P)²) / 2 and (1 + P²) / 2
  kappa: ([agree, luck]) => { const P = agree / 100, L = luck / 100; return [['kappa', 'Kappa', L > (1 + P * P) / 2 + 0.005 || L < (1 - (1 - P) ** 2) / 2 - 0.005 ? 'these two numbers can’t happen together' : num((agree - luck) / (100 - luck), 2)]] },
}
