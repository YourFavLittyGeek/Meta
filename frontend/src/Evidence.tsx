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

/** Black until chosen, then green, yellow or red. */
export function Verdicts({ value, label, disabled, keys, only, onChoose }: { value: string | null | undefined; label: string; disabled?: boolean; keys?: boolean; only?: Verdict[]; onChoose: (v: Verdict) => void }) {
  return (
    <div className="verdicts" role="group" aria-label={label}>
      {(only ?? (['include', 'uncertain', 'exclude'] as const)).map((v) => (
        <button type="button" key={v} data-verdict={v} disabled={disabled} aria-pressed={value === v} onClick={() => onChoose(v)}>{VERDICT[v]}{keys && <kbd>{VERDICT[v][0]}</kbd>}</button>
      ))}
    </div>
  )
}

/** Why a paper is in or out: the decision and its rule, what the AI says, and the words found. */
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
  const reason = decided === 'exclude' ? rule(r.reason) : null
  if (!decided && !told && !found.include.length && !found.exclude.length) return null
  return (
    <section className="why" data-verdict={side} aria-label="Reason">
      {decided && <p><b>{DONE[decided]}</b>{reason && `: ${reason}`}{r.note && <span className="muted"> {r.note}</span>}</p>}
      {told && (
        <>
          <p>{decided || (choice && choice !== told.decision) ? <span className="muted">The AI suggested {VERDICT[told.decision].toLowerCase()}: </span> : <b>{VERDICT[told.decision]}: </b>}{[told.decision === 'exclude' && rule(told.reason), told.why].filter(Boolean).join('. ') || 'It gave no reason.'}</p>
          {told.quote && <blockquote><Marked text={told.quote} words={words} /></blockquote>}
        </>
      )}
      {(found.include.length > 0 || found.exclude.length > 0) && (
        <p className="found">
          {found.include.length > 0 && <span><span className="muted">For </span>{found.include.slice(0, 8).map((w) => <mark key={w} data-side="include">{w}</mark>)}</span>}
          {found.exclude.length > 0 && <span><span className="muted">Against </span>{found.exclude.slice(0, 8).map((w) => <mark key={w} data-side="exclude">{w}</mark>)}</span>}
        </p>
      )}
    </section>
  )
}
