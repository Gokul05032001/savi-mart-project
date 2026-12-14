import { useEffect, useState } from 'react'
import { Alert, Button, Modal, Select, Spinner, Textarea } from '@/components/ui'
import { api, getErrorMessage, mediaUrl } from '@/services/api'
import { formatDateTime, humanize } from '@/lib/utils'
import type { SurveyResponse, SurveyTask } from '@/types'

const GROUPS: { title: string; fields: (keyof SurveyResponse)[] }[] = [
  { title: 'Road', fields: ['road_type', 'road_width', 'road_condition', 'accessibility'] },
  { title: 'Residential', fields: ['houses_count', 'apartment_buildings', 'estimated_households'] },
  { title: 'Commercial', fields: ['grocery_shops', 'supermarkets', 'vegetable_shops', 'pharmacies', 'other_shops', 'vacant_commercial'] },
  { title: 'Movement', fields: ['foot_traffic', 'vehicle_traffic', 'parking', 'public_transport', 'pedestrian_access'] },
]

const DECISIONS = [
  { value: 'approve', label: 'Approve' },
  { value: 'correction_required', label: 'Send back for correction' },
  { value: 'reject', label: 'Reject lane' },
]

interface Props {
  task: SurveyTask
  onClose: () => void
  onReviewed: (message: string) => void
}

export function ReviewResponseModal({ task, onClose, onReviewed }: Props) {
  const [response, setResponse] = useState<SurveyResponse | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [decision, setDecision] = useState('approve')
  const [comment, setComment] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!task.response_id) return setLoadError('This lane has no response yet.')
    api
      .get<SurveyResponse>(`/surveys/responses/${task.response_id}/`)
      .then(({ data }) => setResponse(data))
      .catch((e) => setLoadError(getErrorMessage(e, 'Could not load the response')))
  }, [task.response_id])

  async function submit() {
    if (!response) return
    setSaving(true)
    setError(null)
    try {
      await api.post(`/surveys/responses/${response.id}/review/`, { decision, comment })
      onReviewed(`${task.lane_name}: ${DECISIONS.find((d) => d.value === decision)?.label.toLowerCase()}.`)
    } catch (e) {
      setError(getErrorMessage(e, 'Could not record the review'))
    } finally {
      setSaving(false)
    }
  }

  const needsComment = decision !== 'approve'

  return (
    <Modal
      open
      onClose={onClose}
      size="lg"
      title={`Review — ${task.lane_name}`}
      description={response ? `Submitted ${formatDateTime(response.submitted_at)} · surveyed ${response.survey_date}` : undefined}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button loading={saving} disabled={!response || (needsComment && !comment.trim())} onClick={submit}>
            Submit review
          </Button>
        </>
      }
    >
      {loadError && <Alert>{loadError}</Alert>}
      {!response && !loadError && <Spinner label="Loading response..." />}
      {response && (
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2">
            {GROUPS.map((g) => (
              <div key={g.title} className="rounded-lg border border-slate-200 p-3">
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-brand-700">{g.title}</p>
                <dl className="space-y-1 text-sm">
                  {g.fields.map((f) => (
                    <div key={f} className="flex justify-between gap-3">
                      <dt className="text-slate-500">{humanize(f)}</dt>
                      <dd className="font-medium text-slate-900">{response[f] === null || response[f] === '' ? '—' : humanize(String(response[f]))}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            ))}
          </div>
          {response.notes && <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">{response.notes}</p>}
          {response.latitude != null && (
            <p className="text-xs text-slate-500">
              GPS: {response.latitude.toFixed(5)}, {response.longitude?.toFixed(5)}
            </p>
          )}
          {response.photos.length > 0 && (
            <div className="flex gap-2 overflow-x-auto pb-1">
              {response.photos.map((p) => (
                <a key={p.id} href={mediaUrl(p.image)} target="_blank" rel="noreferrer" className="shrink-0">
                  <img src={mediaUrl(p.image)} alt={p.caption || p.category} className="h-20 w-28 rounded-lg object-cover ring-1 ring-slate-200" />
                </a>
              ))}
            </div>
          )}
          <Select label="Decision" value={decision} onChange={(e) => setDecision(e.target.value)} options={DECISIONS} />
          <Textarea
            label={needsComment ? 'Comment (required)' : 'Comment (optional)'}
            rows={3}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
          />
          {error && <Alert>{error}</Alert>}
        </div>
      )}
    </Modal>
  )
}
