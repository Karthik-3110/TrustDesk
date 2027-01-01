import { useResource } from '../../hooks/useResource'
import api from '../../services/api/axios'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  Ban,
  CheckCircle2,
  Loader2,
  MailPlus,
  Shield,
  Trash2,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'
import {
  createInvitationApi,
  revokeInvitationApi,
} from '../../services/api/invitations'
import {
  removeOrganizationMemberApi,
  updateOrganizationMemberRoleApi,
} from '../../services/api/organizations'

const ASSIGNABLE_ROLES = [
  'member',
  'document_manager',
  'publisher',
  'reviewer',
  'admin',
]

export function OrganizationMembersPage({ pending = false }) {
  const { user } = useAuth()
  const { activeOrganization, refreshOrganizations } = useOrganization()

  const [revision, bump] = useState(0)
  const [showInvite, toggle] = useState(false)
  const [busy, setBusy] = useState(false)
  const orgId = activeOrganization.organization_id
  const base = '/api/organizations/' + orgId
  const {
    data = [],
    loading,
    error: loadError,
  } = useResource(base + (pending ? '/invitations' : '/members'), revision)
  const invitations = data.filter((i) =>
    ['pending', 'expired'].includes(i.status),
  )
  function loadData() {
    bump((n) => n + 1)
  }
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const [inviteEmail, setInviteEmail] = useState('')
  const [inviteRole, setInviteRole] = useState('member')
  const [inviting, setInviting] = useState(false)
  const [inviteError, setInviteError] = useState('')

  const owner = activeOrganization?.role === 'owner'
  const canManage = activeOrganization?.permissions.includes('members.invite')
  async function operate(path) {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      await api.post(base + path)
      setSuccess(
        path.includes('resend')
          ? 'Invitation renewed.'
          : 'Ownership transferred.',
      )
      loadData()
      if (path.startsWith('/transfer')) await refreshOrganizations()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  async function handleInvite(event) {
    event.preventDefault()
    if (!orgId || inviting) return
    setInviteError('')
    setSuccess('')

    if (!inviteEmail.trim().includes('@')) {
      setInviteError('Please enter a valid registered email address.')
      return
    }

    setInviting(true)
    setBusy(true)
    try {
      const created = await createInvitationApi(orgId, {
        invited_email: inviteEmail.trim(),
        role: inviteRole,
      })
      setInviteEmail('')
      setSuccess(
        `In-app invitation sent to ${created.invited_email}. They can accept or reject it from their TrustDesk dashboard.`,
      )
      if (pending) loadData()
      toggle(false)
    } catch (err) {
      setInviteError(err?.message || 'Unable to send invitation.')
    } finally {
      setBusy(false)
      setInviting(false)
    }
  }

  async function handleRevoke(invitationId) {
    if (!orgId || !window.confirm('Revoke this pending invitation?')) return
    setError('')
    setSuccess('')
    setBusy(true)
    try {
      await revokeInvitationApi(orgId, invitationId)
      setSuccess('Invitation revoked.')
      loadData()
    } catch (err) {
      setError(err?.message || 'Unable to revoke invitation.')
    } finally {
      setBusy(false)
    }
  }

  async function handleRoleChange(targetUserId, newRole) {
    if (!orgId) return
    setError('')
    setSuccess('')
    setBusy(true)
    try {
      const updated = await updateOrganizationMemberRoleApi(
        orgId,
        targetUserId,
        newRole,
      )
      setSuccess(
        `Updated ${updated.full_name} (${updated.user_id}) role to ${updated.role}.`,
      )
      loadData()
      await refreshOrganizations()
    } catch (err) {
      setError(err?.message || 'Unable to update member role.')
    } finally {
      setBusy(false)
    }
  }

  async function handleRemoveMember(targetUserId, targetName) {
    if (
      !orgId ||
      !window.confirm(
        `Remove ${targetName} (${targetUserId}) from ${activeOrganization.name}?`,
      )
    ) {
      return
    }
    setError('')
    setSuccess('')
    setBusy(true)
    try {
      await removeOrganizationMemberApi(orgId, targetUserId)
      setSuccess(`Removed ${targetName} (${targetUserId}).`)
      loadData()
      await refreshOrganizations()
    } catch (err) {
      setError(err?.message || 'Unable to remove member.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="page stack">
      <div className="spread">
        <h1>Team</h1>
        {canManage && (
          <button
            className="btn primary"
            aria-expanded={showInvite}
            onClick={() => toggle(!showInvite)}
          >
            {showInvite ? 'Close invitation form' : 'Invite member'}
          </button>
        )}
      </div>
      <nav className="tabs" aria-label="Team sections">
        <Link
          aria-current={!pending ? 'page' : undefined}
          to="/organization/team"
        >
          Members
        </Link>
        {canManage && (
          <Link
            aria-current={pending ? 'page' : undefined}
            to="/organization/team/invitations"
          >
            Pending invitations
          </Link>
        )}
      </nav>
      <fieldset disabled={busy || loading} className="panel stack min-w-0">
        {loadError && <p role="alert">{loadError}</p>}
        {error && (
          <div
            role="alert"
            className="mt-5 flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {success && (
          <div
            role="status"
            className="mt-5 flex items-center gap-2.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-success"
          >
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{success}</span>
          </div>
        )}

        {canManage && showInvite && (
          <>
            {inviteError && (
              <div className="flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{inviteError}</span>
              </div>
            )}

            <form
              onSubmit={handleInvite}
              className="flex flex-col gap-3 sm:flex-row"
            >
              <input
                aria-label="Member email"
                type="email"
                required
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                placeholder="registered.user@organization.com"
                className="min-w-0 flex-1 rounded-md border border-line bg-canvas px-3.5 py-2 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
              />
              <select
                aria-label="Invitation role"
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value)}
                className="rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
              >
                <option value="member">Member</option>
                <option value="reviewer">Reviewer</option>
                {owner && <option value="admin">Admin</option>}
                <option value="publisher">Publisher</option>
                <option value="document_manager">Document manager</option>
              </select>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                disabled={inviting}
              >
                {inviting ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <MailPlus className="h-4 w-4" />
                )}
                <span>Send Invitation</span>
              </Button>
            </form>
          </>
        )}
        {!pending &&
          (loading ? (
            <div className="mt-6 space-y-3 animate-pulse">
              <div className="h-14 rounded-md bg-soft" />
              <div className="h-14 rounded-md bg-soft" />
            </div>
          ) : (
            <div className="mt-6 overflow-x-auto">
              <table className="member-table w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-line text-xs uppercase tracking-wider text-muted">
                    <th className="pb-3 pr-4 font-medium">Member</th>
                    <th className="pb-3 pr-4 font-medium">Joined</th>
                    <th className="pb-3 pr-4 font-medium">Role</th>
                    <th className="pb-3 pr-4 font-medium">Status</th>
                    {canManage && (
                      <th className="pb-3 font-medium text-right">Actions</th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {data.map((member) => (
                    <tr key={member.user_id} className="text-ink">
                      <td className="py-3.5 pr-4">
                        <div className="font-medium text-ink">
                          {member.full_name}
                        </div>
                        <div className="text-xs text-muted">{member.email}</div>
                      </td>
                      <td className="py-3.5 pr-4 font-mono text-xs text-brand">
                        {new Date(member.joined_at).toLocaleDateString()}
                      </td>
                      <td className="py-3.5 pr-4">
                        {canManage &&
                        (owner || member.role !== 'admin') &&
                        member.user_id !== user.id &&
                        member.role !== 'owner' ? (
                          <select
                            aria-label={`Role for ${member.user_id}`}
                            value={member.role}
                            onChange={(e) =>
                              handleRoleChange(member.user_id, e.target.value)
                            }
                            className="rounded-md border border-line bg-surface px-2.5 py-1 text-xs capitalize text-ink focus:border-teal-500 focus-visible:outline-brand"
                          >
                            {ASSIGNABLE_ROLES.filter(
                              (r) => owner || r !== 'admin',
                            ).map((r) => (
                              <option key={r} value={r}>
                                {r}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-md border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 text-xs font-medium capitalize text-brand">
                            <Shield className="h-3 w-3" />
                            {member.role}
                          </span>
                        )}
                      </td>
                      <td className="py-3.5 pr-4 capitalize text-xs text-success">
                        {member.status}
                      </td>
                      {canManage && (
                        <td className="py-3.5 text-right">
                          {owner && member.role !== 'owner' && (
                            <button
                              className="link mr-3"
                              onClick={() =>
                                confirm(
                                  'Transfer ownership to ' +
                                    member.full_name +
                                    ' and become an admin?',
                                ) && operate('/transfer/' + member.user_id)
                              }
                            >
                              Transfer ownership
                            </button>
                          )}
                          {(owner || member.role !== 'admin') &&
                            member.user_id !== user?.id &&
                            member.role !== 'owner' && (
                              <button
                                type="button"
                                onClick={() =>
                                  handleRemoveMember(
                                    member.user_id,
                                    member.full_name,
                                  )
                                }
                                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-danger hover:bg-red-500/10 transition-colors cursor-pointer"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                                Remove
                              </button>
                            )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        {pending && loading && <p role="status">Loading invitations...</p>}
        {pending && !loading && !loadError && !invitations.length && (
          <p>No pending invitations.</p>
        )}
        {pending && invitations.length > 0 && (
          <div className="border-t border-line pt-5 space-y-2.5">
            <h3 className="text-xs font-medium uppercase tracking-wider text-muted">
              Pending and expired invitations
            </h3>
            <div className="divide-y divide-line rounded-md border border-line bg-canvas">
              {invitations.map((inv) => (
                <div
                  key={inv.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
                >
                  <div>
                    <span className="text-ink">{inv.invited_email}</span>
                    <span className="ml-2 text-xs capitalize text-brand">
                      ({inv.role})
                    </span>
                    <div className="text-xs text-muted">
                      Invited {new Date(inv.created_at).toLocaleDateString()} ·
                      Expires {new Date(inv.expires_at).toLocaleDateString()}
                    </div>
                  </div>
                  <div className="flex items-center gap-2.5">
                    <span className="text-xs capitalize text-warning">
                      {inv.status}
                    </span>
                    {(owner || inv.role !== 'admin') && (
                      <button
                        className="link"
                        onClick={() =>
                          operate('/invitations/' + inv.id + '/resend')
                        }
                      >
                        Resend
                      </button>
                    )}
                    {(owner || inv.role !== 'admin') &&
                      inv.status === 'pending' && (
                        <button
                          type="button"
                          onClick={() => handleRevoke(inv.id)}
                          className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-danger hover:bg-red-500/10 cursor-pointer"
                        >
                          <Ban className="h-3.5 w-3.5" />
                          Cancel invitation
                        </button>
                      )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </fieldset>
    </section>
  )
}
