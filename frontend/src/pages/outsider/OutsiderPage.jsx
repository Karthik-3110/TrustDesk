import { useState } from 'react'
import { CheckCircle2, LogOut, RefreshCw } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { useAuth } from '../../hooks/useAuth'
import apiClient from '../../services/api/axios'

export function OutsiderPage() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [meData, setMeData] = useState(null)
  const [loadingMe, setLoadingMe] = useState(false)
  const [meError, setMeError] = useState('')

  async function handleVerifyMe() {
    setLoadingMe(true)
    setMeError('')
    try {
      const response = await apiClient.get('/api/auth/me')
      setMeData(response.data)
    } catch (err) {
      setMeError(err?.message || 'Failed to load /api/auth/me')
    } finally {
      setLoadingMe(false)
    }
  }

  async function handleLogout() {
    await logout()
    navigate('/login', { replace: true })
  }

  const profile = meData || user

  return (
    <section className="mx-auto max-w-3xl px-4 py-16 sm:px-6 lg:px-8">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <span className="inline-block rounded-md border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 text-xs font-mono text-blue-300">
              /outsider
            </span>
            <h1 className="mt-3 text-2xl font-semibold tracking-tight text-white">
              Authenticated Workspace
            </h1>
            <p className="mt-1 text-sm text-slate-400">
              Your Firebase identity is verified and synchronized with
              PostgreSQL.
            </p>
          </div>
          <Button onClick={handleLogout} variant="secondary" size="sm">
            <LogOut className="h-4 w-4" />
            <span>Logout</span>
          </Button>
        </div>

        {profile && (
          <dl className="mt-6 grid gap-4 rounded-xl border border-slate-800 bg-slate-950/60 p-5 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wider text-slate-500">
                User ID
              </dt>
              <dd className="mt-1 font-mono text-sm font-semibold text-blue-300">
                {profile.id}
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider text-slate-500">
                Full Name
              </dt>
              <dd className="mt-1 text-sm text-white">{profile.full_name}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider text-slate-500">
                Email
              </dt>
              <dd className="mt-1 text-sm text-slate-200">{profile.email}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider text-slate-500">
                Status
              </dt>
              <dd className="mt-1 inline-flex items-center gap-1.5 text-sm text-emerald-400">
                <CheckCircle2 className="h-4 w-4" />
                <span>
                  {profile.is_active ? 'Active' : 'Inactive'} ·{' '}
                  {profile.email_verified ? 'Verified' : 'Unverified'}
                </span>
              </dd>
            </div>
          </dl>
        )}

        <div className="mt-6 flex flex-wrap items-center gap-3">
          <Button
            type="button"
            onClick={handleVerifyMe}
            variant="primary"
            size="sm"
            disabled={loadingMe}
          >
            <RefreshCw
              className={`h-4 w-4 ${loadingMe ? 'animate-spin' : ''}`}
            />
            <span>Refresh Profile (/api/auth/me)</span>
          </Button>
          {meError && <span className="text-sm text-red-400">{meError}</span>}
        </div>
      </div>
    </section>
  )
}
