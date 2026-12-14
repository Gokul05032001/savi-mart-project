import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Marker, Popup } from 'react-leaflet'
import { CalendarClock, CheckCircle2, ClipboardList, FilePlus2, MapPin, Play, RefreshCw } from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { PriorityBadge } from '@/components/PriorityBadge'
import { ChennaiMap } from '@/components/map/ChennaiMap'
import { MapViewController, type MapViewTarget } from '@/components/map/MapViewController'
import { numberedIcon } from '@/components/map/markers'
import { Alert, Badge, Button, Card, EmptyState, Modal, Spinner, StatusBadge, Textarea } from '@/components/ui'
import { api, getErrorMessage, listAll } from '@/services/api'
import { cn, formatDate, toLatLng } from '@/lib/utils'
import type { ScoutingAssignment } from '@/types'

type Filter = 'active' | 'done' | 'all'

/** Pin location: the hotspot when targeted, otherwise the area centre. */
function pinOf(a: ScoutingAssignment): [number, number] | null {
  const c = a.hotspot_summary?.location?.coordinates ?? a.area_summary.center?.coordinates
  return c ? toLatLng(c) : null
}

export default function MyAssignments() {
  const [items, setItems] = useState<ScoutingAssignment[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [filter, setFilter] = useState<Filter>('active')
  const [activeId, setActiveId] = useState<number | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [completing, setCompleting] = useState<ScoutingAssignment | null>(null)
  const [view, setView] = useState<MapViewTarget | null>(null)
  const viewKey = useRef(0)

  const load = useCallback(async () => {
    try {
      setItems(await listAll<ScoutingAssignment>('/scouting/my-assignments/', { ordering: '-created_at' }))
      setError(null)
    } catch (e) {
      setItems((cur) => cur ?? [])
      setError(getErrorMessage(e, 'Could not load your assignments'))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const visible = useMemo(() => {
    const list = items ?? []
    if (filter === 'active') return list.filter((a) => a.status === 'PENDING' || a.status === 'IN_PROGRESS')
    if (filter === 'done') return list.filter((a) => a.status === 'COMPLETED' || a.status === 'CANCELLED')
    return list
  }, [items, filter])

  const focus = (a: ScoutingAssignment) => {
    setActiveId(a.id)
    const p = pinOf(a)
    if (p) {
      viewKey.current += 1
      setView({ key: viewKey.current, center: p, zoom: a.hotspot_summary ? 16 : 14 })
    }
  }

  async function patch(a: ScoutingAssignment, body: Record<string, unknown>, success: string) {
    setBusyId(a.id)
    setError(null)
    try {
      await api.patch(`/scouting/assignments/${a.id}/`, body)
      setNotice(success)
      await load()
      return true
    } catch (e) {
      setError(getErrorMessage(e, 'Could not update the assignment'))
      return false
    } finally {
      setBusyId(null)
    }
  }

  const counts = {
    active: (items ?? []).filter((a) => a.status === 'PENDING' || a.status === 'IN_PROGRESS').length,
    done: (items ?? []).filter((a) => a.status === 'COMPLETED' || a.status === 'CANCELLED').length,
    all: items?.length ?? 0,
  }

  return (
    <Page>
      <PageHeader
        eyebrow="BD Executive"
        title="My Assignments"
        description="Areas and hotspots your manager wants you to scout. Start one, register properties, then mark it complete."
        actions={
          <Button variant="secondary" onClick={() => void load()}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
        }
      />

      {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}
      {error && <Alert className="mb-4">{error}</Alert>}

      <div className="mb-4 flex gap-2">
        {(['active', 'done', 'all'] as Filter[]).map((f) => (
          <button
            key={f}
            type="button"
            onClick={() => setFilter(f)}
            className={cn(
              'rounded-full px-4 py-2 text-sm font-semibold ring-1 ring-inset transition',
              filter === f ? 'bg-brand text-white ring-brand' : 'bg-white text-slate-600 ring-slate-300 hover:bg-brand-50',
            )}
          >
            {f === 'active' ? 'Active' : f === 'done' ? 'Finished' : 'All'} ({counts[f]})
          </button>
        ))}
      </div>

      {!items ? (
        <div className="py-16 text-center">
          <Spinner label="Loading assignments..." />
        </div>
      ) : visible.length === 0 ? (
        <EmptyState
          icon={ClipboardList}
          title={filter === 'active' ? 'Nothing to scout right now' : 'No assignments here'}
          description="When your BD manager assigns you an area or hotspot it will show up here with its location on the map."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-5">
          <div className="lg:order-2 lg:col-span-3">
            <div className="sticky top-2">
              <ChennaiMap className="h-64 sm:h-80 lg:h-[560px]" zoom={11}>
                <MapViewController target={view} />
                {visible.map((a, i) => {
                  const p = pinOf(a)
                  if (!p) return null
                  return (
                    <Marker
                      key={a.id}
                      position={p}
                      icon={numberedIcon(i + 1, a.id === activeId)}
                      zIndexOffset={a.id === activeId ? 1000 : 0}
                      eventHandlers={{ click: () => setActiveId(a.id) }}
                    >
                      <Popup>
                        <strong>{a.hotspot_summary?.name ?? a.area_summary.name}</strong>
                        <br />
                        {a.hotspot_summary ? `${a.area_summary.name} · ` : ''}
                        {a.area_summary.pincode}
                        {a.hotspot_summary?.reason && (
                          <>
                            <br />
                            {a.hotspot_summary.reason}
                          </>
                        )}
                      </Popup>
                    </Marker>
                  )
                })}
              </ChennaiMap>
            </div>
          </div>

          <ul className="space-y-4 lg:order-1 lg:col-span-2">
            {visible.map((a, i) => {
              const isActive = a.id === activeId
              const busy = busyId === a.id
              const overdue = a.due_date && a.status !== 'COMPLETED' && a.status !== 'CANCELLED' && new Date(a.due_date) < new Date(new Date().toDateString())
              return (
                <li key={a.id}>
                  <Card className={cn('transition', isActive && 'ring-2 ring-brand')}>
                    <div className="space-y-3 p-4">
                      <button type="button" onClick={() => focus(a)} className="flex w-full items-start gap-3 text-left">
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-[3px] border-brand bg-accent text-sm font-extrabold text-brand">
                          {i + 1}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-base font-semibold text-slate-900">{a.area_summary.name}</span>
                          {a.hotspot_summary && (
                            <span className="mt-0.5 flex items-center gap-1 text-sm text-slate-600">
                              <MapPin className="h-3.5 w-3.5 text-brand" aria-hidden /> {a.hotspot_summary.name}
                            </span>
                          )}
                        </span>
                        <StatusBadge status={a.status} />
                      </button>

                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <PriorityBadge priority={a.priority} />
                        {a.due_date && (
                          <Badge tone={overdue ? 'danger' : 'neutral'}>
                            <CalendarClock className="h-3 w-3" aria-hidden /> Due {formatDate(a.due_date)}
                          </Badge>
                        )}
                        <Badge>{a.properties_count} registered</Badge>
                        {a.analysis_summary?.overall_score != null && <Badge tone="brand">Area score {Math.round(a.analysis_summary.overall_score)}</Badge>}
                      </div>

                      {a.instructions && <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">{a.instructions}</p>}
                      {a.hotspot_summary?.reason && <p className="text-xs text-slate-500">Why here: {a.hotspot_summary.reason}</p>}
                      {a.notes && <p className="text-xs italic text-slate-500">Your notes: {a.notes}</p>}

                      <div className="flex flex-wrap gap-2">
                        {a.status === 'PENDING' && (
                          <Button className="h-11 flex-1" loading={busy} onClick={() => patch(a, { status: 'IN_PROGRESS' }, `Started scouting ${a.area_summary.name}.`)}>
                            <Play className="h-4 w-4" /> Start
                          </Button>
                        )}
                        {(a.status === 'PENDING' || a.status === 'IN_PROGRESS') && (
                          <Link
                            to={`/bd-executive/register-property?assignment=${a.id}`}
                            className="inline-flex h-11 flex-1 items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                          >
                            <FilePlus2 className="h-4 w-4" /> Register property
                          </Link>
                        )}
                        {a.status === 'IN_PROGRESS' && (
                          <Button className="h-11 flex-1" variant="accent" onClick={() => setCompleting(a)}>
                            <CheckCircle2 className="h-4 w-4" /> Complete
                          </Button>
                        )}
                      </div>
                    </div>
                  </Card>
                </li>
              )
            })}
          </ul>
        </div>
      )}

      {completing && (
        <CompleteModal
          assignment={completing}
          onClose={() => setCompleting(null)}
          onSubmit={async (notes) => {
            const ok = await patch(
              completing,
              { status: 'COMPLETED', ...(notes.trim() ? { notes } : {}) },
              `Completed scouting ${completing.area_summary.name}.`,
            )
            if (ok) setCompleting(null)
          }}
          busy={busyId === completing.id}
        />
      )}
    </Page>
  )
}

function CompleteModal({
  assignment,
  onClose,
  onSubmit,
  busy,
}: {
  assignment: ScoutingAssignment
  onClose: () => void
  onSubmit: (notes: string) => void
  busy: boolean
}) {
  const [notes, setNotes] = useState(assignment.notes ?? '')
  return (
    <Modal
      open
      onClose={onClose}
      title="Complete assignment"
      description={`${assignment.area_summary.name} — ${assignment.properties_count} propert${assignment.properties_count === 1 ? 'y' : 'ies'} registered.`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="accent" loading={busy} onClick={() => onSubmit(notes)}>
            <CheckCircle2 className="h-4 w-4" /> Mark complete
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        {assignment.properties_count === 0 && (
          <Alert tone="warning">You have not registered any property for this assignment yet.</Alert>
        )}
        <Textarea label="Field notes (optional)" rows={4} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="What did you find on the ground?" />
      </div>
    </Modal>
  )
}
