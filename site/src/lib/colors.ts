// Team colors, by the rules in DESIGN.md, "The Two Teams Rule". The table there is the same one.
export const TEAMS: Record<string, [string, string]> = {
  ATL: ['#c8102e', '#ffc72c'], BOS: ['#007a33', '#ba9653'], BKN: ['#ffffff', '#707372'], CHA: ['#00788c', '#1d1160'],
  CHI: ['#ce1141', '#ffffff'], CLE: ['#860038', '#b9975b'], DAL: ['#00538c', '#bbc4ca'], DEN: ['#0e2240', '#fec524'],
  DET: ['#1d428a', '#c8102e'], GSW: ['#1d428a', '#ffc72c'], HOU: ['#c8102e', '#ffcd00'], IND: ['#0c2340', '#ffcd00'],
  LAC: ['#0c2340', '#c8102e'], LAL: ['#552583', '#fdb927'], MEM: ['#5d76a9', '#f5b112'], MIA: ['#98002e', '#f9a01b'],
  MIL: ['#00471b', '#eee1c6'], MIN: ['#1d428a', '#009a44'], NOP: ['#0c2340', '#b9975b'], NYK: ['#1d428a', '#f58426'],
  OKC: ['#007ac1', '#ef3b24'], ORL: ['#0050b5', '#c4ced4'], PHI: ['#1d428a', '#c8102e'], PHX: ['#1d1160', '#e56020'],
  POR: ['#e03a3e', '#ffffff'], SAC: ['#5a2d81', '#707372'], SAS: ['#c4ced4', '#ffffff'], TOR: ['#ce1141', '#ffffff'],
  UTA: ['#330072', '#7ba4db'], WAS: ['#002b5c', '#e31837'],
}
// The made-up teams borrow a real team's colors, as in the mockup
const BORROWED: Record<string, string> = { HCG: 'OKC', HCM: 'BOS', LKF: 'LAL', RDG: 'SAS', PNH: 'CHI' }
const UNKNOWN: [string, string] = ['#8b8b93', '#c9c9cf']
const CLOSE = 0.12 // in OKLab
const CONTRAST = 4

type Lch = [light: number, chroma: number, hue: number]
const turn = Math.PI / 180

const linear = (hex: string) =>
  [1, 3, 5].map((i) => {
    const v = parseInt(hex.slice(i, i + 2), 16) / 255
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  }) as [number, number, number]

function toLch(hex: string): Lch {
  const [r, g, b] = linear(hex)
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
  const x = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s
  const y = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, Math.hypot(x, y), Math.atan2(y, x) / turn]
}

/** The color, with less chroma if a screen can't show it. */
function toHex(light: number, chroma: number, hue: number): string {
  for (let c = chroma; ; c -= 0.005) {
    const x = c * Math.cos(hue * turn)
    const y = c * Math.sin(hue * turn)
    const l = (light + 0.3963377774 * x + 0.2158037573 * y) ** 3
    const m = (light - 0.1055613458 * x - 0.0638541728 * y) ** 3
    const s = (light - 0.0894841775 * x - 1.291485548 * y) ** 3
    const rgb = [
      4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
      -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
      -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ]
    if (c > 0 && !rgb.every((v) => v > -0.002 && v < 1.002)) continue
    const hex = rgb.map((v) => {
      const on = Math.max(0, Math.min(1, v))
      const shown = on <= 0.0031308 ? 12.92 * on : 1.055 * on ** (1 / 2.4) - 0.055
      return Math.round(255 * shown).toString(16).padStart(2, '0')
    })
    return `#${hex.join('')}`
  }
}

export function distance(one: string, other: string): number {
  const [p, c, h] = toLch(one)
  const [q, d, i] = toLch(other)
  const across = c * Math.cos(h * turn) - d * Math.cos(i * turn)
  return Math.hypot(p - q, across, c * Math.sin(h * turn) - d * Math.sin(i * turn))
}

export function onBlack(hex: string): number {
  const [r, g, b] = linear(hex)
  return (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05) / 0.05
}

/** A team's own color, only made light enough to show on black. White becomes silver, because white is ours. */
function shown(hex: string): string {
  let [light, chroma, hue] = toLch(hex)
  hue = (hue + 360) % 360
  if (chroma < 0.03) return toHex(Math.max(0.6, Math.min(0.76, light)), chroma, hue)
  const blue = hue > 200 && hue < 330
  const least = blue ? 0.62 : 0.57
  if (light < least && blue) chroma = Math.max(chroma, 0.15)
  light = Math.max(least, Math.min(0.8, light))
  while (onBlack(toHex(light, chroma, hue)) < CONTRAST) light += 0.005
  return toHex(light, chroma, hue)
}

/** One color for each of two teams, in the order given. The same two always get the same ones. */
export function teamColors(one: string, other: string): [string, string] {
  const [first, second] = [one, other].sort() as [string, string]
  const [a, b] = [first, second].map((id) => (TEAMS[BORROWED[id] ?? id] ?? UNKNOWN).map(shown)) as [string[], string[]]
  let best: { score: number; pair: [string, string] } | undefined
  a.forEach((mine, i) =>
    b.forEach((theirs, j) => {
      const apart = distance(mine, theirs)
      const score = apart >= CLOSE ? 1000 - i - j + apart : apart // as few second colors as possible, then the clearest
      if (!best || score > best.score) best = { score, pair: [mine, theirs] }
    }),
  )
  const { pair } = best!
  return first === one ? pair : [pair[1], pair[0]]
}

export const REAL_TEAMS = Object.keys(TEAMS)
