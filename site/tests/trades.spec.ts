import { readdirSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { ask, commandLine, open, realAnswer, RULES, TRADES, turns } from './helpers'

const LINES: Record<string, [lines: number, dashed: boolean, color: string]> = {
  legal: [1, false, 'rgb(37, 203, 100)'],
  'likely legal': [1, true, 'rgb(37, 203, 100)'],
  'we say legal': [2, false, 'rgb(37, 203, 100)'],
  "can't tell": [1, false, 'rgb(139, 139, 147)'],
  'we say not legal': [2, false, 'rgb(255, 59, 63)'],
  'likely not legal': [1, true, 'rgb(255, 59, 63)'],
  'not legal': [1, false, 'rgb(255, 59, 63)'],
}
const plain = (text: string) => text.toLowerCase().replace('’', "'").replace(/\s+/g, ' ').trim()

test('there is a trade for each of the seven verdicts', () => {
  expect(TRADES.map((one) => one.verdict).sort()).toEqual(Object.keys(LINES).sort())
})

for (const { verdict, asks, typed, rule } of TRADES) {
  test(`${verdict}: the same as the command line, and the same picture as before`, async ({ page }, { project }) => {
    const answer = commandLine(typed)
    const [move] = answer.moves
    expect(move.verdict).toBe(verdict)

    await open(page)
    await ask(page, asks)
    const turn = turns(page)
    await expect(turn.getByRole('heading', { level: 2 }).first()).toHaveText(asks)
    const words = await turn.getByTestId('trade').getByRole('heading').innerText()
    expect(plain(words)).toBe(move.verdict)
    await expect(page.getByRole('status')).toHaveText(move.verdict)

    // What each team sends, with the team that ends up with the lower payroll first
    const payroll = ({ after: { team_salary } }: any) => team_salary.amount ?? team_salary.at_least
    const teams = [...move.teams].sort((one: any, other: any) => payroll(one) - payroll(other))
    const sides = turn.getByRole('listitem')
    await expect(sides).toHaveCount(2)
    for (const [i, team] of teams.entries()) {
      await expect(sides.nth(i)).toContainText(`${team.team.name} send`)
      for (const { name } of [...team.sends, ...team.sends_assets]) {
        expect((await sides.nth(i).innerText()).replaceAll('\u2011', '-')).toContain(name)
      }
    }
    await expect(turn).toContainText(`If made ${move.day === '2027-01-15' ? 'Jan 15, 2027' : 'Dec 26, 2026'}`)
    await expect(turn).toContainText('Data from Dec 26')

    const link = turn.getByRole('link')
    await expect(link).toHaveText(answer.rules[rule].screen_name)
    await expect(link).toHaveAttribute('href', answer.rules[rule].link)

    // The line under the word, which is too small for a picture to guard
    const line = turn.locator('h2 + span svg')
    const [lines, dashed, color] = LINES[verdict]!
    await expect(line.locator('path')).toHaveCount(lines)
    expect(await line.locator('g').getAttribute('stroke-dasharray')).toBe(dashed ? '4 4' : null)
    await expect(line).toHaveCSS('color', color)

    // The saved pictures are from Linux, like GitHub's. Another system draws letters a little differently
    if (process.platform !== 'linux') return
    await page.evaluate(() => document.fonts.ready)
    await page.evaluate(() => (document.activeElement as HTMLElement).blur())
    await expect(page).toHaveScreenshot(`${verdict.replace(/\W+/g, '-')}.png`, { maxDiffPixels: project.name === 'phone' ? 400 : 250 })
  })
}

for (const { asks, rule, why } of RULES) {
  test(`links ${rule} when ${why}`, async ({ page }) => {
    const { rules } = (await realAnswer(page, asks)).answers[0].answer
    await open(page)
    await ask(page, asks)
    await expect(turns(page).getByRole('link')).toHaveText(rules[rule].screen_name)
  })
}

test('each saved picture belongs to a verdict', ({}, { project }) => {
  const saved = readdirSync(new URL(`pictures/${project.name}`, import.meta.url)).sort()
  expect(saved).toEqual(TRADES.map((one) => `${one.verdict.replace(/\W+/g, '-')}.png`).sort())
})
