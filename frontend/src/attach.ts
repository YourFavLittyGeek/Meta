import { api, message } from './api'
import { expand } from './zip'

/** What the chat takes. PDFs belong to papers, the rest is read. */
export const TAKES = '.xlsx,.xlsm,.xls,.csv,.tsv,.rm5,.ris,.txt,.nbib,.bib,.xml,.enw,.docx,.md,.pdf,.zip'
export const isPdf = (f: File) => /\.pdf$/i.test(f.name)

/** PDFs wait here until their papers are in the project. They are never sent anywhere */
export const waiting = new Map<string, File[]>()
/** Imports with files that the AI has not looked at yet, and what could not be read */
export const fresh = new Map<string, string>()

/** Puts files into an import, with what is in each ZIP. What could not be read is kept in `fresh`. The answer is the files that were given. */
export async function giveFiles(id: string, given: File[], onStep: (what: string) => void) {
  onStep(given.some((f) => /\.zip$/i.test(f.name)) ? 'Opening the ZIP file' : 'Reading')
  const files = await expand(given)
  const pdfs = files.filter(isPdf), wrong: string[] = []
  if (pdfs.length) {
    const has = waiting.get(id) ?? []
    waiting.set(id, [...has, ...pdfs.filter((f) => !has.some((p) => p.name === f.name && p.size === f.size))])
  }
  for (const file of files.filter((f) => !isPdf(f))) {
    onStep(`Reading ${file.name}`)
    try {
      await api.bringFile(id, file)
    } catch (e) {
      wrong.push(`${file.name}: ${message(e)}`)
    }
  }
  fresh.set(id, wrong.join(' '))
  return files
}

/** Starts an import from a message with files, and opens its conversation. */
export async function startWith(text: string, given: File[], pid: string | undefined, onStep: (what: string) => void) {
  const files = await expand(given)
  const { id } = await api.startBring({ pid, text, files: files.some((f) => !isPdf(f)) })
  await giveFiles(id, files, onStep)
  location.hash = `#/bring/${id}`
}

/** Saves PDFs with their papers. Those that fit no paper for sure are counted and left out, or become papers of their own. */
export async function savePdfs(pid: string, files: File[], own: boolean, onStep: (what: string) => void) {
  let left = 0
  for (const [n, file] of files.entries()) {
    onStep(`Adding PDF ${n + 1} of ${files.length}`)
    try {
      if (own) { await api.upload(pid, file, null); continue }
      const found = await api.matchPdf(pid, file)
      if (found.status === 'match' && found.study_id) await api.upload(pid, file, found.study_id)
      else if (found.status !== 'stored' && found.status !== 'has_pdf') left++
    } catch {
      left++
    }
  }
  return left
}
