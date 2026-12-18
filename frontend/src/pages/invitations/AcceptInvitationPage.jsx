import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  MailCheck,
  ShieldCheck,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'
import {
  acceptInvitationApi,
  validateInvitationApi,
} from '../../services/api/invitations'

export function AcceptInvitationPage() {
  const { token } = useParams()
  const { isAuthenticated, user, loading: authLoading } = useAuth()
  const { refreshOrganizations } = useOrganization()
  const navigate = useNavigate()
  const location = useLocation()

  const [preview, setPreview] = useState(null)
  const [loading, setLoading] = useState(true)
  const [accepting, setAccepting] = useState(false)
  const [error, setError] = useState('')
  const [accepted, setAccepted] = useState(null)

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      setError('')
      try {
        const data = await validateInvitationApi(token)
        if (active) setPreview(data)
      } catch (err) {
        if (active) {
          setError(err?.message || 'Invitation is invalid or unavailable.')
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => {
      active = false
    }
  }, [token])

  async function handleAccept() {
    setAccepting(true)
    setError('')
    try {
      const result = await acceptInvitationApi(token)
      setAccepted(result)
      await refreshOrganizations()
    } catch (err) {
      setError(err?.message || 'Unable to accept invitation.')
    } finally {
      setAccepting(false)
    }
  }

  if (loading || authLoading) {
    return (
      <section className="mx-auto max-w-md px-4 py-20 text-center">
        <Loader2 className="mx-auto h-7 w-7 animate-spin text-blue-400" />
        <p className="mt-3 text-sm text-slate-400">Validating invitation...</p>
      </section>
    )
  }

  if (accepted) {
    return (
      <section className="mx-auto max-w-md px-4 py-16 sm:px-6">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center">
          <div className="mx-auto mb-4 inline-flex h-12 w-12 items-center justify-center rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-400">
            <CheckCircle2 className="h-6 w-6" />
          </div>
          <h1 className="text-xl font-semibold text-white">
            Joined {accepted.organization_name}
          </h1>
          <p className="mt-2 text-sm text-slate-300">
            You are now an active{' '}
            <span className="capitalize font-medium text-blue-300">
              {accepted.role}
            </span>{' '}
            of{' '}
            <span className="font-mono text-white">
              {accepted.organization_id}
            </span>
            .
          </p>
          <div className="mt-6">
            <Button
              type="button"
              variant="primary"
              className="w-full"
              onClick={() => navigate('/organization', { replace: true })}
            >
              Open Organization Workspace
            </Button>
          </div>
        </div>
      </section>
    )
  }

  return (
    <section className="mx-auto max-w-md px-4 py-16 sm:px-6">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 shadow-xl shadow-slate-950/50">
        <div className="mb-5 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-600/15 text-blue-400">
            <MailCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-white">
              Organization Invitation
            </h1>
            <p className="text-xs text-slate-400">
              Verify your identity to join this workspace.
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-5 flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {preview && (
          <div className="space-y-4">
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-slate-400">Organization</span>
                <span className="font-medium text-white">
                  {preview.organization_name} ({preview.organization_id})
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Invited Email</span>
                <span className="text-slate-200">{preview.invited_email}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Assigned Role</span>
                <span className="inline-flex items-center gap-1 capitalize text-blue-300">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  {preview.role}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Status</span>
                <span className="capitalize text-slate-200">
                  {preview.status}
                </span>
              </div>
            </div>

            {preview.status !== 'pending' ? (
              <p className="text-sm text-amber-300">
                This invitation is {preview.status} and can no longer be
                accepted.
              </p>
            ) : !isAuthenticated ? (
              <div className="space-y-3">
                <p className="text-xs text-slate-400">
                  Sign in or register with{' '}
                  <span className="text-white font-medium">
                    {preview.invited_email}
                  </span>{' '}
                  to accept this invitation.
                </p>
                <div className="grid grid-cols-2 gap-3">
                  <Button
                    to="/login"
                    state={{ from: location }}
                    variant="primary"
                    size="sm"
                  >
                    Sign In
                  </Button>
                  <Button
                    to="/register"
                    state={{ from: location }}
                    variant="secondary"
                    size="sm"
                  >
                    Register
                  </Button>
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-xs text-slate-400">
                  Signed in as{' '}
                  <span className="text-white font-medium">{user?.email}</span>
                </p>
                <Button
                  type="button"
                  variant="primary"
                  className="w-full"
                  disabled={accepting}
                  onClick={handleAccept}
                >
                  {accepting ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4" />
                  )}
                  <span>
                    {accepting ? 'Joining...' : 'Accept Invitation'}
                  </span>
                </Button>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  )
}
