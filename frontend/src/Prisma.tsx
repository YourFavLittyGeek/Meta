import { api } from './api'
import type { ViewProps } from './Workspace'

export function Prisma({ project, panel }: ViewProps) {
  return (
    <div className="columns">
      <main>
        {project.has_records ? (
          <div className="figure">
            <img src={api.prismaUrl(project.id)} alt="PRISMA 2020 flow diagram with the current counts" />
            <a className="button" href={api.prismaUrl(project.id)} download="prisma.svg">Download the diagram</a>
          </div>
        ) : (
          <div className="blank"><h2>No diagram yet</h2><p>The PRISMA diagram counts records from your searches.</p><a className="button primary" href={`#/p/${project.id}/search`}>Search</a></div>
        )}
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}
