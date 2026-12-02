import { useInViewOnce } from './useInViewOnce'

const W = 160
const H = 44
const PAD = 3

/**
 * A small SVG line of a series, drawn once when it enters the view. A day without an observation breaks the line
 * instead of being bridged, so a gap reads as missing data. An optional band shades the daily range.
 */
export function Sparkline({
  values,
  band,
  label,
}: {
  values: readonly (number | null)[]
  band?: readonly [number | null, number | null][]
  label: string
}) {
  const [ref, seen] = useInViewOnce<SVGSVGElement>('0px')
  const all = [...values, ...(band ?? []).flat()].filter((v): v is number => v !== null && Number.isFinite(v))
  if (values.filter((v) => v !== null).length < 2 || all.length === 0) return null
  const lo = Math.min(...all)
  const hi = Math.max(...all)
  const span = hi - lo || 1
  const x = (i: number) => PAD + (i * (W - 2 * PAD)) / Math.max(1, values.length - 1)
  const y = (v: number) => PAD + (1 - (v - lo) / span) * (H - 2 * PAD)

  const line = segments(values.map((v, i) => (v === null ? null : ([x(i), y(v)] as const))))
  const area = band ? bandPath(band, x, y) : ''

  return (
    <svg
      ref={ref}
      className="lp-spark"
      data-drawn={seen || undefined}
      viewBox={`0 0 ${W} ${H}`}
      preserveAspectRatio="none"
      role="img"
      aria-label={label}
    >
      {area && <path className="lp-spark__band" d={area} />}
      <path className="lp-spark__line" d={line} pathLength={1} vectorEffect="non-scaling-stroke" />
    </svg>
  )
}

function segments(points: (readonly [number, number] | null)[]): string {
  let d = ''
  let pen = false
  for (const p of points) {
    if (!p) {
      pen = false
      continue
    }
    d += `${pen ? 'L' : 'M'}${p[0].toFixed(1)} ${p[1].toFixed(1)}`
    pen = true
  }
  return d
}

/** Closed shapes between the lower and upper bound, one per run of observed days. */
function bandPath(
  band: readonly [number | null, number | null][],
  x: (i: number) => number,
  y: (v: number) => number,
): string {
  let d = ''
  let run: number[] = []
  const flush = () => {
    if (run.length > 1) {
      const top = run.map((i) => `${x(i).toFixed(1)} ${y(band[i][1] as number).toFixed(1)}`)
      const bottom = [...run].reverse().map((i) => `${x(i).toFixed(1)} ${y(band[i][0] as number).toFixed(1)}`)
      d += `M${top.join('L')}L${bottom.join('L')}Z`
    }
    run = []
  }
  band.forEach(([a, b], i) => {
    if (a === null || b === null) flush()
    else run.push(i)
  })
  flush()
  return d
}
