import { useEffect, useSyncExternalStore } from 'react'

/** What a page tells about itself, so that DALIL knows what “this” means. The server looks the paper up by itself. */
export interface Seen {
  title?: string
  filter?: string
  /** What is chosen on the page and not saved yet, in the words of the page */
  choices?: Record<string, string>
  /** The settings of an analysis, for the check before it runs */
  form?: object
  /** The decision that was just made */
  last?: { study: string; stage: string; n: number }
  /** Text that the person marked */
  selected?: string
}

let now: Seen = {}
const listeners = new Set<() => void>()
const set = (next: Seen) => { now = next; listeners.forEach((f) => f()) }

const listen = (f: () => void) => { listeners.add(f); return () => listeners.delete(f) }
export const useSeen = () => useSyncExternalStore(listen, () => now)
/** Only what the quick check needs, so that typing does not draw the whole page again */
export const useActed = () => useSyncExternalStore(listen, () => JSON.stringify({ last: now.last, form: now.form }))

/** A page reports what it shows, until it closes. */
export function useShows(part: Pick<Seen, 'title' | 'filter' | 'choices' | 'form'>) {
  const text = JSON.stringify(part)
  useEffect(() => {
    const mine = JSON.parse(text) as Seen
    set({ ...now, ...mine })
    return () => set(Object.fromEntries(Object.entries(now).filter(([k]) => !(k in mine))))
  }, [text])
}

export const decided = (study: string, stage: 'abstract' | 'fulltext') => set({ ...now, last: { study, stage, n: (now.last?.n ?? 0) + 1 } })
export const unmark = () => { if (now.selected) set({ ...now, selected: undefined }) }

/** Follows the text that is marked in the page. A click into the chat keeps it, a click elsewhere in the page lets it go. */
export function useMarked(pid: string) {
  useEffect(() => {
    set({})
    let timer = 0
    const inPage = (n: Node | null) => !!(n instanceof Element ? n : n?.parentElement)?.closest('.workspace main, .workspace .pdf')
    const change = () => {
      clearTimeout(timer)
      timer = window.setTimeout(() => {
        const s = getSelection(), text = s?.toString().replace(/\s+/g, ' ').trim() ?? ''
        if (text.length > 2 && inPage(s!.anchorNode)) { if (text !== now.selected) set({ ...now, selected: text.slice(0, 1500) }) }
      }, 250)
    }
    const click = (e: MouseEvent) => { if (inPage(e.target as Node) && getSelection()?.isCollapsed) unmark() }
    const gone = () => unmark()
    document.addEventListener('selectionchange', change)
    document.addEventListener('click', click)
    addEventListener('hashchange', gone)
    return () => { clearTimeout(timer); document.removeEventListener('selectionchange', change); document.removeEventListener('click', click); removeEventListener('hashchange', gone); set({}) }
  }, [pid])
}
