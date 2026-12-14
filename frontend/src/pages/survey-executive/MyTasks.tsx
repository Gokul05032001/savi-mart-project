import { Fragment, useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import type { GeoJsonObject } from 'geojson'
import { GeoJSON, Marker } from 'react-leaflet'
import { ArrowRight, CalendarClock, ListChecks, MessageSquareWarning, RefreshCw } from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { PriorityBadge } from '@/components/PriorityBadge'
import { DraftActions } from '@/components/survey/DraftActions'
import { ChennaiMap } from '@/components/map/ChennaiMap'
import { MapViewController, type MapViewTarget } from '@/components/map/MapViewController'
import { Alert, Badge, Button, Card, EmptyState, Spinner, StatusBadge } from '@/components/ui'
import { getErrorMessage, listAll } from '@/services/api'
import { extentOf } from '@/lib/geo'
import { cn, formatDate, toLatLng } from '@/lib/utils'
import type { SurveyTask } from '@/types'

type Filter = 'drafts' | 'active' | 'done' | 'all'
const ACTIVE = ['PENDING', 'ASSIGNED', 'IN_PROGRESS', 'CORRECTION_REQUIRED']
const COLOURS = ['#782B90', '#0EA5E9', '#10B981', '#F59E0B', '#EF4444', '#6366F1']

function isDraft(t: SurveyTask) {
  return Boolean(t.response_id && t.response_is_draft)
}

export default function MyTasks() {
  const [tasks, setTasks] = useState<SurveyTask[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [filter, setFilter] = useState<Filter>('active')
  const [activeId, setActiveId] = useState<number | null>(null)
  const [view, setView] = useState<MapViewTarget | null>(null)

  const load = useCallback(async () => {
    try {
      setTasks(await listAll<SurveyTask>('/surveys/my-tasks/', { ordering: 'due_date' }))
      setError(null)
    } catch (e) {
      setTasks((cur) => cur ?? [])
      setError(getErrorMessage(e, 'Could not load your tasks'))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const visible = useMemo(() => {
    const list = tasks ?? []
    if (filter === 'drafts') return list.filter(isDraft)
    if (filter === 'active') return list.filter((t) => ACTIVE.includes(t.status))
    if (filter === 'done') return list.filter((t) => !ACTIVE.includes(t.status))
    return list
  }, [tasks, filter])

  const counts = {
    drafts: (tasks ?? []).filter(isDraft).length,
    active: (tasks ?? []).filter((t) => ACTIVE.includes(t.status)).length,
    done: (tasks ?? []).filter((t) => !ACTIVE.includes(t.status)).length,
    all: tasks?.length ?? 0,
  }

  const focus = (t: SurveyTask) => {
    setActiveId(t.id)
    const geom = t.lane_geometry ?? t.catchment_boundary
    const ext = geom ? extentOf(geom) : null
    if (ext) setView({ key: Date.now(), bounds: [[ext[1], ext[0]], [ext[3], ext[2]]] })
    else if (t.request_summary.location) setView({ key: Date.now(), center: toLatLng(t.request_summary.location.coordinates), zoom: 16 })
  }

  const hasMapData = visible.some((t) => t.lane_geometry || t.request_summary.location)

  async function onDraftChanged(message?: string) {
    if (message) setNotice(message)
    await load()
  }

  return (
    <Page>
      <PageHeader
        eyebrow="Survey Executive"
        title="My Tasks"
        description="Survey lanes assigned to you by the Survey Manager. Saved drafts stay here until you edit, send, or delete them."
        actions={
          <Button variant="secondary" onClick={() => void load()}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
        }
      />

      {error && <Alert className="mb-4">{error}</Alert>}
      {notice && (
        <Alert tone="success" className="mb-4">
          {notice}
        </Alert>
      )}

      <div className="mb-4 flex flex-wrap gap-2">
        {(['drafts', 'active', 'done', 'all'] as Filter[]).map((f) => (
          <button
            key={f}
            type="button"
            onClick={() => setFilter(f)}
            className={cn(
              'rounded-full px-4 py-2 text-sm font-semibold ring-1 ring-inset transition',
              filter === f ? 'bg-brand text-white ring-brand' : 'bg-white text-slate-600 ring-slate-300 hover:bg-brand-50',
            )}
          >
            {f === 'drafts' ? 'Drafts' : f === 'active' ? 'To do' : f === 'done' ? 'Submitted' : 'All'} ({counts[f]})
          </button>
        ))}
      </div>

      {!tasks ? (
        <div className="py-16 text-center">
          <Spinner label="Loading tasks..." />
        </div>
      ) : visible.length === 0 ? (
        <EmptyState
          icon={ListChecks}
          title={filter === 'drafts' ? 'No saved drafts' : filter === 'active' ? 'No tasks to do' : 'No tasks here'}
          description={
            filter === 'drafts'
              ? 'When you tap Save draft on a survey form, it will appear here with Edit, Send and Delete.'
              : 'Assigned lanes will show up here with priority, due date and status.'
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-5">
          {hasMapData && (
            <div className="lg:order-2 lg:col-span-3">
              <div className="sticky top-2">
                <ChennaiMap className="h-56 sm:h-72 lg:h-[520px]" zoom={11}>
                  <MapViewController target={view} />
                  {visible.map((t, i) => (
                    <Fragment key={t.id}>
                      {t.lane_geometry && (
                        <GeoJSON
                          key={`g-${t.id}-${t.id === activeId}`}
                          data={t.lane_geometry as unknown as GeoJsonObject}
                          style={{ color: COLOURS[i % COLOURS.length], weight: t.id === activeId ? 4 : 2, fillOpacity: t.id === activeId ? 0.3 : 0.12 }}
                          eventHandlers={{ click: () => setActiveId(t.id) }}
                        />
                      )}
                      {t.request_summary.location && <Marker position={toLatLng(t.request_summary.location.coordinates)} />}
                    </Fragment>
                  ))}
                </ChennaiMap>
              </div>
            </div>
          )}

          <ul className={cn('space-y-4 lg:order-1', hasMapData ? 'lg:col-span-2' : 'lg:col-span-5')}>
            {visible.map((t, i) => {
              const workable = ACTIVE.includes(t.status)
              const draft = isDraft(t)
              const overdue = t.due_date && workable && new Date(t.due_date) < new Date(new Date().toDateString())
              return (
                <li key={t.id}>
                  <Card className={cn(t.id === activeId && 'ring-2 ring-brand', draft && 'border-amber-200')}>
                    <div className="space-y-3 p-4">
                      <button type="button" onClick={() => focus(t)} className="flex w-full items-start gap-3 text-left">
                        <span className="mt-1 h-3 w-3 shrink-0 rounded-full" style={{ background: COLOURS[i % COLOURS.length] }} aria-hidden />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-base font-semibold text-slate-900">{t.lane_name}</span>
                          <span className="block truncate text-sm text-slate-500">
                            {t.request_summary.target_name}
                            {t.request_summary.purpose ? ` · ${t.request_summary.purpose}` : ''}
                          </span>
                        </span>
                        <StatusBadge status={t.status} />
                      </button>

                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <PriorityBadge priority={t.priority} />
                        {t.due_date && (
                          <Badge tone={overdue ? 'danger' : 'neutral'}>
                            <CalendarClock className="h-3 w-3" aria-hidden /> Due {formatDate(t.due_date)}
                          </Badge>
                        )}
                        {t.response_id && (
                          <Badge tone={draft ? 'warning' : 'success'}>{draft ? 'Draft saved' : 'Response sent'}</Badge>
                        )}
                      </div>

                      {t.instructions && <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">{t.instructions}</p>}
                      {t.status === 'CORRECTION_REQUIRED' && (
                        <p className="flex items-start gap-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
                          <MessageSquareWarning className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> The manager asked for corrections. Open the form to see the comment.
                        </p>
                      )}

                      {draft ? (
                        <DraftActions task={t} onChanged={onDraftChanged} />
                      ) : (
                        <Link
                          to={`/survey-executive/survey/${t.id}`}
                          className={cn(
                            'inline-flex h-11 w-full items-center justify-center gap-2 rounded-lg px-4 text-sm font-semibold shadow-sm',
                            workable ? 'bg-accent text-brand-900 hover:bg-accent-500' : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50',
                          )}
                        >
                          {t.status === 'ASSIGNED' || t.status === 'PENDING'
                            ? 'Start survey'
                            : t.status === 'IN_PROGRESS'
                              ? 'Continue survey'
                              : t.status === 'CORRECTION_REQUIRED'
                                ? 'Fix & resubmit'
                                : 'View response'}
                          <ArrowRight className="h-4 w-4" />
                        </Link>
                      )}
                    </div>
                  </Card>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </Page>
  )
}
