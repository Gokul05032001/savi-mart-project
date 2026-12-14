import type { ComponentType, ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, type LucideProps } from 'lucide-react'
import { Page, PageHeader } from '@/components/PageHeader'
import { Card, CardContent, CardHeader, EmptyState } from '@/components/ui'

interface ModulePlaceholderProps {
  eyebrow: string
  title: string
  description: string
  icon: ComponentType<LucideProps>
  emptyTitle: string
  emptyDescription: string
  /** What this screen will surface. */
  highlights?: string[]
  link?: { to: string; label: string }
  actions?: ReactNode
  children?: ReactNode
}

/** Simple, fully-routed list/detail screen shell until the data modules ship. */
export function ModulePlaceholder({
  eyebrow,
  title,
  description,
  icon,
  emptyTitle,
  emptyDescription,
  highlights,
  link,
  actions,
  children,
}: ModulePlaceholderProps) {
  return (
    <Page>
      <PageHeader eyebrow={eyebrow} title={title} description={description} actions={actions} />
      {children}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <EmptyState
            icon={icon}
            title={emptyTitle}
            description={emptyDescription}
            action={
              link && (
                <Link
                  to={link.to}
                  className="inline-flex items-center gap-1.5 text-sm font-semibold text-brand hover:underline"
                >
                  {link.label}
                  <ArrowRight className="h-4 w-4" aria-hidden />
                </Link>
              )
            }
          />
        </div>
        {highlights && highlights.length > 0 && (
          <Card>
            <CardHeader title="On this screen" />
            <CardContent>
              <ul className="space-y-2.5 text-sm text-slate-600">
                {highlights.map((h) => (
                  <li key={h} className="flex gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent ring-1 ring-brand/40" />
                    {h}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}
      </div>
    </Page>
  )
}
