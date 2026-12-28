import { api } from './api'
import { Picture } from './Picture'
import type { ViewProps } from './Workspace'

export function Prisma({ project, panel }: ViewProps) {
  return (
    <div className="columns">
      <main>
        {project.has_records ? (
          <article className="result"><div><h2>PRISMA flow diagram</h2><p className="muted">Drawn from your own records. It changes by itself when a decision changes.</p></div>
            <Picture url={api.prismaUrl(project.id)} name="prisma" alt="PRISMA 2020 flow diagram with the current counts" />
          </article>
        ) : (
          <div className="blank"><h2>No diagram yet</h2><p>The PRISMA diagram counts records from your searches.</p><a className="button primary" href={`#/p/${project.id}/search`}>Search</a></div>
        )}
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}
