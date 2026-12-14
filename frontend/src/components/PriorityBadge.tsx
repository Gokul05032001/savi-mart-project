import { Badge, type BadgeProps } from '@/components/ui'
import { humanize } from '@/lib/utils'
import type { Priority } from '@/types'

const TONES: Record<Priority, NonNullable<BadgeProps['tone']>> = {
  LOW: 'neutral',
  MEDIUM: 'info',
  HIGH: 'warning',
  URGENT: 'danger',
}

export function PriorityBadge({ priority }: { priority: Priority | string }) {
  return <Badge tone={TONES[priority as Priority] ?? 'neutral'}>{humanize(priority)}</Badge>
}
