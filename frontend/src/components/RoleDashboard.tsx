import type { ComponentType, ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, type LucideProps } from 'lucide-react'
import { Card, CardContent, CardHeader } from '@/components/ui'
import { Page, PageHeader } from '@/components/PageHeader'
import { NAV_BY_ROLE, navHref } from '@/app/navigation'
import { useAuth } from '@/contexts/AuthContext'
import { ROLE_LABELS, type Role } from '@/types'

export interface DashboardStat {
  label: string
  value: string
  icon: ComponentType<LucideProps>
  hint?: string
}

interface RoleDashboardProps {
  role: Role
  headline: string
  summary: string
  stats: DashboardStat[]
  /** Navigation paths (relative to the role base, matching NAV_BY_ROLE) to surface as next actions. */
  nextActions: string[]
  children?: ReactNode
}

/** Shared shell for the four role dashboards. */
export function RoleDashboard({ role, headline, summary, stats, nextActions, children }: RoleDashboardProps) {
  const { user } = useAuth()
  const navItems = NAV_BY_ROLE[role]
  const actions = nextActions
    .map((p) => navItems.find((n) => n.path === p))
    .filter((n): n is NonNullable<typeof n> => !!n)

  return (
    <Page>
      <PageHeader
        eyebrow={`${ROLE_LABELS[role]} workspace`}
        title={`${headline}${user?.display_name ? `, ${user.display_name.split(' ')[0]}` : ''}`}
        description={summary}
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        {stats.map((s) => (
          <Card key={s.label} className="p-4 sm:p-5">
            <div className="flex items-start justify-between">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{s.label}</p>
              <s.icon className="h-4 w-4 text-brand" aria-hidden />
            </div>
            <p className="mt-3 text-2xl font-bold text-slate-900 sm:text-3xl">{s.value}</p>
            {s.hint && <p className="mt-1 text-xs text-slate-500">{s.hint}</p>}
          </Card>
        ))}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Next actions" description="Pick up where your role starts in the workflow." />
          <CardContent className="grid gap-3 sm:grid-cols-2">
            {actions.map((a) => (
              <Link
                key={a.path}
                to={navHref(role, a)}
                className="group flex items-start gap-3 rounded-lg border border-slate-200 p-4 transition hover:border-brand-300 hover:bg-brand-50/60"
              >
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand group-hover:bg-brand group-hover:text-white">
                  <a.icon className="h-[18px] w-[18px]" aria-hidden />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-1 text-sm font-semibold text-slate-900">
                    {a.label}
                    <ArrowRight className="h-3.5 w-3.5 text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-brand" aria-hidden />
                  </span>
                  <span className="mt-0.5 block text-xs text-slate-500">{a.description}</span>
                </span>
              </Link>
            ))}
          </CardContent>
        </Card>

        {children}
      </div>
    </Page>
  )
}
