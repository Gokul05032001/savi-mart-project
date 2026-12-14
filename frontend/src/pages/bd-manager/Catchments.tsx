import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronLeft, ChevronRight, FileText, MapPinned, RefreshCw } from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { PriorityBadge } from '@/components/PriorityBadge'
import { CatchmentReportModal } from '@/components/CatchmentReportModal'
import { Alert, Badge, Button, Card, EmptyState, Select, Spinner, StatusBadge } from '@/components/ui'
import { api, getErrorMessage } from '@/services/api'
import { formatDate, humanize } from '@/lib/utils'
import type { CatchmentRequest, Paginated } from '@/types'

const STATUS_OPTIONS = [
  'PENDING',
  'PLANNING',
  'IN_PROGRESS',
  'REPORT_READY',
  'COMPLETED',
  'REUSED',
  'CANCELLED',
].map((s) => ({
  value: s,
  label: humanize(s),
}))

export default function Catchments() {
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Paginated<CatchmentRequest> | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reportFor, setReportFor] = useState<CatchmentRequest | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const { data } = await api.get<Paginated<CatchmentRequest> | CatchmentRequest[]>('/catchments/requests/', {
        params: { page, ordering: '-created_at', ...(status ? { status } : {}) },
      })
      setData(Array.isArray(data) ? { count: data.length, next: null, previous: null, results: data } : data)
      setError(null)
    } catch (e) {
      setError(getErrorMessage(e, 'Could not load catchment requests'))
    } finally {
      setLoading(false)
    }
  }, [page, status])

  useEffect(() => {
    void load()
  }, [load])

  const rows = data?.results ?? []
  const totalPages = Math.max(1, Math.ceil((data?.count ?? 0) / 25))

  return (
    <Page>
      <PageHeader
        eyebrow="BD Manager"
        title="Catchments"
        description="Follow catchment study requests raised for properties and areas."
        actions={
          <>
            <Button variant="secondary" onClick={() => void load()}>
              <RefreshCw className="h-4 w-4" /> Refresh
            </Button>
            <Link
              to="/bd-manager/properties"
              className="inline-flex h-10 items-center justify-center rounded-lg bg-accent px-4 text-sm font-semibold text-brand-900 shadow-sm hover:bg-accent-500"
            >
              Request from a property
            </Link>
          </>
        }
      />

      <div className="mb-4 max-w-xs">
        <Select
          aria-label="Filter by status"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value)
            setPage(1)
          }}
          placeholder="All statuses"
          options={STATUS_OPTIONS}
        />
      </div>

      {error && <Alert className="mb-4">{error}</Alert>}

      {loading && !data ? (
        <div className="py-16 text-center">
          <Spinner label="Loading requests..." />
        </div>
      ) : rows.length === 0 ? (
        <EmptyState
          icon={MapPinned}
          title="No catchment requests"
          description="Open a shortlisted property and choose “Request catchment study” to start one."
        />
      ) : (
        <>
          <ul className="grid gap-4 md:grid-cols-2">
            {rows.map((r) => (
              <li key={r.id}>
                <Card className="h-full">
                  <div className="space-y-3 p-5">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="eyebrow">{r.target_type === 'PROPERTY' ? 'Property' : 'Area'} · Request #{r.id}</p>
                        <h3 className="truncate text-base font-semibold text-slate-900">{r.target_name}</h3>
                      </div>
                      <StatusBadge status={r.status} />
                    </div>
                    {r.purpose && <p className="text-sm text-slate-600">{r.purpose}</p>}
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <PriorityBadge priority={r.priority} />
                      <Badge tone={r.has_boundary ? 'success' : 'neutral'}>{r.has_boundary ? 'Boundary set' : 'No boundary yet'}</Badge>
                      {r.reuse_of && <Badge tone="success">Reused report</Badge>}
                      <span className="text-slate-500">
                        Raised {formatDate(r.created_at)} by {r.requested_by.display_name || r.requested_by.email}
                      </span>
                    </div>
                    {r.reuse_rationale && <p className="rounded-lg bg-slate-50 p-2 text-xs text-slate-600">{r.reuse_rationale}</p>}
                    <div className="flex justify-end">
                      {r.report_id ? (
                        <Button size="sm" variant="primary" onClick={() => setReportFor(r)}>
                          <FileText className="h-3.5 w-3.5" /> View report
                        </Button>
                      ) : (
                        <span className="text-xs text-slate-500">
                          {r.status === 'CANCELLED' ? 'Cancelled' : 'Report pending — survey team is working on it'}
                        </span>
                      )}
                    </div>
                  </div>
                </Card>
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

      {reportFor && <CatchmentReportModal request={reportFor} onClose={() => setReportFor(null)} />}
    </Page>
  )
}
