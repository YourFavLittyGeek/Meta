/** What the app works out on every board that calculates, as JSON. Used by recalculate.R and by the tests.
 *  node --experimental-strip-types lessons/check/dump.ts */
import { readdirSync, readFileSync } from 'node:fs'
import { area, compare, cutoff, egger, line, mean, pCount, pool, pZ, quantile, readLine, sd, SUMS, trimFill, update } from '../../frontend/src/galaxy/sums.ts'

const here = new URL('..', import.meta.url), out: { id: string; kind: string; board: any; got: Record<string, number | string> }[] = []
for (const file of readdirSync(here).filter((f) => /^\d\d-.*\.md$/.test(f)).sort()) {
  let lesson = '', part = '', nth = 0
  for (const row of readFileSync(new URL(file, here), 'utf8').split(/\r?\n/)) {
    if (/^## \d/.test(row)) lesson = row.match(/\d+/)![0]
    if (/^### /.test(row)) { part = row.slice(4).split(':')[0]; nth = 0 }
    const found = row.match(/^<!--board (\w+) (.*)-->$/)
    if (!found) continue
    const kind = found[1], b = JSON.parse(found[2]), got: Record<string, number | string> = {}
    nth += 1
    if (kind === 'forest' && (b.show ?? ['diamond']).some((s: string) => s !== 'weights')) {
      const f = b.log ? Math.log : (v: number) => v, g = b.log ? Math.exp : (v: number) => v
      const s = b.rows.map(([, a, l, h]: any) => ({ y: f(a), se: (f(h) - f(l)) / 3.92 }))
      for (const model of b.models ? ['fixed', 'random'] : [b.model ?? 'random']) {
        const r = pool(s, model as 'fixed' | 'random')
        Object.assign(got, { [`${model} estimate`]: g(r.y), [`${model} low`]: g(r.low), [`${model} high`]: g(r.high), Q: r.Q, 'p for Q': r.pQ, 'I2 %': r.i2 * 100 })
        if (model === 'random') Object.assign(got, { tau2: r.tau2, ...(r.pi ? { 'prediction low': g(r.pi[0]), 'prediction high': g(r.pi[1]) } : {}) })
      }
    }
    // What the learner sees after tapping one study away
    if (kind === 'forest' && b.tap && b.rows.length > 2) {
      const f = b.log ? Math.log : (v: number) => v, g = b.log ? Math.exp : (v: number) => v, s = b.rows.map(([, a, l, h]: any) => ({ y: f(a), se: (f(h) - f(l)) / 3.92 }))
      s.forEach((_: any, i: number) => { const r = pool(s.filter((_: any, j: number) => j !== i), b.model ?? 'random'); Object.assign(got, { [`without ${i + 1} estimate`]: g(r.y), [`without ${i + 1} low`]: g(r.low), [`without ${i + 1} high`]: g(r.high), [`without ${i + 1} I2 %`]: r.i2 * 100 }) })
    }
    if (kind === 'bayes') { const [m, s] = update(b.prior, b.data); Object.assign(got, { 'now mean': m, 'now SD': s, ...(b.null !== undefined ? { 'chance above': 1 - area((b.null - m) / s) } : {}) }) }
    if (kind === 'cutoff') Object.assign(got, cutoff(b.cut, b.well, b.sick))
    if (kind === 'bell' && b.read === 'z') { const z = (b.line - b.curves[0].m) / b.curves[0].sd; Object.assign(got, { z, 'share below': area(z) }) }
    if (kind === 'plot' && b.at !== undefined) for (const l of b.lines.filter((l: any) => !l.dash)) for (const [n, v] of [['start', b.at], ['middle', (b.x[0] + b.x[1]) / 2], ['end', b.x[1]]] as [string, number][]) got[`${l.name} at ${n}`] = readLine(l, v)
    if (kind === 'funnel') {
      const s = b.pts.map(([y, se]: number[]) => ({ y, se })), t = trimFill(s)
      Object.assign(got, { 'plain average': mean(s.map((q: any) => q.y)), 'weighted average': t.before, 'Egger p': egger(s).p, 'filled in': t.made.length, 'average with twins': t.after })
    }
    if (kind === 'people' && b.groups[1] && b.show) for (const [k, , v] of compare(b.groups[0].on, b.groups[0].n, b.groups[1].on, b.groups[1].n)) if (b.show.includes(k)) got[k] = v
    if (kind === 'calc') for (const [k, , v] of SUMS[b.sum](b.slides.map((s: any) => s[4]))) got[k] = v
    if (kind === 'dots') for (const r of b.rows ?? [{ name: 'values', v: b.v }]) Object.assign(got, { [`${r.name} mean`]: mean(r.v), [`${r.name} median`]: quantile(r.v, 0.5), ...(r.v.length > 1 ? { [`${r.name} SD`]: sd(r.v) } : {}), [`${r.name} Q1`]: quantile(r.v, 0.25), [`${r.name} Q3`]: quantile(r.v, 0.75) })
    if (kind === 'bell' && (b.read === 'p' || b.read === 'chance')) {
      const c = b.curves[0], z = (b.line - c.m) / c.sd
      got[b.read] = b.count ? pCount(b.line, b.count[0], b.count[1], b.tail) : b.tail === 'two' ? pZ(z) : b.tail === 'right' ? 1 - area(z) : area(z)
    }
    if (kind === 'plot' && b.fit) { const l = line(b.pts.map((p: any) => p[0]), b.pts.map((p: any) => p[1]), b.weighted ? b.pts.map((p: any) => (p[2] ?? 11) ** 2) : undefined); Object.assign(got, { intercept: l.a, slope: l.b }) }
    if (Object.keys(got).length) out.push({ id: `${file.slice(3, -3)}/${lesson}, ${part}${nth > 1 ? ` (${nth})` : ''}`, kind, board: b, got })
  }
}
console.log(JSON.stringify(out))
