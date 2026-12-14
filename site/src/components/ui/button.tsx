import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "../../lib/utils";

// shadcn/ui Button. "default" is the inverted pill from design.md section 9.
const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-full text-sm font-medium transition-all duration-200 active:scale-[.98] disabled:pointer-events-none disabled:opacity-50 cursor-pointer [&_svg]:size-4",
  {
    variants: {
      variant: {
        default: "bg-text text-bg hover:opacity-85",
        outline: "border border-border-strong bg-transparent text-text hover:bg-bg-subtle",
        ghost: "text-text-muted hover:bg-bg-subtle hover:text-text",
        glass: "bg-white/15 text-white border border-white/40 backdrop-blur hover:bg-white/25",
        light: "bg-white text-black hover:bg-white/90",
      },
      size: { default: "h-10 px-5", sm: "h-8 px-4", icon: "size-9 rounded-full" },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return <Comp ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
  },
);
Button.displayName = "Button";
