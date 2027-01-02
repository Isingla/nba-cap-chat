import { Button as ButtonPrimitive } from '@base-ui/react/button'
import { cva, type VariantProps } from 'class-variance-authority'
import { cn } from 'cn'

// From shadcn/ui, with DESIGN.md's look: no filled buttons, and 44px to tap
const buttonVariants = cva(
  'inline-flex shrink-0 items-center justify-center gap-2 rounded-full border bg-court text-sm font-medium whitespace-nowrap transition-[border-color,scale,opacity] duration-150 select-none active:scale-97 disabled:pointer-events-none disabled:opacity-50',
  {
    variants: {
      variant: {
        outline: 'border-strong hover:border-chalk',
        ghost: 'border-transparent',
      },
      size: {
        default: 'h-11 pr-3 pl-1',
        lg: 'h-[50px] pr-4 pl-1.5',
        icon: 'size-11',
      },
    },
    defaultVariants: { variant: 'ghost', size: 'default' },
  },
)

function Button({ className, variant, size, ...props }: ButtonPrimitive.Props & VariantProps<typeof buttonVariants>) {
  return <ButtonPrimitive data-slot="button" className={cn(buttonVariants({ variant, size }), className)} {...props} />
}

export { Button, buttonVariants }
