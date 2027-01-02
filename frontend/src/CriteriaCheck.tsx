import { api, type FullText, type Project } from './api'
import { Ask, type Ai } from './Draft'
import { VERDICT } from './Evidence'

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
          {checked.old && <p className="warn">The protocol or the PDF changed since. Check it again.</p>}
          {checked.orders && <p className="warn">This PDF contains text that gives orders to an AI, so judge it yourself.</p>}
          {checked.again && <p className="muted">You corrected Murph on other papers since. It can check this one again with your decisions as examples.</p>}
          {checked.second && <p>{checked.second.agrees ? 'A second reading also found no reason to keep it.' : <><strong>Two readings disagree,</strong> so look at this one yourself. The first would exclude it. {checked.second.reason ? `The second says: ${checked.second.reason}` : 'The second gave no usable answer.'}</>}</p>}
          <ul className="checks">
            {checked.points.map((p, i) => {
              const [sign, met] = SIGN[p.answer] ?? ['?', 'unclear']
              return (
                <li key={i} data-met={met}>
                  <span aria-hidden="true">{sign}</span>
                  <div>
                    <strong>{p.name}</strong>: {p.text} <span className="muted">· {p.quote ? p.answer : 'no sentence found'}</span>
                    {p.quote && <blockquote>{p.quote}</blockquote>}
                    {p.quote && p.page && <button type="button" className="link" onClick={() => onShow({ page: p.page!, quote: p.quote! })}>Show on page {p.page}</button>}
                  </div>
                </li>
              )
            })}
          </ul>
          <p className="muted">Every sentence stands in the PDF, but an AI can misread it. Read the sentences, then decide.</p>
        </section>
      )}
      {ai && record.has_pdf && record.decision === null && (!checked || checked.old || checked.again) && (
        <Ask ai={ai} pid={project.id} primary={false} what="Check my criteria in this PDF" about="Murph looks for a sentence about each of your criteria and shows its page. You decide." start={(consent) => api.checkCriteria(project.id, record.id, consent)} />
      )}
      {ai && waiting > 1 && record.decision === null && <Ask ai={ai} pid={project.id} primary={false} plain what={`Check all ${waiting} PDFs that wait`} about="" start={(consent) => api.checkCriteria(project.id, null, consent)} />}
    </>
  )
}
