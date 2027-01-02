import { MessageScroller as Primitive } from '@shadcn/react/message-scroller'
import { cn } from 'cn'
import type { ComponentProps } from 'react'
import { Button } from '@/components/ui/button'

// From shadcn/ui. A new question moves to the top, and its answer fills in below it
const MessageScrollerProvider = Primitive.Provider

function MessageScroller({ className, ...props }: ComponentProps<typeof Primitive.Root>) {
  return <Primitive.Root className={cn('relative flex min-h-0 flex-1 flex-col overflow-hidden', className)} {...props} />
}

function MessageScrollerViewport({ className, ...props }: ComponentProps<typeof Primitive.Viewport>) {
  return (
    <Primitive.Viewport
      className={cn(
        'size-full min-h-0 min-w-0 overflow-x-hidden overflow-y-auto overscroll-contain [scrollbar-color:var(--color-strong)_transparent] [scrollbar-width:thin]',
        className,
      )}
      {...props}
    />
  )
}

function MessageScrollerContent({ className, ...props }: ComponentProps<typeof Primitive.Content>) {
  return <Primitive.Content className={cn('flex h-max min-h-full flex-col', className)} {...props} />
}

function MessageScrollerItem({ className, ...props }: ComponentProps<typeof Primitive.Item>) {
  return <Primitive.Item className={cn('min-w-0 shrink-0', className)} {...props} />
}

/** The small chevron that says the answer goes on below. */
function MessageScrollerButton({ className, ...props }: ComponentProps<typeof Primitive.Button>) {
  return (
    <Primitive.Button
      direction="end"
      className={cn('absolute inset-x-0 bottom-0 w-full rounded-none data-[active=false]:opacity-0 focus-visible:outline-offset-[-4px]', className)}
      render={<Button size="icon" />}
      {...props}
    >
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
        <path d="M3 6l5 5 5-5" />
      </svg>
      <span className="sr-only">More below</span>
    </Primitive.Button>
  )
}

export {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
}
