import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { DotsBall } from './dots-ball'

/** The see-through ball with the word Ask. Its dots fly into three rings on hover, or for a moment on a tap. */
export function AskButton({ size, outlined = false }: { size: number; outlined?: boolean }) {
  const [rings, setRings] = useState(false)
  const tapped = () => {
    setRings(true)
    setTimeout(() => setRings(false), 900)
  }
  return (
    <Button
      type="submit"
      variant={outlined ? 'outline' : 'ghost'}
      size={outlined ? 'lg' : 'default'}
      onPointerEnter={(event) => event.pointerType !== 'touch' && setRings(true)}
      onPointerLeave={(event) => event.pointerType !== 'touch' && setRings(false)}
      onClick={tapped}
    >
      <DotsBall size={size} rings={rings} rests={!outlined} />
      Ask
    </Button>
  )
}
