import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Pencil, Send, Trash2 } from 'lucide-react'
import { Alert, Button } from '@/components/ui'
import { api, getErrorMessage } from '@/services/api'
import type { SurveyTask } from '@/types'

interface Props {
  task: SurveyTask
  onChanged: (message?: string) => void | Promise<void>
  className?: string
}

/** Edit / Send / Delete for a Survey Executive saved draft. */
export function DraftActions({ task, onChanged, className }: Props) {
  const [busy, setBusy] = useState<'send' | 'delete' | null>(null)
  const [error, setError] = useState<string | null>(null)

  if (!task.response_id || !task.response_is_draft) return null

  async function send() {
    if (!task.response_id) return
    setBusy('send')
    setError(null)
    try {
      await api.post(`/surveys/responses/${task.response_id}/submit/`)
      await onChanged(`${task.lane_name}: draft submitted for review.`)
    } catch (e) {
      setError(getErrorMessage(e, 'Could not send this draft. Open Edit to finish required fields.'))
    } finally {
      setBusy(null)
    }
  }

  async function remove() {
    if (!task.response_id) return
    const ok = window.confirm(
      `Delete the draft for “${task.lane_name}”?\n\nSaved answers and draft photos for this lane will be removed. You can start the survey again later.`,
    )
    if (!ok) return
    setBusy('delete')
    setError(null)
    try {
      await api.delete(`/surveys/responses/${task.response_id}/`)
      await onChanged(`${task.lane_name}: draft deleted.`)
    } catch (e) {
      setError(getErrorMessage(e, 'Could not delete the draft'))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className={className}>
      <div className="flex flex-wrap gap-2">
        <Link
          to={`/survey-executive/survey/${task.id}`}
          className="inline-flex h-10 flex-1 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 sm:flex-none"
        >
          <Pencil className="h-4 w-4" aria-hidden /> Edit
        </Link>
        <Button
          size="md"
          variant="accent"
          className="h-10 flex-1 sm:flex-none"
          loading={busy === 'send'}
          disabled={busy === 'delete'}
          onClick={() => void send()}
        >
          <Send className="h-4 w-4" aria-hidden /> Send
        </Button>
        <Button
          size="md"
          variant="danger"
          className="h-10 flex-1 sm:flex-none"
          loading={busy === 'delete'}
          disabled={busy === 'send'}
          onClick={() => void remove()}
        >
          <Trash2 className="h-4 w-4" aria-hidden /> Delete
        </Button>
      </div>
      {error && <Alert className="mt-2">{error}</Alert>}
    </div>
  )
}
