import { type FormEvent, type KeyboardEvent, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { dayInWords } from '@/lib/answer'
import type { Examples } from '@/lib/examples'
import { useScreen } from '@/lib/motion'
import { AskButton } from './ask-button'

const TYPED = 35 // milliseconds a letter
const STAYS = 5200
const DELETED = 15
const BETWEEN = 250

/** An example question that types and deletes itself. Once stopped, or with animations off, it just stands there. */
function useTyped(examples: Examples | null, stopped: boolean): [shown: string, whole: string] {
  const still = useScreen('still')
  const [whole, setWhole] = useState('')
  const [length, setLength] = useState(0)
  const [deleting, setDeleting] = useState(false)
  useEffect(() => {
    if (examples && !whole) setWhole(examples.next())
  }, [examples, whole])
  useEffect(() => {
    if (!examples || !whole || still || stopped) return
    const full = length === whole.length
    const wait = deleting ? (length ? DELETED : BETWEEN) : full ? STAYS : TYPED
    const timer = setTimeout(() => {
      if (!deleting) return full ? setDeleting(true) : setLength(length + 1)
      if (length) return setLength(length - 1)
      setDeleting(false)
      setWhole(examples.next())
    }, wait)
    return () => clearTimeout(timer)
  }, [examples, whole, length, deleting, still, stopped])
  return [still || stopped ? whole : whole.slice(0, length), whole]
}

type Props = { examples: Examples | null; dataDay: string | null; longest: number; onAsk: (question: string) => void }

export function Opening({ examples, dataDay, longest, onAsk }: Props) {
  const [typed, setTyped] = useState('')
  const [stopped, setStopped] = useState(false)
  const [focused, setFocused] = useState(false)
  const [shown, whole] = useTyped(examples, stopped)
  const field = useRef<HTMLTextAreaElement>(null)

  useLayoutEffect(() => {
    const { current } = field
    if (!current) return
    current.style.height = 'auto'
    current.style.height = `${current.scrollHeight}px`
  }, [typed])

  const submit = (event: FormEvent) => {
    event.preventDefault()
    onAsk(typed.trim() || whole) // with nothing typed it asks the example that is there
  }
  const enter = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    event.currentTarget.form?.requestSubmit()
  }
  const size = typed.length > 60 || (!typed && whole.length > 60) ? 'text-question-long' : 'text-question'
  return (
    <form className="fixed inset-0" onSubmit={submit} onPointerDown={() => setStopped(true)} data-testid="opening">
      <div className="absolute top-1/2 left-1/2 size-(--court) -translate-1/2 rounded-full border border-hairline" aria-hidden="true" />
      <div
        className={`absolute inset-x-0 top-1/2 h-px transition-colors duration-200 ${focused ? 'bg-chalk' : 'bg-strong'}`}
        aria-hidden="true"
      />
      <div
        className={`absolute bottom-[calc(50%+14px)] left-1/2 w-[min(520px,calc(var(--court)*0.88))] -translate-x-1/2 text-center leading-tight tracking-[-0.01em] ${size}`}
      >
        {!typed && (
          <p className="pointer-events-none absolute inset-x-0 bottom-0 text-balance text-note" aria-hidden="true" data-testid="example">
            {shown}
            {!focused && <span className="caret ml-0.5 inline-block h-[1.15em] w-[1.5px] bg-chalk align-[-0.2em]" />}
          </p>
        )}
        <textarea
          ref={field}
          rows={1}
          value={typed}
          maxLength={longest}
          aria-label="Ask about a trade"
          className="block max-h-[calc(var(--court)*0.36)] w-full resize-none bg-transparent text-center caret-chalk outline-none [scrollbar-width:none]"
          onChange={(event) => setTyped(event.target.value)}
          onFocus={() => {
            setFocused(true)
            setStopped(true)
          }}
          onBlur={() => setFocused(false)}
          onKeyDown={enter}
        />
      </div>
      <div className="absolute top-[calc(50%+20px)] left-1/2 -translate-x-1/2">
        <AskButton size={38} outlined />
      </div>
      {dataDay && (
        <p className="absolute inset-x-0 bottom-[22px] text-center text-[13px] text-note [@media(max-height:480px)]:hidden">
          Data from {dayInWords(dataDay)}
        </p>
      )}
    </form>
  )
}
