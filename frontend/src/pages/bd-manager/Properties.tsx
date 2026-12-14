import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Building2, ChevronLeft, ChevronRight, GitCompare, RefreshCw, Search, Settings2 } from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { PropertyManageModal } from '@/components/PropertyManageModal'
import { Alert, Badge, Button, Card, EmptyState, Input, Spinner, StatusBadge } from '@/components/ui'
import { api, getErrorMessage } from '@/services/api'
import { cn, formatINR, formatNumber } from '@/lib/utils'
import type { Paginated, Property } from '@/types'

const PIPELINE: { value: string; label: string }[] = [
  { value: '', label: 'All' },
  { value: 'SUBMITTED', label: 'Submitted' },
  { value: 'UNDER_REVIEW', label: 'Under review' },
  { value: 'MORE_INFO_REQUIRED', label: 'More info' },
  { value: 'SHORTLISTED', label: 'Shortlisted' },
  { value: 'CATCHMENT_STUDY_REQUESTED', label: 'Catchment requested' },
  { value: 'CATCHMENT_STUDY_COMPLETED', label: 'Catchment done' },
  { value: 'APPROVED', label: 'Approved' },
  { value: 'ON_HOLD', label: 'On hold' },
  { value: 'REJECTED', label: 'Rejected' },
  { value: 'RECOMMENDED_FOR_EXPANSION', label: 'Recommended' },
]

const MAX_COMPARE = 6

function scoreClass(score: number | null) {
  if (score == null) return 'text-slate-400'
  if (score >= 70) return 'text-emerald-600'
  if (score >= 50) return 'text-amber-600'
  return 'text-rose-600'
}

export default function Properties() {
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Paginated<Property> | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<number[]>([])
  const [managing, setManaging] = useState<number | null>(null)

  useEffect(() => {
    const t = setTimeout(() => {
      setDebounced(search.trim())
      setPage(1)
    }, 350)
    return () => clearTimeout(t)
  }, [search])

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true)
      try {
        const { data } = await api.get<Paginated<Property> | Property[]>('/properties/', {
          params: {
            page,
            ordering: '-updated_at',
            ...(status ? { status } : {}),
            ...(debounced ? { search: debounced } : {}),
          },
        })
        setData(Array.isArray(data) ? { count: data.length, next: null, previous: null, results: data } : data)
        setError(null)
      } catch (e) {
        setError(getErrorMessage(e, 'Could not load properties'))
      } finally {
        setLoading(false)
      }
    },
    [page, status, debounced],
  )

  useEffect(() => {
    void load()
  }, [load])

  const toggle = (id: number) =>
    setSelected((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : cur.length >= MAX_COMPARE ? cur : [...cur, id]))

  const rows = data?.results ?? []
  const totalPages = Math.max(1, Math.ceil((data?.count ?? 0) / 25))

  return (
    <Page>
      <PageHeader
        eyebrow="BD Manager"
        title="Properties"
        description="Review submitted properties, move them through the pipeline and request catchment studies."
        actions={
          <Button variant="secondary" onClick={() => void load()}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
        }
      />

      {/* Pipeline filter */}
      <div className="-mx-4 mb-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
        <div className="flex gap-2 pb-1">
          {PIPELINE.map((p) => (
            <button
              key={p.value || 'all'}
              type="button"
              onClick={() => {
                setStatus(p.value)
                setPage(1)
              }}
              className={cn(
                'shrink-0 rounded-full px-3.5 py-1.5 text-sm font-semibold ring-1 ring-inset transition',
                status === p.value
                  ? 'bg-brand text-white ring-brand'
                  : 'bg-white text-slate-600 ring-slate-300 hover:bg-brand-50 hover:text-brand',
              )}
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      <div className="relative mb-4 max-w-sm">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
        <Input
          aria-label="Search properties"
          placeholder="Search name, address, pincode..."
          className="pl-9"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {selected.length > 0 && (
        <div className="sticky top-2 z-20 mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-brand px-4 py-3 text-white shadow-pop">
          <p className="text-sm font-semibold">
            {selected.length} selected{selected.length < 2 && ' — pick at least 2 to compare'}
          </p>
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" className="text-white hover:bg-white/10 hover:text-white" onClick={() => setSelected([])}>
              Clear
            </Button>
            {selected.length >= 2 ? (
              <Link
                to={`/bd-manager/compare?ids=${selected.join(',')}`}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-accent px-3 text-xs font-semibold text-brand-900 hover:bg-accent-500"
              >
                <GitCompare className="h-3.5 w-3.5" /> Compare
              </Link>
            ) : null}
          </div>
        </div>
      )}

      {error && <Alert className="mb-4">{error}</Alert>}

      {loading && !data ? (
        <div className="py-16 text-center">
          <Spinner label="Loading properties..." />
        </div>
      ) : rows.length === 0 ? (
        <EmptyState
          icon={Building2}
          title="No properties here"
          description={
            status || debounced
              ? 'Nothing matches this filter. Try another pipeline stage or search term.'
              : 'Properties submitted by BD executives will appear here for review.'
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="w-10 px-4 py-3" />
                  <th className="px-4 py-3 font-semibold">Property</th>
                  <th className="px-4 py-3 font-semibold">Rent</th>
                  <th className="px-4 py-3 font-semibold">Area</th>
                  <th className="px-4 py-3 font-semibold">Score</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        aria-label={`Select ${p.reference_name} for comparison`}
                        checked={selected.includes(p.id)}
                        disabled={!selected.includes(p.id) && selected.length >= MAX_COMPARE}
                        onChange={() => toggle(p.id)}
                        className="h-4 w-4 rounded border-slate-300 text-brand focus:ring-brand"
                      />
                    </td>
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => setManaging(p.id)} className="text-left font-semibold text-slate-900 hover:text-brand">
                        {p.reference_name}
                      </button>
                      <p className="text-xs text-slate-500">
                        {[p.locality, p.pincode].filter(Boolean).join(' · ') || '—'} · by {p.created_by_name}
                      </p>
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      {formatINR(p.monthly_rent)}
                      {p.rent_is_mock && <span className="ml-1 text-xs text-amber-600">(demo)</span>}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{formatNumber(p.building_area_sqft)} sq ft</td>
                    <td className={cn('px-4 py-3 text-lg font-extrabold', scoreClass(p.latest_score))}>
                      {p.latest_score != null ? Math.round(p.latest_score) : '—'}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={p.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Button size="sm" variant="secondary" onClick={() => setManaging(p.id)}>
                        <Settings2 className="h-3.5 w-3.5" /> Manage
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ul className="divide-y divide-slate-100 md:hidden">
            {rows.map((p) => (
              <li key={p.id} className="flex gap-3 p-4">
                <input
                  type="checkbox"
                  aria-label={`Select ${p.reference_name} for comparison`}
                  checked={selected.includes(p.id)}
                  disabled={!selected.includes(p.id) && selected.length >= MAX_COMPARE}
                  onChange={() => toggle(p.id)}
                  className="mt-1 h-5 w-5 shrink-0 rounded border-slate-300 text-brand focus:ring-brand"
                />
                <div className="min-w-0 flex-1 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <button type="button" onClick={() => setManaging(p.id)} className="text-left font-semibold text-slate-900">
                      {p.reference_name}
                    </button>
                    <span className={cn('text-xl font-extrabold', scoreClass(p.latest_score))}>
                      {p.latest_score != null ? Math.round(p.latest_score) : '—'}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500">
                    {[p.locality, p.pincode].filter(Boolean).join(' · ')} · {formatINR(p.monthly_rent)} · {formatNumber(p.building_area_sqft)} sq ft
                  </p>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <StatusBadge status={p.status} />
                    <Button size="sm" variant="secondary" onClick={() => setManaging(p.id)}>
                      <Settings2 className="h-3.5 w-3.5" /> Manage
                    </Button>
                  </div>
                </div>
              </li>
            ))}
          </ul>

          <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm text-slate-600">
            <span>
              {data?.count ?? 0} properties · page {page} of {totalPages}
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
        </Card>
      )}

      <p className="mt-3 flex items-center gap-2 text-xs text-slate-500">
        <Badge tone="neutral">Tip</Badge> Tick up to {MAX_COMPARE} properties to compare them side by side.
      </p>

      {managing != null && (
        <PropertyManageModal propertyId={managing} onClose={() => setManaging(null)} onChanged={() => void load(true)} />
      )}
    </Page>
  )
}
