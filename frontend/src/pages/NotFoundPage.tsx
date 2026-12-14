import { Link } from 'react-router-dom'
import { buttonVariants } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { ROLE_BASE_PATH } from '@/types'

export default function NotFoundPage() {
  const { user } = useAuth()
  return (
    <div className="flex min-h-[70vh] flex-col items-center justify-center px-6 text-center">
      <p className="text-6xl font-bold text-brand">404</p>
      <h1 className="mt-3 text-xl font-semibold">Page not found</h1>
      <p className="mt-1 text-sm text-slate-500">The page you are looking for does not exist.</p>
      <Link to={user ? ROLE_BASE_PATH[user.role] : '/login'} className={`${buttonVariants()} mt-6`}>
        {user ? 'Back to dashboard' : 'Go to login'}
      </Link>
    </div>
  )
}
