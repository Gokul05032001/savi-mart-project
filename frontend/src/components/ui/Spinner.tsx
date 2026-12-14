import { Loader2 } from 'lucide-react'
import { cn } from '@/lib/utils'

export function Spinner({ className, label }: { className?: string; label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-slate-500">
      <Loader2 className={cn('h-5 w-5 animate-spin text-brand', className)} aria-hidden />
      {label ? <span className="text-sm">{label}</span> : <span className="sr-only">Loading</span>}
    </span>
  )
}

export function FullPageSpinner({ label = 'Loading SiteScout...' }: { label?: string }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-surface-muted">
      <Spinner className="h-7 w-7" label={label} />
    </div>
  )
}
