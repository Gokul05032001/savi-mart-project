import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CheckCircle2, Inbox, Route, UserCheck } from 'lucide-react'
import { PriorityBadge } from '@/components/PriorityBadge'
import { RoleDashboard } from '@/components/RoleDashboard'
import { Badge, Card, CardContent, CardHeader, Spinner, StatusBadge } from '@/components/ui'
import { api, listAll } from '@/services/api'
import { formatDate, humanize } from '@/lib/utils'
import type { CatchmentRequest, Paginated, SurveyTask } from '@/types'
import { Role } from '@/types'

const DASH = '—'

interface Counts {
  newRequests: string
  activeLanes: string
  toReview: string
  reportsReady: string
}

async function countOf(path: string, params?: Record<string, string>): Promise<string> {
  const { data } = await api.get<Paginated<unknown> | unknown[]>(path, { params })
  return String(Array.isArray(data) ? data.length : data.count)
}

export default function SurveyManagerDashboard() {
  const [counts, setCounts] = useState<Counts>({
    newRequests: DASH,
    activeLanes: DASH,
    toReview: DASH,
    reportsReady: DASH,
  })
  const [requests, setRequests] = useState<CatchmentRequest[] | null>(null)
  const [lanes, setLanes] = useState<SurveyTask[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    const loadCount = (key: keyof Counts, path: string, params?: Record<string, string>) =>
      countOf(path, params)
        .then((v) => !cancelled && setCounts((c) => ({ ...c, [key]: v })))
        .catch(() => undefined)

    // New / planning queue
    void loadCount('newRequests', '/catchments/requests/', { status: 'PENDING' })
    // Active field work
    void loadCount('activeLanes', '/surveys/tasks/', { status: 'ASSIGNED' })
    void loadCount('toReview', '/surveys/tasks/', { status: 'SUBMITTED' })
    void loadCount('reportsReady', '/catchments/requests/', { status: 'REPORT_READY' })

    Promise.all([
      listAll<CatchmentRequest>('/catchments/requests/', { ordering: '-updated_at' }),
      listAll<SurveyTask>('/surveys/tasks/', { ordering: '-updated_at' }),
    ])
      .then(([reqs, tasks]) => {
        if (cancelled) return
        setRequests(reqs.slice(0, 8))
        // Active lanes = not yet approved/rejected
        setLanes(
          tasks
            .filter((t) => !['APPROVED', 'REJECTED', 'CANCELLED'].includes(t.status))
            .slice(0, 8),
        )
        // Recompute planning + in-progress request count from full list for accuracy
        const planning = reqs.filter((r) => ['PENDING', 'PLANNING'].includes(r.status)).length
        const activeLaneCount = tasks.filter((t) =>
          ['PENDING', 'ASSIGNED', 'IN_PROGRESS', 'CORRECTION_REQUIRED'].includes(t.status),
        ).length
        const reviewCount = tasks.filter((t) => ['SUBMITTED', 'UNDER_REVIEW'].includes(t.status)).length
        const readyToForward = reqs.filter((r) => r.status === 'REPORT_READY').length
        setCounts({
          newRequests: String(planning),
          activeLanes: String(activeLaneCount),
          toReview: String(reviewCount),
          reportsReady: String(readyToForward),
        })
      })
      .catch(() => {
        if (!cancelled) {
          setRequests([])
          setLanes([])
          setError('Could not load survey queue. Check that the API is running.')
        }
      })

    return () => {
      cancelled = true
    }
  }, [])

  return (
    <RoleDashboard
      role={Role.SURVEY_MANAGER}
      headline="Survey operations"
      summary="Turn catchment requests into survey lanes, assign field executives and review what comes back."
      stats={[
        { label: 'New requests', value: counts.newRequests, icon: Inbox, hint: 'Pending / planning' },
        { label: 'Active lanes', value: counts.activeLanes, icon: Route, hint: 'Being surveyed' },
        { label: 'To review', value: counts.toReview, icon: UserCheck, hint: 'Submitted responses' },
        { label: 'Reports ready', value: counts.reportsReady, icon: CheckCircle2, hint: 'Awaiting forward' },
      ]}
      nextActions={['requests']}
    >
      <div className="space-y-6">
        {error && (
          <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader
              title="Catchment requests"
              description="Open a request to set the boundary, create lanes and track progress."
              action={
                <Link
                  to="/survey-manager/requests"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
                >
                  View all <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            />
            <CardContent>
              {requests === null ? (
                <Spinner label="Loading requests..." />
              ) : requests.length === 0 ? (
                <p className="text-sm text-slate-500">No catchment requests yet. BD Managers raise them from a property or area.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {requests.map((r) => (
                    <li key={r.id}>
                      <Link
                        to={`/survey-manager/requests/${r.id}`}
                        className="flex items-start justify-between gap-3 py-3 transition hover:bg-slate-50"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-900">{r.target_name}</p>
                          <p className="mt-0.5 truncate text-xs text-slate-500">
                            {r.purpose || 'No purpose noted'} · {formatDate(r.updated_at)}
                          </p>
                        </div>
                        <div className="flex shrink-0 flex-col items-end gap-1">
                          <StatusBadge status={r.status} />
                          <PriorityBadge priority={r.priority} />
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
              title="Active lanes"
              description="Lane-level survey tasks that still need fieldwork or review."
              action={
                <Link
                  to="/survey-manager/requests"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
                >
                  Manage <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            />
            <CardContent>
              {lanes === null ? (
                <Spinner label="Loading lanes..." />
              ) : lanes.length === 0 ? (
                <p className="text-sm text-slate-500">No active lanes. Open a request and create lane tasks for your executives.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {lanes.map((t) => (
                    <li key={t.id}>
                      <Link
                        to={`/survey-manager/requests/${t.survey_request}`}
                        className="flex items-start justify-between gap-3 py-3 transition hover:bg-slate-50"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-900">{t.lane_name}</p>
                          <p className="mt-0.5 truncate text-xs text-slate-500">
                            {t.request_summary?.target_name || `Request #${t.survey_request}`}
                            {t.assigned_to ? ` · ${t.assigned_to.display_name}` : ' · Unassigned'}
                          </p>
                        </div>
                        <div className="flex shrink-0 flex-col items-end gap-1">
                          <StatusBadge status={t.status} />
                          <Badge tone="neutral">{humanize(t.priority)}</Badge>
                        </div>
                      </Link>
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
