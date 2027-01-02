import { useEffect, useRef, useSyncExternalStore } from 'react'

const QUERIES = { still: '(prefers-reduced-motion: reduce)', phone: '(max-width: 900px)', hover: '(hover: hover)' }

/** Whether the screen is like this now. It changes when the visitor's setting or the window does. */
export function useScreen(name: keyof typeof QUERIES): boolean {
  const query = QUERIES[name]
  return useSyncExternalStore(
    (changed) => {
      const list = matchMedia(query)
      list.addEventListener('change', changed)
      return () => list.removeEventListener('change', changed)
    },
    () => matchMedia(query).matches,
  )
}

/** Calls frame(seconds since the last one) until it returns false. Nothing runs in a tab that isn't in front. */
export function useFrames(frame: (seconds: number) => boolean, on: boolean, again: unknown) {
  const latest = useRef(frame)
  latest.current = frame
  useEffect(() => {
    if (!on) return
    let id = 0
    let last = 0
    const tick = (now: number) => {
      const seconds = last ? Math.min(0.033, (now - last) / 1000) : 0
      last = now
      if (latest.current(seconds)) id = requestAnimationFrame(tick)
    }
    id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [on, again])
}

export type Point = [x: number, y: number, z: number]
export type Rgb = [number, number, number]

const spin = (a: number) => [Math.cos(a), Math.sin(a)] as const
export function rotateX([x, y, z]: Point, a: number): Point {
  const [c, s] = spin(a)
  return [x, c * y - s * z, s * y + c * z]
}
export function rotateY([x, y, z]: Point, a: number): Point {
  const [c, s] = spin(a)
  return [c * x + s * z, y, -s * x + c * z]
}
export function rotateZ([x, y, z]: Point, a: number): Point {
  const [c, s] = spin(a)
  return [c * x - s * y, s * x + c * y, z]
}
export const between = (x: number, from = 0, to = 1) => Math.max(from, Math.min(to, x))
export const easeOut = (x: number) => 1 - (1 - between(x)) ** 4
export function smooth(from: number, to: number, x: number): number {
  const u = between((x - from) / (to - from))
  return u * u * (3 - 2 * u)
}
export const mix = (a: Rgb, b: Rgb, u: number): Rgb => [0, 1, 2].map((i) => a[i]! + (b[i]! - a[i]!) * u) as Rgb
export const toRgb = (hex: string): Rgb => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as Rgb
export const TAU = Math.PI * 2

/** A canvas that stays sharp, at most at twice its size. */
export function sharpen(canvas: HTMLCanvasElement, width: number, height: number) {
  const scale = Math.min(2, window.devicePixelRatio || 1)
  canvas.width = width * scale
  canvas.height = height * scale
  const paint = canvas.getContext('2d')
  paint?.scale(scale, scale)
  return paint
}
