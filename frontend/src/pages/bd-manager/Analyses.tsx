import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BarChart3, ChevronLeft, ChevronRight, ClipboardPlus, ExternalLink, RefreshCw, RotateCcw } from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { AssignScoutingModal } from '@/components/AssignScoutingModal'
import { Alert, Badge, Button, Card, EmptyState, Select, Spinner, StatusBadge } from '@/components/ui'
import { api, getErrorMessage } from '@/services/api'
import { cn, formatDateTime } from '@/lib/utils'
import type { AreaAnalysis, Paginated } from '@/types'

const STATUS_OPTIONS = ['PENDING', 'PROCESSING', 'COMPLETED', 'FAILED'].map((s) => ({
  value: s,
  label: s.charAt(0) + s.slice(1).toLowerCase(),
}))

function scoreClass(score: number | null) {
  if (score == null) return 'text-slate-400'
  if (score >= 70) return 'text-emerald-600'
  if (score >= 50) return 'text-amber-600'
  return 'text-rose-600'
}

export default function Analyses() {
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const [data, setData] = useState<Paginated<AreaAnalysis> | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [retryingId, setRetryingId] = useState<number | null>(null)
  const [assignFor, setAssignFor] = useState<AreaAnalysis | null>(null)

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true)
      try {
        const { data } = await api.get<Paginated<AreaAnalysis> | AreaAnalysis[]>('/areas/analyses/', {
          params: { page, ordering: '-created_at', ...(status ? { status } : {}) },
        })
        setData(
          Array.isArray(data) ? { count: data.length, next: null, previous: null, results: data } : data,
        )
        setError(null)
      } catch (e) {
        setError(getErrorMessage(e, 'Could not load analyses'))
      } finally {
        setLoading(false)
      }
    },
    [page, status],
  )

  useEffect(() => {
    void load()
  }, [load])

  // Keep running analyses fresh.
  const hasActive = data?.results.some((a) => a.status === 'PENDING' || a.status === 'PROCESSING') ?? false
  useEffect(() => {
    if (!hasActive) return
    const t = setInterval(() => void load(true), 4000)
    return () => clearInterval(t)
  }, [hasActive, load])

  async function retry(a: AreaAnalysis) {
    setRetryingId(a.id)
    setError(null)
    try {
      await api.post(`/areas/analyses/${a.id}/retry/`)
      setNotice(`Re-running analysis for ${a.area.name}.`)
      await load(true)
    } catch (e) {
      setError(getErrorMessage(e, 'Could not retry the analysis'))
    } finally {
      setRetryingId(null)
    }
  }

  const rows = data?.results ?? []
  const pageSize = 25
  const totalPages = Math.max(1, Math.ceil((data?.count ?? 0) / pageSize))

  return (
    <Page>
      <PageHeader
        eyebrow="BD Manager"
        title="Analyses"
        description="Every area analysis with its status, score and hotspot findings."
        actions={
          <>
            <Button variant="secondary" onClick={() => void load()} aria-label="Refresh">
              <RefreshCw className="h-4 w-4" /> Refresh
            </Button>
            <Link
              to="/bd-manager/area-intelligence"
              className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-accent px-4 text-sm font-semibold text-brand-900 shadow-sm hover:bg-accent-500"
            >
              New analysis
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

      {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}
      {error && <Alert className="mb-4">{error}</Alert>}

      {loading && !data ? (
        <div className="py-16 text-center">
          <Spinner label="Loading analyses..." />
        </div>
      ) : rows.length === 0 ? (
        <EmptyState
          icon={BarChart3}
          title="No analyses yet"
          description="Run an analysis from Area Intelligence and it will appear here with live status."
        />
      ) : (
        <Card className="overflow-hidden">
          {/* Desktop table */}
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-semibold">Area</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold">Score</th>
                  <th className="px-4 py-3 font-semibold">Hotspots</th>
                  <th className="px-4 py-3 font-semibold">Created</th>
                  <th className="px-4 py-3 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3">
                      <Link to={`/bd-manager/area-intelligence?analysis=${a.id}`} className="font-semibold text-slate-900 hover:text-brand">
                        {a.area.name}
                      </Link>
                      <p className="text-xs text-slate-500">
                        #{a.id}
                        {a.area.pincode ? ` · ${a.area.pincode}` : ''}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <StatusBadge status={a.status} />
                        {a.is_demo_data && <Badge tone="warning">Demo data</Badge>}
                      </div>
                    </td>
                    <td className={cn('px-4 py-3 text-lg font-extrabold', scoreClass(a.overall_score))}>
                      {a.overall_score != null ? Math.round(a.overall_score) : '—'}
                    </td>
                    <td className="px-4 py-3 text-slate-600">{a.hotspots.length}</td>
                    <td className="px-4 py-3 text-slate-600">{formatDateTime(a.created_at)}</td>
                    <td className="px-4 py-3">
                      <RowActions a={a} retrying={retryingId === a.id} onRetry={() => retry(a)} onAssign={() => setAssignFor(a)} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Mobile cards */}
          <ul className="divide-y divide-slate-100 md:hidden">
            {rows.map((a) => (
              <li key={a.id} className="space-y-2 p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <Link to={`/bd-manager/area-intelligence?analysis=${a.id}`} className="font-semibold text-slate-900">
                      {a.area.name}
                    </Link>
                    <p className="text-xs text-slate-500">{formatDateTime(a.created_at)}</p>
                  </div>
                  <span className={cn('text-2xl font-extrabold', scoreClass(a.overall_score))}>
                    {a.overall_score != null ? Math.round(a.overall_score) : '—'}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <StatusBadge status={a.status} />
                  {a.is_demo_data && <Badge tone="warning">Demo data</Badge>}
                  <Badge>{a.hotspots.length} hotspots</Badge>
                </div>
                <RowActions a={a} retrying={retryingId === a.id} onRetry={() => retry(a)} onAssign={() => setAssignFor(a)} />
              </li>
            ))}
          </ul>

          <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm text-slate-600">
            <span>
              {data?.count ?? 0} analyses · page {page} of {totalPages}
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

      {assignFor && (
        <AssignScoutingModal
          open
          onClose={() => setAssignFor(null)}
          areaId={assignFor.area.id}
          areaName={assignFor.area.name}
          analysisId={assignFor.id}
          hotspots={assignFor.hotspots.map((h) => ({
            id: h.id,
            name: h.name,
            priority: h.priority,
            suitability: h.suitability,
            score: h.score,
          }))}
          onCreated={(created) =>
            setNotice(
              `${created.length} scouting assignment${created.length === 1 ? '' : 's'} created for ${assignFor.area.name}.`,
            )
          }
        />
      )}
    </Page>
  )
}

function RowActions({
  a,
  retrying,
  onRetry,
  onAssign,
}: {
  a: AreaAnalysis
  retrying: boolean
  onRetry: () => void
  onAssign: () => void
}) {
  return (
    <div className="flex flex-wrap justify-end gap-2 md:justify-end">
      <Link
        to={`/bd-manager/area-intelligence?analysis=${a.id}`}
        className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-xs font-semibold text-slate-700 hover:bg-slate-50"
      >
        <ExternalLink className="h-3.5 w-3.5" /> View
      </Link>
      {a.status === 'COMPLETED' && (
        <Button size="sm" variant="primary" onClick={onAssign}>
          <ClipboardPlus className="h-3.5 w-3.5" /> Assign scouting
        </Button>
      )}
      {(a.status === 'FAILED' || a.status === 'COMPLETED') && (
        <Button size="sm" variant="ghost" loading={retrying} onClick={onRetry}>
          <RotateCcw className="h-3.5 w-3.5" /> Re-run
        </Button>
      )}
    </div>
  )
}
