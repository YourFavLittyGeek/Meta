import Graph from 'graphology'
import louvain from 'graphology-communities-louvain'
import type { Library } from './api'

export const MOST = 12 // more would be too small to tell apart
/** Tells the library map which topic to open */
export const GO_TO = 'map-topic'

/** Groups of papers about similar things, each named after the words that stand out in it. */
export function topicsOf(data: Library): { of: number[]; names: string[] } {
  const g = new Graph({ type: 'undirected' })
  data.papers.forEach((_, i) => g.addNode(i))
  for (const [a, b, w] of data.ideas) g.mergeEdge(a, b, { weight: w })
  for (const [a, b] of data.cites) if (g.hasEdge(a, b)) g.updateEdgeAttribute(a, b, 'weight', (w) => (w as number) + 0.15); else g.addEdge(a, b, { weight: 0.15 })
  let seed = 7
  const rng = () => (seed = (seed * 16807) % 2147483647) / 2147483647 // the same groups each time
  const found = louvain(g, { getEdgeWeight: 'weight', resolution: 0.8, rng })
  const groups = new Map<number, number[]>()
  data.papers.forEach((_, i) => groups.set(found[i], [...(groups.get(found[i]) ?? []), i]))
  const big = [...groups.values()].filter((m) => m.length >= 3).sort((a, b) => b.length - a.length).slice(0, MOST)
  const of = data.papers.map(() => -1)
  const used = new Set<string>()
  const said = new Map<string, number>()
  for (const p of data.papers) for (const [t] of p.terms) said.set(t, (said.get(t) ?? 0) + 1)
  const names = big.map((mine, k) => {
    const sum = new Map<string, number>()
    for (const i of mine) { of[i] = k; for (const [t] of data.papers[i].terms) sum.set(t, (sum.get(t) ?? 0) + 1) }
    // Said by many papers of the group and by few others. Words from titles name a topic better than words from the middle of a sentence
    const titles = mine.map((i) => data.papers[i].title.toLowerCase())
    const titled = (t: string) => titles.filter((x) => x.includes(t.toLowerCase())).length / mine.length
    const best = [...sum].map(([t, n]): [string, number] => [t, (n / mine.length) * (n / said.get(t)!) ** 0.7 * (t.includes(' ') ? 1.35 : 1) * (0.25 + titled(t))]).sort((a, b) => b[1] - a[1]).map(([t]) => t)
    const name = best.find((t) => !used.has(t) && ![...used].some((u) => u.split(' ').some((x) => t.split(' ').includes(x)))) ?? best.find((t) => !used.has(t)) ?? 'Other'
    used.add(name)
    return name[0].toUpperCase() + name.slice(1)
  })
  return { of, names }
}
