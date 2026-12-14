import { Link } from 'react-router-dom'
import { ArrowRight, Shield, Users } from 'lucide-react'
import { RoleDashboard } from '@/components/RoleDashboard'
import { Card, CardContent, CardHeader } from '@/components/ui'
import { Role } from '@/types'

export default function AdminDashboard() {
  return (
    <RoleDashboard
      role={Role.ADMINISTRATOR}
      headline="Administration"
      summary="Manage SiteScout users and roles. Operational staff only see the dashboard for their assigned role."
      stats={[
        { label: 'Your role', value: 'Admin', icon: Shield, hint: 'Full user management' },
        { label: 'Users', value: '→', icon: Users, hint: 'Create BD & Survey accounts' },
      ]}
      nextActions={['users']}
    >
      <Card>
        <CardHeader title="Quick start" />
        <CardContent className="space-y-3 text-sm text-slate-600">
          <p>1. Open Users and create accounts for BD Manager, BD Executive, Survey Manager and Survey Executive.</p>
          <p>2. Share each person’s email and temporary password with them.</p>
          <p>3. When they sign in, they land only on their role workspace — no role switcher.</p>
          <Link to="/admin/users" className="inline-flex items-center gap-1 font-semibold text-brand hover:underline">
            Manage users <ArrowRight className="h-4 w-4" />
          </Link>
        </CardContent>
      </Card>
    </RoleDashboard>
  )
}
