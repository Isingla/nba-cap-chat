import { useEffect, useRef } from 'react'
import { type Point, rotateX, rotateY, rotateZ, sharpen, TAU, useFrames, useScreen } from '@/lib/motion'

const SIDE = (47 * Math.PI) / 180 // where a basketball's two side seams run
type Dot = { home: Point; at: Point; speed: Point; seam: boolean; order: number; ring: number; a: number; b: number }

function makeDots(): Dot[] {
  let seed = 7 // the same dots every time
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647
  const places: [Point, boolean][] = []
  for (const [seam, count] of [26, 26, 18, 18].entries()) {
    for (let i = 0; i < count; i++) {
      const [c, s] = [Math.cos((TAU * (i + 0.5)) / count), Math.sin((TAU * (i + 0.5)) / count)]
      const side = seam === 2 ? 1 : -1
      const curve: Point = [side * Math.cos(SIDE), Math.sin(SIDE) * c, Math.sin(SIDE) * s]
      places.push([seam === 0 ? [c, 0, s] : seam === 1 ? [0, c, s] : curve, true])
    }
  }
  for (let i = 0; i < 40; i++) {
    const y = 1 - (2 * (i + 0.5)) / 40
    const r = Math.sqrt(1 - y * y)
    const a = Math.PI * (3 - Math.sqrt(5)) * i
    const [x, z] = [r * Math.cos(a), r * Math.sin(a)]
    const near = Math.min(Math.abs(Math.asin(x)), Math.abs(Math.asin(y)), Math.abs(Math.acos(Math.abs(x)) - SIDE))
    if (near > 0.2) places.push([[x, y, z], false])
  }
  const dots = places.map(([home, seam], i): Dot => {
    return { home, seam, at: [...home], speed: [0, 0, 0], ring: i % 3, order: random(), a: random(), b: random() }
  })
  // A shuffled order, so neighbours don't travel together
  for (const [i, dot] of [...dots].sort((one, other) => one.order - other.order).entries()) dot.order = i / dots.length
  return dots
}

const tumble = (p: Point, t: number) => rotateZ(rotateX(rotateY(rotateX(p, t * 0.62), t * 0.62), 0.3), -0.31)

function onRing({ ring, order, a, b }: Dot, t: number): Point {
  const angle = TAU * order + t * (1.5 + 0.25 * ring)
  const r = 1.12 + 0.05 * a
  const flat: Point = [Math.cos(angle) * r, (b - 0.5) * 0.09, Math.sin(angle) * r]
  return rotateZ(rotateX(flat, 0.42), (ring * TAU) / 6 + 0.2)
}

/** The see-through basketball of dots. Its dots fly into three turning rings while rings is true. With
 * rests it stands still otherwise, because nothing loops once an answer is on screen. */
export function DotsBall({ size, rings = false, rests = false }: { size: number; rings?: boolean; rests?: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const still = useScreen('still')
  const ball = useRef<{ dots: Dot[]; time: number; since: number }>(null)
  ball.current ??= { dots: makeDots(), time: 2.6, since: 0 }
  const box = size * 2.6

  const draw = () => {
    const paint = canvas.current?.getContext('2d')
    if (!paint) return
    const radius = (size / 2) * 0.96
    paint.clearRect(0, 0, box, box)
    paint.fillStyle = '#ededee'
    for (const { at, seam } of [...ball.current!.dots].sort((one, other) => one.at[2] - other.at[2])) {
      const z = Math.max(-1, Math.min(1, at[2]))
      paint.globalAlpha = (seam ? 1 : 0.42) * (z < 0 ? 0.1 + 0.22 * (1 + z) : 0.45 + 0.55 * z)
      const r = Math.max(0.45, radius * (seam ? 0.056 : 0.034) * (0.62 + 0.25 * (z + 1)))
      paint.beginPath()
      paint.arc(box / 2 + radius * at[0], box / 2 + radius * at[1], r, 0, TAU)
      paint.fill()
    }
  }

  useEffect(() => {
    sharpen(canvas.current!, box, box)
    const { dots, time } = ball.current!
    for (const dot of dots) dot.at = rings && still ? onRing(dot, time) : tumble(dot.home, time)
    draw()
  }, [box, still])

  useEffect(() => {
    ball.current!.since = 0
  }, [rings])

  useFrames(
    (seconds) => {
      const now = ball.current!
      if (rings || !rests) now.time += seconds // at rest the dots only fly back to their places
      now.since += seconds
      for (const dot of now.dots) {
        if (rings && now.since < dot.a * 0.09) continue
        const goal = rings ? onRing(dot, now.time) : tumble(dot.home, now.time)
        const pull = rings ? 70 + 50 * dot.b : 95 + 75 * dot.b
        const drag = 2 * Math.sqrt(pull) * (rings ? 0.72 : 0.78)
        for (const i of [0, 1, 2] as const) {
          dot.speed[i] += (pull * (goal[i] - dot.at[i]) - drag * dot.speed[i]) * seconds
          dot.at[i] += dot.speed[i] * seconds
        }
      }
      draw()
      return rings || !rests || now.since < 1.5
    },
    !still,
    `${rings} ${rests}`,
  )

  return (
    <span className="relative block shrink-0" style={{ width: size, height: size }} aria-hidden="true">
      <canvas
        ref={canvas}
        className="pointer-events-none absolute top-1/2 left-1/2 max-w-none -translate-1/2"
        style={{ width: box, height: box }}
      />
    </span>
  )
}
