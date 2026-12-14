import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useForm, type Path } from 'react-hook-form'
import type { GeoJsonObject } from 'geojson'
import { GeoJSON, Marker } from 'react-leaflet'
import { Camera, CheckCircle2, ListChecks, LocateFixed, MessageSquareWarning, Save, Send, X } from 'lucide-react'
import { ChennaiMap } from '@/components/map/ChennaiMap'
import { MapViewController, type MapViewTarget } from '@/components/map/MapViewController'
import { Page, PageHeader } from '@/components/PageHeader'
import { PriorityBadge } from '@/components/PriorityBadge'
import { Alert, Badge, Button, Card, CardContent, CardHeader, EmptyState, Input, Select, Spinner, StatusBadge, Textarea } from '@/components/ui'
import { api, getErrorMessage, listAll, mediaUrl } from '@/services/api'
import { extentOf } from '@/lib/geo'
import { cn, formatDate, humanize, toLatLng } from '@/lib/utils'
import type { SurveyPhoto, SurveyResponse, SurveyTask } from '@/types'

/** Field names mirror backend `SurveyResponseWriteSerializer` / `RESPONSE_DATA_FIELDS`. */
interface Values {
  survey_date: string
  road_type: string
  road_width: string
  road_condition: string
  accessibility: string
  houses_count: string
  apartment_buildings: string
  estimated_households: string
  grocery_shops: string
  supermarkets: string
  vegetable_shops: string
  pharmacies: string
  other_shops: string
  vacant_commercial: string
  foot_traffic: string
  vehicle_traffic: string
  parking: string
  public_transport: string
  pedestrian_access: string
  notes: string
  latitude: string
  longitude: string
}

const COUNT_FIELDS = [
  'houses_count',
  'apartment_buildings',
  'estimated_households',
  'grocery_shops',
  'supermarkets',
  'vegetable_shops',
  'pharmacies',
  'other_shops',
  'vacant_commercial',
] as const
const DECIMAL_FIELDS = ['road_width'] as const

/** Backend rejects submit when any of these are empty (surveys.services.REQUIRED_FOR_SUBMIT). */
const REQUIRED_FOR_SUBMIT: (keyof Values)[] = ['survey_date', 'road_type', ...COUNT_FIELDS, 'foot_traffic', 'vehicle_traffic']

const TODAY = () => new Date().toISOString().slice(0, 10)

const EMPTY: Values = {
  survey_date: TODAY(),
  road_type: '',
  road_width: '',
  road_condition: '',
  accessibility: '',
  houses_count: '',
  apartment_buildings: '',
  estimated_households: '',
  grocery_shops: '',
  supermarkets: '',
  vegetable_shops: '',
  pharmacies: '',
  other_shops: '',
  vacant_commercial: '',
  foot_traffic: '',
  vehicle_traffic: '',
  parking: '',
  public_transport: '',
  pedestrian_access: '',
  notes: '',
  latitude: '',
  longitude: '',
}

const opts = (values: string[]) => values.map((v) => ({ value: v, label: humanize(v) }))
const CONDITION = opts(['GOOD', 'FAIR', 'POOR'])
const LEVELS = opts(['LOW', 'MEDIUM', 'HIGH'])
const ACCESS = opts(['EXCELLENT', 'GOOD', 'FAIR', 'POOR'])
const PARKING = opts(['NONE', 'LIMITED', 'ADEQUATE', 'AMPLE'])
const TRANSPORT = opts(['NONE', 'LIMITED', 'GOOD', 'EXCELLENT'])
const PEDESTRIAN = opts(['POOR', 'FAIR', 'GOOD', 'EXCELLENT'])
const PHOTO_CATEGORIES = opts(['ROAD', 'BUILDING', 'SHOP', 'TRAFFIC', 'OTHER'])

const COUNT_LABELS: Record<(typeof COUNT_FIELDS)[number], string> = {
  houses_count: 'Houses',
  apartment_buildings: 'Apartment buildings',
  estimated_households: 'Estimated households',
  grocery_shops: 'Grocery shops',
  supermarkets: 'Supermarkets',
  vegetable_shops: 'Vegetable shops',
  pharmacies: 'Pharmacies',
  other_shops: 'Other shops',
  vacant_commercial: 'Vacant commercial units',
}

function fromResponse(r: SurveyResponse): Values {
  const s = (v: unknown) => (v === null || v === undefined ? '' : String(v))
  return {
    survey_date: r.survey_date || TODAY(),
    road_type: r.road_type,
    road_width: s(r.road_width),
    road_condition: r.road_condition,
    accessibility: r.accessibility,
    houses_count: s(r.houses_count),
    apartment_buildings: s(r.apartment_buildings),
    estimated_households: s(r.estimated_households),
    grocery_shops: s(r.grocery_shops),
    supermarkets: s(r.supermarkets),
    vegetable_shops: s(r.vegetable_shops),
    pharmacies: s(r.pharmacies),
    other_shops: s(r.other_shops),
    vacant_commercial: s(r.vacant_commercial),
    foot_traffic: r.foot_traffic,
    vehicle_traffic: r.vehicle_traffic,
    parking: r.parking,
    public_transport: r.public_transport,
    pedestrian_access: r.pedestrian_access,
    notes: r.notes,
    latitude: s(r.latitude),
    longitude: s(r.longitude),
  }
}

function toPayload(v: Values) {
  const num = (s: string) => (s.trim() === '' ? null : Number(s))
  const payload: Record<string, unknown> = {
    survey_date: v.survey_date || undefined,
    road_type: v.road_type.trim(),
    road_condition: v.road_condition,
    accessibility: v.accessibility,
    foot_traffic: v.foot_traffic,
    vehicle_traffic: v.vehicle_traffic,
    parking: v.parking,
    public_transport: v.public_transport,
    pedestrian_access: v.pedestrian_access,
    notes: v.notes,
  }
  for (const f of DECIMAL_FIELDS) payload[f] = num(v[f])
  for (const f of COUNT_FIELDS) payload[f] = num(v[f])
  const lat = num(v.latitude)
  const lng = num(v.longitude)
  if (lat !== null && lng !== null && Number.isFinite(lat) && Number.isFinite(lng)) {
    payload.latitude = lat
    payload.longitude = lng
  }
  return payload
}

const WORKABLE = ['ASSIGNED', 'IN_PROGRESS', 'CORRECTION_REQUIRED']

export default function SurveyForm() {
  const { taskId } = useParams<{ taskId?: string }>()
  return taskId ? <TaskForm key={taskId} taskId={taskId} /> : <TaskPicker />
}

/* ------------------------------------------------------------------ */
/* /survey-executive/survey  -> choose a lane                          */
/* ------------------------------------------------------------------ */
function TaskPicker() {
  const [tasks, setTasks] = useState<SurveyTask[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listAll<SurveyTask>('/surveys/my-tasks/')
      .then((t) => setTasks(t.filter((x) => WORKABLE.includes(x.status))))
      .catch((e) => {
        setTasks([])
        setError(getErrorMessage(e, 'Could not load your tasks'))
      })
  }, [])

  return (
    <Page>
      <PageHeader eyebrow="Survey Executive" title="Survey Form" description="Pick the lane you are surveying right now." />
      {error && <Alert className="mb-4">{error}</Alert>}
      {!tasks ? (
        <Spinner label="Loading tasks..." />
      ) : tasks.length === 0 ? (
        <EmptyState
          icon={ListChecks}
          title="No lanes to survey"
          description="You have no assigned lanes waiting for a response."
          action={
            <Link to="/survey-executive/tasks" className="text-sm font-semibold text-brand hover:underline">
              View all my tasks
            </Link>
          }
        />
      ) : (
        <ul className="max-w-2xl space-y-3">
          {tasks.map((t) => (
            <li key={t.id}>
              <Link to={`/survey-executive/survey/${t.id}`} className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-card hover:border-brand-300">
                <span className="min-w-0">
                  <span className="block truncate font-semibold text-slate-900">{t.lane_name}</span>
                  <span className="block truncate text-sm text-slate-500">{t.request_summary.target_name}</span>
                </span>
                <StatusBadge status={t.status} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Page>
  )
}

/* ------------------------------------------------------------------ */
/* /survey-executive/survey/:taskId                                    */
/* ------------------------------------------------------------------ */
function TaskForm({ taskId }: { taskId: string }) {
  const [task, setTask] = useState<SurveyTask | null>(null)
  const [response, setResponse] = useState<SurveyResponse | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState<'draft' | 'submit' | null>(null)
  const [submitted, setSubmitted] = useState(false)
  const [queued, setQueued] = useState<{ file: File; category: string }[]>([])
  const [category, setCategory] = useState('ROAD')
  const [view, setView] = useState<MapViewTarget | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  const {
    register,
    handleSubmit,
    reset,
    setError: setFieldError,
    clearErrors,
    setValue,
    watch,
    formState: { errors, isDirty },
  } = useForm<Values>({ defaultValues: EMPTY })

  const load = useCallback(async () => {
    try {
      const { data: t } = await api.get<SurveyTask>(`/surveys/tasks/${taskId}/`)
      setTask(t)
      if (t.response_id) {
        const { data: r } = await api.get<SurveyResponse>(`/surveys/responses/${t.response_id}/`)
        setResponse(r)
        reset(fromResponse(r))
      }
      const ext = t.lane_geometry ? extentOf(t.lane_geometry) : t.catchment_boundary ? extentOf(t.catchment_boundary) : null
      if (ext) setView({ key: 1, bounds: [[ext[1], ext[0]], [ext[3], ext[2]]] })
      else if (t.request_summary.location) setView({ key: 1, center: toLatLng(t.request_summary.location.coordinates), zoom: 16 })
      setLoadError(null)
    } catch (e) {
      setLoadError(getErrorMessage(e, 'Could not load this task'))
    }
  }, [taskId, reset])

  useEffect(() => {
    void load()
  }, [load])

  const previews = useMemo(() => queued.map((q) => URL.createObjectURL(q.file)), [queued])
  useEffect(() => () => previews.forEach(URL.revokeObjectURL), [previews])

  // Warn before leaving with unsaved edits.
  useEffect(() => {
    if (!isDirty && queued.length === 0) return
    const h = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', h)
    return () => window.removeEventListener('beforeunload', h)
  }, [isDirty, queued.length])

  const editable = !!task && WORKABLE.includes(task.status) && (response?.is_draft ?? true)

  const addFiles = (list: FileList | null) => {
    if (!list) return
    const files = Array.from(list).filter((f) => f.type.startsWith('image/'))
    setQueued((cur) => [...cur, ...files.map((file) => ({ file, category }))].slice(0, 12))
    if (fileInput.current) fileInput.current.value = ''
  }

  const captureGps = () => {
    if (!navigator.geolocation) return setError('Geolocation is not available on this device.')
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setValue('latitude', p.coords.latitude.toFixed(6), { shouldDirty: true })
        setValue('longitude', p.coords.longitude.toFixed(6), { shouldDirty: true })
      },
      () => setError('Could not read your location. Allow location access and try again.'),
      { enableHighAccuracy: true, timeout: 10_000 },
    )
  }

  /** POST /surveys/responses/ upserts the draft for this task, then queued photos are uploaded. */
  async function saveDraft(values: Values): Promise<SurveyResponse> {
    const { data } = await api.post<SurveyResponse>('/surveys/responses/', { task: Number(taskId), ...toPayload(values) })
    let latest = data
    if (queued.length) {
      const byCategory = new Map<string, File[]>()
      queued.forEach((q) => byCategory.set(q.category, [...(byCategory.get(q.category) ?? []), q.file]))
      const uploaded: SurveyPhoto[] = []
      for (const [cat, files] of byCategory) {
        const form = new FormData()
        files.forEach((f) => form.append('images', f))
        form.append('category', cat)
        const res = await api.post<SurveyPhoto[]>(`/surveys/responses/${data.id}/photos/`, form)
        uploaded.push(...res.data)
      }
      latest = { ...data, photos: [...data.photos, ...uploaded] }
      setQueued([])
    }
    setResponse(latest)
    reset(values) // clears dirty state but keeps what the user typed
    return latest
  }

  function applyServerErrors(e: unknown) {
    const data = (e as { response?: { data?: Record<string, unknown> } }).response?.data
    if (!data || typeof data !== 'object') return
    for (const [key, val] of Object.entries(data)) {
      if (key in EMPTY) setFieldError(key as Path<Values>, { message: Array.isArray(val) ? val.join(' ') : String(val) })
    }
  }

  async function onDraft(values: Values) {
    setBusy('draft')
    setError(null)
    setNotice(null)
    clearErrors()
    try {
      await saveDraft(values)
      setNotice('Draft saved. You can come back and finish later.')
      const { data: t } = await api.get<SurveyTask>(`/surveys/tasks/${taskId}/`)
      setTask(t)
    } catch (e) {
      applyServerErrors(e)
      setError(getErrorMessage(e, 'Could not save the draft'))
    } finally {
      setBusy(null)
    }
  }

  async function onSubmit(values: Values) {
    setError(null)
    setNotice(null)
    clearErrors()
    const missing = REQUIRED_FOR_SUBMIT.filter((f) => String(values[f] ?? '').trim() === '')
    if (missing.length) {
      missing.forEach((f) => setFieldError(f, { message: 'Required to submit' }))
      setError(`Fill in the highlighted fields before submitting (${missing.length} missing).`)
      return
    }
    setBusy('submit')
    try {
      const saved = await saveDraft(values)
      await api.post(`/surveys/responses/${saved.id}/submit/`)
      setSubmitted(true)
    } catch (e) {
      applyServerErrors(e)
      setError(getErrorMessage(e, 'Could not submit the response'))
    } finally {
      setBusy(null)
    }
  }

  const err = (f: keyof Values) => errors[f]?.message
  const lat = Number(watch('latitude'))
  const lng = Number(watch('longitude'))
  const hasGps = watch('latitude') !== '' && watch('longitude') !== '' && Number.isFinite(lat) && Number.isFinite(lng)

  if (loadError) {
    return (
      <Page>
        <PageHeader eyebrow="Survey Executive" title="Survey Form" />
        <Alert>{loadError}</Alert>
        <Link to="/survey-executive/tasks" className="mt-4 inline-block text-sm font-semibold text-brand hover:underline">
          Back to my tasks
        </Link>
      </Page>
    )
  }
  if (!task) {
    return (
      <Page>
        <PageHeader eyebrow="Survey Executive" title="Survey Form" />
        <Spinner label="Loading task..." />
      </Page>
    )
  }

  if (submitted) {
    return (
      <Page>
        <PageHeader eyebrow="Survey Executive" title="Response submitted" />
        <Alert tone="success">
          <span className="flex items-center gap-1.5">
            <CheckCircle2 className="h-4 w-4" aria-hidden /> {task.lane_name} was sent to the survey manager for review.
          </span>
        </Alert>
        <Link
          to="/survey-executive/tasks"
          className="mt-4 inline-flex h-12 items-center justify-center rounded-lg bg-accent px-6 text-base font-semibold text-brand-900 hover:bg-accent-500"
        >
          Back to my tasks
        </Link>
      </Page>
    )
  }

  return (
    <Page>
      <PageHeader
        eyebrow="Survey Executive"
        title={task.lane_name}
        description={`${task.request_summary.target_name}${task.request_summary.purpose ? ` — ${task.request_summary.purpose}` : ''}`}
        actions={
          <div className="flex items-center gap-2">
            <PriorityBadge priority={task.priority} />
            <StatusBadge status={task.status} />
          </div>
        }
      />

      {task.instructions && <Alert tone="info" className="mb-4">{task.instructions}</Alert>}
      {task.status === 'CORRECTION_REQUIRED' && response?.review_comment && (
        <Alert tone="warning" className="mb-4">
          <p className="flex items-center gap-1.5 font-semibold">
            <MessageSquareWarning className="h-4 w-4" aria-hidden /> Correction requested
          </p>
          <p className="mt-1">{response.review_comment}</p>
        </Alert>
      )}
      {!editable && (
        <Alert tone="info" className="mb-4">
          This lane is {humanize(task.status)} — the form is read-only.
          {response?.review_comment && <> Manager comment: “{response.review_comment}”</>}
        </Alert>
      )}
      {task.due_date && <p className="mb-4 text-xs text-slate-500">Due {formatDate(task.due_date)}</p>}

      <form noValidate onSubmit={(e) => e.preventDefault()} className="grid gap-6 lg:grid-cols-3">
        <fieldset disabled={!editable || !!busy} className="min-w-0 space-y-6 lg:col-span-2">
          <Card>
            <CardHeader title="Survey basics" />
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <Input label="Survey date" type="date" max={TODAY()} error={err('survey_date')} {...register('survey_date')} />
              <div>
                <Input label="Road type" list="road-types" placeholder="Main road, internal street..." error={err('road_type')} {...register('road_type')} />
                <datalist id="road-types">
                  {['Main road', 'Arterial road', 'Internal street', 'Service lane', 'Bylane'].map((t) => (
                    <option key={t} value={t} />
                  ))}
                </datalist>
              </div>
              <Input label="Road width (ft)" type="number" inputMode="decimal" step="any" min={0} error={err('road_width')} {...register('road_width')} />
              <Select label="Road condition" placeholder="Select" options={CONDITION} error={err('road_condition')} {...register('road_condition')} />
              <Select label="Accessibility" placeholder="Select" options={ACCESS} error={err('accessibility')} {...register('accessibility')} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader title="Residential &amp; commercial counts" description="Count what you can see along the lane. Enter 0 if none." />
            <CardContent className="grid grid-cols-2 gap-4 sm:grid-cols-3">
              {COUNT_FIELDS.map((f) => (
                <Input
                  key={f}
                  label={COUNT_LABELS[f]}
                  type="number"
                  inputMode="numeric"
                  min={0}
                  step={1}
                  error={err(f)}
                  {...register(f)}
                />
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader title="Movement" />
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <Select label="Foot traffic" placeholder="Select" options={LEVELS} error={err('foot_traffic')} {...register('foot_traffic')} />
              <Select label="Vehicle traffic" placeholder="Select" options={LEVELS} error={err('vehicle_traffic')} {...register('vehicle_traffic')} />
              <Select label="Parking" placeholder="Select" options={PARKING} error={err('parking')} {...register('parking')} />
              <Select label="Public transport" placeholder="Select" options={TRANSPORT} error={err('public_transport')} {...register('public_transport')} />
              <Select label="Pedestrian access" placeholder="Select" options={PEDESTRIAN} error={err('pedestrian_access')} {...register('pedestrian_access')} />
              <div className="sm:col-span-2">
                <Textarea label="Notes" placeholder="Peak hours, customer profile, obstructions..." error={err('notes')} {...register('notes')} />
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader title="Photos" description="Road, buildings and shops along the lane. Up to 12, 10 MB each." />
            <CardContent className="space-y-3">
              {response && response.photos.length > 0 && (
                <ul className="grid grid-cols-3 gap-2 sm:grid-cols-5">
                  {response.photos.map((p) => (
                    <li key={p.id} className="relative">
                      <img src={mediaUrl(p.image)} alt={p.caption || p.category} className="aspect-square w-full rounded-lg object-cover ring-1 ring-slate-200" />
                      <Badge className="absolute bottom-1 left-1 bg-white/90">{humanize(p.category)}</Badge>
                    </li>
                  ))}
                </ul>
              )}
              {editable && (
                <>
                  <div className="flex flex-wrap items-end gap-3">
                    <div className="w-40">
                      <Select aria-label="Photo category" value={category} onChange={(e) => setCategory(e.target.value)} options={PHOTO_CATEGORIES} />
                    </div>
                    <input ref={fileInput} type="file" accept="image/*" multiple capture="environment" hidden onChange={(e) => addFiles(e.target.files)} />
                    <Button variant="secondary" size="lg" onClick={() => fileInput.current?.click()} disabled={queued.length >= 12}>
                      <Camera className="h-5 w-5" /> Add photos
                    </Button>
                  </div>
                  {queued.length > 0 && (
                    <ul className="grid grid-cols-3 gap-2 sm:grid-cols-5">
                      {queued.map((q, i) => (
                        <li key={`${q.file.name}-${i}`} className="relative">
                          <img src={previews[i]} alt={q.file.name} className="aspect-square w-full rounded-lg object-cover ring-2 ring-accent" />
                          <Badge tone="accent" className="absolute bottom-1 left-1">{humanize(q.category)}</Badge>
                          <button
                            type="button"
                            aria-label={`Remove ${q.file.name}`}
                            onClick={() => setQueued((cur) => cur.filter((_, j) => j !== i))}
                            className="absolute -right-1.5 -top-1.5 rounded-full bg-rose-600 p-1 text-white shadow"
                          >
                            <X className="h-3 w-3" />
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                  {queued.length > 0 && <p className="text-xs text-slate-500">Queued photos upload when you save the draft or submit.</p>}
                </>
              )}
            </CardContent>
          </Card>
        </fieldset>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Lane map" />
            <CardContent className="space-y-3">
              <ChennaiMap className="h-56" zoom={13} scrollWheelZoom={false}>
                <MapViewController target={view} />
                {task.catchment_boundary && (
                  <GeoJSON data={task.catchment_boundary as unknown as GeoJsonObject} style={{ color: '#94A3B8', weight: 2, dashArray: '6 6', fillOpacity: 0 }} />
                )}
                {task.lane_geometry && (
                  <GeoJSON data={task.lane_geometry as unknown as GeoJsonObject} style={{ color: '#782B90', weight: 3, fillColor: '#FFF200', fillOpacity: 0.2 }} />
                )}
                {task.request_summary.location && <Marker position={toLatLng(task.request_summary.location.coordinates)} />}
                {hasGps && <Marker position={[lat, lng]} />}
              </ChennaiMap>
              <fieldset disabled={!editable || !!busy} className="space-y-3">
                <Button variant="secondary" className="w-full" onClick={captureGps}>
                  <LocateFixed className="h-4 w-4" /> {hasGps ? 'Update my GPS' : 'Capture my GPS'}
                </Button>
                <div className="grid grid-cols-2 gap-3">
                  <Input label="Latitude" type="number" step="any" inputMode="decimal" {...register('latitude')} />
                  <Input label="Longitude" type="number" step="any" inputMode="decimal" {...register('longitude')} />
                </div>
              </fieldset>
            </CardContent>
          </Card>

          {error && <Alert>{error}</Alert>}
          {notice && <Alert tone="success">{notice}</Alert>}
          {response && response.is_draft && response.missing_for_submit.length > 0 && (
            <p className="text-xs text-slate-500">Still needed to submit: {response.missing_for_submit.map(humanize).join(', ')}.</p>
          )}

          {editable && (
            <div className={cn('sticky bottom-0 -mx-4 space-y-2 border-t border-slate-200 bg-surface-muted/95 p-4 backdrop-blur lg:static lg:mx-0 lg:border-0 lg:bg-transparent lg:p-0')}>
              <Button variant="accent" size="lg" className="w-full" loading={busy === 'submit'} disabled={busy === 'draft'} onClick={handleSubmit(onSubmit)}>
                <Send className="h-4 w-4" /> Submit for review
              </Button>
              <Button variant="secondary" size="lg" className="w-full" loading={busy === 'draft'} disabled={busy === 'submit'} onClick={handleSubmit(onDraft)}>
                <Save className="h-4 w-4" /> Save draft
              </Button>
            </div>
          )}
        </div>
      </form>
    </Page>
  )
}
