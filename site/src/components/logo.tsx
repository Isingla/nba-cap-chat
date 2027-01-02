import { useId } from 'react'

// brand/logo-small.svg and brand/icon-small.svg, put straight into the page with a mask id of their own.
// tests/page.spec.ts compares the lines with those files.
const BALL = 'M23 90A49 49 0 1 1 41 98.200L-5 109C8 101 17 98 23 90Z'
const LINES = ['M50 -5V105', 'M-5 50H105', 'M4 0L10 8C30 34 30 66 10 92L4 100', 'M96 0L90 8C70 34 70 66 90 92L96 100']
const LETTERS: [number, string][] = [
  [148, 'M2.8 100 38.8 0H58.2L94.2 100H78L68.9 73.9H28.1L19 100ZM32.8 60.2H64.2L48.5 14.5Z'],
  [241, 'M39.5 101.7Q28.6 101.7 21.3 98.4Q14.1 95.2 10.2 89.5Q6.4 83.7 5.9 76.4L21.3 75.6Q22.3 81.9 26.4 85.5Q30.5 89.2 39.5 89.2Q46.5 89.2 50.2 86.9Q54 84.6 54 79.7Q54 77 52.7 75.1Q51.4 73.3 47.7 71.9Q44 70.5 36.9 69.2Q26 67.2 19.8 64.3Q13.6 61.4 11.1 57.1Q8.6 52.8 8.6 46.6Q8.6 36.4 16.3 29.9Q24.1 23.4 38.7 23.4Q49 23.4 55.6 26.8Q62.3 30.3 65.7 35.9Q69.1 41.5 69.7 48L54.4 48.8Q54.2 45.3 52.5 42.4Q50.8 39.4 47.4 37.6Q44 35.9 38.4 35.9Q31.2 35.9 27.6 38.7Q24.1 41.5 24.1 46Q24.1 49.4 25.5 51.5Q26.9 53.7 30.4 55Q33.9 56.4 39.9 57.4Q51.2 59.2 57.7 62Q64.2 64.9 66.8 69.2Q69.5 73.5 69.5 79.6Q69.5 90.1 61.2 95.9Q52.9 101.7 39.5 101.7Z'],
  [312.6, 'M10.6 100V0H25.5V62.1L59.1 25.1H78.1L48.7 56.6L79.2 100H61.9L38.8 65.9L25.5 79.9V100Z'],
  [394.4, 'M51.4 102.3Q37.2 102.3 27 95.5Q16.9 88.8 11.6 77.1Q6.2 65.3 6.2 50.1Q6.2 35.1 11.6 23.2Q17.1 11.4 27.4 4.6Q37.6 -2.3 52 -2.3Q64.3 -2.3 72.7 2.1Q81.2 6.5 86.2 14.1Q91.3 21.7 93.2 31.4L77.4 32.3Q75.6 23 69.7 17.3Q63.9 11.6 52 11.6Q41.5 11.6 34.9 16.9Q28.3 22.2 25.1 30.9Q22 39.6 22 50.1Q22 61.1 25.2 69.7Q28.3 78.3 35 83.3Q41.7 88.4 52.1 88.4Q60.3 88.4 66.2 84.8Q72.1 81.2 75.4 75.2Q78.7 69.1 79 61.9H52.2V49H93.5V100H83.1L82.1 77.5L84.1 79.2Q82.5 85.9 77.7 91.1Q72.9 96.3 66.1 99.3Q59.3 102.3 51.4 102.3Z'],
  [490.8, 'M12.1 100V0H32.9L62.7 82.1L92.4 0H113.2V100H98V26.8L71.1 99.9H54.2L27.3 26.8V100Z'],
]

export function Logo({ iconOnly = false, className = '' }: { iconOnly?: boolean; className?: string }) {
  const mask = useId()
  return (
    <svg
      viewBox={iconOnly ? '-10 -10 120 120' : '-14 -16 644.2 140'}
      className={`h-6 w-auto text-chalk ${className}`}
      fill="currentColor"
      role="img"
      aria-label="AskGM"
    >
      <mask id={mask} maskUnits="userSpaceOnUse" x="-10" y="-10" width="120" height="130">
        <path fill="#fff" d="M-10-10H110V120H-10Z" />
        <g transform="rotate(-24 50 50)" fill="none" stroke="#000" strokeWidth="7.5">
          {LINES.map((line) => (
            <path key={line} className="logo-line" pathLength={1} d={line} />
          ))}
        </g>
      </mask>
      <g transform={iconOnly ? undefined : 'translate(0 -10) scale(1.2)'}>
        <g className="logo-ball">
          <path mask={`url(#${mask})`} d={BALL} />
        </g>
      </g>
      {!iconOnly && LETTERS.map(([x, letter]) => <path key={x} transform={`translate(${x} 0)`} d={letter} />)}
    </svg>
  )
}
