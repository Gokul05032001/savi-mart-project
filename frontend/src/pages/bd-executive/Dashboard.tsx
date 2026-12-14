import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, ClipboardList, FilePlus2, Hourglass, Send } from 'lucide-react'
import { PriorityBadge } from '@/components/PriorityBadge'
import { RoleDashboard } from '@/components/RoleDashboard'
import { Card, CardContent, CardHeader, Spinner, StatusBadge } from '@/components/ui'
import { listAll } from '@/services/api'
import { formatDate } from '@/lib/utils'
import type { Property, ScoutingAssignment } from '@/types'
import { Role } from '@/types'

const DASH = '—'

interface Counts {
  assignments: string
  drafts: string
  submitted: string
  needsInfo: string
}

export default function BdExecutiveDashboard() {
  const [counts, setCounts] = useState<Counts>({
    assignments: DASH,
    drafts: DASH,
    submitted: DASH,
    needsInfo: DASH,
  })
  const [assignments, setAssignments] = useState<ScoutingAssignment[] | null>(null)
  const [properties, setProperties] = useState<Property[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    Promise.all([
      listAll<ScoutingAssignment>('/scouting/my-assignments/', { ordering: '-updated_at' }),
      listAll<Property>('/properties/', { ordering: '-updated_at' }),
    ])
      .then(([asg, props]) => {
        if (cancelled) return
        setAssignments(asg)
        setProperties(props)
        setCounts({
          assignments: String(asg.filter((a) => a.status !== 'CANCELLED').length),
          drafts: String(props.filter((p) => p.is_draft || p.status === 'DRAFT').length),
          submitted: String(
            props.filter((p) => !p.is_draft && !['DRAFT', 'MORE_INFO_REQUIRED'].includes(p.status)).length,
          ),
          needsInfo: String(props.filter((p) => p.status === 'MORE_INFO_REQUIRED').length),
        })
      })
      .catch(() => {
        if (!cancelled) {
          setAssignments([])
          setProperties([])
          setError('Could not load your scouting queue. Check that the API is running.')
        }
      })

    return () => {
      cancelled = true
    }
  }, [])

  const openAssignments =
    assignments?.filter((a) => ['PENDING', 'IN_PROGRESS'].includes(a.status)).slice(0, 8) ?? null
  const recentProps = properties?.slice(0, 6) ?? null

  return (
    <RoleDashboard
      role={Role.BD_EXECUTIVE}
      headline="Ready to scout"
      summary="Work through the areas assigned to you, register promising properties and submit them for evaluation."
      stats={[
        { label: 'Assignments', value: counts.assignments, icon: ClipboardList, hint: 'Assigned to you' },
        { label: 'Drafts', value: counts.drafts, icon: FilePlus2, hint: 'Not yet submitted' },
        { label: 'Submitted', value: counts.submitted, icon: Send, hint: 'With the BD Manager' },
        { label: 'Needs info', value: counts.needsInfo, icon: Hourglass, hint: 'Awaiting your update' },
      ]}
      nextActions={['assignments', 'register-property']}
    >
      <div className="space-y-6">
        {error && (
          <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader
              title="My assignments"
              description="Areas / hotspots the BD Manager asked you to scout."
              action={
                <Link
                  to="/bd-executive/assignments"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
                >
                  View all <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            />
            <CardContent>
              {openAssignments === null ? (
                <Spinner label="Loading assignments..." />
              ) : openAssignments.length === 0 ? (
                <p className="text-sm text-slate-500">No open assignments. New scouting work will appear here.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {openAssignments.map((a) => (
                    <li key={a.id}>
                      <Link
                        to="/bd-executive/assignments"
                        className="flex items-start justify-between gap-3 py-3 transition hover:bg-slate-50"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-900">
                            {a.area_summary?.name || `Area #${a.area}`}
                          </p>
                          <p className="mt-0.5 truncate text-xs text-slate-500">
                            {a.hotspot_summary?.name || a.instructions || 'No instructions'}
                            {a.due_date ? ` · due ${formatDate(a.due_date)}` : ''}
                            {` · ${a.properties_count} propert${a.properties_count === 1 ? 'y' : 'ies'}`}
                          </p>
                        </div>
                        <div className="flex shrink-0 flex-col items-end gap-1">
                          <StatusBadge status={a.status} />
                          <PriorityBadge priority={a.priority} />
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader
              title="My properties"
              description="Drafts and submissions you have registered."
              action={
                <Link
                  to="/bd-executive/register-property"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
                >
                  Register <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            />
            <CardContent>
              {recentProps === null ? (
                <Spinner label="Loading properties..." />
              ) : recentProps.length === 0 ? (
                <p className="text-sm text-slate-500">No properties yet. Open an assignment and register a site from the field.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {recentProps.map((p) => (
                    <li key={p.id} className="flex items-start justify-between gap-3 py-3">
                      <div className="min-w-0">
                        <p className="truncate font-medium text-slate-900">{p.reference_name}</p>
                        <p className="mt-0.5 truncate text-xs text-slate-500">
                          {[p.locality, p.pincode].filter(Boolean).join(' · ') || p.address || 'No address'}
                          {` · ${formatDate(p.updated_at)}`}
                        </p>
                      </div>
                      <StatusBadge status={p.status} />
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </RoleDashboard>
  )
}
