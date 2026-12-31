/** Formulas are written in a small part of LaTeX and drawn as MathML, which every browser and screen reader knows. */
import { createElement as h, type ReactNode } from 'react'

const WORDS: Record<string, string> = { tau: 'τ', theta: 'θ', mu: 'μ', sigma: 'σ', alpha: 'α', beta: 'β', chi: 'χ', delta: 'δ', rho: 'ρ', Phi: 'Φ', sum: '∑', prod: '∏', pm: '±', times: '×', cdot: '·', le: '≤', ge: '≥', ne: '≠', approx: '≈', propto: '∝', infty: '∞', in: '∈', sim: '∼', mid: '|', to: '→', ln: 'ln', max: 'max', min: 'min', exp: 'exp', quad: ' ' }
export function Maths({ tex, block = true }: { tex: string; block?: boolean }) {
  let at = 0, id = 0
  const el = (tag: string, props: object | null, ...kids: ReactNode[]) => h(tag, { key: id++, ...props }, ...kids)
  const group = (): ReactNode => { if (tex[at] === '{') { at++; const k = row('}'); at++; return el('mrow', null, ...k) } return atom() }
  const skip = () => { while (tex[at] === ' ') at++ }
  function atom(): ReactNode {
    skip()
    const c = tex[at]
    if (c === '\\') {
      const word = tex.slice(at + 1).match(/^[A-Za-z]+/)![0]
      at += word.length + 1
      if (word === 'frac') { skip(); const a = group(); skip(); return el('mfrac', null, a, group()) }
      if (word === 'sqrt') { skip(); return el('msqrt', null, group()) }
      if (word === 'hat' || word === 'bar') { skip(); return el('mover', { accent: 'true' }, group(), el('mo', null, word === 'hat' ? '^' : '¯')) }
      if (word === 'text') { const end = tex.indexOf('}', at), t = tex.slice(at + 1, end); at = end + 1; return el('mtext', null, t) }
      const s = WORDS[word]
      if (s === undefined) throw new Error(`Unknown sign in a formula: ${word}`)
      return el(/^[τθμσαβχδρΦ]$|^[a-z]/.test(s) ? 'mi' : 'mo', word === 'ln' || word === 'exp' || word === 'max' || word === 'min' ? { mathvariant: 'normal' } : null, s)
    }
    if (c === '{') return group()
    const n = tex.slice(at).match(/^\d+(\.\d+)?/)
    if (n) { at += n[0].length; return el('mn', null, n[0]) }
    at++
    return el(/[A-Za-z]/.test(c) ? 'mi' : 'mo', c === '(' || c === ')' || c === '|' ? { stretchy: 'false' } : null, c === '-' ? '−' : c)
  }
  function row(stop: string): ReactNode[] {
    const out: ReactNode[] = []
    for (skip(); at < tex.length && tex[at] !== stop; skip()) {
      let a = atom(), low: ReactNode = null, high: ReactNode = null
      for (skip(); tex[at] === '_' || tex[at] === '^'; skip()) { const s = tex[at++]; skip(); if (s === '_') low = group(); else high = group() }
      if (low && high) a = el('msubsup', null, a, low, high); else if (low) a = el('msub', null, a, low); else if (high) a = el('msup', null, a, high)
      out.push(a)
    }
    return out
  }
  return h('math', { display: block ? 'block' : 'inline', role: 'math' }, ...row('\0'))
}
