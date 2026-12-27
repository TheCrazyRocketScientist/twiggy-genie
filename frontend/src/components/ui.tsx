import type { ButtonHTMLAttributes, ReactNode } from 'react'

type Variant = 'primary' | 'secondary' | 'ghost' | 'dark'
const VARIANTS: Record<Variant, string> = {
  primary: 'bg-brand-500 text-white hover:bg-brand-600 shadow-sm shadow-brand-500/20',
  secondary: 'bg-white text-ink border border-stone-200 hover:bg-stone-50',
  ghost: 'text-stone-600 hover:bg-stone-100',
  dark: 'bg-ink text-white hover:bg-stone-800',
}

export function Button({ variant = 'secondary', className = '', ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      {...rest}
      className={`inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-xl px-3.5 py-2 text-sm font-medium
        transition disabled:cursor-not-allowed disabled:opacity-45 ${VARIANTS[variant]} ${className}`}
    />
  )
}

export function Card({ title, icon, children, action }: { title: string; icon: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="rounded-2xl border border-stone-200/80 bg-white p-4 shadow-sm">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-stone-800">
          <span className="text-base">{icon}</span>{title}
        </h2>
        {action}
      </div>
      {children}
    </section>
  )
}

// The Indian veg / non-veg / egg mark: a dot in a square.
export function VegDot({ type }: { type: string }) {
  const color = type === 'veg' ? 'border-green-600 text-green-600' : type === 'egg' ? 'border-amber-500 text-amber-500' : 'border-red-600 text-red-600'
  return (
    <span title={type} className={`inline-flex size-3.5 shrink-0 items-center justify-center rounded-[3px] border-[1.5px] ${color}`}>
      <span className="size-1.5 rounded-full bg-current" />
    </span>
  )
}

export const Muted = ({ children, className = '' }: { children: ReactNode; className?: string }) =>
  <p className={`text-sm text-stone-500 ${className}`}>{children}</p>

export const inputClass =
  'w-full rounded-xl border border-stone-200 bg-white px-3 py-2 text-sm outline-none transition ' +
  'focus:border-brand-500 focus:ring-4 focus:ring-brand-500/10'

export const Label = ({ children }: { children: ReactNode }) =>
  <span className="mb-1 mt-3 block text-xs font-medium uppercase tracking-wide text-stone-500">{children}</span>
