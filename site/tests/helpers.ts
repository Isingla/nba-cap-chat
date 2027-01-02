import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { expect, type Page } from '@playwright/test'

const ROOT = new URL('../../', import.meta.url).pathname
export const fromRepo = (path: string) => readFileSync(ROOT + path, 'utf8')

type Question = { verdict: string; asks: string; typed: string[]; rule: string }
const QUESTIONS = JSON.parse(fromRepo('checks/chat_questions.json'))
export const TRADES: Question[] = QUESTIONS.trades
export const RULES: { asks: string; rule: string; why: string }[] = QUESTIONS.rules

/** What the command line says about the same trade. */
export function commandLine(typed: string[]): any {
  const command = ['run', '-q', 'cap', 'trade', ...typed, '--json', '--data', 'made-up-league']
  try {
    return JSON.parse(execFileSync('uv', command, { cwd: ROOT, encoding: 'utf8' }))
  } catch (stopped: any) {
    return JSON.parse(stopped.stdout) // it ends with an error when a trade isn't legal
  }
}

export const box = (page: Page) => page.getByRole('textbox')
export const turns = (page: Page) => page.getByTestId('turn')

export async function open(page: Page) {
  await page.goto('/')
  await expect(page.getByTestId('example')).not.toBeEmpty()
}

export async function ask(page: Page, question: string) {
  const before = await turns(page).count()
  await box(page).fill(question)
  await box(page).press('Enter')
  await expect(turns(page)).toHaveCount(before + 1)
  await expect(page.getByTestId('working')).toHaveCount(0)
}

/** Answers the page's questions with these parts instead of the server's. */
export async function serverSays(page: Page, ...parts: object[]) {
  const body = [...parts.map((part) => JSON.stringify(part)), '[DONE]'].map((one) => `data: ${one}\n\n`).join('')
  await page.route('/api/ask', (route) =>
    route.fulfill({ body, contentType: 'text/event-stream', headers: { 'x-vercel-ai-ui-message-stream': 'v1' } }),
  )
}

/** The real answer to a question, to change before the page sees it. */
export async function realAnswer(page: Page, message: string): Promise<any> {
  const said = await page.request.post('/api/ask', { data: { message } })
  const line = (await said.text()).split('\n\n').find((one) => one.includes('"data-answer"'))!
  return JSON.parse(line.slice('data: '.length)).data
}
