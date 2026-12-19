import { useCallback, useEffect, useState } from 'react'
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

const ASSIGNABLE_ROLES = ['member', 'reviewer', 'admin']

export function OrganizationMembersPage() {
  const { user } = useAuth()
  const { activeOrganization, loading: orgLoading, refreshOrganizations } =
    useOrganization()

  const [members, setMembers] = useState([])
  const [invitations, setInvitations] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const [inviteEmail, setInviteEmail] = useState('')
  const [inviteRole, setInviteRole] = useState('member')
  const [inviting, setInviting] = useState(false)
  const [inviteError, setInviteError] = useState('')

  const isOwner = activeOrganization?.role === 'owner'
  const orgId = activeOrganization?.organization_id

  const loadData = useCallback(async () => {
    if (!orgId) {
      setMembers([])
      setInvitations([])
      return
    }
    setLoading(true)
    setError('')
    try {
      const memberList = await fetchOrganizationMembers(orgId)
      setMembers(memberList)
      if (isOwner) {
        const invList = await fetchOrganizationInvitations(orgId)
        setInvitations(invList)
      } else {
        setInvitations([])
      }
    } catch (err) {
      setError(err?.message || 'Unable to load organization members.')
    } finally {
      setLoading(false)
    }
  }, [orgId, isOwner])

  useEffect(() => {
    loadData()
  }, [loadData])

  async function handleInvite(event) {
    event.preventDefault()
    if (!orgId) return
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
        `In-app invitation sent to ${created.invited_email}. They can accept or reject it from their TrustDesk dashboard.`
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
        newRole
      )
      setSuccess(
        `Updated ${updated.full_name} (${updated.user_id}) role to ${updated.role}.`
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
        `Remove ${targetName} (${targetUserId}) from ${activeOrganization.name}?`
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
      <section className="mx-auto max-w-2xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center">
          <h1 className="text-xl font-semibold text-white">
            No Active Organization
          </h1>
          <p className="mt-2 text-sm text-slate-400">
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
    <section className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8 space-y-6">
      <div>
        <Link
          to="/organization"
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to {activeOrganization.name}</span>
        </Link>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 shadow-xl shadow-slate-950/50">
        <div className="flex items-center justify-between gap-4 border-b border-slate-800 pb-5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-600/15 text-blue-400">
              <Users className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-semibold text-white">
                Organization Members
              </h1>
              <p className="text-sm text-slate-400">
                {activeOrganization.name} ·{' '}
                <span className="font-mono text-blue-300">
                  {activeOrganization.organization_id}
                </span>{' '}
                /{' '}
                <span className="font-mono text-slate-300">
                  {activeOrganization.tenant_id}
                </span>
              </p>
            </div>
          </div>
          <span className="rounded-md border border-slate-700 bg-slate-800/70 px-2.5 py-1 text-xs text-slate-300">
            {members.length} {members.length === 1 ? 'member' : 'members'}
          </span>
        </div>

        {error && (
          <div className="mt-5 flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {success && (
          <div className="mt-5 flex items-center gap-2.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-300">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{success}</span>
          </div>
        )}

        {loading ? (
          <div className="mt-6 space-y-3 animate-pulse">
            <div className="h-14 rounded-xl bg-slate-800/60" />
            <div className="h-14 rounded-xl bg-slate-800/60" />
          </div>
        ) : (
          <div className="mt-6 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-800 text-xs uppercase tracking-wider text-slate-500">
                  <th className="pb-3 pr-4 font-medium">Member</th>
                  <th className="pb-3 pr-4 font-medium">User ID</th>
                  <th className="pb-3 pr-4 font-medium">Role</th>
                  <th className="pb-3 pr-4 font-medium">Status</th>
                  {isOwner && (
                    <th className="pb-3 font-medium text-right">Actions</th>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {members.map((member) => (
                  <tr key={member.user_id} className="text-slate-200">
                    <td className="py-3.5 pr-4">
                      <div className="font-medium text-white">
                        {member.full_name}
                      </div>
                      <div className="text-xs text-slate-400">
                        {member.email}
                      </div>
                    </td>
                    <td className="py-3.5 pr-4 font-mono text-xs text-blue-300">
                      {member.user_id}
                    </td>
                    <td className="py-3.5 pr-4">
                      {isOwner && member.role !== 'owner' ? (
                        <select
                          aria-label={`Role for ${member.user_id}`}
                          value={member.role}
                          onChange={(e) =>
                            handleRoleChange(member.user_id, e.target.value)
                          }
                          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs capitalize text-white focus:border-blue-500 focus:outline-none"
                        >
                          {ASSIGNABLE_ROLES.map((r) => (
                            <option key={r} value={r}>
                              {r}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-md border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-xs font-medium capitalize text-blue-300">
                          <Shield className="h-3 w-3" />
                          {member.role}
                        </span>
                      )}
                    </td>
                    <td className="py-3.5 pr-4 capitalize text-xs text-emerald-400">
                      {member.status}
                    </td>
                    {isOwner && (
                      <td className="py-3.5 text-right">
                        {member.user_id !== user?.id &&
                          member.role !== 'owner' && (
                            <button
                              type="button"
                              onClick={() =>
                                handleRemoveMember(
                                  member.user_id,
                                  member.full_name
                                )
                              }
                              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-red-400 hover:bg-red-500/10 transition-colors cursor-pointer"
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

      {isOwner && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 space-y-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-600/15 text-blue-400">
              <MailPlus className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-white">
                Invite Registered User
              </h2>
              <p className="text-xs text-slate-400">
                The invitation appears directly in the user&apos;s TrustDesk
                dashboard after they log in.
              </p>
            </div>
          </div>

          {inviteError && (
            <div className="flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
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
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
            <select
              aria-label="Invitation role"
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            >
              <option value="member">Member</option>
              <option value="reviewer">Reviewer</option>
              <option value="admin">Admin</option>
            </select>
            <Button type="submit" variant="primary" size="sm" disabled={inviting}>
              {inviting ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <MailPlus className="h-4 w-4" />
              )}
              <span>Send Invitation</span>
            </Button>
          </form>

          {invitations.length > 0 && (
            <div className="border-t border-slate-800 pt-5 space-y-2.5">
              <h3 className="text-xs font-medium uppercase tracking-wider text-slate-400">
                Organization Invitations
              </h3>
              <div className="divide-y divide-slate-800/70 rounded-xl border border-slate-800 bg-slate-950/50">
                {invitations.map((inv) => (
                  <div
                    key={inv.id}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
                  >
                    <div>
                      <span className="text-white">{inv.invited_email}</span>
                      <span className="ml-2 text-xs capitalize text-blue-300">
                        ({inv.role})
                      </span>
                      <div className="text-xs text-slate-500">
                        Expires{' '}
                        {new Date(inv.expires_at).toLocaleDateString()}
                      </div>
                    </div>
                    <div className="flex items-center gap-2.5">
                      <span
                        className={`text-xs capitalize ${
                          inv.status === 'accepted'
                            ? 'text-emerald-400'
                            : inv.status === 'rejected' ||
                                inv.status === 'revoked'
                              ? 'text-red-400'
                              : 'text-amber-300'
                        }`}
                      >
                        {inv.status}
                      </span>
                      {inv.status === 'pending' && (
                        <button
                          type="button"
                          onClick={() => handleRevoke(inv.id)}
                          className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-red-400 hover:bg-red-500/10 cursor-pointer"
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
