import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronLeft, ChevronRight, MapPin, RefreshCw, Search, ThumbsUp } from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { Alert, Badge, Button, Card, EmptyState, Input, Spinner, StatusBadge } from '@/components/ui'
import { api, getErrorMessage } from '@/services/api'
import { formatDate, formatINR, formatNumber, humanize } from '@/lib/utils'
import type { Paginated, Recommendation } from '@/types'

const asText = (v: unknown) => (typeof v === 'string' ? v : JSON.stringify(v))

export default function Recommendations() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [data, setData] = useState<Paginated<Recommendation> | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const t = setTimeout(() => {
      setDebounced(search.trim())
      setPage(1)
    }, 350)
    return () => clearTimeout(t)
  }, [search])

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const { data } = await api.get<Paginated<Recommendation> | Recommendation[]>('/reports/recommendations/', {
        params: { page, ordering: '-created_at', ...(debounced ? { search: debounced } : {}) },
      })
      setData(Array.isArray(data) ? { count: data.length, next: null, previous: null, results: data } : data)
      setError(null)
    } catch (e) {
      setError(getErrorMessage(e, 'Could not load recommendations'))
    } finally {
      setLoading(false)
    }
  }, [page, debounced])

  useEffect(() => {
    void load()
  }, [load])

  const rows = data?.results ?? []
  const totalPages = Math.max(1, Math.ceil((data?.count ?? 0) / 25))

  return (
    <Page>
      <PageHeader
        eyebrow="BD Manager"
        title="Recommendations"
        description="Final expansion calls with the evidence that backed each decision."
        actions={
          <Button variant="secondary" onClick={() => void load()}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
        }
      />

      <div className="relative mb-4 max-w-sm">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
        <Input aria-label="Search recommendations" placeholder="Search property or reason..." className="pl-9" value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>

      {error && <Alert className="mb-4">{error}</Alert>}

      {loading && !data ? (
        <div className="py-16 text-center">
          <Spinner label="Loading recommendations..." />
        </div>
      ) : rows.length === 0 ? (
        <EmptyState
          icon={ThumbsUp}
          title="No recommendations yet"
          description="Compare shortlisted properties and recommend the best one for expansion."
          action={
            <Link to="/bd-manager/compare" className="text-sm font-semibold text-brand hover:underline">
              Go to Compare
            </Link>
          }
        />
      ) : (
        <>
          <ul className="space-y-4">
            {rows.map((r) => {
              const ps = r.property_summary
              const evidence = r.supporting_evidence as { is_demo_data?: boolean; warnings?: string[] }
              const cost = Object.entries(r.cost_details ?? {}).filter(([, v]) => v != null && v !== '')
              return (
                <li key={r.id}>
                  <Card>
                    <div className="space-y-4 p-5">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="eyebrow">Recommendation #{r.id}</p>
                          <h3 className="text-lg font-bold text-slate-900">{ps.reference_name}</h3>
                          <p className="flex items-center gap-1 text-sm text-slate-500">
                            <MapPin className="h-3.5 w-3.5" aria-hidden />
                            {[ps.address, ps.locality, ps.pincode].filter(Boolean).join(', ') || '—'}
                          </p>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <StatusBadge status={r.status} />
                          {evidence?.is_demo_data && <Badge tone="warning">Demo data</Badge>}
                        </div>
                      </div>

                      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                        <Stat label="Property score" value={r.evaluation_score != null ? String(Math.round(r.evaluation_score)) : '—'} />
                        <Stat label="Area score" value={r.area_analysis_score != null ? String(Math.round(r.area_analysis_score)) : '—'} />
                        <Stat label="Monthly rent" value={formatINR(ps.monthly_rent)} />
                        <Stat label="Built-up area" value={`${formatNumber(ps.building_area_sqft)} sq ft`} />
                      </dl>

                      <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">
                        <p className="mb-0.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Reason</p>
                        {r.reason}
                      </div>

                      <div className="grid gap-4 sm:grid-cols-2">
                        <Points title="Strengths" items={r.strengths} tone="text-emerald-700" />
                        <Points title="Risks" items={r.risks} tone="text-rose-700" />
                      </div>

                      {cost.length > 0 && (
                        <p className="text-xs text-slate-600">
                          <span className="font-semibold">Cost: </span>
                          {cost.map(([k, v]) => `${humanize(k)} ${typeof v === 'number' ? formatINR(v) : asText(v)}`).join(' · ')}
                        </p>
                      )}
                      {evidence?.warnings?.map((w) => (
                        <Alert key={w} tone="warning">{w}</Alert>
                      ))}

                      <p className="border-t border-slate-100 pt-3 text-xs text-slate-500">
                        Decided by {r.decided_by.display_name || r.decided_by.email} on {formatDate(r.created_at)}
                        {r.catchment_report ? ' · includes catchment report' : ' · no catchment report'}
                      </p>
                    </div>
                  </Card>
                </li>
              )
            })}
          </ul>
          <div className="mt-4 flex items-center justify-between text-sm text-slate-600">
            <span>
              {data?.count ?? 0} recommendations · page {page} of {totalPages}
            </span>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" disabled={!data?.previous} onClick={() => setPage((p) => p - 1)}>
                <ChevronLeft className="h-4 w-4" /> Prev
              </Button>
              <Button size="sm" variant="secondary" disabled={!data?.next} onClick={() => setPage((p) => p + 1)}>
                Next <ChevronRight className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </>
      )}
    </Page>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-brand-50 p-3">
      <dt className="text-xs uppercase tracking-wide text-brand-700">{label}</dt>
      <dd className="text-lg font-extrabold text-brand-900">{value}</dd>
    </div>
  )
}

function Points({ title, items, tone }: { title: string; items: unknown[]; tone: string }) {
  return (
    <div>
      <p className={`mb-1 text-xs font-semibold uppercase tracking-wide ${tone}`}>{title}</p>
      {items?.length ? (
        <ul className="list-disc space-y-0.5 pl-4 text-sm text-slate-700">
          {items.map((t, i) => (
            <li key={i}>{asText(t)}</li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-slate-500">None recorded.</p>
      )}
    </div>
  )
}
