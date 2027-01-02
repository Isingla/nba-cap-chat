import type { ReactNode } from 'react'
import { dayInWords, type Shown, type Trade } from '@/lib/answer'
import { teamColors } from '@/lib/colors'
import { VerdictBall } from './verdict-ball'

export function Answer({ shown }: { shown: Shown }) {
  if (shown.kind === 'line') return <Line>{shown.text}</Line>
  return <TradeAnswer trade={shown} />
}

export function Line({ children }: { children: ReactNode }) {
  return (
    <p className="arrive mx-auto mt-4 max-w-[560px] text-center text-xl leading-7 font-medium tracking-[-0.02em] text-balance text-chalk phone:text-lg phone:leading-[25px]" data-testid="line">
      {children}
    </p>
  )
}

function TradeAnswer({ trade }: { trade: Trade }) {
  const { verdict, sides, day, dataDay, onlyIf, madeUp, rule } = trade
  const colors = teamColors(sides[0].id, sides[1].id)
  return (
    <div data-testid="trade" data-verdict={verdict}>
      <VerdictBall verdict={verdict} colors={colors} />
      <div className="arrive-rest mx-auto mt-1 max-w-[560px] text-center">
        {onlyIf.map((one) => (
          <p key={one} className="mb-1 text-balance" data-testid="only-if">
            Only if {amounts(one)}
          </p>
        ))}
        <p className="mb-3 text-xs text-balance text-note">
          If made {dayInWords(day, { short: true, year: true })} <span aria-hidden="true">·</span> Data from{' '}
          {dayInWords(dataDay, { short: true })}
          {madeUp && ' · Made-up\u00a0teams'}
        </p>
        <ul className="mb-1.5 space-y-1">
          {sides.map((side, i) => (
            <li key={side.id} className="text-balance">
              <span className="whitespace-nowrap text-note">
                <span
                  className="mr-2 inline-block size-[7px] rounded-full align-[0.1em]"
                  style={{ background: colors[i] }}
                  aria-hidden="true"
                />
                {side.name} send
              </span>{' '}
              <span className="inline-block">{amounts(side.sends.join(' and ') || 'nothing')}</span>
            </li>
          ))}
        </ul>
        {rule && (
          <a
            href={rule.link}
            target="_blank"
            rel="noreferrer"
            className="inline-flex min-h-11 items-center text-[13px] text-soft underline decoration-strong underline-offset-4 transition-colors duration-150 hover:text-chalk hover:decoration-chalk"
          >
            {rule.name}
          </a>
        )}
      </div>
    </div>
  )
}

/** Dollar amounts always wear the number font, also inside a sentence. */
function amounts(text: string): ReactNode[] {
  const whole = text.replace(/\btop-(?=\d)/g, 'top\u2011') // "top-4" stays on one line
  return whole.split(/(\$[\d,]+)/).map((part, i) => (i % 2 ? <span key={i} className="amount">{part}</span> : part))
}
