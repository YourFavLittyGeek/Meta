import { useState } from 'react'
import type { Job } from './api'
import { Thinking } from './Thinking'

const time = (s: number) => (s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`)

/** What Murph is doing now. The bar also moves inside a paper, so that one long paper does not look stuck. */
export function Working({ job, paper, onStop }: { job: Job; paper?: string; onStop: () => Promise<unknown> }) {
  const [stopping, setStopping] = useState(false)
  const reading = /read|fill|bias|prepare|criteria|ask/.test(job.kind)
  const at = job.total ? Math.min(job.total, job.done + (reading ? job.share : 0)) : 0
  return (
    <section className="working" aria-label="Progress">
      <div className="working-head">
        <h3 className="grow">{job.step || 'Starting'}{job.total ? <span className="muted"> · {reading ? 'paper ' : ''}{Math.min(job.total, job.done + (reading ? 1 : 0))} of {job.total}{job.left !== null && job.done < job.total && ` · about ${Math.max(1, Math.round(job.left / 60))} min left`}</span> : '…'}</h3>
        <button disabled={stopping} onClick={() => { setStopping(true); void onStop().finally(() => setStopping(false)) }}>{stopping ? 'Stopping…' : 'Stop'}</button>
      </div>
      {job.total ? <progress className="live" value={at} max={job.total} aria-label={job.step} /> : <progress aria-label="Starting" />}
      <Thinking murph what={job.step || 'Starting'} />
      {paper && <p className="now-paper"><i aria-hidden="true" /><span className="cut">{paper}</span><span className="muted">{reading && job.asked > 0 && `${job.asked} ${job.asked === 1 ? 'answer' : 'answers'} · `}{time(job.seconds)}</span></p>}
      <p className="muted">{job.failed > 0 && `${job.failed} could not be read. `}{reading && job.seconds > 90 ? 'Still working. An AI on this computer can need several minutes for one paper.' : 'You can use other pages meanwhile. Keep Murph open.'}</p>
    </section>
  )
}
