import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Page, PageHeader } from '@/components/PageHeader'
import { Alert, Badge, Button, Card, CardContent, CardHeader, Input, Select, Spinner, StatusBadge } from '@/components/ui'
import { api, getErrorMessage, listAll } from '@/services/api'
import { formatDateTime, humanize } from '@/lib/utils'
import { Role, ROLE_LABELS, type User } from '@/types'

interface RoleOption {
  value: string
  label: string
}

const EMPTY_FORM = {
  email: '',
  password: '',
  display_name: '',
  role: Role.BD_MANAGER as string,
}

export default function AdminUsersPage() {
  const [users, setUsers] = useState<User[] | null>(null)
  const [roles, setRoles] = useState<RoleOption[]>([])
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [form, setForm] = useState(EMPTY_FORM)
  const [saving, setSaving] = useState(false)
  const [busyId, setBusyId] = useState<number | string | null>(null)

  const reload = useCallback(async () => {
    try {
      const [list, roleData] = await Promise.all([
        listAll<User>('/users/', { ordering: 'role' }),
        api.get<RoleOption[]>('/users/operational-roles/').then((r) => r.data),
      ])
      setUsers(list)
      setRoles(roleData)
      setError(null)
    } catch (e) {
      setError(getErrorMessage(e, 'Could not load users'))
      setUsers([])
    }
  }, [])

  useEffect(() => {
    void reload()
  }, [reload])

  async function handleCreate(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    setNotice(null)
    try {
      await api.post('/users/', form)
      setForm(EMPTY_FORM)
      setNotice(`Created ${form.email}`)
      await reload()
    } catch (err) {
      setError(getErrorMessage(err, 'Could not create user'))
    } finally {
      setSaving(false)
    }
  }

  async function toggleActive(u: User) {
    setBusyId(u.id)
    setError(null)
    try {
      await api.patch(`/users/${u.id}/`, { is_active: !u.is_active })
      await reload()
    } catch (err) {
      setError(getErrorMessage(err, 'Could not update user'))
    } finally {
      setBusyId(null)
    }
  }

  async function removeUser(u: User) {
    if (u.role === Role.ADMINISTRATOR) {
      setError('Administrators cannot be deleted from this list.')
      return
    }
    if (!window.confirm(`Delete user ${u.email}? They will be deactivated and can no longer sign in.`)) return
    setBusyId(u.id)
    setError(null)
    try {
      await api.delete(`/users/${u.id}/`)
      setNotice(`Removed ${u.email}`)
      await reload()
    } catch (err) {
      setError(getErrorMessage(err, 'Could not delete user'))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <Page>
      <PageHeader
        title="User management"
        description="Create and manage BD and Survey accounts. Each user sees only their role dashboard after login."
      />

      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {notice && <Alert tone="success" className="mb-4">{notice}</Alert>}

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-2">
          <CardHeader title="Add user" description="Assign one of the four operational roles." />
          <CardContent>
            <form className="space-y-3" onSubmit={(e) => void handleCreate(e)}>
              <Input
                label="Email"
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
              />
              <Input
                label="Display name"
                value={form.display_name}
                onChange={(e) => setForm((f) => ({ ...f, display_name: e.target.value }))}
              />
              <Select
                label="Role"
                value={form.role}
                onChange={(e) => setForm((f) => ({ ...f, role: e.target.value }))}
                options={(roles.length
                  ? roles
                  : Object.values(Role)
                      .filter((r) => r !== Role.ADMINISTRATOR)
                      .map((r) => ({ value: r, label: ROLE_LABELS[r] }))
                ).map((r) => ({ value: r.value, label: r.label }))}
              />
              <Input
                label="Temporary password"
                type="password"
                required
                minLength={6}
                value={form.password}
                onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
              />
              <Button type="submit" loading={saving} className="w-full">
                Create user
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="lg:col-span-3">
          <CardHeader title="All users" description={`${users?.length ?? 0} accounts`} />
          <CardContent>
            {users === null ? (
              <Spinner label="Loading users..." />
            ) : users.length === 0 ? (
              <p className="text-sm text-slate-500">No users yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-sm">
                  <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="pb-2 pr-3 font-semibold">User</th>
                      <th className="pb-2 pr-3 font-semibold">Role</th>
                      <th className="pb-2 pr-3 font-semibold">Status</th>
                      <th className="pb-2 pr-3 font-semibold">Joined</th>
                      <th className="pb-2 font-semibold">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {users.map((u) => (
                      <tr key={u.id}>
                        <td className="py-3 pr-3">
                          <p className="font-medium text-slate-900">{u.display_name || u.email}</p>
                          <p className="text-xs text-slate-500">{u.email}</p>
                        </td>
                        <td className="py-3 pr-3">
                          <Badge tone="brand">{ROLE_LABELS[u.role] || humanize(u.role)}</Badge>
                        </td>
                        <td className="py-3 pr-3">
                          <StatusBadge status={u.is_active ? 'APPROVED' : 'REJECTED'} />
                          <span className="ml-1 text-xs text-slate-500">{u.is_active ? 'Active' : 'Inactive'}</span>
                        </td>
                        <td className="py-3 pr-3 text-xs text-slate-500">{formatDateTime(u.date_joined)}</td>
                        <td className="py-3">
                          <div className="flex flex-wrap gap-2">
                            {u.role !== Role.ADMINISTRATOR && (
                              <>
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  loading={busyId === u.id}
                                  onClick={() => void toggleActive(u)}
                                >
                                  {u.is_active ? 'Disable' : 'Enable'}
                                </Button>
                                <Button
                                  size="sm"
                                  variant="danger"
                                  loading={busyId === u.id}
                                  onClick={() => void removeUser(u)}
                                >
                                  Delete
                                </Button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </Page>
  )
}
