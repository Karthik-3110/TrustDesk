import api from '../../services/api/axios'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  ArrowLeft,
  Ban,
  CheckCircle2,
  Loader2,
  MailPlus,
  Shield,
  Trash2,
  Users,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'
import {
  createInvitationApi,
  fetchOrganizationInvitations,
  revokeInvitationApi,
} from '../../services/api/invitations'
import {
  fetchOrganizationMembers,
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

export function OrganizationMembersPage() {
  const { user } = useAuth()
  const {
    activeOrganization,
    loading: orgLoading,
    refreshOrganizations,
  } = useOrganization()

  const [members, setMembers] = useState([])
  const [invitations, setInvitations] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const [inviteEmail, setInviteEmail] = useState('')
  const [inviteRole, setInviteRole] = useState('member')
  const [inviting, setInviting] = useState(false)
  const [inviteError, setInviteError] = useState('')

  const owner = activeOrganization?.role === 'owner'
  const canManage = activeOrganization?.permissions.includes('members.invite')
  async function operate(path) {
    try {
      await api.post('/api/organizations/' + orgId + path)
      await loadData()
      await refreshOrganizations()
    } catch (e) {
      setError(e.message)
    }
  }
  const orgId = activeOrganization?.organization_id

  const latestLoad = useRef(0)
  const loadData = useCallback(async () => {
    if (!orgId) {
      setMembers([])
      setInvitations([])
      return
    }
    const revision = ++latestLoad.current
    setLoading(true)
    setError('')
    try {
      const [members, invitations] = await Promise.all([
        fetchOrganizationMembers(orgId),
        canManage ? fetchOrganizationInvitations(orgId) : [],
      ])
      if (revision !== latestLoad.current) return
      setMembers(members)
      setInvitations(invitations)
    } catch (err) {
      if (revision === latestLoad.current)
        setError(err?.message || 'Unable to load organization members.')
    } finally {
      if (revision === latestLoad.current) setLoading(false)
    }
  }, [orgId, canManage])

  useEffect(() => {
    const timer = setTimeout(loadData, 0)
    return () => {
      clearTimeout(timer)
      latestLoad.current++
    }
  }, [loadData])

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
    try {
      const created = await createInvitationApi(orgId, {
        invited_email: inviteEmail.trim(),
        role: inviteRole,
      })
      setInviteEmail('')
      setSuccess(
        `In-app invitation sent to ${created.invited_email}. They can accept or reject it from their TrustDesk dashboard.`,
      )
      await loadData()
    } catch (err) {
      setInviteError(err?.message || 'Unable to send invitation.')
    } finally {
      setInviting(false)
    }
  }

  async function handleRevoke(invitationId) {
    if (!orgId || !window.confirm('Revoke this pending invitation?')) return
    setError('')
    setSuccess('')
    try {
      await revokeInvitationApi(orgId, invitationId)
      setSuccess('Invitation revoked.')
      await loadData()
    } catch (err) {
      setError(err?.message || 'Unable to revoke invitation.')
    }
  }

  async function handleRoleChange(targetUserId, newRole) {
    if (!orgId) return
    setError('')
    setSuccess('')
    try {
      const updated = await updateOrganizationMemberRoleApi(
        orgId,
        targetUserId,
        newRole,
      )
      setSuccess(
        `Updated ${updated.full_name} (${updated.user_id}) role to ${updated.role}.`,
      )
      await loadData()
      await refreshOrganizations()
    } catch (err) {
      setError(err?.message || 'Unable to update member role.')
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
    try {
      await removeOrganizationMemberApi(orgId, targetUserId)
      setSuccess(`Removed ${targetName} (${targetUserId}).`)
      await loadData()
      await refreshOrganizations()
    } catch (err) {
      setError(err?.message || 'Unable to remove member.')
    }
  }

  if (orgLoading) {
    return null
  }

  if (!activeOrganization) {
    return (
      <section className="mx-auto max-w-2xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="rounded-md border border-line bg-surface p-5 text-center">
          <h1 className="text-xl font-semibold text-ink">
            No Active Organization
          </h1>
          <p className="mt-2 text-sm text-muted">
            Select an organization first to view its members.
          </p>
          <div className="mt-6">
            <Button to="/organization" variant="primary" size="sm">
              Go to Organizations
            </Button>
          </div>
        </div>
      </section>
    )
  }

  return (
    <section className="mx-auto max-w-4xl px-4 py-8 sm:px-6 lg:px-8 space-y-6">
      <div>
        <Link
          to="/organization"
          className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to {activeOrganization.name}</span>
        </Link>
      </div>

      <div className="rounded-md border border-line bg-surface p-6 sm:p-6  ">
        <div className="flex items-center justify-between gap-4 border-b border-line pb-5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-md border border-teal-500/30 bg-teal-600/15 text-brand">
              <Users className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-semibold text-ink">
                Organization Members
              </h1>
              <p className="text-sm text-muted">
                {activeOrganization.name} ·{' '}
                <span className="font-mono text-brand">
                  {activeOrganization.organization_id}
                </span>{' '}
                /{' '}
                <span className="font-mono text-muted">
                  {activeOrganization.tenant_id}
                </span>
              </p>
            </div>
          </div>
          <span className="rounded-md border border-line bg-soft px-2.5 py-1 text-xs text-muted">
            {members.length} {members.length === 1 ? 'member' : 'members'}
          </span>
        </div>

        {error && (
          <div className="mt-5 flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {success && (
          <div className="mt-5 flex items-center gap-2.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-success">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{success}</span>
          </div>
        )}

        {loading ? (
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
                  <th className="pb-3 pr-4 font-medium">User ID</th>
                  <th className="pb-3 pr-4 font-medium">Role</th>
                  <th className="pb-3 pr-4 font-medium">Status</th>
                  {canManage && (
                    <th className="pb-3 font-medium text-right">Actions</th>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {members.map((member) => (
                  <tr key={member.user_id} className="text-ink">
                    <td className="py-3.5 pr-4">
                      <div className="font-medium text-ink">
                        {member.full_name}
                      </div>
                      <div className="text-xs text-muted">{member.email}</div>
                    </td>
                    <td className="py-3.5 pr-4 font-mono text-xs text-brand">
                      {member.user_id}
                    </td>
                    <td className="py-3.5 pr-4">
                      {canManage &&
                      (owner || member.role !== 'admin') &&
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
        )}
      </div>

      {canManage && (
        <div className="rounded-md border border-line bg-surface p-6 sm:p-6 space-y-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-md border border-teal-500/30 bg-teal-600/15 text-brand">
              <MailPlus className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-ink">
                Invite Registered User
              </h2>
              <p className="text-xs text-muted">
                The invitation appears directly in the user&apos;s TrustDesk
                dashboard after they log in.
              </p>
            </div>
          </div>

          {inviteError && (
            <div className="flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{inviteError}</span>
            </div>
          )}

          <form
            onSubmit={handleInvite}
            className="flex flex-col gap-3 sm:flex-row"
            noValidate
          >
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="registered.user@organization.com"
              className="flex-1 rounded-md border border-line bg-canvas px-3.5 py-2 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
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

          {invitations.length > 0 && (
            <div className="border-t border-line pt-5 space-y-2.5">
              <h3 className="text-xs font-medium uppercase tracking-wider text-muted">
                Organization Invitations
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
                        Expires {new Date(inv.expires_at).toLocaleDateString()}
                      </div>
                    </div>
                    <div className="flex items-center gap-2.5">
                      <span
                        className={`text-xs capitalize ${
                          inv.status === 'accepted'
                            ? 'text-success'
                            : inv.status === 'rejected' ||
                                inv.status === 'revoked'
                              ? 'text-danger'
                              : 'text-warning'
                        }`}
                      >
                        {inv.status}
                      </span>
                      {(owner || inv.role !== 'admin') &&
                        ['pending', 'expired'].includes(inv.status) && (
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
                            Revoke
                          </button>
                        )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
