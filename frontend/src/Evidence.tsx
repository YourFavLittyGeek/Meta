import { useMemo } from 'react'
import type { Criterion, Keywords, StudyRecord, Verdict } from './api'

export const VERDICT: Record<Verdict, string> = { include: 'Include', uncertain: 'Unsure', exclude: 'Exclude' }
const DONE: Record<Verdict, string> = { include: 'Included', uncertain: 'Unsure', exclude: 'Excluded' }

const pattern = (k: Keywords) => {
  const words = [...k.include, ...k.exclude].sort((a, b) => b.length - a.length).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/[\s-]+/g, '[\\s-]+'))
  return words.length ? new RegExp(`(?<![\\p{L}\\p{N}])(${words.join('|')})(?:e?s)?(?![\\p{L}\\p{N}])`, 'giu') : null
}
const plain = (w: string) => w.toLowerCase().replace(/[\s-]+/g, ' ')

/** Text with the words for including in green and those against it in red. */
export function Marked({ text, words }: { text: string; words: Keywords }) {
  const parts = useMemo(() => {
    const re = pattern(words)
    if (!re) return [text]
    const against = new Set(words.exclude.map(plain))
    const out: React.ReactNode[] = []
    let at = 0
    for (const m of text.matchAll(re)) {
      out.push(text.slice(at, m.index), <mark key={m.index} data-side={against.has(plain(m[1])) ? 'exclude' : 'include'}>{m[0]}</mark>)
      at = m.index + m[0].length
    }
    return [...out, text.slice(at)]
  }, [text, words])
  return <>{parts}</>
}

/** Black, with a quiet green, yellow or red outline once chosen. */
export function Verdicts({ value, label, disabled, keys, only, onChoose }: { value: string | null | undefined; label: string; disabled?: boolean; keys?: boolean; only?: Verdict[]; onChoose: (v: Verdict) => void }) {
  return (
    <div className="verdicts" role="group" aria-label={label}>
      {(only ?? (['include', 'uncertain', 'exclude'] as const)).map((v) => (
        <button type="button" key={v} data-verdict={v} disabled={disabled} aria-pressed={value === v} onClick={() => onChoose(v)}>{VERDICT[v]}{keys && <kbd>{VERDICT[v][0]}</kbd>}</button>
      ))}
    </div>
  )
}

/** The stored reasons: one line for each part that was checked, then the conclusion. Older ones are a single sentence. */
export function reasons(text: string | null) {
  const checks: { part: string; met: string; finding: string }[] = []
  const rest: string[] = []
  let settle = ''
  for (const line of (text ?? '').split('\n')) {
    const m = line.match(/^(.{1,80}?): (met|not met|unclear)\. (.+)$/)
    if (m) checks.push({ part: m[1], met: m[2], finding: m[3] })
    else if (line.startsWith('To settle: ')) settle = line.slice(11)
    else if (line.trim()) rest.push(line.trim())
  }
  return { checks, conclusion: rest.join(' '), settle }
}
const SIGN: Record<string, string> = { met: '✓', 'not met': '×', unclear: '?' }

/** Why a paper is in or out: the decision and its rule, what Murph found for each part, and the words found. */
export function Why({ record: r, rules, words, ai, choice }: { record: StudyRecord; rules: Criterion[]; words: Keywords; ai: boolean; choice?: Verdict }) {
  const found = useMemo(() => {
    const seen = new Map<string, string>()
    const re = pattern(words)
    if (re) for (const m of `${r.title}\n${r.abstract ?? ''}`.matchAll(re)) seen.set(plain(m[1]), m[1])
    const against = new Set(words.exclude.map(plain))
    return { include: [...seen].filter(([w]) => !against.has(w)).map(([, w]) => w), exclude: [...seen].filter(([w]) => against.has(w)).map(([, w]) => w) }
  }, [r, words])
  const decided = r.decision && r.decision !== 'conflict' ? r.decision : null
  const rule = (code: string | null) => rules.find((c) => c.code === code)?.text ?? code
  const told = ai ? r.ai : null
  const side = decided ?? choice ?? told?.decision
  const { checks, conclusion, settle } = reasons(told?.why ?? null)
  if (!decided && !told && !found.include.length && !found.exclude.length) return null
  return (
    <section className="why" data-bare={(!decided && !told) || undefined} data-verdict={side} aria-label={`Reason: ${r.title}`}>
      {decided && <p><b>{DONE[decided]}</b>{decided === 'exclude' && r.reason && `: ${rule(r.reason)}`}{r.note && <span className="muted"> {r.note}</span>}</p>}
      {told && (
        <>
          <p>{decided || (choice && choice !== told.decision) ? <span className="muted">Murph suggested {VERDICT[told.decision].toLowerCase()}</span> : <><span className="muted">Murph suggests </span><b>{VERDICT[told.decision]}</b></>}{told.decision === 'exclude' && told.reason && !(decided === 'exclude' && r.reason === told.reason) && `: ${rule(told.reason)}`}</p>
          {conclusion ? <p>{conclusion}</p> : !checks.length && <p className="muted">It gave no reason.</p>}
          {settle && !decided && <p className="to-settle"><strong>Look for:</strong> {settle}</p>}
          {checks.length > 0 && (
            <ul className="checks">
              {checks.map((c, i) => <li key={i} data-met={c.met}><span aria-hidden="true">{SIGN[c.met]}</span><div><strong>{c.part}</strong>{c.met === 'met' ? <span className="unseen"> met</span> : <span className="muted"> {c.met}</span>}: {c.finding}</div></li>)}
            </ul>
          )}
          {told.quote && <div><p className="muted">From the paper</p><blockquote><Marked text={told.quote} words={words} /></blockquote></div>}
        </>
      )}
      {(found.include.length > 0 || found.exclude.length > 0) && (
        <p className="found">
          {found.include.length > 0 && <span><span className="muted">Words for </span>{found.include.slice(0, 8).map((w) => <mark key={w} data-side="include">{w}</mark>)}</span>}
          {found.exclude.length > 0 && <span><span className="muted">Words against </span>{found.exclude.slice(0, 8).map((w) => <mark key={w} data-side="exclude">{w}</mark>)}</span>}
        </p>
      )}
    </section>
  )
}
