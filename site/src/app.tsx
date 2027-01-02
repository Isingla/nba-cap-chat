import { useChat } from '@ai-sdk/react'
import { DefaultChatTransport, type UIMessage } from 'ai'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { Answer } from '@/components/answer'
import { AskButton } from '@/components/ask-button'
import { DotsBall } from '@/components/dots-ball'
import { Logo } from '@/components/logo'
import { Court, Opening } from '@/components/opening'
import { InputGroup, InputGroupInput } from '@/components/ui/input-group'
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from '@/components/ui/message-scroller'
import { FAILED, type Shown, show } from '@/lib/answer'
import { Examples } from '@/lib/examples'
import { useScreen } from '@/lib/motion'

type Message = UIMessage<never, { step: string; answer: unknown }>
type Start = { examples: Examples | null; dataDay: string | null; madeUp: boolean; longest: number }

const textOf = (message?: Message) => message?.parts.find((part) => part.type === 'text')?.text ?? ''
// Only the newest message goes to the server. It keeps nothing between two questions yet (#253)
const transport = new DefaultChatTransport<Message>({
  api: '/api/ask',
  prepareSendMessagesRequest: ({ messages }) => ({ body: { message: textOf(messages.at(-1)) } }),
})

function useStart(): Start {
  const [start, setStart] = useState<Start>({ examples: null, dataDay: null, madeUp: false, longest: 500 })
  useEffect(() => {
    fetch('/api/start')
      .then((answer) => answer.json())
      .then(({ examples, data, most_letters }) => {
        setStart({ examples: new Examples(examples), dataDay: data.as_of, madeUp: data.made_up, longest: most_letters })
      })
      .catch(() => {}) // the page works without examples
  }, [])
  return start
}

export function App() {
  const { examples, dataDay, madeUp, longest } = useStart()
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
  const latest = turns.at(-1)
  const still = useScreen('still')
  if (!latest) {
    return (
      <>
        <Opening examples={examples} dataDay={dataDay} madeUp={madeUp} longest={longest} onAsk={ask} />
        <header className="pointer-events-none fixed inset-x-0 top-0 z-10 flex h-16 items-center justify-center phone:h-[60px]">
          <Logo />
        </header>
      </>
    )
  }
  return (
    <div className="flex h-dvh flex-col">
      <div className="leave pointer-events-none fixed inset-0">
        <Court />
      </div>
      <header className="flex h-16 shrink-0 items-center justify-center phone:h-[60px]">
        <Logo className="phone:hidden" />
        <Logo iconOnly className="hidden phone:block" />
      </header>
      <MessageScrollerProvider scrollPreviousItemPeek={0} scrollMargin={0}>
        <MessageScroller>
          <MessageScrollerViewport aria-label="Questions and answers">
            <MessageScrollerContent role="presentation">
              {turns.map((turn) => (
                <MessageScrollerItem key={turn.id} messageId={turn.id} scrollAnchor className="px-5 pt-2 pb-12" data-testid="turn">
                  <Turn {...turn} step={turn === latest && working ? step : null} />
                </MessageScrollerItem>
              ))}
            </MessageScrollerContent>
          </MessageScrollerViewport>
          <MessageScrollerButton behavior={still ? 'auto' : 'smooth'} />
        </MessageScroller>
      </MessageScrollerProvider>
      <p role="status" className="sr-only">
        {working ? step : said(latest.answer)}
      </p>
      <AskBox longest={longest} onAsk={ask} />
    </div>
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

function Turn({ question, answer, step }: { question: string; answer: Shown; step: string | null }) {
  return (
    <section>
      <h2 className="mx-auto mb-3 max-w-[560px] text-center text-[13px] leading-[19px] text-balance wrap-anywhere text-quiet">{question}</h2>
      {step === null ? <Answer shown={answer} /> : <Working step={step} />}
    </section>
  )
}

function Working({ step }: { step: string }) {
  return (
    <div className="flex h-[212px] flex-col items-center justify-center gap-5 text-note phone:h-[132px]" data-testid="working">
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
    <form className="arrive relative shrink-0 bg-court px-5 pt-2 pb-[22px] phone:pb-3.5" onSubmit={submit}>
      <InputGroup className="mx-auto max-w-[720px]">
        <InputGroupInput
          ref={field}
          value={typed}
          maxLength={longest}
          placeholder="Ask another"
          aria-label="Ask another question"
          onChange={(event) => setTyped(event.target.value)}
        />
        <AskButton size={32} />
      </InputGroup>
    </form>
  )
}
