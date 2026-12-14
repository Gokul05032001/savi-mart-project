import type { ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, Info } from 'lucide-react'
import { cn } from '@/lib/utils'

const STYLES = {
  error: { box: 'border-rose-200 bg-rose-50 text-rose-700', icon: AlertTriangle },
  success: { box: 'border-emerald-200 bg-emerald-50 text-emerald-700', icon: CheckCircle2 },
  info: { box: 'border-brand-200 bg-brand-50 text-brand-800', icon: Info },
  warning: { box: 'border-amber-200 bg-amber-50 text-amber-800', icon: AlertTriangle },
}

export function Alert({
  tone = 'error',
  children,
  className,
}: {
  tone?: keyof typeof STYLES
  children: ReactNode
  className?: string
}) {
  const { box, icon: Icon } = STYLES[tone]
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={cn('flex items-start gap-2 rounded-lg border px-3 py-2 text-sm', box, className)}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}
