import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, BarChart3, Building2, MapPinned, Radar, ThumbsUp } from 'lucide-react'
import { RoleDashboard } from '@/components/RoleDashboard'
import { Badge, Button, Card, CardContent, CardHeader, Spinner, StatusBadge } from '@/components/ui'
import { api } from '@/services/api'
import type { AreaAnalysis, Paginated } from '@/types'
import { Role } from '@/types'

const PIPELINE = ['SUBMITTED', 'UNDER_REVIEW', 'SHORTLISTED', 'CATCHMENT_STUDY_REQUESTED', 'APPROVED', 'RECOMMENDED_FOR_EXPANSION']

interface Counts {
  analyses: string
  properties: string
  catchments: string
  recommendations: string
}

const DASH = '—'

async function countOf(path: string, params?: Record<string, string>): Promise<string> {
  const { data } = await api.get<Paginated<unknown> | unknown[]>(path, { params })
  return String(Array.isArray(data) ? data.length : data.count)
}

export default function BdManagerDashboard() {
  const [recent, setRecent] = useState<AreaAnalysis[] | null>(null)
  const [recentError, setRecentError] = useState(false)
  const [counts, setCounts] = useState<Counts>({
    analyses: DASH,
    properties: DASH,
    catchments: DASH,
    recommendations: DASH,
  })

  useEffect(() => {
    let cancelled = false

    api
      .get<Paginated<AreaAnalysis> | AreaAnalysis[]>('/areas/analyses/', { params: { ordering: '-created_at' } })
      .then(({ data }) => {
        if (cancelled) return
        setRecent((Array.isArray(data) ? data : data.results).slice(0, 5))
      })
      .catch(() => !cancelled && (setRecent([]), setRecentError(true)))

    // Each stat is independent: a failing endpoint just leaves a dash.
    const load = (key: keyof Counts, path: string, params?: Record<string, string>) =>
      countOf(path, params)
        .then((v) => !cancelled && setCounts((c) => ({ ...c, [key]: v })))
        .catch(() => undefined)

    void load('analyses', '/areas/analyses/', { status: 'COMPLETED' })
    void load('properties', '/properties/')
    void load('catchments', '/catchments/requests/', { status: 'IN_PROGRESS' })
    void load('recommendations', '/properties/', { status: 'RECOMMENDED_FOR_EXPANSION' })

    return () => {
      cancelled = true
    }
  }, [])

  return (
    <RoleDashboard
      role={Role.BD_MANAGER}
      headline="Expansion command centre"
      summary="Find high-potential areas in Chennai, review scouted properties and turn the best sites into expansion recommendations."
      stats={[
        { label: 'Areas analysed', value: counts.analyses, icon: BarChart3, hint: 'Completed analyses' },
        { label: 'Properties', value: counts.properties, icon: Building2, hint: 'In the pipeline' },
        { label: 'Open catchments', value: counts.catchments, icon: MapPinned, hint: 'Studies in progress' },
        { label: 'Recommendations', value: counts.recommendations, icon: ThumbsUp, hint: 'Ready for expansion' },
      ]}
      nextActions={['area-intelligence', 'analyses', 'properties', 'compare', 'catchments', 'recommendations']}
    >
      <div className="space-y-6">
        <Card>
          <CardHeader
            title="Recent analyses"
            description="Latest area analyses."
            action={
              <Link to="/bd-manager/area-intelligence">
                <Button size="sm" variant="accent">
                  <Radar className="h-4 w-4" aria-hidden /> New analysis
                </Button>
              </Link>
            }
          />
          <CardContent>
            {recent === null ? (
              <Spinner label="Loading analyses..." />
            ) : recent.length === 0 ? (
              <div className="text-sm text-slate-500">
                {recentError ? 'Analyses are unavailable right now.' : 'No analyses yet.'}{' '}
                <Link to="/bd-manager/area-intelligence" className="inline-flex items-center gap-1 font-semibold text-brand hover:underline">
                  Open Area Intelligence <ArrowRight className="h-3.5 w-3.5" aria-hidden />
                </Link>
              </div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {recent.map((a) => (
                  <li key={a.id} className="flex items-center justify-between gap-3 py-2.5">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-900">{a.area?.name ?? `Area #${a.id}`}</p>
                      <p className="text-xs text-slate-500">{new Date(a.created_at).toLocaleString()}</p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      {a.is_demo_data && <Badge tone="warning">Demo</Badge>}
                      {a.overall_score != null && <span className="text-sm font-bold text-brand">{Math.round(a.overall_score)}</span>}
                      <StatusBadge status={a.status} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {recent && recent.length > 0 && (
              <Link to="/bd-manager/analyses" className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-brand hover:underline">
                View all analyses <ArrowRight className="h-3.5 w-3.5" aria-hidden />
              </Link>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader title="Property pipeline" description="Stages a site moves through." />
          <CardContent>
            <ol className="space-y-3">
              {PIPELINE.map((s, i) => (
                <li key={s} className="flex items-center gap-3">
                  <span className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-50 text-xs font-bold text-brand">
                    {i + 1}
                  </span>
                  <StatusBadge status={s} />
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      </div>
    </RoleDashboard>
  )
}
