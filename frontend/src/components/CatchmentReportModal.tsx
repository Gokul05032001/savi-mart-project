import { useEffect, useState } from 'react'
import { Send } from 'lucide-react'
import { Alert, Button, Modal, Spinner } from '@/components/ui'
import { api, getErrorMessage } from '@/services/api'
import { formatDate, formatNumber } from '@/lib/utils'
import type { CatchmentReport, CatchmentRequest } from '@/types'

const TOTAL_LABELS: [string, string][] = [
  ['estimated_households', 'Households'],
  ['houses_count', 'Houses'],
  ['apartment_buildings', 'Apartments'],
  ['total_shops', 'Shops'],
  ['supermarkets', 'Supermarkets'],
  ['grocery_shops', 'Grocery shops'],
  ['vacant_commercial', 'Vacant units'],
  ['lanes_surveyed', 'Lanes surveyed'],
]

interface Props {
  request: CatchmentRequest
  onClose: () => void
  /** Survey Manager review mode: show warnings + Forward to BD Manager. */
  canForward?: boolean
  onForwarded?: () => void | Promise<void>
}

export function CatchmentReportModal({ request, onClose, canForward = false, onForwarded }: Props) {
  const [report, setReport] = useState<(CatchmentReport & { reused?: boolean }) | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [forwardError, setForwardError] = useState<string | null>(null)
  const [forwarding, setForwarding] = useState(false)

  const awaitingForward = canForward && request.status === 'REPORT_READY'

  useEffect(() => {
    api
      .get<CatchmentReport & { reused?: boolean }>(`/reports/catchments/by-request/${request.id}/`)
      .then(({ data }) => setReport(data))
      .catch((e) => setError(getErrorMessage(e, 'Could not load the report')))
  }, [request.id])

  async function forward() {
    setForwarding(true)
    setForwardError(null)
    try {
      await api.post(`/catchments/requests/${request.id}/forward-report/`)
      await onForwarded?.()
      onClose()
    } catch (e) {
      setForwardError(getErrorMessage(e, 'Could not forward the report'))
    } finally {
      setForwarding(false)
    }
  }

  const forced = Boolean(report?.data_quality?.forced)
  const warnings = (report?.data_quality?.warnings ?? []).filter(
    (w) => !forced || !String(w).toLowerCase().includes('force-generated'),
  )
  const completeness = report?.data_quality?.completeness

  return (
    <Modal
      open
      onClose={() => !forwarding && onClose()}
      size="lg"
      title={`Catchment report — ${request.target_name}`}
      description={
        report
          ? `Generated ${formatDate(report.created_at)}${report.reused ? ' · reused from an earlier study' : ''}${
              awaitingForward ? ' · review before forwarding' : ''
            }`
          : undefined
      }
      footer={
        <>
          <Button variant="secondary" disabled={forwarding} onClick={onClose}>
            Close
          </Button>
          {canForward && (
            <Button
              variant="accent"
              loading={forwarding}
              disabled={!awaitingForward}
              title={awaitingForward ? undefined : 'Already sent to the BD Manager'}
              onClick={() => void forward()}
            >
              <Send className="h-4 w-4" /> Send
            </Button>
          )}
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      {!report && !error && <Spinner label="Loading report..." />}
      {report && (
        <div className="space-y-5">
          {awaitingForward && (
            <Alert tone="info">
              Review this report and its warnings, then press <strong>Send</strong> to complete the
              study and send it to the BD Manager.
            </Alert>
          )}
          {canForward && !awaitingForward && request.status === 'COMPLETED' && (
            <Alert tone="success">This report has already been sent to the BD Manager.</Alert>
          )}

          {(warnings.length > 0 || forced) && (
            <div className="space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-amber-800">Warnings</p>
              {forced && (
                <Alert tone="warning">
                  This report was force-generated
                  {report.data_quality?.forced_by ? ` by ${String(report.data_quality.forced_by)}` : ''}.
                  It may include lanes that were not fully reviewed or lack photos.
                </Alert>
              )}
              {warnings.map((w) => (
                <Alert key={w} tone="warning">
                  {w}
                </Alert>
              ))}
            </div>
          )}

          {forwardError && <Alert>{forwardError}</Alert>}

          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {TOTAL_LABELS.filter(([k]) => report.totals[k] != null).map(([k, label]) => (
              <div key={k} className="rounded-lg bg-brand-50 p-3">
                <dt className="text-xs uppercase tracking-wide text-brand-700">{label}</dt>
                <dd className="text-xl font-extrabold text-brand-900">{formatNumber(report.totals[k])}</dd>
              </div>
            ))}
          </dl>

          {completeness != null && (
            <p className="text-sm text-slate-600">
              Data completeness <strong>{Math.round(Number(completeness) * 100)}%</strong>
              {report.survey_date_range?.start &&
                ` · surveyed ${report.survey_date_range.start} → ${report.survey_date_range.end}`}
            </p>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <ListBlock title="Opportunities" items={report.opportunities} tone="text-emerald-700" />
            <ListBlock title="Risks" items={report.risks} tone="text-rose-700" />
          </div>

          {(report.ai_summary || report.explanation) && (
            <div className="rounded-lg bg-slate-50 p-4 text-sm text-slate-700">
              <p className="whitespace-pre-line">{report.ai_summary || report.explanation}</p>
            </div>
          )}
        </div>
      )}
    </Modal>
  )
}

function ListBlock({ title, items, tone }: { title: string; items: string[]; tone: string }) {
  return (
    <div>
      <p className={`mb-1 text-xs font-semibold uppercase tracking-wide ${tone}`}>{title}</p>
      {items?.length ? (
        <ul className="list-disc space-y-1 pl-4 text-sm text-slate-700">
          {items.map((t, i) => (
            <li key={i}>{t}</li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-slate-500">None flagged.</p>
      )}
    </div>
  )
}
