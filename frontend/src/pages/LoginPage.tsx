import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { BrandLockup } from '@/components/Brand'
import { Button, Input, Spinner } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { getErrorMessage } from '@/services/api'
import { ROLE_BASE_PATH } from '@/types'

export default function LoginPage() {
  const { user, loading, login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner label="Loading..." />
      </div>
    )
  }

  if (user) return <Navigate to={ROLE_BASE_PATH[user.role]} replace />

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const next = await login(email.trim(), password)
      navigate(ROLE_BASE_PATH[next.role], { replace: true })
    } catch (err) {
      setError(getErrorMessage(err, 'Invalid email or password'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hero-grid relative flex flex-col justify-between overflow-hidden bg-brand-900 px-6 py-8 text-white sm:px-10 lg:px-14 lg:py-12">
        <div className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-brand-600/50 blur-3xl" aria-hidden />
        <BrandLockup />
        <div className="relative my-10 max-w-md lg:my-0">
          <span className="mb-4 inline-block h-1.5 w-12 rounded-full bg-accent" />
          <h1 className="text-3xl font-bold leading-tight !text-white sm:text-4xl">
            Find the next Savomart location with evidence, not instinct.
          </h1>
          <p className="mt-4 text-base text-brand-100/90">
            Area intelligence, property scouting and catchment surveys in one workflow for Chennai expansion.
          </p>
        </div>
        <p className="relative hidden text-xs text-brand-200 lg:block">
          Sign in with your SiteScout account. Your role determines your workspace.
        </p>
      </div>

      <div className="flex items-center justify-center bg-surface-muted px-6 py-10 sm:px-10">
        <div className="w-full max-w-md">
          <h2 className="text-2xl font-bold">Sign in</h2>
          <p className="mt-1 text-sm text-slate-600">Use the email and password issued by your administrator.</p>

          <form className="mt-8 space-y-4" onSubmit={(e) => void handleSubmit(e)}>
            <Input
              label="Email"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@savomart.local"
            />
            <Input
              label="Password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />

            {error && (
              <p role="alert" className="text-sm font-medium text-rose-600">
                {error}
              </p>
            )}

            <Button type="submit" className="w-full" loading={busy} disabled={busy}>
              Sign in
            </Button>
          </form>

          <p className="mt-6 rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-500">
            Default administrator (after seed): <span className="font-medium text-slate-700">admin@savomart.local</span> /{' '}
            <span className="font-medium text-slate-700">password</span>
          </p>
        </div>
      </div>
    </div>
  )
}
