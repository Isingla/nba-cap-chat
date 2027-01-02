import { expect, type Page, test } from '@playwright/test'
import { ask, box, fromRepo, open, realAnswer, serverSays, TRADES, turns } from './helpers'

const LEGAL = TRADES.find((one) => one.verdict === 'legal')!
const BROKEN = TRADES.find((one) => one.verdict === 'not legal')!
const example = (page: Page) => page.getByTestId('example')
const moving = { contextOptions: { reducedMotion: 'no-preference' } } as const

// Nothing may go wrong quietly: no error in the console, and nothing the page's safety rules refuse
let wrong: string[] = []
let expected: RegExp | null = null
test.beforeEach(({ page }) => {
  wrong = []
  expected = null
  page.on('console', (said) => said.type() === 'error' && wrong.push(said.text()))
  page.on('pageerror', (error) => wrong.push(String(error)))
})
test.afterEach(() => expect(wrong.filter((one) => !expected?.test(one))).toEqual([]))

test.describe('the opening screen', () => {
  test('has the question on the half-court line, and nothing in the way', async ({ page }) => {
    await open(page)
    const { height, width } = page.viewportSize()!
    const field = (await box(page).boundingBox())!
    expect(Math.abs(height / 2 - field.y - field.height - 14)).toBeLessThan(2)
    expect(Math.abs(width / 2 - field.x - field.width / 2)).toBeLessThan(1)
    await expect(page.getByRole('img', { name: 'AskGM' })).toBeVisible()
    await expect(page.getByText('Data from December 26 · Made-up teams')).toBeVisible()
    await expect(page.getByRole('button')).toHaveCount(1)
  })

  test('asks the example that is there when nothing is typed', async ({ page }) => {
    await open(page)
    const question = (await example(page).innerText()).trim()
    await page.getByRole('button', { name: 'Ask' }).click()
    await expect(turns(page).getByRole('heading', { level: 2 }).first()).toHaveText(question)
    await expect(turns(page).getByTestId('trade')).toBeVisible()
  })

  test('shows every example once before one comes back, also after a reload', async ({ page }) => {
    const { examples } = await (await page.request.get('/api/start')).json()
    await page.addInitScript(() => localStorage.setItem('opened', String(Number(localStorage.getItem('opened') ?? 0) + 1)))
    const seen: string[] = []
    for (let i = 0; i < examples.length; i++) {
      await open(page)
      seen.push((await example(page).innerText()).trim())
    }
    expect([...seen].sort()).toEqual([...examples].sort())
    await open(page)
    expect((await example(page).innerText()).trim()).not.toBe(seen.at(-1))
  })

  test('works when the examples do not load', async ({ page }) => {
    expected = /500/
    await page.route('/api/start', (route) => route.fulfill({ status: 500, body: 'no' }))
    await page.goto('/')
    await ask(page, LEGAL.asks)
    await expect(turns(page).getByTestId('trade')).toBeVisible()
  })
})

test.describe('with animations on', () => {
  test.use(moving)

  test('an example types itself, deletes itself and makes room for the next', async ({ page }) => {
    await page.clock.install()
    const { examples } = await (await page.request.get('/api/start')).json()
    await page.goto('/')
    const texts = new Set<string>()
    for (let i = 0; i < 400; i++) {
      await page.clock.runFor(50)
      texts.add((await example(page).innerText()).trim())
    }
    const whole = [...texts].filter((one) => examples.includes(one))
    expect(whole.length).toBeGreaterThan(1) // two different ones in 20 seconds
    expect([...texts].filter((one) => one && !examples.includes(one)).length).toBeGreaterThan(10) // letter by letter
  })

  test('a click stops it, with the whole question there', async ({ page }) => {
    const { examples } = await (await page.request.get('/api/start')).json()
    await page.goto('/')
    await expect(example(page)).not.toBeEmpty()
    await page.mouse.click(30, 300)
    const stopped = (await example(page).innerText()).trim()
    expect(examples).toContain(stopped)
    await page.waitForTimeout(400)
    expect((await example(page).innerText()).trim()).toBe(stopped)
  })

  test('the answer arrives, and then nothing moves', async ({ page }) => {
    await page.goto('/')
    await ask(page, BROKEN.asks)
    await page.waitForTimeout(5600)
    expect(await page.evaluate(() => document.getAnimations().filter((one) => one.playState === 'running').length)).toBe(0)
    const ball = turns(page).locator('canvas')
    const [one, other] = [await ball.screenshot(), (await page.waitForTimeout(300), await ball.screenshot())]
    expect(one.equals(other)).toBe(true)
    const askBall = page.locator('form canvas')
    const [before, after] = [await askBall.screenshot(), (await page.waitForTimeout(300), await askBall.screenshot())]
    expect(before.equals(after)).toBe(true)
  })
})

test('with animations off nothing moves, not even the working line', async ({ page }) => {
  await open(page)
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0)
  await ask(page, LEGAL.asks)
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0)
})

test('while it works, one line says the step the server is at', async ({ page }) => {
  // A server that stops halfway, so the page can be looked at
  await page.addInitScript(() => {
    const real = window.fetch
    window.fetch = async (...asked) => {
      if (!String(asked[0]).includes('/api/ask')) return real(...asked)
      const body = new ReadableStream({
        start(control) {
          const say = (part: object) => control.enqueue(new TextEncoder().encode(`data: ${JSON.stringify(part)}\n\n`))
          say({ type: 'start' })
          say({ type: 'data-step', data: 'Checking the trade', transient: true })
        },
      })
      return new Response(body, { headers: { 'Content-Type': 'text/event-stream', 'x-vercel-ai-ui-message-stream': 'v1' } })
    }
  })
  await open(page)
  await box(page).fill(LEGAL.asks)
  await box(page).press('Enter')
  await expect(page.getByTestId('working')).toHaveText('Checking the trade')
  await expect(page.getByTestId('trade')).toHaveCount(0)
  await box(page).fill('another one')
  await box(page).press('Enter')
  await expect(turns(page)).toHaveCount(1) // one at a time, and what was typed isn't lost
  await expect(box(page)).toHaveValue('another one')
})

test('answers stack above the ask box, with the newest in view', async ({ page }) => {
  await open(page)
  for (const { asks } of [LEGAL, BROKEN, LEGAL]) await ask(page, asks)
  await expect(turns(page).getByTestId('trade')).toHaveCount(3)
  const bar = (await page.locator('form').boundingBox())!
  expect(Math.round(bar.y + bar.height)).toBe(page.viewportSize()!.height)
  const newest = turns(page).last()
  const question = (await newest.getByRole('heading', { level: 2 }).first().boundingBox())!
  const logo = (await page.getByRole('banner').boundingBox())!
  expect(question.y).toBeGreaterThanOrEqual(logo.y + logo.height)
  const link = (await newest.getByRole('link').boundingBox())!
  expect(link.y + link.height).toBeLessThanOrEqual(bar.y)
  await expect(turns(page).first().getByTestId('trade')).not.toBeInViewport()
})

test('a chevron shows when an answer goes on below', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 420 })
  await open(page)
  await ask(page, LEGAL.asks)
  const more = page.getByRole('button', { name: 'More below' })
  await expect(more).toHaveAttribute('data-active', 'true')
  await more.click()
  await expect(turns(page).getByRole('link')).toBeInViewport({ ratio: 1 })
  await expect(more).toHaveAttribute('data-active', 'false')
})

test('works with only a keyboard', async ({ page }) => {
  await open(page)
  await page.keyboard.press('Tab')
  await expect(box(page)).toBeFocused()
  await page.keyboard.type(LEGAL.asks)
  await page.keyboard.press('Enter')
  await expect(turns(page).getByTestId('trade')).toBeVisible()
  await turns(page).getByRole('link').focus() // then the ask box, with nothing hidden in between
  await page.keyboard.press('Tab')
  await expect(box(page)).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'Ask' })).toBeFocused()
})

test('a trade that only works on a condition says so', async ({ page }) => {
  await open(page)
  await ask(page, 'Can the Herons trade Hollis Quarterman to the Foxes for Nestor Eventide?')
  await expect(turns(page).getByTestId('trade')).toHaveAttribute('data-verdict', 'legal')
  await expect(turns(page).getByTestId('only-if')).toHaveText('Only if Nestor Eventide agrees to it')

  const answer = await realAnswer(page, LEGAL.asks)
  const him = { name: 'Abe Long', player: '9001' }
  const option = { ...him, rule: 'T10', option: 'player option', season: '2027-28', within_hours: 48 }
  const bonus = { ...him, what: 'gives up some of his trade bonus', rule: 'T9', by_promise: false }
  answer.answers[0].answer.moves[0].conditions = [
    { ...him, what: 'agrees to it', rule: 'T14' },
    { ...him, name: 'Ed Short', what: 'agrees to it', rule: 'T14' },
    { ...option, what: 'picks up' },
    { ...option, what: 'turns down' },
    { ...bonus, amount: 1234567, whole: false, or_shared_with: ['Ed Short'] },
    { ...bonus, amount: 2, whole: true, or_shared_with: [], by_promise: true },
    { what: 'first waives players it isn\'t trading', rule: 'T15', team: 'HCG', name: 'Gulls', players: 2, two_way: 1 },
  ]
  await serverSays(page, { type: 'start' }, { type: 'data-answer', data: answer }, { type: 'finish' })
  await ask(page, LEGAL.asks)
  await expect(turns(page).last().getByTestId('only-if')).toHaveText([
    'Only if Abe Long and Ed Short agree to it',
    'Only if Abe Long agrees to pick up his 2027-28 player option, and the trade follows within 48 hours',
    'Only if Abe Long agrees to turn down his 2027-28 player option, and the trade follows within 48 hours',
    'Only if Abe Long gives up at least $1,234,567 of his trade bonus, or shares that with Ed Short',
    'Only if Abe Long gives up his whole trade bonus, needed only by our reading that promised cash locks a team',
    "Only if the Gulls first waive 2 players and a two-way player they aren't trading",
  ])
})

for (const width of [899, 900, 901]) {
  test(`there is one logo at ${width}px wide`, async ({ page }) => {
    await page.setViewportSize({ width, height: 740 })
    await open(page)
    await ask(page, LEGAL.asks)
    await expect(page.getByRole('img', { name: 'AskGM' })).toHaveCount(1)
  })
}

test.describe('what the page cannot draw is one plain line', () => {
  const plainLine = async (page: Page, text: string | RegExp) => {
    await expect(turns(page).getByTestId('line')).toHaveText(text)
    await expect(turns(page).getByTestId('trade')).toHaveCount(0)
    await expect(turns(page).locator('canvas')).toHaveCount(0)
    await expect(turns(page).getByRole('link')).toHaveCount(0)
  }

  test('an answer with a field missing or of another kind, or a new verdict', async ({ page }) => {
    const spoil: ((move: any, all: any) => void)[] = [
      (move) => delete move.verdict,
      (move) => (move.verdict = 'maybe'),
      (move) => (move.teams[0].team.name = null),
      (move) => (move.day = 20270115),
      (_, all) => delete all.answers[0].answer.data.as_of,
      (_, all) => (all.answers = 'none'),
    ]
    for (const change of spoil) {
      await page.unrouteAll()
      const answer = await realAnswer(page, LEGAL.asks)
      change(answer.answers[0].answer.moves[0], answer)
      await serverSays(page, { type: 'start' }, { type: 'data-answer', data: answer }, { type: 'finish' })
      await open(page)
      await ask(page, LEGAL.asks)
      await plainLine(page, "We got an answer that this page can't show.")
    }
  })

  test('a link that is not a web address is never followed', async ({ page }) => {
    const answer = await realAnswer(page, LEGAL.asks)
    for (const rule of Object.values<any>(answer.answers[0].answer.rules)) rule.link = 'javascript:alert(1)'
    await serverSays(page, { type: 'start' }, { type: 'data-answer', data: answer }, { type: 'finish' })
    await open(page)
    await ask(page, LEGAL.asks)
    await expect(turns(page).locator('a[href]')).toHaveCount(0)
    await expect(turns(page).getByTestId('trade')).toBeVisible()
  })

  test('a question it cannot read', async ({ page }) => {
    await open(page)
    await ask(page, 'Who won the 2016 Finals?')
    await plainLine(page, "We couldn't read that. Try a trade between two teams.")
  })

  test('a player who is not there', async ({ page }) => {
    await open(page)
    await ask(page, 'Can the Gulls trade Jasper Nobody to the Goats for Abner Whitlock?')
    await plainLine(page, 'We couldn\'t find “Jasper Nobody”.')
  })

  test('a player on another team, or a day too far ahead', async ({ page }) => {
    await open(page)
    await ask(page, 'Can the Gulls trade Abner Whitlock to the Goats for Jasper Fairweather?')
    await plainLine(page, '“Abner Whitlock” is not on the Gulls.')
    await page.reload()
    await ask(page, 'Can the Gulls trade Jasper Fairweather to the Goats for Abner Whitlock on January 15, 2035?')
    await plainLine(page, /^We can only check days up to June 30, 2027\. /)
  })

  test('a server that fails, stops halfway or is gone', async ({ page }) => {
    expected = /500|Failed to load|ERR_FAILED/
    const failed = "We couldn't work this out. Try again."
    await open(page)
    await serverSays(page, { type: 'start' }, { type: 'error', errorText: "We couldn't work this out" })
    await ask(page, LEGAL.asks)
    await plainLine(page, failed)
    await page.unrouteAll()
    await page.route('/api/ask', (route) => route.fulfill({ status: 500, body: '<b>no</b>' }))
    await ask(page, LEGAL.asks)
    await page.unrouteAll()
    await page.route('/api/ask', (route) => route.abort())
    await ask(page, LEGAL.asks)
    await expect(turns(page).getByTestId('line')).toHaveText([failed, failed, failed])
    await page.unrouteAll() // and it still works after that
    await ask(page, LEGAL.asks)
    await expect(turns(page).getByTestId('trade')).toHaveCount(1)
  })
})

test('what someone types is only ever text', async ({ page }) => {
  await open(page)
  const typed = '<img src=x onerror="document.title=1"><b>bold</b>'
  await ask(page, typed)
  await expect(turns(page).getByRole('heading', { level: 2 })).toHaveText(typed)
  await expect(turns(page).locator('img, b')).toHaveCount(0)
  await expect(page).toHaveTitle('AskGM')
})

for (const width of [320, 393, 1280]) {
  test(`nothing is cut off or under 44px to tap at ${width}px wide`, async ({ page }) => {
    await page.setViewportSize({ width, height: 740 })
    await open(page)
    const long = TRADES.find((one) => one.verdict === 'we say not legal')!
    for (const question of [long.asks, 'W'.repeat(500)]) {
      await ask(page, question)
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    }
    for (const one of await page.locator('a, button, input').all()) {
      const at = (await one.boundingBox())!
      expect(at.height).toBeGreaterThanOrEqual(44)
      expect(at.x).toBeGreaterThanOrEqual(0)
      expect(at.x + at.width).toBeLessThanOrEqual(width)
    }
  })
}

test('the logo is the one in brand/', async ({ page }) => {
  const paths = (svg: string) => [...svg.matchAll(/\sd="([^"]+)"/g)].map((one) => one[1]!).filter((one) => !/^M-10/.test(one))
  await open(page)
  const inPage = await page.getByRole('img', { name: 'AskGM' }).evaluate((one) => one.outerHTML)
  expect(paths(inPage).sort()).toEqual(paths(fromRepo('brand/logo-small.svg')).sort())
  expect(fromRepo('site/public/browser-tab.svg')).toBe(fromRepo('brand/browser-tab.svg'))
})
