import { humanize } from '@/lib/utils'
import type { AnyStatus } from '@/types'
import { Badge, type BadgeProps } from './Badge'

type Tone = NonNullable<BadgeProps['tone']>

const TONES: Record<string, Tone> = {
  // generic / pipeline
  DRAFT: 'neutral',
  PENDING: 'neutral',
  ASSIGNED: 'info',
  PLANNING: 'info',
  SUBMITTED: 'info',
  PROCESSING: 'info',
  UNDER_REVIEW: 'brand',
  IN_PROGRESS: 'brand',
  REPORT_READY: 'warning',
  MORE_INFO_REQUIRED: 'warning',
  CORRECTION_REQUIRED: 'warning',
  ON_HOLD: 'warning',
  SHORTLISTED: 'brand',
  CATCHMENT_STUDY_REQUESTED: 'info',
  CATCHMENT_STUDY_COMPLETED: 'success',
  COMPLETED: 'success',
  APPROVED: 'success',
  REUSED: 'success',
  RECOMMENDED_FOR_EXPANSION: 'accent',
  REJECTED: 'danger',
  FAILED: 'danger',
  CANCELLED: 'danger',
}

export function StatusBadge({ status, className }: { status: AnyStatus; className?: string }) {
  return (
    <Badge tone={TONES[status] ?? 'neutral'} className={className}>
      {humanize(status)}
    </Badge>
  )
}
