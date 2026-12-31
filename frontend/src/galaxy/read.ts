/** The lessons are the .md files in /lessons. This turns one file into lessons that the app can play, one message at a time. */
export type Board = { kind: string } & Record<string, any>
export type Answer = { text: string; why: string; right: boolean }
export type Beat = { text: string; light: string; board: Board | null; act: boolean; ask?: Answer[] }
export type Part = { name: string; beats: Beat[] }
export type Lesson = { title: string; parts: Part[] }

const files = import.meta.glob<string>('../../../lessons/*.md', { query: '?raw', import: 'default' })

export async function lessonsOf(planet: string): Promise<Lesson[]> {
  const path = Object.keys(files).find((f) => f.endsWith(`-${planet}.md`))
  return path ? read(await files[path]()) : []
}

const cells = (row: string) => row.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim())

export function read(md: string): Lesson[] {
  return md.split(/^## (?=\d+\. )/m).slice(1).map((chunk) => {
    const [head, ...rest] = chunk.split(/^### /m)
    const parts = rest.map((section) => {
      const end = section.indexOf('\n')
      return part(section.slice(0, end).trim(), section.slice(end))
    })
    // A part without its own board keeps the one before it
    let last: Board | null = null
    for (const p of parts) for (const b of p.beats) { b.board ??= last; last = b.board }
    return { title: head.split('\n')[0].replace(/^\d+\. /, '').trim(), parts }
  })
}

function part(name: string, body: string): Part {
  const beats: Beat[] = []
  let board: Board | null = null
  for (const block of body.split(/\n\s*\n/).map((b) => b.trim()).filter(Boolean)) {
    if (/^(\[|---|>|<a )/.test(block)) continue // links and drawings, for readers of the file
    const spec = block.match(/^<!--board (\w+)\s*([\s\S]*?)-->$/)
    if (spec) { board = { ...JSON.parse(spec[2] || '{}'), kind: spec[1] }; continue }
    if (block.startsWith('|')) {
      const [head, , ...rows] = block.split('\n').map(cells)
      board = { kind: 'short', head, rows }
      for (const b of beats) b.board ??= board
      beats.push({ text: 'How do you read the answer? **Tap each line** on the board.', light: '', board, act: true })
      continue
    }
    const lines = block.split('\n')
    if (lines.some((l) => /^- \[[ x]\]/.test(l))) {
      const answers = lines.filter((l) => l.startsWith('- [')).map((l) => {
        const [text, ...why] = l.slice(6).split(' — ')
        return { text: text.trim(), why: why.join(' — ').trim(), right: l[3] === 'x' }
      })
      beats.push({ ...say(lines.filter((l) => !l.startsWith('- [')).join(' ').replace(/^\*\*(.*)\*\*$/, '$1'), board), ask: answers })
      continue
    }
    if (block.startsWith('- ')) for (const l of lines) beats.push(say(l.slice(2), board))
    else beats.push(say(lines.join(' '), board))
  }
  return { name, beats }
}

function say(raw: string, board: Board | null): Beat {
  const light = raw.match(/<!--([\w ]+)-->/)?.[1] ?? ''
  const text = raw.replace(/<!--.*?-->/g, '').trim()
  return { text: text.replace(/^👉\s*/, ''), light, board, act: text.startsWith('👉') }
}
