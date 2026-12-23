import type { PDFDocumentProxy } from 'pdfjs-dist'

/** A piece of text on a page: which piece, and the first and last letter in it. */
export interface Piece {
  item: number
  from: number
  to: number
}

export interface Hit {
  page: number
  pieces: Piece[]
}

interface PageText {
  text: string
  /** For each letter of `text`: the piece it came from and its place there. */
  item: number[]
  at: number[]
}

const LETTER = /\p{L}/u

/** Case, accents, ligatures, spacing and hyphens inside words don't matter: "meta-analysis" also finds "metaanaly-sis". */
export function searchable(pieces: { str: string; hasEOL?: boolean }[]): PageText {
  const out: PageText = { text: '', item: [], at: [] }
  let hyphen: { item: number; at: number; spaced: boolean } | null = null
  const add = (ch: string, item: number, at: number) => {
    out.text += ch
    for (let i = 0; i < ch.length; i++) {
      out.item.push(item)
      out.at.push(at)
    }
  }
  const space = (item: number, at: number) => {
    if (hyphen) hyphen.spaced = true
    else if (out.text && !out.text.endsWith(' ')) add(' ', item, at)
  }
  pieces.forEach(({ str, hasEOL }, item) => {
    let at = 0
    for (const raw of str) {
      for (const ch of raw.normalize('NFKC').normalize('NFD').toLowerCase()) {
        if (/[\p{M}\u00ad\u200b]/u.test(ch)) continue
        if (/\s/.test(ch)) {
          space(item, at)
          continue
        }
        if (hyphen) {
          // Only a hyphen between two letters is left out, so that 10-20 is not 1020
          if (!LETTER.test(ch)) {
            add('-', hyphen.item, hyphen.at)
            if (hyphen.spaced) add(' ', hyphen.item, hyphen.at)
          }
          hyphen = null
        }
        if (/[-\u2010\u2011]/.test(ch) && LETTER.test(out.text.slice(-1))) hyphen = { item, at, spaced: false }
        else add(ch, item, at)
      }
      at += raw.length
    }
    if (hasEOL) space(item, Math.max(0, str.length - 1))
  })
  return out
}

/** The text of a paper, read once and only when something is searched. */
export class Finder {
  private pages = new Map<number, Promise<PageText>>()
  private doc: PDFDocumentProxy

  constructor(doc: PDFDocumentProxy) {
    this.doc = doc
  }

  private read(page: number): Promise<PageText> {
    let text = this.pages.get(page)
    if (!text) {
      text = this.doc.getPage(page).then((p) => p.getTextContent()).then((content) =>
        searchable(content.items.flatMap((i) => ('str' in i ? [i] : []))))
      this.pages.set(page, text)
    }
    return text
  }

  /** Every place in the paper, and whether there was any text to search in. */
  async find(query: string, live: () => boolean): Promise<{ hits: Hit[]; readable: boolean } | null> {
    const needle = searchable([{ str: query }]).text.trim()
    const hits: Hit[] = []
    let readable = false
    for (let page = 1; needle && page <= this.doc.numPages; page++) {
      const { text, item, at } = await this.read(page)
      if (!live()) return null
      if (text) readable = true
      for (let i = text.indexOf(needle); i >= 0; i = text.indexOf(needle, i + needle.length)) {
        const pieces: Piece[] = []
        for (let k = i; k < i + needle.length; k++) {
          const last = pieces.at(-1)
          if (last?.item === item[k]) last.to = Math.max(last.to, at[k])
          else pieces.push({ item: item[k], from: at[k], to: at[k] })
        }
        hits.push({ page, pieces })
      }
    }
    return { hits, readable }
  }
}
