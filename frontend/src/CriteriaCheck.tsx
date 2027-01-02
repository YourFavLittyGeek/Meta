import { api, type FullText, type Project } from './api'
import { Ask, type Ai } from './Draft'
import { VERDICT } from './Evidence'
import { LEVEL } from './Weights'

const OPINION = { include: 'Include', unsure: 'Unsure', exclude: 'Exclude' }

const SIGN: Record<string, [string, string]> = { fits: ['✓', 'met'], 'does not apply': ['✓', 'met'], 'does not fit': ['×', 'not met'], applies: ['×', 'not met'] }

/** What the full text says about each criterion. It is asked for with a button, so that nobody sees a suggestion they did not want. */
export function CriteriaCheck({ project, record, waiting, ai, onShow }: { project: Project; record: FullText; waiting: number; ai: Ai | null; onShow: (at: { page: number; quote: string }) => void }) {
  const { checked } = record
  const rule = project.criteria.exclusion.find((c) => c.code === checked?.reason)?.text ?? checked?.reason
  return (
    <>
      {record.to_settle && record.decision === null && <p className="to-settle"><strong>Look for:</strong> {record.to_settle}</p>}
      {checked && (
        <section className="why" data-verdict={checked.decision} aria-label="Criteria in the full text">
          <p><span className="muted">From the full text, Murph suggests </span><b>{VERDICT[checked.decision]}</b>{rule && `: ${rule}`}</p>
          {checked.why && <p><strong>Please look yourself.</strong> {checked.why}</p>}
          {checked.old && <p className="warn">The protocol or the PDF changed since. Check it again.</p>}
          {checked.orders && <p className="warn">This PDF contains text that gives orders to an AI, so judge it yourself.</p>}
          {checked.again && <p className="muted">You corrected Murph on other papers since. It can check this one again with your decisions as examples.</p>}
          {checked.more && !checked.old && !checked.again && <p className="muted">Murph can now also read the tables and the words in pictures. Check it again to use them.</p>}
          {checked.second && <p>{checked.second.agrees ? 'A second reading also found no reason to keep it.' : <><strong>Two readings disagree,</strong> so look at this one yourself. The first would exclude it. {checked.second.reason ? `The second says: ${checked.second.reason}` : 'The second gave no usable answer.'}</>}</p>}
          {checked.opinion && (
            <div className="opinion">
              <p><strong>Murph's opinion of the whole paper: {OPINION[checked.opinion.verdict]}.</strong> {checked.opinion.reason}</p>
              {checked.opinion.study && <p className="muted">{checked.opinion.study}</p>}
              {checked.opinion.for.length > 0 && <><p>Speaks for it</p><ul className="plain">{checked.opinion.for.map((x, i) => <li key={i}>{x}</li>)}</ul></>}
              {checked.opinion.against.length > 0 && <><p>Speaks against it</p><ul className="plain">{checked.opinion.against.map((x, i) => <li key={i}>{x}</li>)}</ul></>}
            </div>
          )}
          <p className="checks-head"><strong>Your criteria, one by one</strong> <a href={`#/p/${project.id}/protocol`}>Change how much each counts</a></p>
          <ul className="checks">
            {checked.points.map((p, i) => {
              const [sign, met] = SIGN[p.answer] ?? ['?', 'unclear']
              return (
                <li key={i} data-met={met}>
                  <span aria-hidden="true">{sign}</span>
                  <div>
                    <strong>{p.name}</strong>: {p.text} <span className="muted">· {p.quote ? `${p.answer}${p.holds === 'hint' ? ', only a hint' : ''}` : 'nothing found in the text, tables or pictures'} · {LEVEL[p.level]}</span>
                    {p.doubt && <p className="muted">Murph first chose a sentence that does not prove this. {p.doubt}</p>}
                    {p.place === 'table' && <p className="muted">From a table{p.table && `: ${p.table}`}</p>}
                    {p.place === 'picture' && <p className="muted">Read from a picture on page {p.page}. A letter or number can be wrong, so compare it with the picture.</p>}
                    {p.quote && <blockquote>{p.quote}</blockquote>}
                    {p.quote && p.page && <button type="button" className="link" onClick={() => onShow({ page: p.page!, quote: p.quote! })}>Show on page {p.page}</button>}
                  </div>
                </li>
              )
            })}
          </ul>
          <p className="muted">The passages stand in the PDF. The opinion is the AI's own words, and it can be wrong. Read the passages, then decide.</p>
        </section>
      )}
      {ai && record.has_pdf && record.decision === null && (!checked || checked.old || checked.again || checked.more) && (
        <Ask ai={ai} pid={project.id} primary={false} what="Check my criteria in this PDF" about="Murph reads the whole paper with its tables and the words in its pictures, gives its opinion, and shows a passage for each of your criteria. You decide." start={(consent) => api.checkCriteria(project.id, record.id, consent)} />
      )}
      {ai && waiting > 1 && record.decision === null && <Ask ai={ai} pid={project.id} primary={false} plain what={`Check all ${waiting} PDFs that wait`} about="" start={(consent) => api.checkCriteria(project.id, null, consent)} />}
    </>
  )
}
