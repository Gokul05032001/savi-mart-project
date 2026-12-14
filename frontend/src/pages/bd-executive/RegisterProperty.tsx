import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Marker, useMapEvents } from 'react-leaflet'
import { Camera, CheckCircle2, LocateFixed, MapPin, Send, X } from 'lucide-react'
import { ChennaiMap } from '@/components/map/ChennaiMap'
import { MapViewController, type MapViewTarget } from '@/components/map/MapViewController'
import { Page, PageHeader } from '@/components/PageHeader'
import { Alert, Button, Card, CardContent, CardHeader, Input, Select, Textarea } from '@/components/ui'
import { api, getErrorMessage, listAll } from '@/services/api'
import { cn, humanize, toLatLng } from '@/lib/utils'
import type { Property, ScoutingAssignment } from '@/types'

/** Optional numeric input. */
const optionalNumber = z.number({ invalid_type_error: 'Enter a number' }).min(0, 'Cannot be negative').optional()
/** react-hook-form option: empty string -> undefined. */
const blankToUndefined = { setValueAs: (v: unknown) => (v === '' || v == null ? undefined : Number(v)) }

/** Field names mirror backend `PropertyWriteSerializer`. */
const schema = z.object({
  reference_name: z.string().trim().min(3, 'Enter a property name'),
  address: z.string().trim().min(5, 'Enter the street address'),
  locality: z.string().trim().min(2, 'Enter the locality'),
  pincode: z.string().regex(/^\d{6}$/, 'Pincode must be 6 digits'),
  latitude: z.coerce.number({ invalid_type_error: 'Pick a location on the map' }).min(12.5, 'Outside Chennai').max(13.6, 'Outside Chennai'),
  longitude: z.coerce.number({ invalid_type_error: 'Pick a location on the map' }).min(79.9, 'Outside Chennai').max(80.6, 'Outside Chennai'),
  monthly_rent: optionalNumber,
  building_area_sqft: z.coerce.number({ invalid_type_error: 'Enter the size' }).positive('Size must be greater than 0'),
  frontage_ft: optionalNumber,
  road_width_ft: optionalNumber,
  floor: z.string().trim().optional(),
  property_type: z.string().optional(),
  road_accessibility: z.string().optional(),
  parking_available: z.boolean().optional(),
  occupancy_status: z.enum(['VACANT', 'OCCUPIED']),
  owner_contact: z.string().trim().optional(),
  comments: z.string().trim().optional(),
})

type FormInput = z.input<typeof schema>
type FormOutput = z.output<typeof schema>

const PROPERTY_TYPES = ['SHOP', 'SHOWROOM', 'STANDALONE_BUILDING', 'WAREHOUSE', 'OFFICE_SPACE', 'OTHER']
const ACCESSIBILITY = ['EXCELLENT', 'GOOD', 'FAIR', 'POOR']

interface DuplicateMatch {
  id: number
  reference_name: string
  address: string
  status: string
  distance_m: number
  is_likely_duplicate: boolean
}

function LocationPicker({ onPick, position }: { onPick: (lat: number, lng: number) => void; position: [number, number] | null }) {
  useMapEvents({
    click(e) {
      onPick(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)))
    },
  })
  return position ? <Marker position={position} /> : null
}

const DEFAULTS: Partial<FormInput> = { occupancy_status: 'VACANT', parking_available: false }

export default function RegisterProperty() {
  const [params] = useSearchParams()
  const [assignments, setAssignments] = useState<ScoutingAssignment[]>([])
  const [assignmentId, setAssignmentId] = useState(params.get('assignment') ?? '')
  const [photos, setPhotos] = useState<File[]>([])
  const [savedId, setSavedId] = useState<number | null>(null)
  const [submitted, setSubmitted] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [duplicates, setDuplicates] = useState<DuplicateMatch[] | null>(null)
  const [nearby, setNearby] = useState<DuplicateMatch[]>([])
  const [busy, setBusy] = useState<'draft' | 'submit' | null>(null)
  const [view, setView] = useState<MapViewTarget | null>(null)
  const viewKey = useRef(0)
  const fileInput = useRef<HTMLInputElement>(null)

  const {
    register,
    handleSubmit,
    setValue,
    getValues,
    watch,
    reset,
    formState: { errors },
  } = useForm<FormInput, unknown, FormOutput>({ resolver: zodResolver(schema), defaultValues: DEFAULTS })

  const lat = Number(watch('latitude'))
  const lng = Number(watch('longitude'))
  const hasPin = Number.isFinite(lat) && Number.isFinite(lng) && !!lat && !!lng
  const position: [number, number] | null = hasPin ? [lat, lng] : null

  const moveTo = (center: [number, number], zoom = 16) => {
    viewKey.current += 1
    setView({ key: viewKey.current, center, zoom })
  }

  // ---- scouting assignments I can register against ----
  useEffect(() => {
    listAll<ScoutingAssignment>('/scouting/my-assignments/')
      .then((list) => setAssignments(list.filter((a) => a.status === 'PENDING' || a.status === 'IN_PROGRESS')))
      .catch(() => setAssignments([]))
  }, [])

  const assignment = useMemo(
    () => assignments.find((a) => String(a.id) === assignmentId) ?? null,
    [assignments, assignmentId],
  )

  // Pre-fill locality / pincode and centre the map when an assignment is chosen.
  useEffect(() => {
    if (!assignment) return
    const { area_summary: area, hotspot_summary: hotspot } = assignment
    if (!getValues('locality')) setValue('locality', area.locality || area.name)
    if (!getValues('pincode') && area.pincode) setValue('pincode', area.pincode)
    const c = hotspot?.location?.coordinates ?? area.center?.coordinates
    if (c) moveTo(toLatLng(c), hotspot ? 16 : 14)
  }, [assignment, getValues, setValue])

  // ---- advisory duplicate check once a pin exists ----
  useEffect(() => {
    if (!hasPin || savedId) return setNearby([])
    let cancelled = false
    const t = setTimeout(async () => {
      try {
        const { data } = await api.post<{ matches: DuplicateMatch[] }>('/properties/check-duplicate/', {
          latitude: lat,
          longitude: lng,
          reference_name: getValues('reference_name') ?? '',
          address: getValues('address') ?? '',
        })
        if (!cancelled) setNearby(data.matches ?? [])
      } catch {
        if (!cancelled) setNearby([])
      }
    }, 700)
    return () => {
      cancelled = true
      clearTimeout(t)
    }
  }, [hasPin, lat, lng, savedId, getValues])

  const pick = (la: number, ln: number) => {
    setValue('latitude', la, { shouldValidate: true })
    setValue('longitude', ln, { shouldValidate: true })
  }

  const useMyLocation = () => {
    if (!navigator.geolocation) return setError('Geolocation is not available on this device.')
    navigator.geolocation.getCurrentPosition(
      (p) => {
        pick(Number(p.coords.latitude.toFixed(6)), Number(p.coords.longitude.toFixed(6)))
        moveTo([p.coords.latitude, p.coords.longitude], 17)
      },
      () => setError('Could not read your location. Allow location access or tap the map instead.'),
      { enableHighAccuracy: true, timeout: 10_000 },
    )
  }

  const addFiles = (list: FileList | null) => {
    if (!list) return
    setPhotos((cur) => [...cur, ...Array.from(list).filter((f) => f.type.startsWith('image/'))].slice(0, 10))
    if (fileInput.current) fileInput.current.value = ''
  }
  const previews = useMemo(() => photos.map((f) => URL.createObjectURL(f)), [photos])
  useEffect(() => () => previews.forEach(URL.revokeObjectURL), [previews])

  /** Create (or update) the draft, then upload queued photos. Returns the property id. */
  async function persist(values: FormOutput): Promise<number> {
    const payload = {
      ...values,
      owner_contact: values.owner_contact || undefined,
      comments: values.comments || undefined,
      floor: values.floor || undefined,
      property_type: values.property_type || undefined,
      road_accessibility: values.road_accessibility || undefined,
      scouting_assignment: assignmentId ? Number(assignmentId) : null,
    }
    let id = savedId
    if (id) {
      await api.patch(`/properties/${id}/`, payload)
    } else {
      const { data } = await api.post<Property>('/properties/', payload)
      id = data.id
      setSavedId(id)
    }
    if (photos.length) {
      const form = new FormData()
      photos.forEach((f) => form.append('images', f))
      await api.post(`/properties/${id}/photos/`, form)
      setPhotos([])
    }
    return id
  }

  async function run(values: FormOutput, mode: 'draft' | 'submit', confirmDuplicate = false) {
    setBusy(mode)
    setError(null)
    setDuplicates(null)
    try {
      const id = await persist(values)
      if (mode === 'submit') {
        await api.post(`/properties/${id}/submit/`, { confirm_duplicate: confirmDuplicate })
        setSubmitted(true)
      }
      setSavedId(id)
      if (mode === 'draft') setSubmitted(false)
    } catch (e) {
      const data = (e as { response?: { data?: { code?: string; duplicates?: DuplicateMatch[]; property_id?: number } } }).response?.data
      if (data?.property_id) setSavedId(data.property_id)
      if (data?.code === 'duplicate_property') setDuplicates(data.duplicates ?? [])
      setError(getErrorMessage(e, 'Could not save the property'))
    } finally {
      setBusy(null)
    }
  }

  const resetAll = () => {
    reset(DEFAULTS)
    setPhotos([])
    setSavedId(null)
    setSubmitted(false)
    setDuplicates(null)
    setError(null)
    setAssignmentId('')
  }

  if (savedId && submitted) {
    return (
      <Page>
        <PageHeader eyebrow="BD Executive" title="Property submitted" />
        <Alert tone="success">
          Property #{savedId} was submitted and queued for evaluation. Your BD manager can now review it.
        </Alert>
        <div className="mt-4 flex flex-wrap gap-3">
          <Button variant="accent" size="lg" onClick={resetAll}>
            Register another
          </Button>
          <Link
            to="/bd-executive/assignments"
            className="inline-flex h-12 items-center justify-center rounded-lg border border-slate-300 bg-white px-6 text-base font-semibold text-slate-700 hover:bg-slate-50"
          >
            Back to assignments
          </Link>
        </div>
      </Page>
    )
  }

  return (
    <Page>
      <PageHeader
        eyebrow="BD Executive"
        title="Register Property"
        description="Capture the essentials of a property you scouted. Tap the map to drop the pin, add photos, then submit."
      />

      <form noValidate className="grid gap-6 lg:grid-cols-5" onSubmit={(e) => e.preventDefault()}>
        <div className="space-y-6 lg:col-span-3">
          <Card>
            <CardHeader title="Property details" />
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <Select
                  label="Scouting assignment"
                  hint="Optional — links this property to the assignment you are working on."
                  value={assignmentId}
                  onChange={(e) => setAssignmentId(e.target.value)}
                  placeholder="Not linked to an assignment"
                  options={assignments.map((a) => ({
                    value: String(a.id),
                    label: `${a.area_summary.name}${a.hotspot_summary ? ` — ${a.hotspot_summary.name}` : ''}`,
                  }))}
                />
              </div>
              <div className="sm:col-span-2">
                <Input label="Property name" placeholder="e.g. Ground floor, 14 Usman Road" error={errors.reference_name?.message} {...register('reference_name')} />
              </div>
              <div className="sm:col-span-2">
                <Input label="Address" placeholder="Street, door number" error={errors.address?.message} {...register('address')} />
              </div>
              <Input label="Locality" placeholder="T. Nagar" error={errors.locality?.message} {...register('locality')} />
              <Input label="Pincode" inputMode="numeric" maxLength={6} placeholder="600017" error={errors.pincode?.message} {...register('pincode')} />
              <Input label="Monthly rent (INR)" type="number" inputMode="numeric" min={0} error={errors.monthly_rent?.message} {...register('monthly_rent', blankToUndefined)} />
              <Input label="Built-up area (sq ft)" type="number" inputMode="numeric" min={0} error={errors.building_area_sqft?.message} {...register('building_area_sqft')} />
              <Input label="Frontage (ft)" type="number" inputMode="decimal" min={0} step="any" error={errors.frontage_ft?.message} {...register('frontage_ft', blankToUndefined)} />
              <Input label="Road width (ft)" type="number" inputMode="decimal" min={0} step="any" error={errors.road_width_ft?.message} {...register('road_width_ft', blankToUndefined)} />
              <Input label="Floor" placeholder="Ground" {...register('floor')} />
              <Select
                label="Property type"
                placeholder="Select type"
                options={PROPERTY_TYPES.map((t) => ({ value: t, label: humanize(t) }))}
                {...register('property_type')}
              />
              <Select
                label="Road accessibility"
                placeholder="Select"
                options={ACCESSIBILITY.map((t) => ({ value: t, label: humanize(t) }))}
                {...register('road_accessibility')}
              />
              <Select
                label="Occupancy"
                options={[
                  { value: 'VACANT', label: 'Vacant' },
                  { value: 'OCCUPIED', label: 'Occupied' },
                ]}
                error={errors.occupancy_status?.message}
                {...register('occupancy_status')}
              />
              <Input label="Owner contact" placeholder="Name / phone" {...register('owner_contact')} />
              <label className="flex h-10 items-center gap-2 self-end text-sm font-medium text-slate-700">
                <input type="checkbox" className="h-5 w-5 rounded border-slate-300 text-brand focus:ring-brand" {...register('parking_available')} />
                Parking available
              </label>
              <div className="sm:col-span-2">
                <Textarea label="Comments" placeholder="Visibility, landlord expectations, nearby anchors..." {...register('comments')} />
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader title="Photos" description="Front, interior and street view help the evaluation. Up to 10, 10 MB each." />
            <CardContent className="space-y-3">
              <input ref={fileInput} type="file" accept="image/*" multiple capture="environment" hidden onChange={(e) => addFiles(e.target.files)} />
              <Button variant="secondary" size="lg" className="w-full sm:w-auto" onClick={() => fileInput.current?.click()} disabled={photos.length >= 10}>
                <Camera className="h-5 w-5" /> Add photos
              </Button>
              {photos.length > 0 && (
                <ul className="grid grid-cols-3 gap-2 sm:grid-cols-5">
                  {photos.map((f, i) => (
                    <li key={`${f.name}-${i}`} className="relative">
                      <img src={previews[i]} alt={f.name} className="aspect-square w-full rounded-lg object-cover ring-1 ring-slate-200" />
                      <button
                        type="button"
                        aria-label={`Remove ${f.name}`}
                        onClick={() => setPhotos((cur) => cur.filter((_, j) => j !== i))}
                        className="absolute -right-1.5 -top-1.5 rounded-full bg-rose-600 p-1 text-white shadow"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardHeader title="Location" description="Tap the map to set coordinates." />
            <CardContent className="space-y-4">
              <ChennaiMap className="h-72" zoom={12} scrollWheelZoom={false}>
                <MapViewController target={view} />
                <LocationPicker position={position} onPick={pick} />
              </ChennaiMap>
              <Button variant="secondary" className="w-full" onClick={useMyLocation}>
                <LocateFixed className="h-4 w-4" /> Use my current location
              </Button>
              <div className="grid grid-cols-2 gap-3">
                <Input label="Latitude" type="number" step="any" inputMode="decimal" error={errors.latitude?.message} {...register('latitude')} />
                <Input label="Longitude" type="number" step="any" inputMode="decimal" error={errors.longitude?.message} {...register('longitude')} />
              </div>
              {!position && (
                <p className="flex items-center gap-1.5 text-xs text-slate-500">
                  <MapPin className="h-3.5 w-3.5" aria-hidden /> No pin placed yet.
                </p>
              )}
              {nearby.length > 0 && (
                <Alert tone="warning">
                  <p className="font-semibold">Already registered nearby</p>
                  <ul className="mt-1 list-disc pl-4 text-xs">
                    {nearby.slice(0, 3).map((m) => (
                      <li key={m.id}>
                        {m.reference_name} · {Math.round(m.distance_m)} m away
                      </li>
                    ))}
                  </ul>
                </Alert>
              )}
            </CardContent>
          </Card>

          {error && (
            <Alert>
              <p>{error}</p>
              {duplicates && duplicates.length > 0 && (
                <ul className="mt-2 list-disc pl-4 text-xs">
                  {duplicates.map((d) => (
                    <li key={d.id}>
                      {d.reference_name} ({Math.round(d.distance_m)} m){d.is_likely_duplicate ? ' — likely duplicate' : ''}
                    </li>
                  ))}
                </ul>
              )}
            </Alert>
          )}
          {savedId && !submitted && !error && (
            <Alert tone="success">
              <span className="flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4" aria-hidden /> Draft #{savedId} saved. You can keep editing or submit it.
              </span>
            </Alert>
          )}

          <div className={cn('sticky bottom-0 -mx-4 space-y-2 border-t border-slate-200 bg-surface-muted/95 p-4 backdrop-blur sm:static sm:mx-0 sm:border-0 sm:bg-transparent sm:p-0')}>
            {duplicates && duplicates.length > 0 && (
              <Button
                variant="danger"
                size="lg"
                className="w-full"
                loading={busy === 'submit'}
                onClick={handleSubmit((v) => run(v, 'submit', true))}
              >
                Submit anyway
              </Button>
            )}
            <Button variant="accent" size="lg" className="w-full" loading={busy === 'submit'} disabled={busy === 'draft'} onClick={handleSubmit((v) => run(v, 'submit'))}>
              <Send className="h-4 w-4" /> Save &amp; submit
            </Button>
            <Button variant="secondary" size="lg" className="w-full" loading={busy === 'draft'} disabled={busy === 'submit'} onClick={handleSubmit((v) => run(v, 'draft'))}>
              Save as draft
            </Button>
          </div>
        </div>
      </form>
    </Page>
  )
}
