import { cn } from 'cn'
import type { ComponentProps } from 'react'

// From shadcn/ui. 16px text, or iPhones zoom in
function Input({ className, ...props }: ComponentProps<'input'>) {
  return (
    <input
      data-slot="input"
      className={cn('h-11 w-full min-w-0 bg-transparent text-base outline-none placeholder:text-note', className)}
      {...props}
    />
  )
}

export { Input }
