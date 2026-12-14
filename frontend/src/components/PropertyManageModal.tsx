import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { GitCompare, Sparkles } from 'lucide-react'
import { Alert, Badge, Button, Input, Modal, Select, Spinner, StatusBadge, Textarea } from '@/components/ui'
import { api, getErrorMessage, mediaUrl } from '@/services/api'
import { formatINR, formatNumber, humanize } from '@/lib/utils'
import { PRIORITIES, type Priority, type PropertyDetail, type PropertyStatus } from '@/types'

/** Mirrors backend `properties.services`. */
const REASON_REQUIRED: PropertyStatus[] = ['MORE_INFO_REQUIRED', 'REJECTED', 'ON_HOLD']
const CATCHMENT_REQUESTABLE: PropertyStatus[] = ['UNDER_REVIEW', 'SHORTLISTED', 'APPROVED', 'CATCHMENT_STUDY_COMPLETED']

interface Props {
  propertyId: number
  onClose: () => void
  /** Called after any successful mutation so the list can refresh. */
  onChanged: () => void
}

export function PropertyManageModal({ propertyId, onClose, onChanged }: Props) {
  const [prop, setProp] = useState<PropertyDetail | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  // status change
  const [nextStatus, setNextStatus] = useState('')
  const [reason, setReason] = useState('')
  const [changing, setChanging] = useState(false)

  // catchment request
  const [purpose, setPurpose] = useState('')
  const [priority, setPriority] = useState<Priority>('MEDIUM')
  const [instructions, setInstructions] = useState('')
  const [requesting, setRequesting] = useState(false)

  const [evaluating, setEvaluating] = useState(false)

  const load = useCallback(async () => {
    try {
      const { data } = await api.get<PropertyDetail>(`/properties/${propertyId}/`)
      setProp(data)
      setLoadError(null)
    } catch (e) {
      setLoadError(getErrorMessage(e, 'Could not load the property'))
    }
  }, [propertyId])

  useEffect(() => {
    void load()
  }, [load])

  async function changeStatus() {
    if (!nextStatus) return
    setChanging(true)
    setError(null)
    setNotice(null)
    try {
      await api.post(`/properties/${propertyId}/status/`, { status: nextStatus, reason })
      setNotice(`Status changed to ${humanize(nextStatus)}.`)
      setNextStatus('')
      setReason('')
      await load()
      onChanged()
    } catch (e) {
      setError(getErrorMessage(e, 'Could not change the status'))
    } finally {
      setChanging(false)
    }
  }

  async function requestCatchment() {
    setRequesting(true)
    setError(null)
    setNotice(null)
    try {
      await api.post(`/properties/${propertyId}/catchment-request/`, { purpose, priority, instructions })
      setNotice('Catchment study requested. The survey manager will plan it.')
      setPurpose('')
      setInstructions('')
      await load()
      onChanged()
    } catch (e) {
      setError(getErrorMessage(e, 'Could not request the catchment study'))
    } finally {
      setRequesting(false)
    }
  }

  async function evaluate() {
    setEvaluating(true)
    setError(null)
    setNotice(null)
    try {
      await api.post(`/properties/${propertyId}/evaluate/`)
      setNotice('Evaluation refreshed.')
      await load()
      onChanged()
    } catch (e) {
      setError(getErrorMessage(e, 'Could not evaluate the property'))
    } finally {
      setEvaluating(false)
    }
  }

  const reasonNeeded = REASON_REQUIRED.includes(nextStatus as PropertyStatus)
  const canRequestCatchment =
    !!prop && CATCHMENT_REQUESTABLE.includes(prop.status) && !prop.open_catchment_request

  return (
    <Modal
      open
      onClose={onClose}
      size="lg"
      title={prop?.reference_name ?? 'Property'}
      description={prop ? [prop.address, prop.locality, prop.pincode].filter(Boolean).join(', ') : undefined}
      footer={<Button variant="secondary" onClick={onClose}>Close</Button>}
    >
      {loadError && <Alert>{loadError}</Alert>}
      {!prop && !loadError && <Spinner label="Loading property..." />}
      {prop && (
        <div className="space-y-6">
          {notice && <Alert tone="success">{notice}</Alert>}
          {error && <Alert>{error}</Alert>}

          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={prop.status} />
            {prop.rent_is_mock && <Badge tone="warning">Demo rent</Badge>}
            {prop.open_catchment_request && (
              <Badge tone="info">
                Catchment request #{prop.open_catchment_request.id} · {humanize(prop.open_catchment_request.status)}
              </Badge>
            )}
          </div>

          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm sm:grid-cols-4">
            <Fact label="Monthly rent" value={formatINR(prop.monthly_rent)} />
            <Fact label="Built-up area" value={`${formatNumber(prop.building_area_sqft)} sq ft`} />
            <Fact label="Frontage" value={prop.frontage_ft ? `${formatNumber(prop.frontage_ft)} ft` : '—'} />
            <Fact label="Road width" value={prop.road_width_ft ? `${formatNumber(prop.road_width_ft)} ft` : '—'} />
            <Fact label="Occupancy" value={humanize(prop.occupancy_status)} />
            <Fact label="Parking" value={prop.parking_available ? 'Available' : 'No'} />
            <Fact label="Type" value={prop.property_type ? humanize(prop.property_type) : '—'} />
            <Fact label="Scouted by" value={prop.created_by_name || '—'} />
          </dl>

          {prop.comments && <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">{prop.comments}</p>}

          {prop.photos.length > 0 && (
            <div className="flex gap-2 overflow-x-auto pb-1">
              {prop.photos.map((p) => (
                <a key={p.id} href={mediaUrl(p.image)} target="_blank" rel="noreferrer" className="shrink-0">
                  <img src={mediaUrl(p.image)} alt={p.caption || 'Property photo'} className="h-20 w-28 rounded-lg object-cover ring-1 ring-slate-200" />
                </a>
              ))}
            </div>
          )}

          {/* Evaluation */}
          <section className="rounded-xl border border-slate-200 p-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Evaluation</h3>
                {prop.latest_evaluation ? (
                  <p className="mt-1 text-sm text-slate-600">
                    Score <span className="text-lg font-extrabold text-brand">{Math.round(prop.latest_evaluation.score)}</span>
                    {prop.latest_evaluation.recommendation && <> · {humanize(prop.latest_evaluation.recommendation)}</>}
                    {prop.latest_evaluation.is_demo_data && <Badge tone="warning" className="ml-2">Demo data</Badge>}
                  </p>
                ) : (
                  <p className="mt-1 text-sm text-slate-500">Not evaluated yet.</p>
                )}
              </div>
              <Button size="sm" variant="secondary" loading={evaluating} onClick={evaluate}>
                <Sparkles className="h-3.5 w-3.5" /> {prop.latest_evaluation ? 'Re-evaluate' : 'Evaluate'}
              </Button>
            </div>
            {prop.latest_evaluation && (
              <div className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
                <Bullets title="Strengths" items={prop.latest_evaluation.strengths} tone="text-emerald-700" />
                <Bullets title="Risks" items={prop.latest_evaluation.risks} tone="text-rose-700" />
              </div>
            )}
          </section>

          {/* Status change */}
          <section className="rounded-xl border border-slate-200 p-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-900">Change status</h3>
            {prop.allowed_next_statuses.length === 0 ? (
              <p className="text-sm text-slate-500">
                No manual transitions are available from {humanize(prop.status)}.
                {prop.status === 'CATCHMENT_STUDY_REQUESTED' && ' It moves on automatically when the catchment study completes.'}
              </p>
            ) : (
              <div className="space-y-3">
                <Select
                  aria-label="New status"
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value)}
                  placeholder="Select new status"
                  options={prop.allowed_next_statuses.map((s) => ({ value: s, label: humanize(s) }))}
                />
                {nextStatus && (
                  <Textarea
                    rows={2}
                    label={reasonNeeded ? 'Reason (required)' : 'Reason (optional)'}
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                  />
                )}
                <Button
                  onClick={changeStatus}
                  loading={changing}
                  disabled={!nextStatus || (reasonNeeded && !reason.trim())}
                >
                  Update status
                </Button>
              </div>
            )}
          </section>

          {/* Catchment request */}
          <section className="rounded-xl border border-slate-200 p-4">
            <h3 className="mb-3 text-sm font-semibold text-slate-900">Catchment study</h3>
            {prop.open_catchment_request ? (
              <p className="text-sm text-slate-600">
                A request is already open ({humanize(prop.open_catchment_request.status)}). Follow it on the{' '}
                <Link to="/bd-manager/catchments" className="font-semibold text-brand hover:underline">Catchments</Link> page.
              </p>
            ) : !canRequestCatchment ? (
              <p className="text-sm text-slate-500">
                Move the property to Under review, Shortlisted or Approved before requesting a catchment study.
              </p>
            ) : (
              <div className="space-y-3">
                <Input label="Purpose" placeholder="Validate footfall and competition around the site" value={purpose} onChange={(e) => setPurpose(e.target.value)} />
                <div className="grid gap-3 sm:grid-cols-2">
                  <Select
                    label="Priority"
                    value={priority}
                    onChange={(e) => setPriority(e.target.value as Priority)}
                    options={PRIORITIES.map((p) => ({ value: p, label: humanize(p) }))}
                  />
                </div>
                <Textarea rows={2} label="Instructions" value={instructions} onChange={(e) => setInstructions(e.target.value)} />
                <Button variant="accent" loading={requesting} onClick={requestCatchment}>
                  Request catchment study
                </Button>
              </div>
            )}
          </section>

          <Link
            to={`/bd-manager/compare?ids=${prop.id}`}
            className="inline-flex items-center gap-1.5 text-sm font-semibold text-brand hover:underline"
          >
            <GitCompare className="h-4 w-4" /> Compare this property with others
          </Link>
        </div>
      )}
    </Modal>
  )
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="font-medium text-slate-900">{value}</dd>
    </div>
  )
}

function Bullets({ title, items, tone }: { title: string; items: string[]; tone: string }) {
  if (!items?.length) return null
  return (
    <div>
      <p className={`mb-1 text-xs font-semibold uppercase tracking-wide ${tone}`}>{title}</p>
      <ul className="list-disc space-y-0.5 pl-4 text-slate-700">
        {items.map((t, i) => (
          <li key={i}>{typeof t === 'string' ? t : JSON.stringify(t)}</li>
        ))}
      </ul>
    </div>
  )
}
