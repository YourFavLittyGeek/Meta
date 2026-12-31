// Checks Stats Galaxy without a browser: every lab draws itself, every link leads somewhere, and what the texts claim is what the app calculates.
// npm run check
import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToString } from 'react-dom/server'
import { createServer } from 'vite'

const vite = await createServer({ server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom', logLevel: 'error' })
const load = (name) => vite.ssrLoadModule(`/src/galaxy/${name}`)
let checks = 0
const ok = (is, text) => { checks++; assert.ok(is, text) }
const near = (a, b, by, text) => ok(Math.abs(a - b) <= by, `${text}: ${a}, not ${b}`)

try {
  // The browser keeps the progress; here a plain object does.
  const kept = {}
  globalThis.localStorage = { getItem: (k) => kept[k] ?? null, setItem: (k, v) => { kept[k] = String(v) }, removeItem: (k) => { delete kept[k] } }
  const [{ LABS }, { PATHS }, { PLANETS }, { lessonsOf }, { Maths }, P, E] = await Promise.all([load('labs/index.ts'), load('paths.ts'), load('planets.ts'), load('read.ts'), load('maths.tsx'), load('progress.ts'),
    Promise.all(['chance', 'meta', 'trial', 'tests', 'model', 'network', 'designs', 'bayes', 'cause', 'bias'].map((n) => load(`engine/${n}.ts`).then((m) => [n, m]))).then(Object.fromEntries)])
  const lessons = new Map()
  for (const p of PLANETS) lessons.set(p.id, (await lessonsOf(p.id)).length)
  const lesson = (p, n) => n >= 1 && n <= (lessons.get(p) ?? 0)

  // Labs and pathways are complete
  const asks = (list, where) => {
    ok(new Set(list.map((a) => a.id)).size === list.length, `${where}: two questions with one name`)
    for (const a of list) {
      ok(/^[a-z0-9-]{1,30}$/.test(a.id), `${where}: the server would not keep "${a.id}"`)
      ok(a.a.length >= 2 && a.a.filter((q) => q[1]).length === 1, `${where} ${a.id}: exactly one right answer`)
      ok(a.a.every((q) => q[2]) && new Set(a.a.map((q) => q[0])).size === a.a.length, `${where} ${a.id}: each answer is different and explained`)
    }
  }
  const labs = {}
  ok(new Set(LABS.map((l) => l.id)).size === LABS.length, 'each lab has its own name')
  for (const info of LABS) {
    const { lab } = labs[info.id] = await info.load()
    ok(/^[a-z]{2,20}(-[a-z]{2,20}){1,3}$/.test(info.id) && lessons.has(info.planet), info.id)
    ok(info.lessons.every(([p, n]) => lesson(p, n)), `${info.id}: a lesson that does not exist`)
    assert.deepEqual(Object.keys(lab.experiments), info.experiments.map(([e]) => e), `${info.id}: experiments in the list and in the lab`)
    ok(lab.formulas.length && lab.limits.length, `${info.id}: says how it calculates, and what it cannot show`)
    for (const [, tex] of lab.formulas) renderToString(createElement(Maths, { tex }))
    asks(Object.values(lab.experiments).flatMap((e) => e.ask), info.id)
    for (const [exp] of info.experiments) {
      const html = renderToString(createElement(lab.Body, { exp }))
      ok(html.length > 400 && !/NaN|undefined|Infinity|\*\*|\[object/.test(html), `${info.id}/${exp}: ${html.match(/.{40}(?:NaN|undefined|Infinity|\*\*|\[object).{20}/)}`)
    }
  }
  for (const p of PATHS) {
    ok(/^[a-z]{2,20}$/.test(p.id) && p.steps.length < 100, p.id)
    p.steps.forEach((s, i) => {
      const at = `path ${p.id}/${i + 1}`
      asks(s.ask, at); ok(s.ask.length && s.text.length && s.links.length, `${at}: something is empty`)
      ok(!s.data || s.data.rows.every((r) => r.length === s.data.head.length), `${at}: a table with a hole`)
      for (const l of s.links) { const [a, b, c] = l.split('/'); ok(a === 'lab' ? LABS.find((q) => q.id === b)?.experiments.some(([e]) => e === c) : lesson(a, +b), `${at}: ${l} leads nowhere`) }
    })
  }

  // What the texts say is what the app calculates
  near(1 - 0.95 ** 20, 0.64, 0.005, 'Saturn: 20 tests, 64% false alarms')
  { const s = [[-4, 1], [-6, 1.2]].map(([y, se], i) => ({ a: 0, b: i + 1, y, se })); near(E.network.indirect(3, s, 1, 2).se, Math.hypot(1, 1.2), 1e-9, 'Ganymede: both doubts add up') }
  { const w = E.bayes.factor([0, 4], [-3, 1.5]), h = E.bayes.factor([0, 30], [-3, 1.5]); ok(w < 1 && h > 1, 'Io: with huge expectations, a significant result speaks for no effect'); ok(E.bayes.factor([0, 4], [0, 0.5]) > 3, 'Io: data can speak for no effect') }
  { const gap = (n) => { const d = [-5, 15 * Math.sqrt(2 / n)]; return Math.abs(E.bayes.belief([0, 1.5], d).after[0] - E.bayes.belief([-8, 2], d).after[0]) }; ok(gap(30) > 5 && gap(3000) < 1, 'Io: many data convince both doctors') }
  { const s = labs['io-bayes'].POOL.slice(0, 3).map(([, y, se]) => ({ y, v: se * se })); near(E.meta.tau2(s, 'REML'), 0, 1e-6, 'Io: with 3 trials the usual tau is 0'); const f = E.bayes.few(s, 3, 20), u = E.meta.analyse(s); ok(f.high - f.low > u.high - u.low, 'Io: the Bayesian interval is wider') }
  for (const [name, up] of [['stroke', 0], ['pain', 2], ['child', 2]]) ok(Object.values(labs['ceres-certainty'].GRADES[name].down).reduce((s, d) => s + d[0], 0) === up, `Ceres: ${name}`)
  ok(E.bias.alarms(0.9, 6, 300) < 0.25 && E.bias.alarms(0.9, 40, 300) > E.bias.alarms(0.9, 6, 300) + 0.1, 'Uranus: the alarm is nearly deaf with few studies')
  { const q = E.tests.result(0.9, 0.95, 0.01); near(q.ppv, 0.15, 0.01, 'Callisto: 1 of 100 is ill, a positive test means 15%') }
  { const q = E.tests.result(0.95, 0.9, 0.001); ok(q.ppv < 0.01, 'Pathway: in the airport nearly all are false alarms') }
  near(120 / 300, 0.4, 0, 'Pathway: the AI finds 40%'); near((120 + 9580) / 10000, 0.97, 0, 'Pathway: and is right in 97%')
  { const m = E.meta.analyse; ok(m([]) === null, 'no studies, no result'); const one = m([{ y: -1, v: 0.04 }]); ok(one && one.pi === null, 'one study has no prediction interval') }

  // Progress: old saves still count, and mistakes come back
  kept['galaxy-done'] = 'earth/1 mars/5'; ok(P.finished().has('mars/5') && P.level('earth/1') === 'completed', 'progress from the last version still counts')
  const day = 86400000; let t = P.next(undefined, false, 0); ok(t.due === 0 && !t.ok, 'a mistake can be tried again at once')
  const gaps = []; for (let now = 0; ;) { t = P.next(t, true, now); if (!t.due) break; gaps.push((t.due - now) / day); now = t.due } assert.deepEqual(gaps, [1, 3, 7, 21, 60])
  ok(P.next(P.next(undefined, true, 0), true, 9).due === 0, 'what was right at once does not come back')
  const n = (asked, more = {}) => ({ seen: {}, did: {}, of: {}, asked, ...more }), T = (yes, at = 1) => ({ ok: yes, step: 0, due: 0, at })
  ok(P.level('x', n({}), new Set()) === 'new' && P.level('x', n({}, { seen: { x: 1 } }), new Set()) === 'viewed' && P.level('x', n({}, { did: { x: 1 } }), new Set()) === 'practised', 'levels before the end')
  ok(P.level('x', n({ 'x?a': T(true) }, { of: { x: 2 } }), new Set(['x'])) === 'completed' && P.level('x', n({ 'x?a': T(true), 'x?b': T(true) }, { of: { x: 2 } }), new Set(['x'])) === 'understood' && P.level('x', n({ 'x?a': T(true), 'x?b': T(false) }, { of: { x: 2 } }), new Set(['x'])) === 'completed', 'understood needs every question right')
  ok(P.merge(n({ 'x?a': T(true, 5) }), { asked: { 'x?a': T(false, 3) } }).asked['x?a'].ok, 'the newer answer wins')
  kept['galaxy-notes'] = '{broken'; ok(P.level('earth/2') === 'new', 'broken notes do not stop the app')
  console.log(`${checks} checks are fine: ${LABS.length} labs, ${LABS.reduce((s, l) => s + l.experiments.length, 0)} experiments, ${PATHS.length} pathways`)
} finally {
  await vite.close()
}
process.exit(0)
