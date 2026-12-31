/** Small matrix sums. The matrices here are never bigger than about 30 by 30. */
export type Matrix = number[][]
export function invert(m: Matrix): Matrix {
  const n = m.length, a = m.map((r, i) => [...r, ...r.map((_, j) => (i === j ? 1 : 0))])
  for (let c = 0; c < n; c++) {
    let p = c
    for (let r = c + 1; r < n; r++) if (Math.abs(a[r][c]) > Math.abs(a[p][c])) p = r
    if (Math.abs(a[p][c]) < 1e-12) throw new Error('This matrix has no inverse')
    ;[a[c], a[p]] = [a[p], a[c]]
    const d = a[c][c]
    for (let j = 0; j < 2 * n; j++) a[c][j] /= d
    for (let r = 0; r < n; r++) if (r !== c && a[r][c]) { const f = a[r][c]; for (let j = 0; j < 2 * n; j++) a[r][j] -= f * a[c][j] }
  }
  return a.map((r) => r.slice(n))
}
export const times2 = (m: Matrix, v: number[]) => m.map((r) => r.reduce((s, x, i) => s + x * v[i], 0))
/** Weighted least squares: coefficients and their covariance (weights are 1 / variance) */
export function wls(x: Matrix, y: number[], w: number[]) {
  const p = x[0].length, xx = Array.from({ length: p }, () => Array(p).fill(0) as number[]), xy = Array(p).fill(0) as number[]
  x.forEach((r, i) => { for (let a = 0; a < p; a++) { xy[a] += w[i] * r[a] * y[i]; for (let b = 0; b < p; b++) xx[a][b] += w[i] * r[a] * r[b] } })
  const cov = invert(xx), b = times2(cov, xy)
  return { b, cov, q: x.reduce((s, r, i) => s + w[i] * (y[i] - r.reduce((t, v, j) => t + v * b[j], 0)) ** 2, 0) }
}
export function cholesky(m: Matrix): Matrix {
  const n = m.length, l = Array.from({ length: n }, () => Array(n).fill(0) as number[])
  for (let i = 0; i < n; i++) for (let j = 0; j <= i; j++) { let s = m[i][j]; for (let k = 0; k < j; k++) s -= l[i][k] * l[j][k]; l[i][j] = i === j ? Math.sqrt(Math.max(0, s)) : l[j][j] ? s / l[j][j] : 0 }
  return l
}
