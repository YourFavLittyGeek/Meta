import { useEffect, useState } from 'react'
import { message, type Field } from './api'
import type { Draft } from './Fields'

export interface Calculated { mean: string; sd: string; skewed: boolean; method: string }
export type Converting = (field: Field, body: object, save: boolean) => Promise<Calculated | null>

const KINDS: [string, string, [string, string][]][] = [
  ['iqr', 'Median and quartiles (IQR)', [['q1', 'Lower quartile (Q1)'], ['median', 'Median'], ['q3', 'Upper quartile (Q3)']]],
  ['range', 'Median and range', [['min', 'Lowest value'], ['median', 'Median'], ['max', 'Highest value']]],
  ['five', 'Median, quartiles and range', [['min', 'Lowest value'], ['q1', 'Lower quartile (Q1)'], ['median', 'Median'], ['q3', 'Upper quartile (Q3)'], ['max', 'Highest value']]],
  ['se', 'Mean and standard error (SE)', [['mean', 'Mean'], ['se', 'SE']]],
  ['ci', 'Mean and 95% confidence interval', [['mean', 'Mean'], ['low', 'Lower limit'], ['high', 'Upper limit']]],
  ['p', 'Two means and an exact p value', [['mean', 'Mean of this group'], ['other_mean', 'Mean of the other group'], ['p', 'P value'], ['other_n', 'People in the other group']]],
  ['change', 'Mean and SD before and after', [['mean_before', 'Mean before'], ['sd_before', 'SD before'], ['mean_after', 'Mean after'], ['sd_after', 'SD after'], ['r', 'Correlation, assumed']]],
  ['join', 'Two groups to put together', [['n1', 'People, first group'], ['mean1', 'Mean, first group'], ['sd1', 'SD, first group'], ['n2', 'People, second group'], ['mean2', 'Mean, second group'], ['sd2', 'SD, second group']]],
]

const HINTS: Record<string, string> = {
  p: 'Only from a t test of these two means, and only an exact number such as 0.03. “p < 0.05” is not enough.',
  change: 'This gives the change from baseline. Papers rarely give the correlation: look for a study that gives the SD of the change, or assume one, such as 0.5, and repeat the analysis with another.',
  join: 'For a trial with two similar groups. The number of people is that of both together.',
}

/** For a paper that gives no mean and SD. The quote of the open value has to show the numbers that are typed here. */
export function Convert({ field, n, draft, canVerify, readFromScan, onConvert }: { field: Field; n: string; draft: Draft; canVerify: boolean; readFromScan: boolean; onConvert: Converting }) {
  const [kind, setKind] = useState('')
  const [numbers, setNumbers] = useState<Record<string, string>>({})
  const [people, setPeople] = useState(n)
  const [made, setMade] = useState<Calculated | null>(null)
  const [sure, setSure] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const needed = KINDS.find(([id]) => id === kind)?.[2] ?? []
  useEffect(() => { setMade(null); setSure(false); setError('') }, [kind, numbers, people])
  const run = async (save: boolean) => {
    setBusy(true)
    setError('')
    try {
      const answer = await onConvert(field, { kind, numbers, n: people, quote: draft.quote, page: draft.page, read_from_scan: readFromScan, despite_skew: sure }, save)
      if (answer) setMade(answer)
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  return (
    <details className="convert">
      <summary>The paper gives no mean and SD</summary>
      <label>What does it give for this group?
        <select value={kind} onChange={(e) => { setKind(e.target.value); setNumbers({}) }}>
          <option value="" disabled>Choose</option>
          {KINDS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
      {kind && (
        <>
          {HINTS[kind] && <p className="muted">{HINTS[kind]}</p>}
          <div className="numbers">
            {needed.map(([id, name]) => <label key={id}>{name}<input inputMode="decimal" autoComplete="off" value={numbers[id] ?? ''} onChange={(e) => setNumbers({ ...numbers, [id]: e.target.value })} /></label>)}
            <label>People in this group (N)<input inputMode="numeric" autoComplete="off" value={people} onChange={(e) => setPeople(e.target.value)} /></label>
          </div>
          {!made && <div><button type="button" disabled={busy || !people || needed.some(([id]) => !numbers[id])} onClick={() => void run(false)}>Calculate</button></div>}
          {made && (
            <>
              <p>Mean <b>{made.mean}</b>, SD <b>{made.sd}</b> <span className="muted">({made.method})</span></p>
              {made.skewed && <p className="warn">These numbers look skewed. The methods for medians expect data that are roughly normal, so the result can be wrong. Consider leaving this study out, or check with a sensitivity analysis.</p>}
              {made.skewed && <label className="confirm"><input type="checkbox" checked={sure} onChange={(e) => setSure(e.target.checked)} />Use the calculated values all the same</label>}
              {!draft.quote && <p className="muted">Select the sentence with these numbers in the PDF first. It is saved as the quote.</p>}
              <div><button type="button" className="primary" disabled={busy || !canVerify || !draft.quote || (made.skewed && !sure)} onClick={() => void run(true)}>Save mean and SD</button></div>
            </>
          )}
          {error && <p className="error" role="alert">{error}</p>}
        </>
      )}
    </details>
  )
}
