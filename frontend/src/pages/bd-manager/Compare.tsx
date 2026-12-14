import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Award, GitCompare, ThumbsUp } from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { Alert, Badge, Button, Card, CardContent, CardHeader, EmptyState, Input, Modal, Spinner, StatusBadge, Textarea } from '@/components/ui'
import { api, getErrorMessage, listAll } from '@/services/api'
import { cn, formatINR, formatNumber, humanize } from '@/lib/utils'
import type { Property, PropertyComparison, PropertyComparisonRow, PropertyStatus, Recommendation } from '@/types'

const MIN = 2
const MAX = 6
const SHORTLIST_STATUSES = 'SHORTLISTED,CATCHMENT_STUDY_REQUESTED,CATCHMENT_STUDY_COMPLETED,APPROVED'
/** Statuses the backend accepts for a final recommendation. */
const RECOMMENDABLE: PropertyStatus[] = ['SHORTLISTED', 'CATCHMENT_STUDY_COMPLETED', 'APPROVED']

function parseIds(raw: string | null): number[] {
  return Array.from(
    new Set((raw ?? '').split(',').map((s) => Number(s.trim())).filter((n) => Number.isInteger(n) && n > 0)),
  ).slice(0, MAX)
}

interface MetricRow {
  label: string
  highlight?: string
  render: (r: PropertyComparisonRow) => string
}

const METRICS: MetricRow[] = [
  { label: 'Evaluation score', highlight: 'best_score', render: (r) => (r.evaluation ? String(Math.round(r.evaluation.score)) : '—') },
  { label: 'Recommendation', render: (r) => (r.evaluation?.recommendation ? humanize(r.evaluation.recommendation) : '—') },
  { label: 'Monthly rent', render: (r) => formatINR(r.monthly_rent) + (r.rent_is_mock ? ' (demo)' : '') },
  { label: 'Rent per sq ft', highlight: 'lowest_rent_per_sqft', render: (r) => (r.rent_per_sqft != null ? `₹${formatNumber(r.rent_per_sqft, 1)}` : '—') },
  { label: 'Built-up area', highlight: 'largest_area', render: (r) => `${formatNumber(r.building_area_sqft)} sq ft` },
  { label: 'Frontage', highlight: 'widest_frontage', render: (r) => (r.frontage_ft != null ? `${formatNumber(r.frontage_ft, 1)} ft` : '—') },
  { label: 'Road width', highlight: 'widest_road', render: (r) => (r.road_width_ft != null ? `${formatNumber(r.road_width_ft, 1)} ft` : '—') },
  {
    label: 'Nearest Savomart store',
    highlight: 'farthest_from_existing_store',
    render: (r) => (r.nearest_store_m != null ? `${(r.nearest_store_m / 1000).toFixed(1)} km` : '—'),
  },
  { label: 'Parking', render: (r) => (r.parking_available ? 'Available' : 'No') },
  { label: 'Occupancy', render: (r) => humanize(r.occupancy_status) },
  { label: 'Catchment households', render: (r) => (r.catchment ? formatNumber(r.catchment.estimated_households) : 'No study') },
  { label: 'Catchment shops', render: (r) => (r.catchment ? formatNumber(r.catchment.total_shops) : 'No study') },
  { label: 'Supermarkets nearby', render: (r) => (r.catchment ? formatNumber(r.catchment.supermarkets) : 'No study') },
]

export default function Compare() {
  const [params, setParams] = useSearchParams()
  const [candidates, setCandidates] = useState<Property[] | null>(null)
  const [scope, setScope] = useState<'shortlisted' | 'all'>('shortlisted')
  const [selected, setSelected] = useState<number[]>(() => parseIds(params.get('ids')))
  const [result, setResult] = useState<PropertyComparison | null>(null)
  const [comparing, setComparing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [recommendFor, setRecommendFor] = useState<PropertyComparisonRow | null>(null)
  const autoRan = useRef(false)

  // ---- candidate list ----
  useEffect(() => {
    let cancelled = false
    setCandidates(null)
    listAll<Property>('/properties/', scope === 'shortlisted' ? { status: SHORTLIST_STATUSES } : {})
      .then((list) => {
        if (cancelled) return
        setCandidates(list)
        // Deep-linked ids outside the shortlist -> widen the list once.
        if (scope === 'shortlisted' && selected.some((id) => !list.some((p) => p.id === id))) setScope('all')
      })
      .catch((e) => {
        if (cancelled) return
        setCandidates([])
        setError(getErrorMessage(e, 'Could not load properties'))
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scope])

  const runCompare = useCallback(
    async (ids: number[]) => {
      setComparing(true)
      setError(null)
      try {
        const { data } = await api.get<PropertyComparison>('/properties/compare/', { params: { ids: ids.join(',') } })
        setResult(data)
        setParams({ ids: ids.join(',') }, { replace: true })
      } catch (e) {
        setResult(null)
        setError(getErrorMessage(e, 'Could not compare the selected properties'))
      } finally {
        setComparing(false)
      }
    },
    [setParams],
  )

  // Auto-run when arriving with >=2 ids in the URL.
  useEffect(() => {
    if (autoRan.current) return
    autoRan.current = true
    if (selected.length >= MIN) void runCompare(selected)
  }, [selected, runCompare])

  const toggle = (id: number) =>
    setSelected((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : cur.length >= MAX ? cur : [...cur, id]))

  const byId = useMemo(() => new Map((candidates ?? []).map((p) => [p.id, p])), [candidates])
  const ordered = useMemo(() => {
    if (!result) return []
    const rank = new Map(result.ranking.map((id, i) => [id, i + 1]))
    return [...result.properties].sort((a, b) => (rank.get(a.id) ?? 99) - (rank.get(b.id) ?? 99)).map((r) => ({ row: r, rank: rank.get(r.id) ?? 0 }))
  }, [result])

  return (
    <Page>
      <PageHeader
        eyebrow="BD Manager"
        title="Compare"
        description="Pick 2–6 shortlisted properties and compare score, cost, size and catchment side by side."
      />

      {notice && (
        <Alert tone="success" className="mb-4">
          {notice}{' '}
          <Link to="/bd-manager/recommendations" className="font-semibold underline">
            View recommendations
          </Link>
        </Alert>
      )}
      {error && <Alert className="mb-4">{error}</Alert>}

      <Card className="mb-6">
        <CardHeader
          title="1. Choose properties"
          description={`${selected.length} of ${MAX} selected`}
          action={
            <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-600">
              <input
                type="checkbox"
                checked={scope === 'all'}
                onChange={(e) => setScope(e.target.checked ? 'all' : 'shortlisted')}
                className="h-4 w-4 rounded border-slate-300 text-brand focus:ring-brand"
              />
              Include all submitted
            </label>
          }
        />
        <CardContent>
          {!candidates ? (
            <Spinner label="Loading properties..." />
          ) : candidates.length === 0 ? (
            <EmptyState
              icon={GitCompare}
              title="No shortlisted properties yet"
              description="Shortlist properties from the pipeline first, or tick “Include all submitted”."
              action={
                <Link to="/bd-manager/properties" className="text-sm font-semibold text-brand hover:underline">
                  Go to Properties
                </Link>
              }
            />
          ) : (
            <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {candidates.map((p) => {
                const on = selected.includes(p.id)
                const locked = !on && selected.length >= MAX
                return (
                  <li key={p.id}>
                    <label
                      className={cn(
                        'flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition',
                        on ? 'border-brand bg-brand-50' : 'border-slate-200 hover:border-brand-300',
                        locked && 'cursor-not-allowed opacity-50',
                      )}
                    >
                      <input
                        type="checkbox"
                        checked={on}
                        disabled={locked}
                        onChange={() => toggle(p.id)}
                        className="mt-1 h-4 w-4 rounded border-slate-300 text-brand focus:ring-brand"
                      />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-semibold text-slate-900">{p.reference_name}</span>
                        <span className="block text-xs text-slate-500">
                          {[p.locality, p.pincode].filter(Boolean).join(' · ')} · {formatINR(p.monthly_rent)}
                        </span>
                        <span className="mt-1 flex items-center gap-2">
                          <StatusBadge status={p.status} />
                          {p.latest_score != null && <span className="text-xs font-bold text-brand">{Math.round(p.latest_score)}</span>}
                        </span>
                      </span>
                    </label>
                  </li>
                )
              })}
              {/* Selected ids not present in the loaded list (e.g. deep link) */}
              {selected
                .filter((id) => !byId.has(id))
                .map((id) => (
                  <li key={id} className="rounded-lg border border-brand bg-brand-50 p-3 text-sm">
                    Property #{id}{' '}
                    <button type="button" className="font-semibold text-brand underline" onClick={() => toggle(id)}>
                      remove
                    </button>
                  </li>
                ))}
            </ul>
          )}
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button variant="accent" disabled={selected.length < MIN} loading={comparing} onClick={() => void runCompare(selected)}>
              <GitCompare className="h-4 w-4" /> Compare {selected.length >= MIN ? selected.length : ''} properties
            </Button>
            {selected.length > 0 && (
              <Button variant="ghost" onClick={() => setSelected([])}>
                Clear
              </Button>
            )}
            {selected.length < MIN && <span className="text-xs text-slate-500">Select at least {MIN}.</span>}
          </div>
        </CardContent>
      </Card>

      {comparing && !result ? (
        <div className="py-10 text-center">
          <Spinner label="Comparing..." />
        </div>
      ) : result ? (
        <Card className="overflow-hidden">
          <CardHeader title="2. Side-by-side" description="Best value in each row is highlighted." />
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse text-sm">
              <thead>
                <tr className="bg-slate-50 align-top">
                  <th className="sticky left-0 z-10 w-40 bg-slate-50 px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Metric
                  </th>
                  {ordered.map(({ row, rank }) => (
                    <th key={row.id} className="min-w-[180px] px-4 py-3 text-left">
                      <div className="flex items-center gap-2">
                        <span className={cn('flex h-6 w-6 items-center justify-center rounded-full text-xs font-extrabold', rank === 1 ? 'bg-accent text-brand-900 ring-2 ring-brand' : 'bg-slate-200 text-slate-700')}>
                          {rank}
                        </span>
                        <span className="font-semibold text-slate-900">{row.reference_name}</span>
                      </div>
                      <p className="mt-0.5 text-xs font-normal text-slate-500">{[row.locality, row.pincode].filter(Boolean).join(' · ')}</p>
                      <div className="mt-2 flex flex-wrap items-center gap-2">
                        <StatusBadge status={row.status} />
                        {RECOMMENDABLE.includes(row.status) && row.evaluation && (
                          <Button size="sm" variant="primary" onClick={() => setRecommendFor(row)}>
                            <ThumbsUp className="h-3.5 w-3.5" /> Recommend
                          </Button>
                        )}
                      </div>
                      {RECOMMENDABLE.includes(row.status) && !row.evaluation && (
                        <p className="mt-1 text-xs font-normal text-amber-700">Needs an evaluation first.</p>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {METRICS.map((m) => (
                  <tr key={m.label}>
                    <th scope="row" className="sticky left-0 bg-white px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                      {m.label}
                    </th>
                    {ordered.map(({ row }) => {
                      const best = m.highlight && result.highlights[m.highlight] === row.id
                      return (
                        <td key={row.id} className={cn('px-4 py-3 text-slate-800', best && 'bg-accent-50 font-bold text-brand-800')}>
                          <span className="inline-flex items-center gap-1.5">
                            {best && <Award className="h-3.5 w-3.5 text-brand" aria-label="Best" />}
                            {m.render(row)}
                          </span>
                        </td>
                      )
                    })}
                  </tr>
                ))}
                <tr>
                  <th scope="row" className="sticky left-0 bg-white px-4 py-3 text-left align-top text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Strengths
                  </th>
                  {ordered.map(({ row }) => (
                    <td key={row.id} className="px-4 py-3 align-top text-xs text-slate-700">
                      <TextList items={row.evaluation?.strengths} />
                    </td>
                  ))}
                </tr>
                <tr>
                  <th scope="row" className="sticky left-0 bg-white px-4 py-3 text-left align-top text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Risks
                  </th>
                  {ordered.map(({ row }) => (
                    <td key={row.id} className="px-4 py-3 align-top text-xs text-slate-700">
                      <TextList items={row.evaluation?.risks} />
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </Card>
      ) : null}

      {recommendFor && (
        <RecommendModal
          row={recommendFor}
          onClose={() => setRecommendFor(null)}
          onDone={(rec) => {
            setRecommendFor(null)
            setNotice(`${rec.property_summary.reference_name} is now recommended for expansion.`)
            void runCompare(selected)
          }}
        />
      )}
    </Page>
  )
}

function TextList({ items }: { items?: unknown[] }) {
  if (!items?.length) return <span className="text-slate-400">—</span>
  return (
    <ul className="list-disc space-y-0.5 pl-4">
      {items.map((t, i) => (
        <li key={i}>{typeof t === 'string' ? t : JSON.stringify(t)}</li>
      ))}
    </ul>
  )
}

const lines = (s: string) => s.split('\n').map((l) => l.trim()).filter(Boolean)

function RecommendModal({
  row,
  onClose,
  onDone,
}: {
  row: PropertyComparisonRow
  onClose: () => void
  onDone: (rec: Recommendation) => void
}) {
  const [reason, setReason] = useState('')
  const [strengths, setStrengths] = useState('')
  const [risks, setRisks] = useState('')
  const [deposit, setDeposit] = useState('')
  const [fitOut, setFitOut] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit() {
    setSaving(true)
    setError(null)
    const cost: Record<string, number> = {}
    if (deposit) cost.security_deposit = Number(deposit)
    if (fitOut) cost.fit_out_budget = Number(fitOut)
    try {
      const { data } = await api.post<Recommendation>(`/reports/properties/${row.id}/recommend/`, {
        reason,
        ...(strengths.trim() ? { strengths: lines(strengths) } : {}),
        ...(risks.trim() ? { risks: lines(risks) } : {}),
        ...(Object.keys(cost).length ? { cost_details: cost } : {}),
      })
      onDone(data)
    } catch (e) {
      setError(getErrorMessage(e, 'Could not record the recommendation'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      size="lg"
      title={`Recommend ${row.reference_name}`}
      description="Records the final expansion decision with an evidence snapshot. This cannot be undone."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="accent" loading={saving} disabled={!reason.trim()} onClick={submit}>
            <ThumbsUp className="h-4 w-4" /> Recommend for expansion
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap gap-2 text-sm">
          <Badge tone="brand">Score {row.evaluation ? Math.round(row.evaluation.score) : '—'}</Badge>
          <Badge>{formatINR(row.monthly_rent)} / month</Badge>
          <StatusBadge status={row.status} />
        </div>
        <Textarea label="Reason (required)" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why this site over the alternatives?" />
        <div className="grid gap-4 sm:grid-cols-2">
          <Textarea label="Strengths (one per line, optional)" rows={3} value={strengths} onChange={(e) => setStrengths(e.target.value)} hint="Leave blank to use the evaluation’s findings." />
          <Textarea label="Risks (one per line, optional)" rows={3} value={risks} onChange={(e) => setRisks(e.target.value)} />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="Security deposit (INR)" type="number" inputMode="numeric" min={0} value={deposit} onChange={(e) => setDeposit(e.target.value)} />
          <Input label="Fit-out budget (INR)" type="number" inputMode="numeric" min={0} value={fitOut} onChange={(e) => setFitOut(e.target.value)} />
        </div>
        {error && <Alert>{error}</Alert>}
      </div>
    </Modal>
  )
}
