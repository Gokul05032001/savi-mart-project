import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, ChevronLeft, ChevronRight, Inbox, RefreshCw, Search } from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { PriorityBadge } from '@/components/PriorityBadge'
import { Alert, Badge, Button, Card, EmptyState, Input, Spinner, StatusBadge } from '@/components/ui'
import { api, getErrorMessage } from '@/services/api'
import { cn, formatDate } from '@/lib/utils'
import type { CatchmentRequest, Paginated } from '@/types'

const TABS = [
  { value: '', label: 'All' },
  { value: 'PENDING', label: 'Pending' },
  { value: 'PLANNING', label: 'Planning' },
  { value: 'IN_PROGRESS', label: 'In progress' },
  { value: 'REPORT_READY', label: 'Report ready' },
  { value: 'COMPLETED', label: 'Completed' },
  { value: 'REUSED', label: 'Reused' },
]

export default function Requests() {
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Paginated<CatchmentRequest> | null>(null)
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
      const { data } = await api.get<Paginated<CatchmentRequest> | CatchmentRequest[]>('/catchments/requests/', {
        params: {
          page,
          ordering: '-created_at',
          ...(status ? { status } : {}),
          ...(debounced ? { search: debounced } : {}),
        },
      })
      setData(Array.isArray(data) ? { count: data.length, next: null, previous: null, results: data } : data)
      setError(null)
    } catch (e) {
      setError(getErrorMessage(e, 'Could not load requests'))
    } finally {
      setLoading(false)
    }
  }, [page, status, debounced])

  useEffect(() => {
    void load()
  }, [load])

  const rows = data?.results ?? []
  const totalPages = Math.max(1, Math.ceil((data?.count ?? 0) / 25))

  return (
    <Page>
      <PageHeader
        eyebrow="Survey Manager"
        title="Requests"
        description="Catchment study requests from the BD team. Open one to set the boundary, create lanes and generate the report."
        actions={
          <Button variant="secondary" onClick={() => void load()}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
        }
      />

      <div className="-mx-4 mb-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
        <div className="flex gap-2 pb-1">
          {TABS.map((t) => (
            <button
              key={t.value || 'all'}
              type="button"
              onClick={() => {
                setStatus(t.value)
                setPage(1)
              }}
              className={cn(
                'shrink-0 rounded-full px-3.5 py-1.5 text-sm font-semibold ring-1 ring-inset transition',
                status === t.value ? 'bg-brand text-white ring-brand' : 'bg-white text-slate-600 ring-slate-300 hover:bg-brand-50 hover:text-brand',
              )}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <div className="relative mb-4 max-w-sm">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
        <Input aria-label="Search requests" placeholder="Search area, property or purpose..." className="pl-9" value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>

      {error && <Alert className="mb-4">{error}</Alert>}

      {loading && !data ? (
        <div className="py-16 text-center">
          <Spinner label="Loading requests..." />
        </div>
      ) : rows.length === 0 ? (
        <EmptyState
          icon={Inbox}
          title="No requests in the queue"
          description="New catchment requests from the BD team will appear here for you to plan, assign and track."
        />
      ) : (
        <>
          <ul className="grid gap-4 md:grid-cols-2">
            {rows.map((r) => (
              <li key={r.id}>
                <Link to={`/survey-manager/requests/${r.id}`} className="block h-full rounded-xl focus-visible:outline-brand">
                  <Card className="h-full transition hover:border-brand-300 hover:shadow-pop">
                    <div className="space-y-3 p-5">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="eyebrow">{r.target_type === 'PROPERTY' ? 'Property' : 'Area'} · #{r.id}</p>
                          <h3 className="truncate text-base font-semibold text-slate-900">{r.target_name}</h3>
                        </div>
                        <StatusBadge status={r.status} />
                      </div>
                      {r.purpose && <p className="line-clamp-2 text-sm text-slate-600">{r.purpose}</p>}
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <PriorityBadge priority={r.priority} />
                        <Badge tone={r.has_boundary ? 'success' : 'neutral'}>{r.has_boundary ? 'Boundary set' : 'Needs boundary'}</Badge>
                        {r.report_id && <Badge tone="success">Report ready</Badge>}
                      </div>
                      <div className="flex items-center justify-between text-xs text-slate-500">
                        <span>
                          {formatDate(r.created_at)} · {r.requested_by.display_name || r.requested_by.email}
                        </span>
                        <span className="inline-flex items-center gap-1 font-semibold text-brand">
                          Open <ArrowRight className="h-3.5 w-3.5" />
                        </span>
                      </div>
                    </div>
                  </Card>
                </Link>
              </li>
            ))}
          </ul>
          <div className="mt-4 flex items-center justify-between text-sm text-slate-600">
            <span>
              {data?.count ?? 0} requests · page {page} of {totalPages}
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
