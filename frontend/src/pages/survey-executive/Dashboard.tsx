import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CheckCircle2, ClipboardCheck, ListChecks, RotateCcw } from 'lucide-react'
import { PriorityBadge } from '@/components/PriorityBadge'
import { RoleDashboard } from '@/components/RoleDashboard'
import { DraftActions } from '@/components/survey/DraftActions'
import { Alert, Badge, Card, CardContent, CardHeader, Spinner, StatusBadge } from '@/components/ui'
import { listAll } from '@/services/api'
import { formatDate } from '@/lib/utils'
import type { SurveyTask } from '@/types'
import { Role } from '@/types'

const DASH = '—'
const OPEN = ['PENDING', 'ASSIGNED', 'IN_PROGRESS', 'CORRECTION_REQUIRED']

interface Counts {
  assigned: string
  inProgress: string
  corrections: string
  approved: string
}

function isDraft(t: SurveyTask) {
  return Boolean(t.response_id && t.response_is_draft)
}

export default function SurveyExecutiveDashboard() {
  const [counts, setCounts] = useState<Counts>({
    assigned: DASH,
    inProgress: DASH,
    corrections: DASH,
    approved: DASH,
  })
  const [tasks, setTasks] = useState<SurveyTask[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const all = await listAll<SurveyTask>('/surveys/my-tasks/', { ordering: 'due_date' })
      setTasks(all)
      setCounts({
        assigned: String(all.filter((t) => ['PENDING', 'ASSIGNED'].includes(t.status) && !isDraft(t)).length),
        inProgress: String(all.filter((t) => t.status === 'IN_PROGRESS' || isDraft(t)).length),
        corrections: String(all.filter((t) => t.status === 'CORRECTION_REQUIRED').length),
        approved: String(all.filter((t) => t.status === 'APPROVED').length),
      })
      setError(null)
    } catch {
      setTasks([])
      setError('Could not load your lanes. Check that the API is running.')
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const drafts = tasks?.filter(isDraft) ?? null
  const openTasks =
    tasks
      ?.filter((t) => OPEN.includes(t.status))
      .sort((a, b) => Number(isDraft(b)) - Number(isDraft(a)))
      .slice(0, 8) ?? null

  async function onDraftChanged(message?: string) {
    if (message) setNotice(message)
    await load()
  }

  return (
    <RoleDashboard
      role={Role.SURVEY_EXECUTIVE}
      headline="Field survey desk"
      summary="Pick up your assigned survey lanes, record what you see on the ground and submit for review."
      stats={[
        { label: 'Assigned', value: counts.assigned, icon: ListChecks, hint: 'Tasks waiting' },
        { label: 'In progress', value: counts.inProgress, icon: ClipboardCheck, hint: 'Drafts / started' },
        { label: 'Corrections', value: counts.corrections, icon: RotateCcw, hint: 'Sent back to you' },
        { label: 'Approved', value: counts.approved, icon: CheckCircle2, hint: 'Completed' },
      ]}
      nextActions={['tasks', 'survey']}
    >
      <div className="space-y-6">
        {error && (
          <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>
        )}
        {notice && <Alert tone="success">{notice}</Alert>}

        {drafts && drafts.length > 0 && (
          <Card className="border-amber-200">
            <CardHeader
              title="Saved drafts"
              description="Continue, send for review, or delete a draft."
              action={
                <Link
                  to="/survey-executive/tasks"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
                >
                  My tasks <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            />
            <CardContent>
              <ul className="space-y-4">
                {drafts.map((t) => (
                  <li key={t.id} className="rounded-lg border border-amber-100 bg-amber-50/40 p-3">
                    <div className="mb-3 flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="truncate font-medium text-slate-900">{t.lane_name}</p>
                        <p className="mt-0.5 truncate text-xs text-slate-500">
                          {t.request_summary?.target_name || `Request #${t.survey_request}`}
                          {t.due_date ? ` · due ${formatDate(t.due_date)}` : ''}
                        </p>
                      </div>
                      <div className="flex shrink-0 flex-col items-end gap-1">
                        <Badge tone="warning">Draft saved</Badge>
                        <PriorityBadge priority={t.priority} />
                      </div>
                    </div>
                    <DraftActions task={t} onChanged={onDraftChanged} />
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader
            title="Your active lanes"
            description="Open a lane to capture ground data. Drafts show Edit, Send and Delete."
            action={
              <Link
                to="/survey-executive/tasks"
                className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
              >
                All tasks <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            }
          />
          <CardContent>
            {openTasks === null ? (
              <Spinner label="Loading lanes..." />
            ) : openTasks.length === 0 ? (
              <p className="text-sm text-slate-500">No active lanes assigned right now.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {openTasks.map((t) => {
                  const draft = isDraft(t)
                  return (
                    <li key={t.id} className="py-3">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-900">{t.lane_name}</p>
                          <p className="mt-0.5 truncate text-xs text-slate-500">
                            {t.request_summary?.target_name || `Request #${t.survey_request}`}
                            {t.due_date ? ` · due ${formatDate(t.due_date)}` : ''}
                          </p>
                        </div>
                        <div className="flex shrink-0 flex-col items-end gap-1">
                          {draft ? <Badge tone="warning">Draft saved</Badge> : <StatusBadge status={t.status} />}
                          <PriorityBadge priority={t.priority} />
                        </div>
                      </div>
                      {draft ? (
                        <DraftActions task={t} onChanged={onDraftChanged} className="mt-3" />
                      ) : (
                        <Link
                          to={`/survey-executive/survey/${t.id}`}
                          className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-brand hover:underline"
                        >
                          {t.status === 'CORRECTION_REQUIRED' ? 'Fix & resubmit' : 'Open survey'}
                          <ArrowRight className="h-3.5 w-3.5" />
                        </Link>
                      )}
                    </li>
                  )
                })}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </RoleDashboard>
  )
}
