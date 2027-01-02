import { expect, test } from '@playwright/test'
import { distance, onBlack, REAL_TEAMS, TEAMS, teamColors } from '../src/lib/colors'
import { fromRepo } from './helpers'

test('the team colors are the ones in DESIGN.md', () => {
  const rows = [...fromRepo('DESIGN.md').matchAll(/([A-Z]{3}) \| (#[0-9A-F]{6}) \| (#[0-9A-F]{6})/g)]
  expect(rows).toHaveLength(30)
  for (const [, team, first, second] of rows) expect(TEAMS[team!]).toEqual([first!.toLowerCase(), second!.toLowerCase()])
})

test('no two teams look alike, and every color shows on black', () => {
  let second = 0
  for (const [i, one] of REAL_TEAMS.entries()) {
    for (const other of REAL_TEAMS.slice(i + 1)) {
      const [a, b] = teamColors(one, other)
      expect(distance(a, b), `${one} and ${other}`).toBeGreaterThanOrEqual(0.12)
      expect(Math.min(onBlack(a), onBlack(b)), `${one} and ${other}`).toBeGreaterThanOrEqual(3.95)
      expect(teamColors(other, one)).toEqual([b, a])
      const alone = (team: string) => teamColors(team, 'nobody')[0]
      if (a !== alone(one) || b !== alone(other)) second++
    }
  }
  expect(second).toBe(173) // as DESIGN.md says
})
