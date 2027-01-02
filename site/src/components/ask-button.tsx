import { useState } from 'react'
import { DotsBall } from './dots-ball'

/** The see-through ball with the word Ask. Its dots fly into three rings on hover, or for a moment on a tap. */
export function AskButton({ size, outlined = false }: { size: number; outlined?: boolean }) {
  const [rings, setRings] = useState(false)
  const tapped = () => {
    setRings(true)
    setTimeout(() => setRings(false), 900)
  }
  return (
    <button
      type="submit"
      className={`inline-flex items-center gap-2 rounded-full border bg-court text-sm font-medium transition-[border-color,scale] duration-150 active:scale-97 ${
        outlined
          ? 'h-[50px] border-strong pr-4 pl-1.5 hover:border-chalk'
          : 'h-11 shrink-0 border-transparent pr-3 pl-1'
      }`}
      onPointerEnter={(event) => event.pointerType !== 'touch' && setRings(true)}
      onPointerLeave={(event) => event.pointerType !== 'touch' && setRings(false)}
      onClick={tapped}
    >
      <DotsBall size={size} rings={rings} />
      Ask
    </button>
  )
}
