import { AlertTriangle, LogOut, RefreshCw } from 'lucide-react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { Button } from '../ui/Button'

function SessionLoadingSkeleton() {
  return (
    <section className="mx-auto max-w-3xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="rounded-md border border-line bg-surface p-5 animate-pulse">
        <div className="flex items-center gap-4">
          <div className="h-14 w-14 rounded-full bg-soft" />
          <div className="space-y-2.5 flex-1">
            <div className="h-5 w-44 rounded bg-soft" />
            <div className="h-3.5 w-64 rounded bg-soft" />
          </div>
        </div>
        <div className="mt-8 grid gap-4 sm:grid-cols-2">
          <div className="h-16 rounded-md bg-soft" />
          <div className="h-16 rounded-md bg-soft" />
          <div className="h-16 rounded-md bg-soft" />
          <div className="h-16 rounded-md bg-soft" />
        </div>
      </div>
    </section>
  )
}

export function ProtectedRoute({ children, admin }) {
  const {
    firebaseUser,
    loading,
    syncing,
    syncError,
    isAuthenticated,
    retrySync,
    logout,
  } = useAuth()
  const location = useLocation()

  if (loading || syncing) {
    return <SessionLoadingSkeleton />
  }

  if (firebaseUser && !firebaseUser.emailVerified) {
    return (
      <Navigate
        to={admin ? '/super-admin/login' : '/login'}
        state={{ from: location }}
        replace
      />
    )
  }

  if (firebaseUser && syncError) {
    return (
      <section className="mx-auto max-w-lg px-4 py-20 sm:px-6">
        <div className="rounded-md border border-red-500/30 bg-surface p-5">
          <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-md border border-red-500/30 bg-red-500/10 text-danger">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <h1 className="text-xl font-semibold text-ink">
            We couldn’t restore your session
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-muted">{syncError}</p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Button onClick={retrySync} variant="primary" size="sm">
              <RefreshCw className="h-4 w-4" />
              <span>Retry</span>
            </Button>
            <Button onClick={logout} variant="secondary" size="sm">
              <LogOut className="h-4 w-4" />
              <span>Sign Out</span>
            </Button>
          </div>
        </div>
      </section>
    )
  }

  if (!isAuthenticated) {
    return (
      <Navigate
        to={admin ? '/super-admin/login' : '/login'}
        state={{ from: location }}
        replace
      />
    )
  }

  return children
}
