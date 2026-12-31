import {Monitoring} from '../../features/ai/Dashboards'
import { superAdminApi } from '../../services/api/superadmin'
import { Verification, Reports } from './Verification'
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Loader2,
  Trash2,
  UserPlus,
  Users,
  XCircle,
} from 'lucide-react'
import {
  clearSuperAdminToken,
  getSuperAdminSession,
  hasSuperAdminToken,
  logoutSuperAdmin,
  revokeSuperAdminKeepalive,
  saAddOrganizationMember,
  saApproveRequest,
  saCreateOrganization,
  saFetchActivity,
  saFetchOrganizationMembers,
  saFetchOrganizations,
  saFetchOverview,
  saFetchRequests,
  saFetchUsers,
  saRejectRequest,
  saRemoveMember,
  saUpdateMemberRole,
  saUpdateOrganizationStatus,
  saUpdateSettings,
  saVerifyOrganization,
} from '../../services/api/superadmin'
import { SuperAdminLayout } from './SuperAdminLayout'

const MEMBER_ROLES = [
  'document_manager',
  'publisher',
  'admin',
  'reviewer',
  'member',
]
const REQ_FILTERS = [
  { key: '', label: 'All' },
  { key: 'pending', label: 'Pending' },
  { key: 'approved', label: 'Approved' },
  { key: 'rejected', label: 'Rejected' },
]

export function SuperAdminDashboardPage() {
  const navigate = useNavigate()
  const [authChecked, setAuthChecked] = useState(false)
  const [tab, setTab] = useState('overview')

  // Shared state
  const [overview, setOverview] = useState(null)
  const [requests, setRequests] = useState([])
  const [statusFilter, setStatusFilter] = useState('pending')
  const [selectedReq, setSelectedReq] = useState(null)
  const [reviewNotes, setReviewNotes] = useState('')

  const [orgs, setOrgs] = useState([])
  const [selectedOrg, setSelectedOrg] = useState(null)
  const [members, setMembers] = useState([])
  const [users, setUsers] = useState([])
  const [userQuery, setUserQuery] = useState('')
  const [selectedUserId, setSelectedUserId] = useState('')
  const [selectedRole, setSelectedRole] = useState('member')

  const [showCreateOrg, setShowCreateOrg] = useState(false)
  const [newOrg, setNewOrg] = useState({
    name: '',
    organization_type: 'Enterprise',
    official_email: '',
    website: '',
    description: '',
  })

  const [activity, setActivity] = useState([])
  const [activityPage, setActivityPage] = useState(1)
  const [securityOnly, setSecurityOnly] = useState(false)

  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const handleSessionError = useCallback(
    (err) => {
      if (err?.status === 401) {
        navigate('/superadmin', { replace: true })
        return true
      }
      setError(err?.message || 'Unable to load administrative data.')
      return false
    },
    [navigate],
  )

  // Require an active in-memory temporary token immediately on mount.
  // Refresh, new tab, bfcache restore, or direct URL access ALWAYS redirects to /superadmin.
  useEffect(() => {
    let active = true
    if (!hasSuperAdminToken()) {
      navigate('/superadmin', { replace: true })
      return () => {
        active = false
      }
    }

    const onPageHide = () => {
      revokeSuperAdminKeepalive()
    }
    const onPageShow = (event) => {
      if (event.persisted || !hasSuperAdminToken()) {
        clearSuperAdminToken()
        navigate('/superadmin', { replace: true })
      }
    }

    window.addEventListener('pagehide', onPageHide)
    window.addEventListener('pageshow', onPageShow)

    getSuperAdminSession()
      .then(() => {
        if (active) setAuthChecked(true)
      })
      .catch(() => {
        clearSuperAdminToken()
        if (active) navigate('/superadmin', { replace: true })
      })

    return () => {
      active = false
      window.removeEventListener('pagehide', onPageHide)
      window.removeEventListener('pageshow', onPageShow)
    }
  }, [navigate])

  const loadTabData = useCallback(async () => {
    if (!authChecked) return
    setError('')
    try {
      if (tab === 'overview' || tab === 'screening' || tab === 'settings') {
        const data = await saFetchOverview()
        if (tab === 'screening')
          data.health = (
            await superAdminApi.get('/api/superadmin/security/health')
          ).data
        setOverview(data)
      } else if (tab === 'approvals') {
        const list = await saFetchRequests(statusFilter)
        setRequests(list)
        setSelectedReq((prev) =>
          prev
            ? list.find((item) => item.id === prev.id) || list[0] || null
            : list[0] || null,
        )
      } else if (tab === 'organizations') {
        const [orgList, userList] = await Promise.all([
          saFetchOrganizations(),
          saFetchUsers(),
        ])
        setOrgs(orgList)
        setUsers(userList)
        setSelectedOrg((prev) =>
          prev
            ? orgList.find((o) => o.organization_id === prev.organization_id) ||
              orgList[0] ||
              null
            : orgList[0] || null,
        )
        if (userList.length > 0) {
          setSelectedUserId((prev) => prev || userList[0].id)
        }
      } else if (tab === 'users') {
        setUsers(await saFetchUsers())
      } else if (tab === 'audit') {
        setActivity(
          await saFetchActivity({ page: activityPage, security: securityOnly }),
        )
      }
    } catch (err) {
      handleSessionError(err)
    }
  }, [
    authChecked,
    tab,
    statusFilter,
    activityPage,
    securityOnly,
    handleSessionError,
  ])

  useEffect(() => {
    loadTabData()
  }, [loadTabData])

  useEffect(() => {
    if (
      authChecked &&
      tab === 'organizations' &&
      selectedOrg?.organization_id
    ) {
      saFetchOrganizationMembers(selectedOrg.organization_id)
        .then(setMembers)
        .catch(handleSessionError)
    }
  }, [authChecked, tab, selectedOrg?.organization_id, handleSessionError])

  async function handleLogout() {
    await logoutSuperAdmin()
    navigate('/superadmin', { replace: true })
  }

  async function handleApprove() {
    if (!selectedReq) return
    if (!window.confirm('Approve this organization and create its workspace?'))
      return
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const updated = await saApproveRequest(selectedReq.id, reviewNotes)
      setReviewNotes('')
      setSuccess(
        `Approved ${updated.organization_name} (${updated.approved_organization_id} / ${updated.approved_tenant_id}).`,
      )
      await loadTabData()
    } catch (err) {
      handleSessionError(err)
    } finally {
      setBusy(false)
    }
  }

  async function handleReject() {
    if (!selectedReq) return
    if (!window.confirm('Reject this organization request?')) return
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const updated = await saRejectRequest(selectedReq.id, reviewNotes.trim())
      setReviewNotes('')
      setSuccess(`Rejected ${updated.organization_name}.`)
      await loadTabData()
    } catch (err) {
      handleSessionError(err)
    } finally {
      setBusy(false)
    }
  }

  async function handleCreateOrg(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const created = await saCreateOrganization({
        name: newOrg.name.trim(),
        organization_type: newOrg.organization_type,
        official_email: newOrg.official_email.trim(),
        website: newOrg.website.trim() || null,
        description: newOrg.description.trim() || null,
      })
      setSuccess(
        `Created organization ${created.name} (${created.organization_id}).`,
      )
      setNewOrg({
        name: '',
        organization_type: 'Enterprise',
        official_email: '',
        website: '',
        description: '',
      })
      setShowCreateOrg(false)
      await loadTabData()
    } catch (err) {
      handleSessionError(err)
    } finally {
      setBusy(false)
    }
  }

  async function handleVerifyOrg(org) {
    if (
      !window.confirm(
        `Mark ${org.name} (${org.organization_id}) as manually verified?`,
      )
    )
      return
    setError('')
    try {
      await saVerifyOrganization(org.organization_id)
      setSuccess(`${org.name} is now verified and active.`)
      await loadTabData()
    } catch (err) {
      handleSessionError(err)
    }
  }

  async function handleToggleOrgStatus(
    org,
    next = org.status === 'active' ? 'suspended' : 'active',
  ) {
    if (!window.confirm(`Set ${org.name} to ${next}?`)) return
    setError('')
    try {
      await saUpdateOrganizationStatus(org.organization_id, next)
      setSuccess(`${org.name} is now ${next}.`)
      await loadTabData()
    } catch (err) {
      handleSessionError(err)
    }
  }

  async function handleAddMember(e) {
    e.preventDefault()
    if (!selectedOrg || !selectedUserId) return
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const added = await saAddOrganizationMember(selectedOrg.organization_id, {
        user_id: selectedUserId,
        role: selectedRole,
      })
      setSuccess(`Invited ${added.full_name} as ${added.role}.`)
      setMembers(await saFetchOrganizationMembers(selectedOrg.organization_id))
      await loadTabData()
    } catch (err) {
      handleSessionError(err)
    } finally {
      setBusy(false)
    }
  }

  async function handleRoleChange(userId, newRole) {
    if (!selectedOrg) return
    setError('')
    try {
      await saUpdateMemberRole(selectedOrg.organization_id, userId, newRole)
      setSuccess(`Updated member role to ${newRole}.`)
      setMembers(await saFetchOrganizationMembers(selectedOrg.organization_id))
    } catch (err) {
      handleSessionError(err)
    }
  }

  async function handleRemoveMember(userId, fullName) {
    if (
      !selectedOrg ||
      !window.confirm(`Remove ${fullName} from ${selectedOrg.name}?`)
    ) {
      return
    }
    setError('')
    try {
      await saRemoveMember(selectedOrg.organization_id, userId)
      setSuccess(`Removed ${fullName}.`)
      setMembers(await saFetchOrganizationMembers(selectedOrg.organization_id))
      await loadTabData()
    } catch (err) {
      handleSessionError(err)
    }
  }

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center">
        <Loader2 className="h-6 w-6 animate-spin text-brand" />
      </div>
    )
  }

  return (
    <SuperAdminLayout
      activeTab={tab}
      onSelectTab={(next) => {
        setTab(next)
        setError('')
        setSuccess('')
      }}
      onLogout={handleLogout}
    >
      <div className="mx-auto max-w-6xl space-y-5">
        {success && (
          <div className="flex items-center gap-2 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-success">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{success}</span>
          </div>
        )}
        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {tab === 'overview' && overview && (
          <div className="space-y-5">
            <h1 className="text-2xl font-semibold text-ink">
              Platform Overview
            </h1>
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="rounded-md border border-line bg-surface p-5">
                <p className="text-xs uppercase tracking-wider text-muted">
                  Organizations
                </p>
                <p className="mt-2 text-2xl font-semibold text-ink">
                  {overview.organizations}
                </p>
              </div>
              <div className="rounded-md border border-line bg-surface p-5">
                <p className="text-xs uppercase tracking-wider text-muted">
                  Pending Approvals
                </p>
                <p className="mt-2 text-2xl font-semibold text-warning">
                  {overview.pending}
                </p>
              </div>
              <div className="rounded-md border border-line bg-surface p-5">
                <p className="text-xs uppercase tracking-wider text-muted">
                  Platform Users
                </p>
                <p className="mt-2 text-2xl font-semibold text-ink">
                  {overview.users}
                </p>
              </div>
            </div>
          </div>
        )}

        {tab === 'screening' && overview && (
          <div className="space-y-5">
            <h1 className="text-2xl font-semibold text-ink">
              Document Screening
            </h1>
            {overview.health && (
              <section className="space-y-3">
                <h2>Sentinel services</h2>
                <div className="grid gap-2 sm:grid-cols-2">
                  {Object.entries({
                    Sentinel: overview.health.sentinel,
                    'Experiment A': overview.health.classifier,
                    ClamAV: overview.health.clamav.available,
                    'Signature database': overview.health.clamav.ready,
                  }).map(([k, v]) => (
                    <div className="spread bg-soft p-3 rounded" key={k}>
                      {k}
                      <strong>{v ? 'Ready' : 'Unavailable'}</strong>
                    </div>
                  ))}
                </div>
                <p>
                  {overview.health.clamav.version} / Signatures{' '}
                  {overview.health.clamav.signature || 'unavailable'} / Last
                  successful check{' '}
                  {overview.health.clamav.last_success
                    ? new Date(
                        overview.health.clamav.last_success,
                      ).toLocaleString()
                    : 'Never'}
                </p>
                <h2>File versions across all workspaces</h2>
                <dl className="grid grid-cols-2 md:grid-cols-4 gap-2">
                  {Object.entries({
                    ...overview.health.metrics,
                    incidents: overview.health.incidents,
                  }).map(([k, v]) => (
                    <div key={k} className="bg-soft p-3 rounded">
                      <dt className="capitalize text-xs">
                        {k.replaceAll('_', ' ')}
                      </dt>
                      <dd>{v ?? '--'}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            )}
            <div className="rounded-md border border-line bg-surface p-5 space-y-3">
              {Object.keys(overview.screening).length === 0 ? (
                <p className="text-sm text-muted">No scans recorded yet.</p>
              ) : (
                Object.entries(overview.screening).map(([status, count]) => (
                  <div
                    key={status}
                    className="flex items-center justify-between border-b border-line pb-2 last:border-b-0 last:pb-0"
                  >
                    <span className={'status ' + status}>
                      {status.replaceAll('_', ' ')}
                    </span>
                    <strong className="text-ink">{count}</strong>
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {tab === 'settings' && overview && (
          <div className="space-y-5">
            <h1 className="text-2xl font-semibold text-ink">
              Platform Settings
            </h1>
            <div className="rounded-md border border-line bg-surface p-6 space-y-4">
              <label className="flex items-center gap-2.5 text-sm text-ink cursor-pointer">
                <input
                  type="checkbox"
                  checked={overview.accept_requests}
                  onChange={async (e) => {
                    const next = e.target.checked
                    if (
                      !window.confirm(
                        next
                          ? 'Resume new organization requests?'
                          : 'Pause new organization requests?',
                      )
                    ) {
                      return
                    }
                    try {
                      await saUpdateSettings(next)
                      setSuccess('Platform settings updated.')
                      await loadTabData()
                    } catch (err) {
                      handleSessionError(err)
                    }
                  }}
                />
                <span>Accept new organization requests</span>
              </label>
              <div className="border-t border-line pt-4 text-sm text-muted space-y-1">
                <p>
                  Upload limit: {overview.limits.upload_mb} MB ·{' '}
                  {overview.limits.files} files per queue
                </p>
                <p>
                  Super Admin session max:{' '}
                  {Math.round(overview.limits.session_seconds / 60)} min · Idle
                  timeout: {Math.round(overview.limits.idle_seconds / 60)} min
                </p>
              </div>
            </div>
          </div>
        )}

        {tab === 'reports' && <Reports />}
        {tab === 'approvals' && (
          <div className="space-y-4">
            <h1 className="text-2xl font-semibold text-ink">
              Verification center
            </h1>
            <div className="flex flex-wrap gap-2">
              {REQ_FILTERS.map((f) => (
                <button
                  key={f.key || 'all'}
                  type="button"
                  onClick={() => setStatusFilter(f.key)}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium cursor-pointer ${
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
                {requests.length === 0 ? (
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
                        setReviewNotes('')
                      }}
                      className={`w-full text-left rounded-md border p-4 cursor-pointer ${
                        selectedReq?.id === req.id
                          ? 'border-teal-500/60 bg-surface'
                          : 'border-line bg-surface'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-ink truncate">
                          {req.organization_name}
                        </span>
                        <span className="text-xs capitalize text-muted">
                          {req.stage.replaceAll('_', ' ')}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-muted truncate">
                        {req.official_email} · {req.requested_by_user_id}
                      </p>
                    </button>
                  ))
                )}
              </div>
              <div className="lg:col-span-3">
                {selectedReq ? (
                  <div className="rounded-md border border-line bg-surface p-6 space-y-4">
                    <div className="flex items-start justify-between gap-3 border-b border-line pb-4">
                      <div>
                        <h2 className="text-xl font-semibold text-ink">
                          {selectedReq.organization_name}
                        </h2>
                        <p className="text-xs text-muted">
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
                    <Verification
                      key={selectedReq.id + selectedReq.stage}
                      item={selectedReq}
                      refresh={loadTabData}
                      onMessage={(msg) => setSuccess(msg)}
                    />
                  </div>
                ) : (
                  <div className="rounded-md border border-line bg-surface p-10 text-center text-sm text-muted">
                    Select a request to review.
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {tab === 'organizations' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h1 className="text-2xl font-semibold text-ink">Organizations</h1>
              <button
                type="button"
                className="btn primary"
                onClick={() => setShowCreateOrg((v) => !v)}
              >
                {showCreateOrg ? 'Close form' : 'Create organization'}
              </button>
            </div>

            {showCreateOrg && (
              <form
                onSubmit={handleCreateOrg}
                className="rounded-md border border-line bg-surface p-5 grid gap-3 sm:grid-cols-2"
              >
                <input
                  required
                  placeholder="Organization name"
                  value={newOrg.name}
                  onChange={(e) =>
                    setNewOrg((o) => ({ ...o, name: e.target.value }))
                  }
                  className="rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
                />
                <input
                  required
                  type="email"
                  placeholder="Registered owner email"
                  value={newOrg.official_email}
                  onChange={(e) =>
                    setNewOrg((o) => ({ ...o, official_email: e.target.value }))
                  }
                  className="rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
                />
                <input
                  placeholder="Organization type"
                  value={newOrg.organization_type}
                  onChange={(e) =>
                    setNewOrg((o) => ({
                      ...o,
                      organization_type: e.target.value,
                    }))
                  }
                  className="rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
                />
                <input
                  placeholder="Website (optional)"
                  value={newOrg.website}
                  onChange={(e) =>
                    setNewOrg((o) => ({ ...o, website: e.target.value }))
                  }
                  className="rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
                />
                <textarea
                  rows={2}
                  placeholder="Description (optional)"
                  value={newOrg.description}
                  onChange={(e) =>
                    setNewOrg((o) => ({ ...o, description: e.target.value }))
                  }
                  className="sm:col-span-2 rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
                />
                <div className="sm:col-span-2">
                  <button type="submit" disabled={busy} className="btn primary">
                    Create Organization
                  </button>
                </div>
              </form>
            )}

            <div className="grid gap-6 lg:grid-cols-5">
              <div className="lg:col-span-2 space-y-2.5">
                {orgs.map((org) => (
                  <button
                    key={org.organization_id}
                    type="button"
                    onClick={() => setSelectedOrg(org)}
                    className={`w-full text-left rounded-md border p-4 cursor-pointer ${
                      selectedOrg?.organization_id === org.organization_id
                        ? 'border-teal-500/60 bg-surface'
                        : 'border-line bg-surface'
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
                      {org.status} / {org.verification} · {org.member_count}{' '}
                      member(s)
                    </p>
                  </button>
                ))}
              </div>

              <div className="lg:col-span-3">
                {selectedOrg && (
                  <div className="rounded-md border border-line bg-surface p-6 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-4">
                      <div>
                        <h2 className="text-xl font-semibold text-ink">
                          {selectedOrg.name}
                        </h2>
                        <p className="text-xs text-muted">
                          {selectedOrg.organization_id} /{' '}
                          {selectedOrg.tenant_id} · {selectedOrg.official_email}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {selectedOrg.verification !== 'verified' &&
                          selectedOrg.status !== 'revoked' && (
                            <button
                              type="button"
                              className="btn primary"
                              onClick={() => handleVerifyOrg(selectedOrg)}
                            >
                              Verify organization
                            </button>
                          )}
                        <button
                          type="button"
                          className="btn"
                          onClick={() => handleToggleOrgStatus(selectedOrg)}
                        >
                          {selectedOrg.status === 'active'
                            ? 'Suspend organization'
                            : 'Reactivate organization'}
                        </button>
                      </div>
                    </div>

                    <button
                      className="btn danger"
                      disabled={selectedOrg.status === 'revoked'}
                      onClick={() =>
                        handleToggleOrgStatus(selectedOrg, 'revoked')
                      }
                    >
                      Revoke verification
                    </button>
                    <form
                      onSubmit={handleAddMember}
                      className="flex flex-col gap-2 sm:flex-row"
                    >
                      <select
                        value={selectedUserId}
                        onChange={(e) => setSelectedUserId(e.target.value)}
                        className="flex-1 rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
                      >
                        {users.map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.id} — {u.full_name} ({u.email})
                          </option>
                        ))}
                      </select>
                      <select
                        value={selectedRole}
                        onChange={(e) => setSelectedRole(e.target.value)}
                        className="rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
                      >
                        {MEMBER_ROLES.map((r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        ))}
                      </select>
                      <button
                        type="submit"
                        disabled={busy}
                        className="btn primary"
                      >
                        <UserPlus className="h-4 w-4" />
                        Invite
                      </button>
                    </form>

                    <div className="divide-y divide-line rounded-md border border-line bg-canvas">
                      <div className="flex items-center gap-2 px-4 py-2 text-xs font-medium text-muted">
                        <Users className="h-3.5 w-3.5" />
                        Members ({members.length})
                      </div>
                      {members.map((m) => (
                        <div
                          key={m.user_id}
                          className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm"
                        >
                          <div>
                            <p className="font-medium text-ink">
                              {m.full_name} ({m.user_id})
                            </p>
                            <p className="text-xs text-muted">{m.email}</p>
                          </div>
                          <div className="flex items-center gap-2">
                            <select
                              disabled={m.role === 'owner'}
                              value={m.role}
                              onChange={(e) =>
                                handleRoleChange(m.user_id, e.target.value)
                              }
                              className="rounded-md border border-line bg-surface px-2 py-1 text-xs text-ink"
                            >
                              {m.role === 'owner' && (
                                <option value="owner">owner</option>
                              )}
                              {MEMBER_ROLES.map((r) => (
                                <option key={r} value={r}>
                                  {r}
                                </option>
                              ))}
                            </select>
                            <button
                              type="button"
                              disabled={m.role === 'owner'}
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
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {tab === 'users' && (
          <div className="space-y-4">
            <h1 className="text-2xl font-semibold text-ink">Platform Users</h1>
            <input
              placeholder="Search registered users…"
              value={userQuery}
              onChange={(e) => setUserQuery(e.target.value)}
              className="w-full rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
            />
            <div className="divide-y divide-line rounded-md border border-line bg-surface">
              {users
                .filter((u) =>
                  (u.full_name + ' ' + u.email + ' ' + u.id)
                    .toLowerCase()
                    .includes(userQuery.toLowerCase()),
                )
                .map((u) => (
                  <div
                    key={u.id}
                    className="flex items-center justify-between px-4 py-3 text-sm"
                  >
                    <div>
                      <p className="font-medium text-ink">
                        {u.full_name}{' '}
                        <span className="font-mono text-xs text-brand">
                          ({u.id})
                        </span>
                      </p>
                      <p className="text-xs text-muted">{u.email}</p>
                    </div>
                    <span className="text-xs text-muted">
                      {u.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </div>
                ))}
            </div>
          </div>
        )}

        {tab === 'ai' && <Monitoring />}
        {tab === 'audit' && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h1 className="text-2xl font-semibold text-ink">Audit Logs</h1>
              <label className="flex items-center gap-2 text-xs text-muted cursor-pointer">
                <input
                  type="checkbox"
                  checked={securityOnly}
                  onChange={(e) => {
                    setSecurityOnly(e.target.checked)
                    setActivityPage(1)
                  }}
                />
                Security events only
              </label>
            </div>
            <div className="divide-y divide-line rounded-md border border-line bg-surface">
              {activity.length === 0 ? (
                <p className="p-6 text-center text-sm text-muted">
                  No events recorded.
                </p>
              ) : (
                activity.slice(0, 25).map((event, idx) => (
                  <div
                    key={idx}
                    className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm"
                  >
                    <div>
                      <p className="font-medium text-ink">
                        {event.action.replaceAll(/[._]/g, ' ')}
                      </p>
                      <p className="text-xs text-muted">
                        {event.actor_user_id || 'Super Admin / System'} ·{' '}
                        {event.tenant_id || 'Platform'} · {event.entity_id}
                      </p>
                    </div>
                    <span className="text-xs text-muted">
                      {new Date(event.created_at).toLocaleString()}
                    </span>
                  </div>
                ))
              )}
            </div>
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                className="btn"
                disabled={activityPage <= 1}
                onClick={() => setActivityPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </button>
              <span className="text-xs text-muted">Page {activityPage}</span>
              <button
                type="button"
                className="btn"
                disabled={activity.length <= 25}
                onClick={() => setActivityPage((p) => p + 1)}
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </SuperAdminLayout>
  )
}
