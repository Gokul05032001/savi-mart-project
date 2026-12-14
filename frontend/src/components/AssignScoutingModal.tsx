import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Alert, Button, Input, Modal, Select, Spinner, Textarea } from '@/components/ui'
import { api, getErrorMessage, listAll } from '@/services/api'
import { PRIORITIES, type Priority, type ScoutingAssignment, type User } from '@/types'
import { humanize } from '@/lib/utils'

export interface AssignHotspotOption {
  id: number
  name: string
  priority?: number
  suitability?: string
  score?: number | null
}

interface AssignScoutingModalProps {
  open: boolean
  onClose: () => void
  areaId: number
  areaName: string
  analysisId?: number | null
  /** Sections (Area 1, Area 2, …) — each gets its own executive dropdown. */
  hotspots?: AssignHotspotOption[]
  defaultHotspotId?: number | null
  onCreated?: (assignments: ScoutingAssignment[]) => void
}

function suitabilityLabel(h: AssignHotspotOption) {
  const s = h.suitability || (h.priority === 1 ? 'HIGH' : h.priority === 2 ? 'MEDIUM' : 'LOW')
  const score = h.score != null ? ` · ${Math.round(h.score)}` : ''
  return `${h.name} (${humanize(s)}${score})`
}

/** Assign one or more scored sections to BD Executives. */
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
  const [assignments, setAssignments] = useState<Record<number, string>>({})
  const [priority, setPriority] = useState<Priority>('MEDIUM')
  const [dueDate, setDueDate] = useState('')
  const [instructions, setInstructions] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [doneCount, setDoneCount] = useState(0)

  const sections = useMemo(() => {
    const sorted = [...hotspots].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }))
    // Per-section assign button → only that area; bulk "Assign areas" → all sections.
    if (defaultHotspotId != null) {
      const only = sorted.filter((h) => h.id === defaultHotspotId)
      return only.length > 0 ? only : sorted
    }
    return sorted
  }, [hotspots, defaultHotspotId])
  const multi = sections.length > 0
  const singleSection = defaultHotspotId != null && sections.length === 1

  useEffect(() => {
    if (!open) return
    setError(null)
    setDoneCount(0)
    setAssignments({})
    let cancelled = false
    listAll<User>('/users/', { role: 'BD_EXECUTIVE' })
      .then((u) => {
        if (cancelled) return
        setExecutives(u)
        if (sections.length && defaultHotspotId) {
          const only = u.length === 1 ? String(u[0]!.id) : ''
          setAssignments({ [defaultHotspotId]: only })
        }
      })
      .catch((e) => !cancelled && (setExecutives([]), setError(getErrorMessage(e, 'Could not load BD executives'))))
    return () => {
      cancelled = true
    }
  }, [open, defaultHotspotId, sections.length])

  const selectedPairs = sections
    .map((s) => ({ section: s, execId: assignments[s.id] }))
    .filter((p) => p.execId)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (multi) {
      if (selectedPairs.length === 0) {
        return setError(
          singleSection
            ? 'Choose a BD executive for this area.'
            : 'Choose at least one area and a BD executive.',
        )
      }
    } else if (!assignments[0]) {
      return setError('Choose a BD executive.')
    }

    setSaving(true)
    setError(null)
    try {
      const created: ScoutingAssignment[] = []
      if (multi) {
        for (const { section, execId } of selectedPairs) {
          const { data } = await api.post<ScoutingAssignment>('/scouting/assignments/', {
            area: areaId,
            area_analysis: analysisId ?? null,
            hotspot: section.id,
            assigned_to: Number(execId),
            priority,
            instructions:
              instructions.trim() ||
              `Scout properties in ${section.name} (${suitabilityLabel(section)}).`,
            due_date: dueDate || null,
          })
          created.push(data)
        }
      } else {
        const { data } = await api.post<ScoutingAssignment>('/scouting/assignments/', {
          area: areaId,
          area_analysis: analysisId ?? null,
          hotspot: null,
          assigned_to: Number(assignments[0]),
          priority,
          instructions,
          due_date: dueDate || null,
        })
        created.push(data)
      }
      setDoneCount(created.length)
      onCreated?.(created)
    } catch (err) {
      setError(getErrorMessage(err, 'Could not create the assignment(s)'))
    } finally {
      setSaving(false)
    }
  }

  const today = new Date().toISOString().slice(0, 10)
  const execOptions =
    executives?.map((u) => ({ value: String(u.id), label: u.display_name || u.email })) ?? []

  return (
    <Modal
      open={open}
      onClose={onClose}
      size={multi ? 'lg' : 'md'}
      title={singleSection ? `Assign ${sections[0]?.name ?? 'area'}` : 'Assign areas to BD executives'}
      description={
        singleSection
          ? `Assign ${sections[0]?.name} in ${areaName} to a BD executive for physical scouting.`
          : `Split ${areaName} across executives for physical scouting.`
      }
      footer={
        doneCount > 0 ? (
          <Button onClick={onClose}>Close</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" form="assign-scouting-form" loading={saving} disabled={!executives}>
              {multi && !singleSection ? `Assign ${selectedPairs.length || ''}`.trim() : 'Assign'}
            </Button>
          </>
        )
      }
    >
      {doneCount > 0 ? (
        <Alert tone="success">
          {doneCount} assignment{doneCount === 1 ? '' : 's'} created. Executives will see them under My
          Assignments.
        </Alert>
      ) : (
        <form id="assign-scouting-form" onSubmit={submit} className="space-y-4">
          {!executives ? (
            <Spinner label="Loading executives..." />
          ) : multi ? (
            <div className="space-y-3">
              {!singleSection && (
                <p className="text-sm text-slate-600">
                  Pick a BD executive for each section you want scouted. Leave a row empty to skip that
                  area.
                </p>
              )}
              <ul className="max-h-72 space-y-2 overflow-y-auto rounded-lg border border-slate-200 p-2">
                {sections.map((s) => (
                  <li
                    key={s.id}
                    className="grid gap-2 rounded-md bg-slate-50 p-2 sm:grid-cols-[minmax(0,1fr)_minmax(12rem,14rem)] sm:items-center"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-900">{s.name}</p>
                      <p className="truncate text-xs text-slate-500">{suitabilityLabel(s)}</p>
                    </div>
                    <Select
                      aria-label={`Assign ${s.name}`}
                      value={assignments[s.id] ?? ''}
                      onChange={(e) =>
                        setAssignments((cur) => ({ ...cur, [s.id]: e.target.value }))
                      }
                      placeholder={singleSection ? 'Select a BD executive' : 'Unassigned'}
                      options={execOptions}
                      required={singleSection}
                    />
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <Select
              label="Assign to"
              value={assignments[0] ?? ''}
              onChange={(e) => setAssignments({ 0: e.target.value })}
              placeholder="Select a BD executive"
              options={execOptions}
              required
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
