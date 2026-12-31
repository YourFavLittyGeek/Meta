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
  const wide = k > 2 ? t95(k - 2) * Math.sqrt(tau2 + se * se) : NaN
  return { y, se, low: y - 1.96 * se, high: y + 1.96 * se, weights: w.map((v) => v / W), Q, i2, tau2, pi: [y - wide, y + wide], p: pZ(y / se) }
}
/** A straight line through points */
export function line(x: number[], y: number[]) {
  const mx = mean(x), my = mean(y), sxx = sum(x.map((v) => (v - mx) ** 2)), b = sum(x.map((v, i) => (v - mx) * (y[i] - my))) / sxx, a = my - b * mx
  const left = sum(x.map((v, i) => (y[i] - a - b * v) ** 2)), sse = Math.sqrt((left / (x.length - 2)) * (1 / x.length + (mx * mx) / sxx))
  const r = b * Math.sqrt(sxx / sum(y.map((v) => (v - my) ** 2)))
  return { a, b, r, p: pT(a / sse, x.length - 2) }
}
/** Egger's test: the effect over its standard error, against precision */
export const egger = (s: Study[]) => line(s.map((q) => 1 / q.se), s.map((q) => q.y / q.se))
export const showP = (p: number) => (p < 0.001 ? 'p < 0.001' : `p = ${p.toFixed(p < 0.1 ? 3 : 2)}`)
