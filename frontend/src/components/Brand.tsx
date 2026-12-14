import { MapPin } from 'lucide-react'
import { cn } from '@/lib/utils'

export function BrandMark({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        'flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-accent text-brand-900',
        className,
      )}
    >
      <MapPin className="h-5 w-5" strokeWidth={2.5} aria-hidden />
    </span>
  )
}

export function BrandLockup({ light = true }: { light?: boolean }) {
  return (
    <span className="flex items-center gap-3">
      <BrandMark />
      <span className="leading-tight">
        <span className={cn('block text-[15px] font-bold', light ? 'text-white' : 'text-brand-900')}>
          Savomart <span className={light ? 'text-accent' : 'text-brand'}>SiteScout</span>
        </span>
        <span className={cn('block text-[11px] font-medium', light ? 'text-brand-200' : 'text-slate-500')}>
          Retail site intelligence
        </span>
      </span>
    </span>
  )
}
