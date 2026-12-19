import { useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Loader2,
  Mail,
  Shield,
  XCircle,
} from 'lucide-react'
import { useOrganization } from '../../hooks/useOrganization'
import { Button } from '../ui/Button'

export function PendingInvitationsSection() {
  const { pendingInvitations, acceptInvitation, rejectInvitation } =
    useOrganization()
  const [busyId, setBusyId] = useState(null)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')

  async function handleAccept(inv) {
    setBusyId(inv.id)
    setError('')
    setFeedback('')
    try {
      const res = await acceptInvitation(inv.id)
      setFeedback(
        `Joined ${res.organization_name} (${res.organization_id}) as ${res.role}.`
      )
    } catch (err) {
      setError(err?.message || 'Unable to accept invitation.')
    } finally {
      setBusyId(null)
    }
  }

  async function handleReject(inv) {
    setBusyId(inv.id)
    setError('')
    setFeedback('')
    try {
      await rejectInvitation(inv.id)
      setFeedback(`Declined invitation to ${inv.organization_name}.`)
    } catch (err) {
      setError(err?.message || 'Unable to reject invitation.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 shadow-xl shadow-slate-950/50 space-y-5">
      <div className="flex items-center justify-between gap-3 border-b border-slate-800 pb-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-600/15 text-blue-400">
            <Mail className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-white">
              Organization Invitations
            </h2>
            <p className="text-xs text-slate-400">
              Pending invitations sent to your TrustDesk account.
            </p>
          </div>
        </div>
        {pendingInvitations.length > 0 && (
          <span className="rounded-full border border-blue-500/30 bg-blue-500/15 px-2.5 py-0.5 text-xs font-medium text-blue-300">
            {pendingInvitations.length} pending
          </span>
        )}
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {feedback && (
        <div className="flex items-center gap-2.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-300">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}

      {pendingInvitations.length === 0 ? (
        <p className="text-sm text-slate-400">
          You have no pending organization invitations.
        </p>
      ) : (
        <div className="space-y-3">
          {pendingInvitations.map((inv) => {
            const isBusy = busyId === inv.id
            return (
              <div
                key={inv.id}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-white">
                      {inv.organization_name}
                    </span>
                    <span className="rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 font-mono text-xs text-blue-300">
                      {inv.organization_id}
                    </span>
                    <span className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-xs capitalize text-slate-200">
                      <Shield className="h-3 w-3 text-blue-400" />
                      {inv.role}
                    </span>
                    <span className="inline-flex items-center gap-1 rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-xs text-amber-300">
                      <Clock className="h-3 w-3" />
                      Pending
                    </span>
                  </div>
                  <p className="text-xs text-slate-400">
                    Invited by {inv.invited_by_name} ({inv.invited_by_email}) ·
                    Sent {new Date(inv.created_at).toLocaleDateString()} ·
                    Expires {new Date(inv.expires_at).toLocaleDateString()}
                  </p>
                </div>

                <div className="flex items-center gap-2.5 shrink-0">
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    disabled={isBusy}
                    onClick={() => handleAccept(inv)}
                  >
                    {isBusy ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4" />
                    )}
                    <span>Accept Invitation</span>
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={isBusy}
                    onClick={() => handleReject(inv)}
                  >
                    <XCircle className="h-4 w-4 text-red-400" />
                    <span>Reject Invitation</span>
                  </Button>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
