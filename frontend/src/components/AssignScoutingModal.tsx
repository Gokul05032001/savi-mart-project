import { useEffect, useState, type FormEvent } from 'react'
import { Alert, Button, Input, Modal, Select, Spinner, Textarea } from '@/components/ui'
import { api, getErrorMessage, listAll } from '@/services/api'
import { PRIORITIES, type Priority, type ScoutingAssignment, type User } from '@/types'
import { humanize } from '@/lib/utils'

export interface AssignHotspotOption {
  id: number
  name: string
  priority?: number
}

interface AssignScoutingModalProps {
  open: boolean
  onClose: () => void
  areaId: number
  areaName: string
  analysisId?: number | null
  /** When provided the manager can optionally target a single hotspot. */
  hotspots?: AssignHotspotOption[]
  defaultHotspotId?: number | null
  onCreated?: (assignment: ScoutingAssignment) => void
}

/** POST /scouting/assignments/ - BD Manager assigns an area (or hotspot) to a BD Executive. */
export function AssignScoutingModal({
  open,
  onClose,
  areaId,
  areaName,
  analysisId,
  hotspots = [],
  defaultHotspotId,
  onCreated,
}: AssignScoutingModalProps) {
  const [executives, setExecutives] = useState<User[] | null>(null)
  const [assignedTo, setAssignedTo] = useState('')
  const [hotspotId, setHotspotId] = useState('')
  const [priority, setPriority] = useState<Priority>('MEDIUM')
  const [dueDate, setDueDate] = useState('')
  const [instructions, setInstructions] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [done, setDone] = useState(false)

  useEffect(() => {
    if (!open) return
    setError(null)
    setDone(false)
    setHotspotId(defaultHotspotId ? String(defaultHotspotId) : '')
    let cancelled = false
    listAll<User>('/users/', { role: 'BD_EXECUTIVE' })
      .then((u) => {
        if (cancelled) return
        setExecutives(u)
        setAssignedTo((cur) => cur || (u.length === 1 ? String(u[0]!.id) : ''))
      })
      .catch((e) => !cancelled && (setExecutives([]), setError(getErrorMessage(e, 'Could not load BD executives'))))
    return () => {
      cancelled = true
    }
  }, [open, defaultHotspotId])

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!assignedTo) return setError('Choose a BD executive.')
    setSaving(true)
    setError(null)
    try {
      const { data } = await api.post<ScoutingAssignment>('/scouting/assignments/', {
        area: areaId,
        area_analysis: analysisId ?? null,
        hotspot: hotspotId ? Number(hotspotId) : null,
        assigned_to: Number(assignedTo),
        priority,
        instructions,
        due_date: dueDate || null,
      })
      setDone(true)
      onCreated?.(data)
    } catch (err) {
      setError(getErrorMessage(err, 'Could not create the assignment'))
    } finally {
      setSaving(false)
    }
  }

  const today = new Date().toISOString().slice(0, 10)

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Assign scouting"
      description={`Ask a BD executive to scout properties in ${areaName}.`}
      footer={
        done ? (
          <Button onClick={onClose}>Close</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" form="assign-scouting-form" loading={saving} disabled={!executives}>
              Assign
            </Button>
          </>
        )
      }
    >
      {done ? (
        <Alert tone="success">Assignment created. The executive will see it under My Assignments.</Alert>
      ) : (
        <form id="assign-scouting-form" onSubmit={submit} className="space-y-4">
          {!executives ? (
            <Spinner label="Loading executives..." />
          ) : (
            <Select
              label="Assign to"
              value={assignedTo}
              onChange={(e) => setAssignedTo(e.target.value)}
              placeholder="Select a BD executive"
              options={executives.map((u) => ({ value: String(u.id), label: u.display_name || u.email }))}
              required
            />
          )}
          {hotspots.length > 0 && (
            <Select
              label="Hotspot (optional)"
              value={hotspotId}
              onChange={(e) => setHotspotId(e.target.value)}
              placeholder="Whole area"
              options={hotspots.map((h) => ({ value: String(h.id), label: h.name }))}
            />
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <Select
              label="Priority"
              value={priority}
              onChange={(e) => setPriority(e.target.value as Priority)}
              options={PRIORITIES.map((p) => ({ value: p, label: humanize(p) }))}
            />
            <Input label="Due date" type="date" min={today} value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
          </div>
          <Textarea
            label="Instructions"
            rows={3}
            placeholder="Ground floor, 800+ sq ft, main-road frontage..."
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
          />
          {error && <Alert>{error}</Alert>}
        </form>
      )}
    </Modal>
  )
}
