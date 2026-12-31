/** The frame around every laboratory: what to try, the bench, the questions, the formulas */
import { useEffect, useRef, useState } from 'react'
import { Rich, Question, type Lab } from './labs/kit'
import { LABS, type LabInfo } from './labs'
import { Maths } from './maths'
import { complete, level, notes, practised, saw } from './progress'
import { Mark, Page, placeOf, planetOf, useInView, useProgress } from './parts'

const count = (lab: Lab) => Object.values(lab.experiments).reduce((s, e) => s + e.ask.length, 0)

export function LabPage({ info, exp }: { info: LabInfo; exp: string | null }) {
  const [lab, setLab] = useState<Lab | null>(null), [failed, setFailed] = useState(false), id = `lab/${info.id}`, planet = planetOf(info.planet), at = Math.max(0, info.experiments.findIndex(([e]) => e === exp)), [key, name] = info.experiments[at], top = useInView(key), was = useRef(key)
  useProgress()
  useEffect(() => { let here = true; setLab(null); setFailed(false); info.load().then((m) => here && setLab(m.lab), () => here && setFailed(true)); saw(id); return () => { here = false } }, [info, id])
  useEffect(() => { if (was.current !== key) top.current?.scrollIntoView({ block: 'start' }); was.current = key }, [key])
  const asked = notes().asked, ready = (e: string) => !!lab && lab.experiments[e].ask.every((a) => asked[`${id}?${a.id}`])
  const check = () => { const now = notes().asked; if (lab && info.experiments.every(([e]) => lab.experiments[e].ask.every((a) => now[`${id}?${a.id}`]))) complete(id, count(lab)) }
  const e = lab?.experiments[key], next = info.experiments[at + 1], Body = lab?.Body, all = LABS.indexOf(info)
  return (
    <Page at="labs" title={info.name} sub={info.goal} planet={planet} land={`world-${planet.id}`} crumbs={[['Labs', '#/galaxy/labs'], [planet.name, `#/galaxy/${planet.id}`]]}>
      <nav className="lab-steps" aria-label="Experiments of this lab" ref={top}>{info.experiments.map(([x, n], i) => <a key={x} href={`#/galaxy/lab/${info.id}/${x}`} aria-current={i === at ? 'step' : undefined}><b>{ready(x) ? '✓' : i + 1}</b><span>{n}{ready(x) && <span className="lab-hide"> (questions answered)</span>}</span></a>)}</nav>
      {failed ? <p className="g-empty">The lab couldn’t be loaded. <button type="button" className="pill" onClick={() => location.reload()}>Try again</button></p> : !e || !Body ? <p className="g-empty" role="status">Setting up the lab…</p> : (
        <div className="lab" key={key}>
          <section className="lab-guide"><h2>{at + 1}. {name}</h2><ol>{e.try.map((t) => <li key={t}><Rich text={t} /></li>)}</ol><p className="lab-look"><b>Look at: </b><Rich text={e.look} /></p></section>
          <section className="lab-bench" aria-label={`Bench: ${name}`} onInput={() => practised(id)} onClick={() => practised(id)}><Body exp={key} /><p className="lab-made">Made-up data, to learn with. Not medical advice.</p></section>
          <section className="lab-asks"><h2>Check yourself</h2>{e.ask.map((a) => <Question key={a.id} ask={a} id={`${id}?${a.id}`} onRight={check} />)}
            <div className="g-go">{next ? <a className="pill lead" href={`#/galaxy/lab/${info.id}/${next[0]}`}>Next: {next[1]}</a> : <>{LABS[all + 1] && <a className="pill lead" href={`#/galaxy/lab/${LABS[all + 1].id}`}>Next lab: {LABS[all + 1].name}</a>}<a className="pill" href={`#/galaxy/${planet.id}`}>Back to {planet.name}</a></>}<span className="lab-level"><Mark is={level(id)} /> {({ new: '', viewed: 'opened', practised: 'practised', completed: 'completed', understood: 'understood' })[level(id)]}</span></div></section>
          <section className="lab-more">
            <details><summary>How is it calculated?</summary>{lab!.formulas.map(([n, tex, note]) => <div key={n} className="lab-formula"><h3>{n}</h3><Maths tex={tex} /><p>{note}</p></div>)}</details>
            <details><summary>What this lab can’t show</summary><ul>{lab!.limits.map((l) => <li key={l}>{l}</li>)}</ul></details>
            <details><summary>Lessons that explain it</summary><ul>{info.lessons.map(([p, n]) => <li key={p + n}><a href={`#/galaxy/${p}/${n}`}>{placeOf(`${p}/${n}`)!.name}</a></li>)}</ul></details>
          </section>
        </div>)}
    </Page>
  )
}
export function LabsPage() {
  useProgress()
  return <Page at="labs" title="Labs" sub="Here you change the numbers yourself. All data are made up, so nothing can break."><ul className="g-tiles">{LABS.map((l) => { const p = planetOf(l.planet), is = level(`lab/${l.id}`); return <li key={l.id} style={{ '--t': p.tint } as React.CSSProperties}><a href={`#/galaxy/lab/${l.id}`}><small>{p.name} · about {l.minutes} minutes</small><h2>{l.name}</h2><p>{l.goal}</p><span className="g-foot"><Mark is={is} />{l.experiments.length} experiments</span></a></li> })}</ul></Page>
}
