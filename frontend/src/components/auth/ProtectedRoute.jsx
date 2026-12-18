import { AlertTriangle, LogOut, RefreshCw } from 'lucide-react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { Button } from '../ui/Button'

function SessionLoadingSkeleton() {
  return (
    <section className="mx-auto max-w-3xl px-4 py-16 sm:px-6 lg:px-8">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-8 animate-pulse">
        <div className="flex items-center gap-4">
          <div className="h-14 w-14 rounded-full bg-slate-800" />
          <div className="space-y-2.5 flex-1">
            <div className="h-5 w-44 rounded bg-slate-800" />
            <div className="h-3.5 w-64 rounded bg-slate-800/80" />
          </div>
        </div>
        <div className="mt-8 grid gap-4 sm:grid-cols-2">
          <div className="h-16 rounded-xl bg-slate-800/60" />
          <div className="h-16 rounded-xl bg-slate-800/60" />
          <div className="h-16 rounded-xl bg-slate-800/60" />
          <div className="h-16 rounded-xl bg-slate-800/60" />
        </div>
      </div>
    </section>
  )
}

export function ProtectedRoute({ children }) {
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
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  if (firebaseUser && syncError) {
    return (
      <section className="mx-auto max-w-lg px-4 py-20 sm:px-6">
        <div className="rounded-xl border border-red-500/30 bg-slate-900/80 p-8">
          <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-lg border border-red-500/30 bg-red-500/10 text-red-400">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <h1 className="text-xl font-semibold text-white">
            Session Restoration Failed
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-300">
            {syncError}
          </p>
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
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  return children
}
