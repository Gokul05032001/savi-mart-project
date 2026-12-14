import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { GeoJsonObject } from 'geojson'
import { GeoJSON, Marker, Polygon } from 'react-leaflet'
import { ArrowLeft, ClipboardCheck, FileText, Plus, Recycle, Save, Scissors, Square } from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { PriorityBadge } from '@/components/PriorityBadge'
import { CatchmentReportModal } from '@/components/CatchmentReportModal'
import { ReviewResponseModal } from '@/components/survey/ReviewResponseModal'
import { ChennaiMap } from '@/components/map/ChennaiMap'
import { MapViewController, type MapViewTarget } from '@/components/map/MapViewController'
import { BRAND_PURPLE, BRAND_YELLOW } from '@/components/map/markers'
import { Alert, Badge, Button, Card, CardContent, CardHeader, Input, Select, Spinner, StatusBadge, Textarea } from '@/components/ui'
import { api, getErrorMessage, listAll } from '@/services/api'
import { extentAreaKm2, extentOf, extentPolygon, splitStrips, squareAround, type PolygonGeometry } from '@/lib/geo'
import { formatDate, humanize, toLatLng } from '@/lib/utils'
import { PRIORITIES, type CatchmentRequestDetail, type Priority, type SurveyTask, type User } from '@/types'

const OPEN_STATUSES = ['PENDING', 'PLANNING', 'IN_PROGRESS']
const REASSIGNABLE = ['PENDING', 'ASSIGNED', 'IN_PROGRESS', 'CORRECTION_REQUIRED']
const REVIEWABLE = ['SUBMITTED', 'UNDER_REVIEW']
const RADII = [0.5, 0.75, 1, 1.5, 2, 3]
const LANE_COLOURS = ['#782B90', '#0EA5E9', '#10B981', '#F59E0B', '#EF4444', '#6366F1']

export default function RequestDetail() {
  const { requestId } = useParams<{ requestId: string }>()
  const [detail, setDetail] = useState<CatchmentRequestDetail | null>(null)
  const [tasks, setTasks] = useState<SurveyTask[]>([])
  const [executives, setExecutives] = useState<User[]>([])
  const [loadError, setLoadError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [radius, setRadius] = useState(1)
  const [savingBoundary, setSavingBoundary] = useState(false)

  const [view, setView] = useState<MapViewTarget | null>(null)
  const viewKey = useRef(0)
  const framed = useRef(false)

  const [reviewTask, setReviewTask] = useState<SurveyTask | null>(null)
  const [showReport, setShowReport] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [reusing, setReusing] = useState<number | null>(null)

  const moveTo = useCallback((t: Omit<MapViewTarget, 'key'>) => {
    viewKey.current += 1
    setView({ ...t, key: viewKey.current })
  }, [])

  const reload = useCallback(async () => {
    try {
      const [{ data }, taskList] = await Promise.all([
        api.get<CatchmentRequestDetail>(`/catchments/requests/${requestId}/`),
        listAll<SurveyTask>('/surveys/tasks/', { survey_request: requestId, ordering: 'created_at' }),
      ])
      setDetail(data)
      setTasks(taskList)
      setLoadError(null)
    } catch (e) {
      setLoadError(getErrorMessage(e, 'Could not load this request'))
    }
  }, [requestId])

  useEffect(() => {
    void reload()
    listAll<User>('/users/', { role: 'SURVEY_EXECUTIVE' })
      .then(setExecutives)
      .catch(() => setExecutives([]))
  }, [reload])

  // Frame the map once.
  useEffect(() => {
    if (!detail || framed.current) return
    framed.current = true
    const ext = detail.boundary ? extentOf(detail.boundary) : null
    if (ext) moveTo({ bounds: [[ext[1], ext[0]], [ext[3], ext[2]]] })
    else if (detail.target.center) moveTo({ center: toLatLng(detail.target.center.coordinates), zoom: 15 })
  }, [detail, moveTo])

  const isOpen = !!detail && OPEN_STATUSES.includes(detail.status)
  const center = detail?.target.center?.coordinates ?? null
  const previewExtent = center ? squareAround(center, radius) : null
  const boundaryExtent = detail?.boundary ? extentOf(detail.boundary) : null
  const approved = tasks.filter((t) => t.status === 'APPROVED').length
  const outstanding = tasks.filter((t) => !['APPROVED', 'REJECTED'].includes(t.status)).length
  const forceEligible = tasks.filter(
    (t) =>
      !t.response_is_draft &&
      t.response_id != null &&
      ['APPROVED', 'SUBMITTED', 'UNDER_REVIEW', 'IN_PROGRESS', 'CORRECTION_REQUIRED'].includes(t.status),
  ).length

  async function saveBoundary() {
    if (!previewExtent) return
    setSavingBoundary(true)
    setError(null)
    try {
      await api.post(`/catchments/requests/${requestId}/boundary/`, { geometry: extentPolygon(previewExtent) })
      setNotice(`Boundary saved (about ${extentAreaKm2(previewExtent).toFixed(1)} km²).`)
      framed.current = false
      await reload()
    } catch (e) {
      setError(getErrorMessage(e, 'Could not save the boundary'))
    } finally {
      setSavingBoundary(false)
    }
  }

  async function generateReport() {
    const force = approved === 0
    if (force) {
      const ok = window.confirm(
        'No approved lanes yet. Force-generate a report from submitted lane data for your review?',
      )
      if (!ok) return
    }
    setGenerating(true)
    setError(null)
    try {
      await api.post(`/catchments/requests/${requestId}/generate-report/`, { force })
      setNotice('Report ready for review. Check warnings, then Send to the BD Manager.')
      await reload()
      setShowReport(true)
    } catch (e) {
      setError(getErrorMessage(e, 'Could not generate the report'))
    } finally {
      setGenerating(false)
    }
  }

  async function reuse(reportId: number) {
    setReusing(reportId)
    setError(null)
    try {
      await api.post(`/catchments/requests/${requestId}/reuse/`, { report_id: reportId, rationale: 'Reused from an overlapping recent study.' })
      setNotice('Existing report reused — no new survey needed.')
      await reload()
    } catch (e) {
      setError(getErrorMessage(e, 'Could not reuse this report'))
    } finally {
      setReusing(null)
    }
  }

  async function reassign(task: SurveyTask, userId: string) {
    setError(null)
    try {
      await api.patch(`/surveys/tasks/${task.id}/`, { assigned_to: userId ? Number(userId) : null })
      setNotice(`${task.lane_name} reassigned.`)
      await reload()
    } catch (e) {
      setError(getErrorMessage(e, 'Could not reassign the lane'))
    }
  }

  if (loadError) {
    return (
      <Page>
        <BackLink />
        <Alert>{loadError}</Alert>
      </Page>
    )
  }
  if (!detail) {
    return (
      <Page>
        <BackLink />
        <div className="py-16 text-center">
          <Spinner label="Loading request..." />
        </div>
      </Page>
    )
  }

  const suggestion = detail.reuse_suggestion
  const canReuse = ['PENDING', 'PLANNING'].includes(detail.status) && tasks.length === 0 && suggestion.candidates.length > 0

  return (
    <Page>
      <BackLink />
      <PageHeader
        eyebrow="Survey Manager"
        title={detail.target_name}
        description={
          <>
            {detail.target.type === 'PROPERTY' ? 'Property' : 'Area'} catchment study · request #{detail.id}
            {detail.target.address ? ` · ${detail.target.address}` : ''}
            {detail.purpose ? ` — ${detail.purpose}` : ''}
          </>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <PriorityBadge priority={detail.priority} />
            <StatusBadge status={detail.status} />
          </div>
        }
      />

      {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}
      {error && <Alert className="mb-4">{error}</Alert>}
      {detail.instructions && <Alert tone="info" className="mb-4">{detail.instructions}</Alert>}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* ---------------- Map + lanes ---------------- */}
        <div className="space-y-6 lg:col-span-2">
          <ChennaiMap className="h-[340px] lg:h-[440px]" zoom={11}>
            <MapViewController target={view} />
            {center && <Marker position={toLatLng(center)} />}
            {detail.boundary && (
              <GeoJSON
                key={`boundary-${detail.updated_at}`}
                data={detail.boundary as unknown as GeoJsonObject}
                style={{ color: BRAND_PURPLE, weight: 3, fillColor: BRAND_YELLOW, fillOpacity: 0.15 }}
              />
            )}
            {isOpen && previewExtent && (
              <Polygon
                positions={[
                  [previewExtent[1], previewExtent[0]],
                  [previewExtent[1], previewExtent[2]],
                  [previewExtent[3], previewExtent[2]],
                  [previewExtent[3], previewExtent[0]],
                ]}
                pathOptions={{ color: BRAND_PURPLE, dashArray: '8 6', weight: 2, fillOpacity: 0.05 }}
              />
            )}
            {tasks.map(
              (t, i) =>
                t.lane_geometry && (
                  <GeoJSON
                    key={`lane-${t.id}-${t.updated_at}`}
                    data={t.lane_geometry as unknown as GeoJsonObject}
                    style={{ color: LANE_COLOURS[i % LANE_COLOURS.length], weight: 2, fillOpacity: 0.12 }}
                  />
                ),
            )}
          </ChennaiMap>

          <Card>
            <CardHeader title={`Survey lanes (${tasks.length})`} description="Each lane is a street or block assigned to one survey executive." />
            <CardContent className="space-y-4">
              {tasks.length === 0 ? (
                <p className="text-sm text-slate-500">No lanes yet. Set the boundary, then add lanes below.</p>
              ) : (
                <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                  {tasks.map((t, i) => (
                    <li key={t.id} className="flex flex-col gap-3 p-3 sm:flex-row sm:items-center">
                      <div className="flex min-w-0 flex-1 items-center gap-3">
                        <span className="h-3 w-3 shrink-0 rounded-full" style={{ background: LANE_COLOURS[i % LANE_COLOURS.length] }} aria-hidden />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-slate-900">{t.lane_name}</p>
                          <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                            <StatusBadge status={t.status} />
                            <PriorityBadge priority={t.priority} />
                            {t.due_date && <span className="text-xs text-slate-500">Due {formatDate(t.due_date)}</span>}
                          </div>
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center gap-2 sm:justify-end">
                        {REASSIGNABLE.includes(t.status) ? (
                          <Select
                            aria-label={`Assignee for ${t.lane_name}`}
                            className="h-9 min-w-[10rem]"
                            value={t.assigned_to ? String(t.assigned_to.id) : ''}
                            onChange={(e) => void reassign(t, e.target.value)}
                            placeholder={t.status === 'PENDING' || t.status === 'ASSIGNED' ? 'Unassigned' : undefined}
                            options={executives.map((u) => ({ value: String(u.id), label: u.display_name || u.email }))}
                          />
                        ) : (
                          <span className="text-sm text-slate-600">{t.assigned_to?.display_name ?? 'Unassigned'}</span>
                        )}
                        {REVIEWABLE.includes(t.status) && (
                          <Button size="sm" onClick={() => setReviewTask(t)}>
                            <ClipboardCheck className="h-3.5 w-3.5" /> Review
                          </Button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}

              {isOpen ? (
                <LaneCreator
                  requestId={detail.id}
                  executives={executives}
                  existingCount={tasks.length}
                  boundaryExtent={boundaryExtent}
                  onCreated={async (msg) => {
                    setNotice(msg)
                    await reload()
                  }}
                  onError={setError}
                />
              ) : (
                <p className="text-xs text-slate-500">This request is {humanize(detail.status)}; lanes can no longer be added.</p>
              )}
            </CardContent>
          </Card>
        </div>

        {/* ---------------- Side panels ---------------- */}
        <div className="space-y-6">
          <Card>
            <CardHeader title="1. Catchment boundary" description="A simple square around the target." />
            <CardContent className="space-y-3">
              {boundaryExtent && (
                <p className="text-sm text-slate-600">
                  <Badge tone="success">Set</Badge> about {extentAreaKm2(boundaryExtent).toFixed(1)} km².
                </p>
              )}
              {isOpen ? (
                <>
                  <Select
                    label="Radius from centre"
                    value={String(radius)}
                    onChange={(e) => setRadius(Number(e.target.value))}
                    options={RADII.map((r) => ({ value: String(r), label: `${r} km (~${((r * 2) ** 2).toFixed(1)} km²)` }))}
                  />
                  <Button className="w-full" loading={savingBoundary} disabled={!previewExtent} onClick={saveBoundary}>
                    <Square className="h-4 w-4" /> {boundaryExtent ? 'Update boundary' : 'Set boundary'}
                  </Button>
                  {!previewExtent && <p className="text-xs text-rose-600">This request has no location to centre on.</p>}
                </>
              ) : (
                <p className="text-xs text-slate-500">Boundary is locked for {humanize(detail.status)} requests.</p>
              )}
            </CardContent>
          </Card>

          {(canReuse || detail.status === 'REUSED') && (
            <Card>
              <CardHeader title="Reuse an existing report" description="Skip a new survey when a recent study overlaps." />
              <CardContent className="space-y-3">
                {detail.status === 'REUSED' ? (
                  <p className="text-sm text-slate-600">{detail.reuse_rationale}</p>
                ) : (
                  <>
                    <p className="text-xs text-slate-500">
                      Policy: ≥{Math.round(suggestion.policy.min_overlap * 100)}% overlap, ≤{suggestion.policy.max_age_days} days old, ≥{Math.round(suggestion.policy.min_completeness * 100)}% complete.
                    </p>
                    <ul className="space-y-2">
                      {suggestion.candidates.map((c) => (
                        <li key={c.report_id} className="rounded-lg border border-slate-200 p-3 text-sm">
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <p className="font-semibold text-slate-900">{c.target_name}</p>
                              <p className="text-xs text-slate-500">
                                Overlap {Math.round(c.overlap * 100)}% · {c.age_days} d old · {Math.round(c.completeness * 100)}% complete
                              </p>
                            </div>
                            <Badge tone={c.eligible ? 'success' : 'warning'}>{c.eligible ? 'Eligible' : 'Not eligible'}</Badge>
                          </div>
                          {!c.eligible && c.reasons.length > 0 && <p className="mt-1 text-xs text-amber-700">{c.reasons[0]}</p>}
                          {c.eligible && (
                            <Button size="sm" className="mt-2" loading={reusing === c.report_id} onClick={() => reuse(c.report_id)}>
                              <Recycle className="h-3.5 w-3.5" /> Reuse report #{c.report_id}
                            </Button>
                          )}
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader
              title="3. Report"
              description="Open the report to review warnings and send it to the BD Manager."
            />
            <CardContent className="space-y-3">
              <dl className="grid grid-cols-3 gap-2 text-center">
                <Mini label="Lanes" value={tasks.length} />
                <Mini label="Approved" value={approved} />
                <Mini label="Open" value={outstanding} />
              </dl>
              {detail.report ? (
                <Button className="w-full" variant="accent" onClick={() => setShowReport(true)}>
                  <FileText className="h-4 w-4" /> View report
                </Button>
              ) : (
                ['PLANNING', 'IN_PROGRESS', 'REPORT_READY'].includes(detail.status) && (
                  <Button
                    className="w-full"
                    variant="accent"
                    loading={generating}
                    disabled={approved === 0 && forceEligible === 0}
                    onClick={() => void generateReport()}
                  >
                    Generate report
                  </Button>
                )
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {reviewTask && (
        <ReviewResponseModal
          task={reviewTask}
          onClose={() => setReviewTask(null)}
          onReviewed={async (msg) => {
            setReviewTask(null)
            setNotice(msg)
            await reload()
          }}
        />
      )}
      {showReport && (
        <CatchmentReportModal
          request={detail}
          canForward
          onClose={() => setShowReport(false)}
          onForwarded={async () => {
            setNotice('Report sent to the BD Manager.')
            await reload()
          }}
        />
      )}
    </Page>
  )
}

function BackLink() {
  return (
    <Link to="/survey-manager/requests" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-brand">
      <ArrowLeft className="h-4 w-4" aria-hidden /> All requests
    </Link>
  )
}

function Mini({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg bg-brand-50 p-2">
      <dt className="text-[10px] uppercase tracking-wide text-brand-700">{label}</dt>
      <dd className="text-xl font-extrabold text-brand-900">{value}</dd>
    </div>
  )
}

/** Add a single lane, or split the boundary into N strips. POST /surveys/tasks/ */
function LaneCreator({
  requestId,
  executives,
  existingCount,
  boundaryExtent,
  onCreated,
  onError,
}: {
  requestId: number
  executives: User[]
  existingCount: number
  boundaryExtent: ReturnType<typeof extentOf>
  onCreated: (message: string) => Promise<void>
  onError: (message: string | null) => void
}) {
  const [mode, setMode] = useState<'single' | 'split'>('single')
  const [laneName, setLaneName] = useState('')
  const [assignee, setAssignee] = useState('')
  const [priority, setPriority] = useState<Priority>('MEDIUM')
  const [dueDate, setDueDate] = useState('')
  const [instructions, setInstructions] = useState('')
  const [useBoundary, setUseBoundary] = useState(false)
  const [count, setCount] = useState('3')
  const [roundRobin, setRoundRobin] = useState(true)
  const [busy, setBusy] = useState(false)

  const today = new Date().toISOString().slice(0, 10)
  const execOptions = useMemo(() => executives.map((u) => ({ value: String(u.id), label: u.display_name || u.email })), [executives])

  async function create(body: Record<string, unknown>) {
    await api.post('/surveys/tasks/', {
      survey_request: requestId,
      priority,
      due_date: dueDate || null,
      instructions,
      ...body,
    })
  }

  async function submitSingle() {
    setBusy(true)
    onError(null)
    try {
      await create({
        lane_name: laneName.trim(),
        assigned_to: assignee ? Number(assignee) : null,
        ...(useBoundary && boundaryExtent ? { lane_geometry: extentPolygon(boundaryExtent) } : {}),
      })
      setLaneName('')
      setInstructions('')
      await onCreated('Lane created.')
    } catch (e) {
      onError(getErrorMessage(e, 'Could not create the lane'))
    } finally {
      setBusy(false)
    }
  }

  async function submitSplit() {
    if (!boundaryExtent) return
    const n = Number(count)
    const strips: PolygonGeometry[] = splitStrips(boundaryExtent, n)
    setBusy(true)
    onError(null)
    let made = 0
    try {
      for (const [i, geometry] of strips.entries()) {
        const exec = assignee ? Number(assignee) : roundRobin && executives.length ? Number(executives[i % executives.length]!.id) : null
        await create({ lane_name: `Lane ${existingCount + i + 1}`, lane_geometry: geometry, assigned_to: exec })
        made += 1
      }
      await onCreated(`${made} lanes created from the boundary.`)
    } catch (e) {
      onError(`${getErrorMessage(e, 'Could not create the lanes')}${made ? ` (${made} created before the error)` : ''}`)
      if (made) await onCreated(`${made} lane(s) created.`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="rounded-xl border border-dashed border-brand-300 bg-brand-50/40 p-4">
      <div className="mb-3 flex gap-2">
        <button
          type="button"
          onClick={() => setMode('single')}
          className={`rounded-full px-3 py-1.5 text-sm font-semibold ring-1 ring-inset ${mode === 'single' ? 'bg-brand text-white ring-brand' : 'bg-white text-slate-600 ring-slate-300'}`}
        >
          <Plus className="mr-1 inline h-3.5 w-3.5" />
          Add a lane
        </button>
        <button
          type="button"
          onClick={() => setMode('split')}
          className={`rounded-full px-3 py-1.5 text-sm font-semibold ring-1 ring-inset ${mode === 'split' ? 'bg-brand text-white ring-brand' : 'bg-white text-slate-600 ring-slate-300'}`}
        >
          <Scissors className="mr-1 inline h-3.5 w-3.5" />
          Split boundary
        </button>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        {mode === 'single' ? (
          <div className="sm:col-span-2">
            <Input label="Lane name" placeholder="e.g. Usman Road (north side)" value={laneName} onChange={(e) => setLaneName(e.target.value)} />
          </div>
        ) : (
          <>
            <Select
              label="Number of lanes"
              value={count}
              onChange={(e) => setCount(e.target.value)}
              options={[2, 3, 4, 5, 6].map((n) => ({ value: String(n), label: `${n} strips` }))}
              hint={boundaryExtent ? 'West-to-east strips of the boundary.' : 'Set the boundary first.'}
              disabled={!boundaryExtent}
            />
          </>
        )}
        <Select
          label="Assign to"
          value={assignee}
          onChange={(e) => setAssignee(e.target.value)}
          placeholder={mode === 'split' && roundRobin ? 'Round-robin all executives' : 'Unassigned'}
          options={execOptions}
        />
        <Select label="Priority" value={priority} onChange={(e) => setPriority(e.target.value as Priority)} options={PRIORITIES.map((p) => ({ value: p, label: humanize(p) }))} />
        <Input label="Due date" type="date" min={today} value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
        <div className="sm:col-span-2">
          <Textarea label="Instructions" rows={2} value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder="Count every shop on both sides of the street..." />
        </div>
        {mode === 'single' && (
          <label className="flex items-center gap-2 text-sm text-slate-700 sm:col-span-2">
            <input
              type="checkbox"
              disabled={!boundaryExtent}
              checked={useBoundary}
              onChange={(e) => setUseBoundary(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-brand focus:ring-brand"
            />
            Cover the whole catchment boundary {!boundaryExtent && '(set the boundary first)'}
          </label>
        )}
        {mode === 'split' && (
          <label className="flex items-center gap-2 text-sm text-slate-700 sm:col-span-2">
            <input
              type="checkbox"
              checked={roundRobin}
              disabled={!!assignee}
              onChange={(e) => setRoundRobin(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-brand focus:ring-brand"
            />
            Spread lanes across all survey executives
          </label>
        )}
      </div>

      <Button
        className="mt-4 w-full sm:w-auto"
        loading={busy}
        disabled={mode === 'single' ? !laneName.trim() : !boundaryExtent}
        onClick={mode === 'single' ? submitSingle : submitSplit}
      >
        {mode === 'single' ? (
          <>
            <Save className="h-4 w-4" /> Create lane
          </>
        ) : (
          <>
            <Scissors className="h-4 w-4" /> Create {count} lanes
          </>
        )}
      </Button>
    </div>
  )
}
