import { useChat } from '@ai-sdk/react'
import { DefaultChatTransport, type UIMessage } from 'ai'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { Answer } from '@/components/answer'
import { AskButton } from '@/components/ask-button'
import { DotsBall } from '@/components/dots-ball'
import { Logo } from '@/components/logo'
import { Opening } from '@/components/opening'
import { FAILED, type Shown, show } from '@/lib/answer'
import { Examples } from '@/lib/examples'
import { useScreen } from '@/lib/motion'

type Message = UIMessage<never, { step: string; answer: unknown }>
type Start = { examples: Examples | null; dataDay: string | null; longest: number }

const textOf = (message?: Message) => message?.parts.find((part) => part.type === 'text')?.text ?? ''
// Only the newest message goes to the server. It keeps nothing between two questions yet (#253)
const transport = new DefaultChatTransport<Message>({
  api: '/api/ask',
  prepareSendMessagesRequest: ({ messages }) => ({ body: { message: textOf(messages.at(-1)) } }),
})

function useStart(): Start {
  const [start, setStart] = useState<Start>({ examples: null, dataDay: null, longest: 500 })
  useEffect(() => {
    fetch('/api/start')
      .then((answer) => answer.json())
      .then(({ examples, data, most_letters }) => {
        setStart({ examples: new Examples(examples), dataDay: data.as_of, longest: most_letters })
      })
      .catch(() => {}) // the page works without examples
  }, [])
  return start
}

export function App() {
  const { examples, dataDay, longest } = useStart()
  const [step, setStep] = useState('')
  const { messages, sendMessage, status } = useChat<Message>({
    transport,
    onData: (part) => {
      if (part.type === 'data-step') setStep(part.data)
    },
  })
  const working = status === 'submitted' || status === 'streaming'
  const ask = (question: string) => {
    if (!question || working) return false
    setStep('')
    void sendMessage({ text: question })
    return true
  }

  const turns = messages.flatMap((message, i) =>
    message.role === 'user' ? [{ id: message.id, question: textOf(message), answer: answerIn(messages[i + 1]) }] : [],
  )
  const asked = turns.length > 0
  const latest = turns.at(-1)
  return (
    <>
      {!asked && <Opening examples={examples} dataDay={dataDay} longest={longest} onAsk={ask} />}
      <header
        className={`pointer-events-none fixed inset-x-0 top-0 z-10 flex h-16 items-center justify-center max-[900px]:h-[60px] ${asked ? 'bg-court' : ''}`}
      >
        <Logo className={asked ? 'max-[900px]:hidden' : ''} />
        {asked && <Logo iconOnly className="min-[901px]:hidden" />}
      </header>
      <main className="pt-16 max-[900px]:pt-[60px]">
        <h1 className="sr-only">AskGM</h1>
        {turns.map((turn) => (
          <Turn key={turn.id} {...turn} last={turn === latest} step={turn === latest && working ? step : null} />
        ))}
      </main>
      <p role="status" className="sr-only">
        {latest && (working ? step : said(latest.answer))}
      </p>
      {asked && <AskBox longest={longest} onAsk={ask} />}
    </>
  )
}

/** The answer in a message, or a plain line if there is none because something went wrong. */
function answerIn(message?: Message): Shown {
  const part = message?.role === 'assistant' ? message.parts.find((one) => one.type === 'data-answer') : undefined
  return part ? show(part.data) : { kind: 'line', text: FAILED }
}

function said(answer: Shown): string {
  return answer.kind === 'line' ? answer.text : answer.verdict
}

type TurnProps = { question: string; answer: Shown; last: boolean; step: string | null }

function Turn({ question, answer, last, step }: TurnProps) {
  const section = useRef<HTMLElement>(null)
  const still = useScreen('still')
  useEffect(() => {
    section.current?.scrollIntoView({ behavior: still ? 'auto' : 'smooth' })
  }, [])
  return (
    <section
      ref={section}
      className={`scroll-mt-16 px-5 pt-2 pb-28 max-[900px]:scroll-mt-[60px] ${last ? 'min-h-[calc(100dvh-64px)]' : ''}`}
      data-testid="turn"
    >
      <h2 className="mx-auto mb-3 max-w-[560px] text-center text-[13px] leading-[19px] text-balance wrap-anywhere text-quiet">{question}</h2>
      {step === null ? <Answer shown={answer} /> : <Working step={step} />}
    </section>
  )
}

function Working({ step }: { step: string }) {
  return (
    <div className="flex h-[212px] flex-col items-center justify-center gap-5 text-note max-[900px]:h-[132px]" data-testid="working">
      <DotsBall size={34} rings />
      <p className="h-5">{step}</p>
    </div>
  )
}

function AskBox({ longest, onAsk }: { longest: number; onAsk: (question: string) => boolean }) {
  const [typed, setTyped] = useState('')
  const field = useRef<HTMLInputElement>(null)
  const hover = useScreen('hover')
  useEffect(() => {
    if (hover) field.current?.focus({ preventScroll: true }) // on a phone the keyboard would hide the answer
  }, [])
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!onAsk(typed.trim())) return
    setTyped('')
    if (!hover) field.current?.blur()
  }
  return (
    <form className="arrive fixed inset-x-0 bottom-0 z-10 bg-court px-5 pt-2 pb-[22px] max-[900px]:pb-3.5" onSubmit={submit}>
      <div className="mx-auto flex max-w-[720px] items-center rounded-[30px] border border-strong py-1.5 pr-2 pl-[22px] transition-colors duration-200 focus-within:border-quiet">
        <input
          ref={field}
          value={typed}
          maxLength={longest}
          placeholder="Ask another"
          aria-label="Ask another question"
          className="h-11 min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-note"
          onChange={(event) => setTyped(event.target.value)}
        />
        <AskButton size={32} />
      </div>
    </form>
  )
}
