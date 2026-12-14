import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { FullPageSpinner } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { ROLE_BASE_PATH, type Role } from '@/types'

/**
 * Requires a signed-in user. When `allow` is given, other roles are
 * redirected to their own workspace (backend still enforces permissions).
 */
export function ProtectedRoute({ allow }: { allow?: Role }) {
  const { user, loading } = useAuth()
  const location = useLocation()

  if (loading) return <FullPageSpinner />
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (allow && user.role !== allow) return <Navigate to={ROLE_BASE_PATH[user.role]} replace />
  return <Outlet />
}

export function HomeRedirect() {
  const { user, loading } = useAuth()
  if (loading) return <FullPageSpinner />
  return <Navigate to={user ? ROLE_BASE_PATH[user.role] : '/login'} replace />
}
