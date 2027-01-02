import { cn } from 'cn'
import type { ComponentProps } from 'react'

// From shadcn/ui
function Textarea({ className, ...props }: ComponentProps<'textarea'>) {
  return (
    <textarea
      data-slot="textarea"
      className={cn('block w-full resize-none bg-transparent outline-none placeholder:text-note', className)}
      {...props}
    />
  )
}

export { Textarea }
