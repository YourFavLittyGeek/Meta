/** A forest plot that redraws itself while you change the studies */
import { num, Z95 } from '../sums'
import { analyse, type One, type Options, type Result } from '../engine/meta'
import { steps, useWidth } from './kit'

export type Line = { name: string; one: One | null; out?: boolean; bad?: string; truth?: number }
type Props = { lines: Line[]; r: Result | null; ratio?: boolean; unit: string; good: string; bad: string; pi?: boolean; onTap?: (i: number) => void; second?: Result | null }
export const shown = (v: number, ratio?: boolean) => num(ratio ? Math.exp(v) : v, ratio ? 2 : 1)
export const says = (r: { y: number; low: number; high: number }, ratio?: boolean) => `${shown(r.y, ratio)} (${shown(r.low, ratio)} to ${shown(r.high, ratio)})`

export function Forest({ lines, r, ratio, unit, good, bad, pi = true, onTap, second }: Props) {
  const [box, w] = useWidth(), wide = w >= 600, rowH = wide ? 32 : 46, used = lines.filter((l) => l.one && !l.out)
  const all = lines.flatMap((l) => (l.one ? [l.one.y - Z95 * Math.sqrt(l.one.v), l.one.y + Z95 * Math.sqrt(l.one.v)] : [])).concat(r ? [r.low, r.high] : [], pi && r?.pi ? r.pi : [], [0])
  let a = Math.min(...all), b = Math.max(...all)
  const most = ratio ? 3.5 : 60; a = Math.max(a, -most); b = Math.min(b, most); if (b - a < 0.4) { a -= 0.2; b += 0.2 }
  const pad = (b - a) * 0.04; a -= pad; b += pad
  const left = wide ? 128 : 8, right = w - (wide ? 210 : 8), X = (v: number) => left + ((Math.max(a, Math.min(b, v)) - a) / (b - a)) * (right - left), top = wide ? 12 : 6
  const pis = pi && !!r?.pi, extra = 1 + (pis ? 1 : 0) + (second ? 1 : 0), end = top + rowH * (lines.length + extra) + 8, y = (i: number) => top + rowH * i + (wide ? rowH / 2 : 30)
  const ticks = ratio ? [0.05, 0.1, 0.25, 0.5, 1, 2, 4, 10, 20].map(Math.log).filter((v) => v >= a && v <= b) : steps(a, b, wide ? 6 : 4)
  const row = (i: number, name: string, text: string, strong = false) => wide ? <><text className={strong ? 'strong' : ''} x={4} y={y(i) + 5}>{name}</text><text className={strong ? 'strong' : ''} x={w - 4} y={y(i) + 5} textAnchor="end">{text}</text></> : <><text className={strong ? 'strong' : ''} x={4} y={y(i) - 14}>{name}</text><text className={strong ? 'strong' : ''} x={w - 4} y={y(i) - 14} textAnchor="end">{text}</text></>
  const diamond = (q: Result, i: number, cls: string) => <path className={cls} d={`M${X(q.low)} ${y(i)}L${X(q.y)} ${y(i) - 8}L${Math.max(X(q.high), X(q.low) + 2)} ${y(i)}L${X(q.y)} ${y(i) + 8}Z`} />
  const n = lines.length, list = used.map((l) => `${l.name} ${says({ y: l.one!.y, low: l.one!.y - Z95 * Math.sqrt(l.one!.v), high: l.one!.y + Z95 * Math.sqrt(l.one!.v) }, ratio)}`).join('; ')
  let k = -1
  return (
    <div className="lab-forest" ref={box} style={{ minHeight: end + 58 }}>
      {w > 0 && <svg width={w} height={end + 58} role={onTap ? 'group' : 'img'} aria-label={`Forest plot, ${unit}. ${list}. ${r ? `Together: ${says(r, ratio)}` : 'Nothing to put together'}`}>
        <path className="lab-null" d={`M${X(0)} ${top}V${end}`} />
        {lines.map((l, i) => {
          if (!l.out && l.one) k++
          const q = l.one, s = q ? Math.sqrt(q.v) * Z95 : 0, share = q && !l.out && r ? r.weights[k] : 0, size = 5 + 13 * Math.sqrt(share)
          return <g key={i} className="lab-study" data-out={l.out || undefined} {...(onTap && { role: 'button', tabIndex: 0, 'aria-pressed': !l.out, 'aria-label': `${l.name}: ${l.out ? 'put back' : 'take out'}`, onClick: () => onTap(i), onKeyDown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onTap(i) } } })}>
            <rect className="hit" x={0} y={top + i * rowH} width={w} height={rowH} />
            {q ? <><path className="lab-whisk" d={`M${X(q.y - s)} ${y(i)}H${X(q.y + s)}`} />{q.y - s < a && <path className="lab-whisk" d={`M${X(a) + 7} ${y(i) - 5}L${X(a)} ${y(i)}l7 5`} />}{q.y + s > b && <path className="lab-whisk" d={`M${X(b) - 7} ${y(i) - 5}L${X(b)} ${y(i)}l-7 5`} />}<rect className="lab-sq" x={X(q.y) - size / 2} y={y(i) - size / 2} width={size} height={size} />{l.truth !== undefined && <path className="lab-truth" d={`M${X(l.truth)} ${y(i) - 9}v18`} />}</> : null}
            {row(i, l.name, l.bad ? 'can’t be used' : l.out ? 'taken out' : `${says({ y: q!.y, low: q!.y - s, high: q!.y + s }, ratio)}${r ? ` · ${num(share * 100, share < 0.1 ? 1 : 0)}%` : ''}`)}
          </g>
        })}
        {r && <>{diamond(r, n, 'lab-diamond')}{row(n, second ? 'Random' : 'Together', says(r, ratio), true)}</>}
        {second && <>{diamond(second, n + 1, 'lab-diamond b')}{row(n + 1, 'Common', says(second, ratio), true)}</>}
        {pis && <><path className="lab-pi" d={`M${X(r!.pi![0])} ${y(n + extra - 1)}H${X(r!.pi![1])}`} />{row(n + extra - 1, 'Prediction', `${shown(r!.pi![0], ratio)} to ${shown(r!.pi![1], ratio)}`)}</>}
        <g className="lab-axis"><path d={`M${left} ${end}H${right}`} />{ticks.map((v) => <text key={v} x={X(v)} y={end + 17} textAnchor="middle">{ratio ? num(Math.exp(v), Math.exp(v) < 1 ? 2 : 0) : String(v).replace('-', '−')}</text>)}
          <text className="lab-name" x={Math.max(left, X(0) - 10)} y={end + 40} textAnchor={X(0) - left > 96 ? 'end' : 'start'}>{X(0) - left > 96 ? `← ${good}` : ''}</text><text className="lab-name" x={X(0) + 10} y={end + 40}>{right - X(0) > 116 ? `${bad} →` : ''}</text></g>
      </svg>}
    </div>
  )
}
export const useful = (lines: Line[], o: Options) => analyse(lines.filter((l) => l.one && !l.out).map((l) => l.one!), o)
