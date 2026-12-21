export type FieldStatus = 'empty' | 'check' | 'problem' | 'verified'

export interface Field {
  id: string
  name: string
  outcome: string
  label: string
  type: string
  unit: string | null
  description: string
  options: string[] | null
  value: string | null
  quote: string | null
  page: number | null
  status: FieldStatus
  note: string
}

export interface PaperData {
  pages: number
  scanned_pages: number[]
  fields: Field[]
}

export interface Paper {
  key: string
  study_id: string | null
  title: string
  year: number | null
  retrieval: string
  has_pdf: boolean
  from_search: boolean
  verified: number
}

export interface Project {
  id: string
  title: string
  elements: { name: string; value: string }[]
  stages: { name: string; info: string }[]
  papers: Paper[]
  field_count: number
  reviewers: { id: string; name: string }[]
  outcome_types: { id: string; labels: string[] }[]
  ai: { provider: string; local: boolean }
}

export interface ProjectSummary {
  id: string
  title: string
  question: string
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw new Error('META is not running. Start it again, then reload this page.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new Error(data?.error ?? 'Something went wrong in META. Look at its terminal window for details.')
  return data
}

const post = <T,>(url: string, body: unknown) =>
  request<T>(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

const project = (pid: string) => `/api/projects/${pid}`
const paper = (pid: string, key: string) => `${project(pid)}/papers/${key}`

export const api = {
  projects: () => request<ProjectSummary[]>('/api/projects'),
  project: (pid: string) => request<Project>(project(pid)),
  paper: (pid: string, key: string) => request<PaperData>(paper(pid, key)),
  pdfUrl: (pid: string, key: string) => `${paper(pid, key)}/pdf`,
  verify: (pid: string, key: string, body: object) => post<PaperData>(`${paper(pid, key)}/verify`, body),
  propose: (pid: string, key: string, consent: boolean) => post<PaperData>(`${paper(pid, key)}/propose`, { consent }),
  addFields: (pid: string, outcome: string, outcome_type: string) =>
    post<{ created: number }>(`${project(pid)}/fields`, { outcome, outcome_type }),
  addReviewer: (pid: string, name: string) => post<{ id: string; name: string }>(`${project(pid)}/reviewers`, { name }),
  upload: (pid: string, file: File, studyId: string | null) => {
    const query = new URLSearchParams(studyId ? { study_id: studyId } : { title: file.name.replace(/\.pdf$/i, '') })
    return request<{ key: string }>(`${project(pid)}/pdfs?${query}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/pdf' },
      body: file,
    })
  },
}

export const message = (error: unknown) => (error instanceof Error ? error.message : String(error))
