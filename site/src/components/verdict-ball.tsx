import { useEffect, useRef } from 'react'
import type { Verdict } from '@/lib/answer'
import {
  between,
  easeOut,
  mix,
  type Point,
  type Rgb,
  rotateX,
  rotateY,
  rotateZ,
  sharpen,
  smooth,
  TAU,
  toRgb,
  useFrames,
  useScreen,
} from '@/lib/motion'

// How each verdict looks (DESIGN.md, "The ball"): in one piece or pulled apart, and what kind of seam and underline
type Sure = 'plain' | 'dotted' | 'double'
type Look = { words: string[]; apart: boolean; gray: boolean; sure: Sure; line: string }
export const LOOKS: Record<Verdict, Look> = {
  legal: { words: ['Legal'], apart: false, gray: false, sure: 'plain', line: 'text-gain' },
  'likely legal': { words: ['Likely', 'legal'], apart: false, gray: false, sure: 'dotted', line: 'text-gain' },
  'we say legal': { words: ['We say', 'legal'], apart: false, gray: false, sure: 'double', line: 'text-gain' },
  "can't tell": { words: ['Can’t tell'], apart: false, gray: true, sure: 'plain', line: 'text-quiet' },
  'we say not legal': { words: ['We say', 'not legal'], apart: true, gray: false, sure: 'double', line: 'text-loss' },
  'likely not legal': { words: ['Likely', 'not legal'], apart: true, gray: false, sure: 'dotted', line: 'text-loss' },
  'not legal': { words: ['Not legal'], apart: true, gray: false, sure: 'plain', line: 'text-loss' },
}

const WHITE: Rgb = [237, 237, 238]
const GRAY: Rgb = [138, 138, 144]
const GRAY_SEAM: Rgb = [161, 161, 161]
const RED = toRgb('#ff3b3f')
const DONE = 9 // seconds in, when everything has arrived
const TURNS = 5 // seconds until it rests

type Size = { across: number; width: number; height: number; quiet: [number, number, number]; rings: number; steps: number }
const COMPUTER: Size = { across: 172, width: 290, height: 212, quiet: [74, 42, 2], rings: 15, steps: 72 }
const PHONE: Size = { across: 104, width: 220, height: 132, quiet: [47, 23, 1], rings: 13, steps: 48 }

type Spot = [x: number, y: number, z: number, color: Rgb, alpha: number, half: number]

/** The see-through ball: each team's half meets at a white seam, or is pulled away from it with red edges. */
class Ball {
  private opened = 0
  private doubt = 0
  private grown = 1

  constructor(
    private readonly paint: CanvasRenderingContext2D,
    private readonly size: Size,
    private readonly look: Look,
    private readonly colors: [Rgb, Rgb],
  ) {}

  draw(age: number, time: number) {
    const { paint, size, look } = this
    paint.clearRect(0, 0, size.width, size.height)
    this.grown = easeOut(age / 0.6)
    this.doubt = smooth(0.35, 0.65, age) // it arrives with the word, never before
    this.opened = look.apart ? easeOut((age - 0.4) / 0.55) : 0
    if (!this.grown) return
    paint.globalCompositeOperation = 'lighter'
    const sway = Math.sin(time * 0.35)
    const place = (p: Point, half: number) => this.place(p, half, sway)
    for (let ring = 1; ring < size.rings; ring++) {
      const y = Math.cos((Math.PI * ring) / size.rings)
      const r = Math.sin((Math.PI * ring) / size.rings)
      this.run((u) => {
        const angle = TAU * u
        const p: Point = [r * Math.cos(angle), y, r * Math.sin(angle)]
        const half = u < 0.5 ? 0 : 1
        return [...place(p, half), this.edge(u), look.gray ? 1 - 0.45 * this.doubt : 1, half]
      }, 1.1)
    }
    const white = look.gray ? mix(WHITE, GRAY_SEAM, this.doubt) : WHITE
    for (const half of [0, 1]) {
      const other = 1 - half
      if (this.opened) for (const one of [half, other]) this.seam(Math.PI * half, one, mix(white, RED, this.opened), place)
      else this.seam(Math.PI * half, half, white, place)
      this.meridian(Math.PI * (half + 0.5), half, white, 0.4, 1, place) // the line down the middle of a half
    }
    paint.globalCompositeOperation = 'source-over'
  }

  private seam(at: number, half: number, color: Rgb, place: (p: Point, half: number) => Point) {
    const { doubt } = this
    const width = 1.5 + this.opened
    if (this.look.sure === 'double') {
      for (const side of [-0.06, 0.06])
        this.meridian(at + side * doubt, half, color, 0.95 * (1 - 0.35 * doubt), width * (1 - 0.3 * doubt), place)
    } else {
      const dotted = this.look.sure === 'dotted'
      this.meridian(at, half, color, 0.95, width * (dotted ? 1 + 0.35 * doubt : 1), place, dotted)
    }
  }

  private meridian(
    at: number,
    half: number,
    color: Rgb,
    alpha: number,
    width: number,
    place: (p: Point, half: number) => Point,
    dotted = false,
  ) {
    this.run(
      (u) => {
        const angle = Math.PI * u
        const p: Point = [Math.sin(angle) * Math.cos(at), Math.cos(angle), Math.sin(angle) * Math.sin(at)]
        const gap = dotted && Math.round(u * this.size.steps) % 5 > 2
        return [...place(p, half), color, gap ? alpha * (1 - this.doubt) : alpha, half]
      },
      width,
    )
  }

  /** A team's color. It melts into the other at the seam, or turns red there once the halves are apart. */
  private edge(u: number): Rgb {
    const [one, two] = this.colors
    const own = u < 0.5 ? one : two
    const other = u < 0.5 ? two : one
    const near = Math.min((u * 2) % 1, 1 - ((u * 2) % 1)) / 2
    const gray = (color: Rgb) => (this.look.gray ? mix(color, GRAY, this.doubt) : color)
    if (this.opened) return near < 0.022 ? mix(gray(own), RED, this.opened) : gray(own)
    return gray(mix(own, other, 0.5 * between(1 - near / 0.035)))
  }

  private place([x, y, z]: Point, half: number, sway: number): Point {
    const radius = (this.size.across / 2 - 1) * (1 - 0.1 * this.opened)
    const way = half ? -1 : 1 // the middle of a half points along z
    const tip = [0.42, -Math.PI / 2 + sway * (0.34 - 0.2 * this.opened)] as const
    const turned = (p: Point) => rotateX(rotateY(p, tip[1]), tip[0])
    let p = turned([x, y, z + way * 0.29 * this.opened])
    if (this.opened) p = rotateZ(p, (turned([0, 0, way])[0] > 0 ? 1 : -1) * 0.075 * this.opened)
    const [a, b, c] = rotateZ(p, -0.12)
    return [a * radius, b * radius, c]
  }

  private run(at: (u: number) => Spot, width: number) {
    const { paint, size } = this
    const [wide, high, down] = size.quiet
    let last: Spot | undefined
    for (let i = 0; i <= size.steps * this.grown; i++) {
      const spot = at(i / size.steps)
      const from = last
      last = spot
      if (!from || (this.opened > 0.02 && from[5] !== spot[5])) continue
      const [x, y, z] = [0, 1, 2].map((k) => ((from[k] as number) + (spot[k] as number)) / 2) as Point
      const clear = 0.05 + 0.95 * smooth(0.86, 1.22, Math.hypot(x / wide, (y - down) / high)) // room for the words
      const alpha = (0.42 + 0.58 * smooth(-1, 1, z)) * spot[4] * clear
      if (alpha < 0.02) continue
      paint.strokeStyle = `rgba(${spot[3].map(Math.round).join(',')},${alpha.toFixed(3)})`
      paint.lineWidth = width * (0.7 + 0.5 * smooth(-1, 1, z))
      paint.beginPath()
      paint.moveTo(size.width / 2 + from[0], size.height / 2 + from[1])
      paint.lineTo(size.width / 2 + spot[0], size.height / 2 + spot[1])
      paint.stroke()
    }
  }
}

function Underline({ sure, color }: { sure: Sure; color: string }) {
  const dash = sure === 'dotted' ? '4 4' : undefined
  return (
    <svg className={`mx-auto mt-2.5 block max-[900px]:mt-1.5 ${color}`} width="28" height="5" aria-hidden="true">
      <g stroke="currentColor" strokeWidth="1.5" strokeDasharray={dash}>
        <path d="M0 .75H28" />
        {sure === 'double' && <path d="M0 4.25H28" />}
      </g>
    </svg>
  )
}

export function VerdictBall({ verdict, colors }: { verdict: Verdict; colors: [string, string] }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const ball = useRef<Ball>(null)
  const age = useRef(0)
  const still = useScreen('still')
  const size = useScreen('phone') ? PHONE : COMPUTER
  const look = LOOKS[verdict]
  const [one, two] = colors

  useEffect(() => {
    const paint = sharpen(canvas.current!, size.width, size.height)
    ball.current = paint && new Ball(paint, size, look, [toRgb(one), toRgb(two)])
    ball.current?.draw(still ? DONE : age.current, 1.2 + (still ? 0 : age.current))
  }, [size, look, one, two, still])

  useFrames(
    (seconds) => {
      age.current += seconds
      ball.current?.draw(age.current, 1.2 + age.current)
      return age.current < TURNS // nothing loops once an answer is on screen
    },
    !still,
    size,
  )

  const long = look.words.length > 1
  const text = long ? 'text-2xl leading-[27px]' : verdict === "can't tell" ? 'text-[28px] leading-8' : 'text-[32px] leading-9'
  return (
    <div className="relative mx-auto" style={{ width: size.width, height: size.height }}>
      <canvas ref={canvas} className="absolute inset-0 size-full" aria-hidden="true" />
      <div className="absolute inset-0 grid place-content-center text-center">
        <h2 className={`arrive-word font-normal tracking-[-0.035em] max-[900px]:text-base max-[900px]:leading-[17px] ${text}`}>
          {look.words.map((word) => (
            <span key={word} className="block">
              {word}{' '}
            </span>
          ))}
        </h2>
        <span className="arrive-word">
          <Underline sure={look.sure} color={look.line} />
        </span>
      </div>
    </div>
  )
}
