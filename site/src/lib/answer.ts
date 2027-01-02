// What the page shows for an answer. Every fact comes from the engine, by the fields in answer-shapes/. Nothing here
// decides if a trade is allowed.
import { canRead } from './shapes'

export const VERDICTS = [
  'legal',
  'likely legal',
  'we say legal',
  "can't tell",
  'we say not legal',
  'likely not legal',
  'not legal',
] as const
export type Verdict = (typeof VERDICTS)[number]

export type Side = { id: string; name: string; sends: string[] }
export type Trade = {
  kind: 'trade'
  verdict: Verdict
  sides: [Side, Side]
  day: string
  dataDay: string
  onlyIf: string[] // what has to happen for it to be legal
  madeUp: boolean
  rule: { name: string; link: string } | null
}
/** Everything that isn't a trade we can draw is one plain line. */
export type Shown = Trade | { kind: 'line'; text: string }

const UNREADABLE = "We got an answer that this page can't show."
export const FAILED = "We couldn't work this out. Try again."
const NOT_HERE = "We can't show that yet. Try a trade between two teams."
const LINES: Record<string, string> = {
  'not in this version yet': "We don't check that yet.",
  "we don't do this": "That's not something we do.",
  'off topic': 'We only answer questions about NBA teams, trades and signings.',
  trick: 'We only answer questions about NBA teams, trades and signings.',
}

const line = (text: string): Shown => ({ kind: 'line', text })

export function show(answers: unknown): Shown {
  try {
    return canRead(answers) ? read(answers) : line(UNREADABLE)
  } catch {
    return line(UNREADABLE)
  }
}

// The shapes were checked above, so the fields named here are there
function read(answers: any): Shown {
  const [one] = answers.answers
  if (answers.answers.length !== 1) return line(NOT_HERE)
  if (one.result === 'question') return line(question(one.questions[0]))
  if (one.result !== 'answered') return line(LINES[one.result] ?? UNREADABLE)
  const { moves, rules, data } = one.answer
  const [move] = moves
  if (moves.length !== 1 || move.kind !== 'trade') return line(NOT_HERE)
  if (!move.teams.length) return line("We don't have the cap figures for that season.")
  if (move.teams.length !== 2) return line(NOT_HERE)
  const [left, right] = lowerPayrollFirst(move.teams)
  const rule = rules[ruleFor(move) ?? '']
  return {
    kind: 'trade',
    verdict: move.verdict,
    sides: [side(left), side(right)],
    day: move.day,
    dataDay: data.as_of,
    onlyIf: ['legal', 'likely legal', 'we say legal'].includes(move.verdict) ? conditions(move.conditions) : [],
    madeUp: data.made_up,
    rule: rule?.link.startsWith('https://') ? { name: rule.screen_name, link: rule.link } : null,
  }
}

function question(one: any): string {
  if (!one || one.about === 'form') return "We couldn't read that. Try a trade between two teams."
  const asked = `“${one.asked}”`
  if (one.problem === 'not found') return `We couldn't find ${asked}.`
  if (one.problem === 'fits several') return `${asked} could be ${either(one.options.map((option: any) => option.name))}.`
  if (one.about === 'day') return `${one.problem[0].toUpperCase()}${one.problem.slice(1)}.`
  if (one.problem.startsWith('not on ')) return `${asked} is ${one.problem}.`
  return /^(is|has|can) /.test(one.problem) ? `${asked} ${one.problem}.` : `${asked}: ${one.problem}.`
}

/** What has to happen first, as the command line says it (words.py). */
function conditions(all: any[]): string[] {
  const agree: string[] = all.filter((one) => one.what === 'agrees to it').map((one) => one.name)
  const others = all.filter((one) => one.what !== 'agrees to it').map(condition)
  if (!agree.length) return others
  const names = agree.length > 1 ? `${agree.slice(0, -1).join(', ')} and ${agree.at(-1)} agree` : `${agree[0]} agrees`
  return [`${names} to it`, ...others]
}

function condition(one: any): string {
  const option = (does: string) => `${one.name} agrees to ${does} his ${one.season} ${one.option}, and the trade follows within ${one.within_hours} hours`
  if (one.what === 'picks up') return option('pick up')
  if (one.what === 'turns down') return option('turn down')
  if (one.what === 'gives up some of his trade bonus') {
    const some = one.whole ? 'his whole trade bonus' : `at least $${one.amount.toLocaleString('en-US')} of his trade bonus`
    const shared = one.or_shared_with.length ? `, or shares that with ${either(one.or_shared_with)}` : ''
    const ours = one.by_promise ? ', needed only by our reading that promised cash locks a team' : ''
    return `${one.name} gives up ${some}${shared}${ours}`
  }
  const counts = [
    [one.players, 'player'],
    [one.two_way, 'two-way player'],
  ] as const
  const who = counts.flatMap(([n, kind]) => (n ? [n > 1 ? `${n} ${kind}s` : `a ${kind}`] : []))
  return `the ${one.name} first waive ${who.join(' and ')} they aren't trading`
}

function either(names: string[]): string {
  return names.length < 2 ? (names[0] ?? 'several') : `${names.slice(0, -1).join(', ')} or ${names.at(-1)}`
}

function lowerPayrollFirst(teams: any[]): any[] {
  const payroll = (team: any) => team.after.team_salary.amount ?? team.after.team_salary.at_least
  return [...teams].sort((one, other) => payroll(one) - payroll(other))
}

function side({ team, sends, sends_assets }: any): Side {
  return { id: team.id, name: team.name, sends: [...sends, ...sends_assets].map((one: any) => one.name) }
}

/** The rule behind the verdict: the one it breaks, the one it isn't sure about, or the main one it passed. */
function ruleFor(move: any): string | undefined {
  const checks: any[] = [...move.checks, ...move.teams.flatMap((team: any) => team.checks)]
  const facts: any[] = move.teams.flatMap((team: any) => team.rests_on)
  const unclear: any[] = [...move.unclear, ...move.teams.flatMap((team: any) => team.unclear)]
  const first = (result: string) => ruleOf(checks.find((check) => check.result === result))
  const named = (list: any[]) => list.find((one) => one.rule)?.rule
  const passed = () => {
    const matched = checks.find((check) => check.about === 'salary matching' && check.way.length)
    const other = checks.find((check) => !['salary matching', 'hard cap', 'roster'].includes(check.about))
    return matched?.way[0] ?? ruleOf(other ?? checks.find((check) => check.about === 'roster'))
  }
  switch (move.verdict as Verdict) {
    case 'not legal':
      return first('broken')
    case 'likely not legal':
      return first('likely broken') ?? named(facts)
    case 'we say legal':
    case 'we say not legal':
      return named(move.leans)
    case "can't tell":
      return first('unclear') ?? named(unclear)
    case 'likely legal':
      return named(facts) ?? named(move.conditions) ?? passed()
    case 'legal':
      return passed()
  }
}

function ruleOf(check: any): string | undefined {
  if (check?.about !== 'salary matching') return check?.rule
  const unknown = check.unclear.find((one: any) => one.rule)?.rule
  if (check.result === 'unclear' && unknown) return unknown
  // It was tried by several rules. The one its own fix is about came closest. With nothing to try, it's plain matching
  const waits = (one: any) => one.not_combined && !one.too_much_by && !one.over_that_by && !one.over_next_season_by && !one.too_long
  if (check.combine_wait && check.tried.some(waits)) return check.combine_wait.rule // only the wait is in the way
  const closest = check.tried.find((one: any) => one.too_much_by !== null && one.too_much_by === check.take_back_less)
  return (closest ?? check.tried[0])?.rule ?? unknown ?? 'T2'
}

const MONTHS = 'January February March April May June July August September October November December'.split(' ')

/** 2027-01-15 as "January 15", without the visitor's own time zone changing the day. */
export function dayInWords(day: string, { short = false, year = false } = {}): string {
  const [y, m, d] = day.split('-').map(Number) as [number, number, number]
  const month = MONTHS[m - 1]!
  return `${short ? month.slice(0, 3) : month} ${d}${year ? `, ${y}` : ''}`
}
