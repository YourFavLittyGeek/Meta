import { useCallback, useEffect, useState } from 'react'
import { api, message, type Reference } from './api'
import type { Run } from './References'

/** Papers that are probably the same. One is kept, with the tags, notes, libraries and PDF of the others. */
export function Duplicates({ papers, name, run }: { papers: Reference[]; name: (id: string) => string; run: Run }) {
  const [found, setFound] = useState<{ groups: string[][]; in_projects: number } | null>(null)
  const [keep, setKeep] = useState<Record<string, string>>({})
  const [skipped, setSkipped] = useState<ReadonlySet<string>>(new Set())
  const [error, setError] = useState('')
  const look = useCallback(() => api.duplicates().then(setFound, (e) => setError(message(e))), [])
  useEffect(() => void look(), [look])
  if (error) return <p className="error" role="alert">{error}</p>
  if (!found) return <p className="muted">Comparing your papers…</p>
  const groups = found.groups.filter((g) => !skipped.has(g[0]))
  return (
    <>
      <p className="muted">{groups.length ? 'These look like the same paper. Choose the one to keep. It gets the tags, notes, libraries and PDF of the others, which go to the trash.' : 'No duplicates found.'}{found.in_projects > 0 && ` ${found.in_projects} more ${found.in_projects === 1 ? 'pair is' : 'pairs are'} in your projects, where you join them under Search, because PRISMA counts them.`}</p>
      {groups.map((g) => {
        const rows = g.map((id) => papers.find((p) => p.id === id)).filter((p): p is Reference => !!p)
        const fixed = rows.find((p) => p.in.length)
        const kept = fixed?.id ?? keep[g[0]] ?? [...rows].sort((a, b) => Number(!!b.pdf) - Number(!!a.pdf) || Number(!!b.doi) - Number(!!a.doi))[0]?.id
        return (
          <fieldset className="box twins" key={g[0]}>
            <legend className="unseen">Which one to keep</legend>
            {rows.map((p) => (
              <label key={p.id}><input type="radio" name={g[0]} checked={p.id === kept} disabled={!!fixed && p !== fixed} onChange={() => setKeep({ ...keep, [g[0]]: p.id })} />
                <span><b>{p.title}</b><small className="muted">{[p.authors[0], p.journal, p.year, p.doi, p.pdf && 'PDF', ...p.in.map((i) => name(i.project)), ...p.libraries.map(name)].filter(Boolean).join(' · ')}</small></span></label>
            ))}
            <div className="row"><button className="primary" onClick={() => void run(async () => { await api.mergeReferences(g, kept!); return 'Joined into one paper.' }).then(look)}>Join</button><button className="link" onClick={() => setSkipped(new Set([...skipped, g[0]]))}>They are different</button></div>
          </fieldset>
        )
      })}
    </>
  )
}
