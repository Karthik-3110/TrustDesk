import { AdminOverview } from './AdminOverview'
import api from '../../services/api/axios'
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  Clock,
  Loader2,
  ShieldAlert,
  Trash2,
  UserPlus,
  Users,
  XCircle,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useOrganization } from '../../hooks/useOrganization'
import {
  adminAddOrganizationMember,
  adminApproveRequest,
  adminFetchOrganizationMembers,
  adminFetchOrganizations,
  adminFetchRequests,
  adminFetchUsers,
  adminRejectRequest,
  adminRemoveMember,
  adminUpdateMemberRole,
} from '../../services/api/onboarding'

const FILTERS = [
  { key: '', label: 'All' },
  { key: 'pending', label: 'Pending' },
  { key: 'approved', label: 'Approved' },
  { key: 'rejected', label: 'Rejected' },
]

const MEMBER_ROLES = ['owner', 'admin', 'reviewer', 'member']

export function AdminPage() {
  const { refreshOrganizations } = useOrganization()
  const [tab, setTab] = useState('overview')

  // Requests tab state
  const [statusFilter, setStatusFilter] = useState('pending')
  const [requests, setRequests] = useState([])
  const [selectedReq, setSelectedReq] = useState(null)
  const [reviewNotes, setReviewNotes] = useState('')
  const [loadingReqs, setLoadingReqs] = useState(true)
  const [acting, setActing] = useState(false)

  // Organizations & Members tab state
  const [orgs, setOrgs] = useState([])
  const [selectedOrg, setSelectedOrg] = useState(null)
  const [members, setMembers] = useState([])
  const [registeredUsers, setRegisteredUsers] = useState([])
  const [loadingOrgs, setLoadingOrgs] = useState(false)
  const [loadingMembers, setLoadingMembers] = useState(false)
  const [selectedUserId, setSelectedUserId] = useState('')
  const [selectedRole, setSelectedRole] = useState('member')
  const [addingMember, setAddingMember] = useState(false)

  // Shared feedback
  const [accessError, setAccessError] = useState('')
  const [actionError, setActionError] = useState('')
  const [actionSuccess, setActionSuccess] = useState('')

  const loadRequests = useCallback(async () => {
    setLoadingReqs(true)
    setAccessError('')
    try {
      const list = await adminFetchRequests(statusFilter)
      setRequests(list)
      setSelectedReq((prev) =>
        prev
          ? list.find((item) => item.id === prev.id) || list[0] || null
          : list[0] || null,
      )
    } catch (err) {
      setAccessError(
        err?.message ||
          'Platform administrator access is required to view this page.',
      )
    } finally {
      setLoadingReqs(false)
    }
  }, [statusFilter])

  const loadOrgsAndUsers = useCallback(async () => {
    setLoadingOrgs(true)
    setAccessError('')
    try {
      const [orgList, userList] = await Promise.all([
        adminFetchOrganizations(),
        adminFetchUsers(),
      ])
      setOrgs(orgList)
      setRegisteredUsers(userList)
      setSelectedOrg((prev) =>
        prev
          ? orgList.find((o) => o.organization_id === prev.organization_id) ||
            orgList[0] ||
            null
          : orgList[0] || null,
      )
      if (userList.length > 0) {
        setSelectedUserId((previous) => previous || userList[0].id)
      }
    } catch (err) {
      setAccessError(
        err?.message ||
          'Platform administrator access is required to manage organizations.',
      )
    } finally {
      setLoadingOrgs(false)
    }
  }, [])

  const memberRequest = useRef(null)
  const loadMembersForOrg = useCallback(async (organizationId) => {
    memberRequest.current?.abort()
    const controller = new AbortController()
    memberRequest.current = controller
    setMembers([])
    setLoadingMembers(true)
    try {
      const list = await adminFetchOrganizationMembers(
        organizationId,
        controller.signal,
      )
      if (!controller.signal.aborted) setMembers(list)
    } catch (err) {
      if (!controller.signal.aborted)
        setActionError(err?.message || 'Unable to load organization members.')
    } finally {
      if (!controller.signal.aborted) setLoadingMembers(false)
    }
  }, [])

  useEffect(() => {
    if (tab === 'requests') {
      loadRequests()
    } else if (tab === 'organizations') {
      loadOrgsAndUsers()
    }
  }, [tab, loadRequests, loadOrgsAndUsers])

  useEffect(() => {
    if (tab === 'organizations' && selectedOrg?.organization_id) {
      loadMembersForOrg(selectedOrg.organization_id)
    }
    return () => memberRequest.current?.abort()
  }, [tab, selectedOrg?.organization_id, loadMembersForOrg])

  async function handleApprove() {
    if (!confirm('Approve this organization and create its workspace?')) return
    if (!selectedReq) return
    setActing(true)
    setActionError('')
    setActionSuccess('')
    try {
      const updated = await adminApproveRequest(selectedReq.id, reviewNotes)
      setReviewNotes('')
      setActionSuccess(
        `Approved ${updated.organization_name} (${updated.approved_organization_id} / ${updated.approved_tenant_id}).`,
      )
      await loadRequests()
      await refreshOrganizations()
    } catch (err) {
      setActionError(err?.message || 'Unable to approve request.')
    } finally {
      setActing(false)
    }
  }

  async function handleReject() {
    if (!confirm('Reject this request?')) return
    if (!selectedReq) return
    setActing(true)
    setActionError('')
    setActionSuccess('')
    try {
      const updated = await adminRejectRequest(
        selectedReq.id,
        reviewNotes.trim(),
      )
      setReviewNotes('')
      setActionSuccess(`Rejected ${updated.organization_name}.`)
      await loadRequests()
    } catch (err) {
      setActionError(err?.message || 'Unable to reject request.')
    } finally {
      setActing(false)
    }
  }

  async function handleAddMember(event) {
    event.preventDefault()
    if (!selectedOrg || !selectedUserId) return
    setAddingMember(true)
    setActionError('')
    setActionSuccess('')
    try {
      const added = await adminAddOrganizationMember(
        selectedOrg.organization_id,
        {
          user_id: selectedUserId,
          role: selectedRole,
        },
      )
      setActionSuccess(
        `Added ${added.full_name} (${added.user_id}) as ${added.role} to ${selectedOrg.organization_id}.`,
      )
      await loadMembersForOrg(selectedOrg.organization_id)
      await loadOrgsAndUsers()
      await refreshOrganizations()
    } catch (err) {
      setActionError(err?.message || 'Unable to add member.')
    } finally {
      setAddingMember(false)
    }
  }

  async function handleRoleChange(userId, newRole) {
    if (!selectedOrg) return
    setActionError('')
    setActionSuccess('')
    try {
      const updated = await adminUpdateMemberRole(
        selectedOrg.organization_id,
        userId,
        newRole,
      )
      setActionSuccess(
        `Updated ${updated.full_name} (${updated.user_id}) role to ${updated.role}.`,
      )
      await loadMembersForOrg(selectedOrg.organization_id)
      await refreshOrganizations()
    } catch (err) {
      setActionError(err?.message || 'Unable to update member role.')
    }
  }

  async function handleRemoveMember(userId, fullName) {
    if (
      !selectedOrg ||
      !window.confirm(
        `Remove ${fullName} (${userId}) from ${selectedOrg.name}?`,
      )
    ) {
      return
    }
    setActionError('')
    setActionSuccess('')
    try {
      await adminRemoveMember(selectedOrg.organization_id, userId)
      setActionSuccess(`Removed ${fullName} (${userId}).`)
      await loadMembersForOrg(selectedOrg.organization_id)
      await loadOrgsAndUsers()
      await refreshOrganizations()
    } catch (err) {
      setActionError(err?.message || 'Unable to remove member.')
    }
  }

  if (accessError) {
    return (
      <section className="mx-auto max-w-2xl px-4 py-10 sm:px-6">
        <div className="rounded-md border border-red-500/30 bg-surface p-5">
          <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-md border border-red-500/30 bg-red-500/10 text-danger">
            <ShieldAlert className="h-5 w-5" />
          </div>
          <h1 className="text-xl font-semibold text-ink">
            Platform Administrator Access Required
          </h1>
          <p className="mt-2 text-sm text-muted">{accessError}</p>
        </div>
      </section>
    )
  }

  return (
    <section className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8 space-y-6">
      <div className="spread">
        <h1>Super Admin</h1>
        <Button to="/super-admin/organizations/new">Create organization</Button>
      </div>
      <div className="tabs">
        {Object.entries({
          overview: 'Overview',
          requests: 'Approvals',
          organizations: 'Organizations & members',
          users: 'Users',
          security: 'Security',
          activity: 'Activity history',
        }).map(([key, label]) => (
          <button
            key={key}
            aria-pressed={tab === key}
            onClick={() => {
              setTab(key)
              setActionError('')
              setActionSuccess('')
            }}
          >
            {label}
          </button>
        ))}
      </div>
      {actionSuccess && (
        <div className="flex items-center gap-2.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-success">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{actionSuccess}</span>
        </div>
      )}

      {actionError && (
        <div className="flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      {!['requests', 'organizations'].includes(tab) ? (
        <AdminOverview key={tab} tab={tab} />
      ) : tab === 'requests' ? (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {FILTERS.map((f) => (
              <button
                key={f.key || 'all'}
                type="button"
                onClick={() => setStatusFilter(f.key)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                  statusFilter === f.key
                    ? 'bg-teal-600/20 border border-teal-500/40 text-brand'
                    : 'border border-line bg-surface text-muted hover:text-ink'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          <div className="grid gap-6 lg:grid-cols-5">
            <div className="lg:col-span-2 space-y-2.5">
              {loadingReqs ? (
                <div className="h-40 rounded-md border border-line bg-surface animate-pulse" />
              ) : requests.length === 0 ? (
                <div className="rounded-md border border-line bg-surface p-6 text-center text-sm text-muted">
                  No {statusFilter || ''} requests found.
                </div>
              ) : (
                requests.map((req) => (
                  <button
                    key={req.id}
                    type="button"
                    onClick={() => {
                      setSelectedReq(req)
                      setActionError('')
                      setReviewNotes('')
                    }}
                    className={`w-full text-left rounded-md border p-4 transition-colors cursor-pointer ${
                      selectedReq?.id === req.id
                        ? 'border-teal-500/60 bg-surface'
                        : 'border-line bg-surface hover:border-line'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-ink truncate">
                        {req.organization_name}
                      </span>
                      <span
                        className={`text-xs capitalize ${
                          req.status === 'approved'
                            ? 'text-success'
                            : req.status === 'rejected'
                              ? 'text-danger'
                              : 'text-warning'
                        }`}
                      >
                        {req.status}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-muted truncate">
                      {req.official_email} · User {req.requested_by_user_id}
                    </p>
                  </button>
                ))
              )}
            </div>

            <div className="lg:col-span-3">
              {selectedReq ? (
                <div className="rounded-md border border-line bg-surface p-6 space-y-5">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
                    <div>
                      <h2 className="text-xl font-semibold text-ink">
                        {selectedReq.organization_name}
                      </h2>
                      <p className="mt-1 text-xs text-muted">
                        {selectedReq.organization_type} ·{' '}
                        {selectedReq.official_email}
                      </p>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-md border border-line bg-soft px-2.5 py-1 text-xs capitalize text-ink">
                      {selectedReq.status === 'approved' ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-success" />
                      ) : selectedReq.status === 'rejected' ? (
                        <XCircle className="h-3.5 w-3.5 text-danger" />
                      ) : (
                        <Clock className="h-3.5 w-3.5 text-warning" />
                      )}
                      {selectedReq.status}
                    </span>
                  </div>

                  <dl className="grid gap-3 sm:grid-cols-2 text-sm">
                    <div>
                      <dt className="text-xs uppercase tracking-wider text-muted">
                        Requested By
                      </dt>
                      <dd className="mt-1 font-mono text-xs text-brand">
                        {selectedReq.requested_by_user_id}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs uppercase tracking-wider text-muted">
                        Contact
                      </dt>
                      <dd className="mt-1 text-ink">
                        {selectedReq.contact_person || '—'} (
                        {selectedReq.designation})
                      </dd>
                    </div>
                    <div className="sm:col-span-2">
                      <dt className="text-xs uppercase tracking-wider text-muted">
                        Description
                      </dt>
                      <dd className="mt-1 text-muted">
                        {selectedReq.description || '—'}
                      </dd>
                    </div>
                    <div className="sm:col-span-2">
                      <dt className="text-xs uppercase tracking-wider text-muted">
                        Reason for Requesting Access
                      </dt>
                      <dd className="mt-1 text-muted">{selectedReq.purpose}</dd>
                    </div>
                  </dl>

                  {selectedReq.approved_organization_id && (
                    <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-success">
                      Provisioned:{' '}
                      <span className="font-mono font-semibold">
                        {selectedReq.approved_organization_id}
                      </span>{' '}
                      / Tenant{' '}
                      <span className="font-mono font-semibold">
                        {selectedReq.approved_tenant_id}
                      </span>
                    </div>
                  )}

                  {selectedReq.status === 'pending' ? (
                    <div className="space-y-3 border-t border-line pt-4">
                      <div>
                        <label
                          htmlFor="admin-review-notes"
                          className="mb-1.5 block text-xs font-medium text-muted"
                        >
                          Review Notes / Optional Rejection Reason
                        </label>
                        <textarea
                          id="admin-review-notes"
                          rows={2}
                          value={reviewNotes}
                          onChange={(e) => setReviewNotes(e.target.value)}
                          placeholder="Optional notes or rejection reason..."
                          className="w-full rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
                        />
                      </div>
                      <div className="flex flex-wrap gap-3">
                        <Button
                          type="button"
                          variant="primary"
                          size="sm"
                          disabled={acting}
                          onClick={handleApprove}
                        >
                          {acting ? (
                            <Loader2 className="h-4 w-4 animate-spin" />
                          ) : (
                            <CheckCircle2 className="h-4 w-4" />
                          )}
                          <span>Approve &amp; Provision</span>
                        </Button>
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          disabled={acting}
                          onClick={handleReject}
                        >
                          <XCircle className="h-4 w-4 text-danger" />
                          <span>Reject Request</span>
                        </Button>
                      </div>
                    </div>
                  ) : (
                    selectedReq.review_notes && (
                      <div className="border-t border-line pt-4 text-xs text-muted">
                        Review notes: {selectedReq.review_notes}
                      </div>
                    )
                  )}
                </div>
              ) : (
                <div className="rounded-md border border-line bg-surface p-10 text-center text-sm text-muted">
                  Select a request to inspect details.
                </div>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-5">
          <div className="lg:col-span-2 space-y-2.5">
            {loadingOrgs ? (
              <div className="h-40 rounded-md border border-line bg-surface animate-pulse" />
            ) : orgs.length === 0 ? (
              <div className="rounded-md border border-line bg-surface p-6 text-center text-sm text-muted">
                No approved organizations yet. Approve a pending request first.
              </div>
            ) : (
              orgs.map((org) => (
                <button
                  key={org.organization_id}
                  type="button"
                  onClick={() => {
                    setSelectedOrg(org)
                    setActionError('')
                    setActionSuccess('')
                  }}
                  className={`w-full text-left rounded-md border p-4 transition-colors cursor-pointer ${
                    selectedOrg?.organization_id === org.organization_id
                      ? 'border-teal-500/60 bg-surface'
                      : 'border-line bg-surface hover:border-line'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-ink truncate">
                      {org.name}
                    </span>
                    <span className="font-mono text-xs text-brand">
                      {org.organization_id}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    Tenant {org.tenant_id} · {org.member_count}{' '}
                    {org.member_count === 1 ? 'member' : 'members'}
                  </p>
                </button>
              ))
            )}
          </div>

          <div className="lg:col-span-3 space-y-5">
            {selectedOrg ? (
              <>
                <div className="rounded-md border border-line bg-surface p-6 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-4">
                    <div>
                      <h2 className="text-xl font-semibold text-ink">
                        {selectedOrg.name}
                      </h2>
                      <p className="mt-1 text-xs text-muted">
                        {selectedOrg.organization_type} ·{' '}
                        {selectedOrg.official_email}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="rounded-md border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 font-mono text-xs text-brand">
                        {selectedOrg.organization_id}
                      </span>
                      <span className="rounded-md border border-line bg-soft px-2 py-0.5 font-mono text-xs text-muted">
                        {selectedOrg.tenant_id}
                      </span>
                    </div>
                  </div>

                  <button
                    className="btn"
                    onClick={async () => {
                      const state =
                        selectedOrg.status === 'active' ? 'suspended' : 'active'
                      if (
                        !confirm(
                          'Set ' + selectedOrg.name + ' to ' + state + '?',
                        )
                      )
                        return
                      try {
                        await api.patch(
                          '/api/admin/organizations/' +
                            selectedOrg.organization_id +
                            '/status?state=' +
                            state,
                        )
                        await Promise.all([
                          loadOrgsAndUsers(),
                          refreshOrganizations(),
                        ])
                      } catch (err) {
                        setActionError(err.message)
                      }
                    }}
                  >
                    {selectedOrg.status === 'active'
                      ? 'Suspend organization'
                      : 'Reactivate organization'}
                  </button>
                  <form
                    onSubmit={handleAddMember}
                    className="space-y-3 rounded-md border border-line bg-canvas p-4"
                  >
                    <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted">
                      <UserPlus className="h-3.5 w-3.5 text-brand" />
                      <span>
                        Add Existing User to {selectedOrg.organization_id}
                      </span>
                    </div>
                    <div className="flex flex-col gap-2.5 sm:flex-row">
                      <select
                        value={selectedUserId}
                        onChange={(e) => setSelectedUserId(e.target.value)}
                        className="flex-1 rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink focus:border-teal-500 focus-visible:outline-brand"
                      >
                        {registeredUsers.map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.id} — {u.full_name} ({u.email})
                          </option>
                        ))}
                      </select>
                      <select
                        value={selectedRole}
                        onChange={(e) => setSelectedRole(e.target.value)}
                        className="rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink focus:border-teal-500 focus-visible:outline-brand"
                      >
                        {MEMBER_ROLES.map((r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        ))}
                      </select>
                      <Button
                        type="submit"
                        variant="primary"
                        size="sm"
                        disabled={addingMember || !selectedUserId}
                      >
                        {addingMember ? (
                          <Loader2 className="h-4 w-4 animate-spin" />
                        ) : (
                          <UserPlus className="h-4 w-4" />
                        )}
                        <span>Add Member</span>
                      </Button>
                    </div>
                  </form>

                  <div>
                    <div className="mb-3 flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted">
                      <Users className="h-3.5 w-3.5 text-brand" />
                      <span>Members ({members.length})</span>
                    </div>
                    {loadingMembers ? (
                      <div className="h-24 rounded-md bg-soft animate-pulse" />
                    ) : (
                      <div className="divide-y divide-line rounded-md border border-line bg-canvas">
                        {members.map((m) => (
                          <div
                            key={m.user_id}
                            className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
                          >
                            <div>
                              <div className="font-medium text-ink">
                                {m.full_name}{' '}
                                <span className="font-mono text-xs text-brand">
                                  ({m.user_id})
                                </span>
                              </div>
                              <div className="text-xs text-muted">
                                {m.email}
                              </div>
                            </div>
                            <div className="flex items-center gap-2">
                              <select
                                aria-label={`Role for ${m.user_id}`}
                                value={m.role}
                                onChange={(e) =>
                                  handleRoleChange(m.user_id, e.target.value)
                                }
                                className="rounded-md border border-line bg-surface px-2.5 py-1 text-xs text-ink focus:border-teal-500 focus-visible:outline-brand"
                              >
                                {MEMBER_ROLES.map((r) => (
                                  <option key={r} value={r}>
                                    {r}
                                  </option>
                                ))}
                              </select>
                              <button
                                type="button"
                                onClick={() =>
                                  handleRemoveMember(m.user_id, m.full_name)
                                }
                                className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-danger hover:bg-red-500/10 cursor-pointer"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                                Remove
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </>
            ) : (
              <div className="rounded-md border border-line bg-surface p-10 text-center text-sm text-muted">
                Select an approved organization to manage its members.
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
