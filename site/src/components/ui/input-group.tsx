import { cn } from 'cn'
import type { ComponentProps } from 'react'
import { Input } from '@/components/ui/input'

// From shadcn/ui, with DESIGN.md's ask box
function InputGroup({ className, ...props }: ComponentProps<'div'>) {
  return (
    <div
      data-slot="input-group"
      role="group"
      className={cn(
        'flex w-full min-w-0 items-center rounded-[30px] border border-strong py-1.5 pr-2 pl-[22px] transition-colors duration-200 has-[[data-slot=input-group-control]:focus-visible]:border-quiet',
        className,
      )}
      {...props}
    />
  )
}

function InputGroupInput({ className, ...props }: ComponentProps<'input'>) {
  return <Input data-slot="input-group-control" className={cn('flex-1', className)} {...props} />
}

export { InputGroup, InputGroupInput }
