import { AlertTriangle, Loader2, LogOut, RefreshCw } from 'lucide-react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { Button } from '../ui/Button'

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
    return (
      <div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 px-4">
        <Loader2 className="h-7 w-7 animate-spin text-blue-400" />
        <p className="text-sm text-slate-400">
          Verifying session and synchronizing profile...
        </p>
      </div>
    )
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
            Session Synchronization Failed
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-300">
            {syncError}
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Button onClick={retrySync} variant="primary" size="sm">
              <RefreshCw className="h-4 w-4" />
              <span>Retry Sync</span>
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
