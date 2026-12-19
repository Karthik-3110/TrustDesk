import { useEffect, useState } from 'react'
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  ExternalLink,
  FileSearch,
  Globe,
  Loader2,
  Pencil,
  Plus,
  Save,
  Shield,
  Users,
  X,
} from 'lucide-react'
import { PendingInvitationsSection } from '../../components/common/PendingInvitationsSection'
import { Button } from '../../components/ui/Button'
import { useOrganization } from '../../hooks/useOrganization'

export function OrganizationPage() {
  const {
    organizations,
    activeOrganization,
    loading,
    error,
    selectOrganization,
    updateOrganization,
  } = useOrganization()

  const [editing, setEditing] = useState(false)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [website, setWebsite] = useState('')
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [saveSuccess, setSaveSuccess] = useState('')

  useEffect(() => {
    if (activeOrganization) {
      setName(activeOrganization.name || '')
      setDescription(activeOrganization.description || '')
      setWebsite(activeOrganization.website || '')
      setEditing(false)
      setSaveError('')
      setSaveSuccess('')
    }
  }, [activeOrganization?.organization_id])

  async function handleSave(event) {
    event.preventDefault()
    if (!activeOrganization) return
    setSaveError('')
    setSaveSuccess('')

    const trimmedName = name.trim()
    if (trimmedName.length < 2) {
      setSaveError('Organization name must be at least 2 characters.')
      return
    }

    const trimmedWebsite = website.trim()
    if (
      trimmedWebsite &&
      !(
        trimmedWebsite.startsWith('http://') ||
        trimmedWebsite.startsWith('https://')
      )
    ) {
      setSaveError('Website URL must start with http:// or https://.')
      return
    }

    setSaving(true)
    try {
      await updateOrganization(activeOrganization.organization_id, {
        name: trimmedName,
        description: description.trim() || '',
        website: trimmedWebsite || '',
      })
      setEditing(false)
      setSaveSuccess('Organization details updated.')
    } catch (err) {
      setSaveError(err?.message || 'Unable to update organization.')
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return (
      <section className="mx-auto max-w-4xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-8 animate-pulse space-y-4">
          <div className="h-6 w-48 rounded bg-slate-800" />
          <div className="h-4 w-80 rounded bg-slate-800/70" />
          <div className="grid gap-4 sm:grid-cols-3 pt-4">
            <div className="h-20 rounded-xl bg-slate-800/60" />
            <div className="h-20 rounded-xl bg-slate-800/60" />
            <div className="h-20 rounded-xl bg-slate-800/60" />
          </div>
        </div>
      </section>
    )
  }

  if (error) {
    return (
      <section className="mx-auto max-w-2xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="rounded-xl border border-red-500/30 bg-slate-900/80 p-6 flex items-start gap-3 text-red-300">
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <h1 className="font-semibold text-white">
              Could not load organizations
            </h1>
            <p className="mt-1 text-sm">{error}</p>
          </div>
        </div>
      </section>
    )
  }

  if (organizations.length === 0) {
    return (
      <section className="mx-auto max-w-3xl px-4 py-14 sm:px-6 lg:px-8 space-y-6">
        <PendingInvitationsSection />
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center">
          <div className="mx-auto mb-4 inline-flex h-12 w-12 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-600/15 text-blue-400">
            <Building2 className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-semibold text-white">
            No Organizations Yet
          </h1>
          <p className="mt-2 text-sm text-slate-400 max-w-md mx-auto">
            Organizations are provisioned after Platform Administrator approval.
            Submit an onboarding request or accept a pending invitation above.
          </p>
          <div className="mt-6">
            <Button to="/requests/new" variant="primary" size="md">
              <Plus className="h-4 w-4" />
              <span>Request Organization</span>
            </Button>
          </div>
        </div>
      </section>
    )
  }

  const isOwner = activeOrganization?.role === 'owner'

  return (
    <section className="mx-auto max-w-5xl px-4 py-12 sm:px-6 lg:px-8 space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            Organizations
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Select an active organization or create a new tenant workspace.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {organizations.length > 1 && (
            <select
              aria-label="Active organization"
              value={activeOrganization?.organization_id || ''}
              onChange={(e) => selectOrganization(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            >
              {organizations.map((org) => (
                <option key={org.organization_id} value={org.organization_id}>
                  {org.name} ({org.organization_id} · {org.role})
                </option>
              ))}
            </select>
          )}
          <Button to="/requests/new" variant="secondary" size="sm">
            <Plus className="h-4 w-4" />
            <span>Request Organization</span>
          </Button>
        </div>
      </div>

      {activeOrganization && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 shadow-xl shadow-slate-950/50">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between border-b border-slate-800 pb-6">
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-xl font-semibold text-white">
                  {activeOrganization.name}
                </h2>
                <span className="rounded-md border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 font-mono text-xs font-semibold text-blue-300">
                  {activeOrganization.organization_id}
                </span>
                <span className="rounded-md border border-slate-700 bg-slate-800/70 px-2 py-0.5 font-mono text-xs text-slate-300">
                  {activeOrganization.tenant_id}
                </span>
                <span className="rounded-md border border-blue-500/30 bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium capitalize text-blue-300">
                  {activeOrganization.role}
                </span>
                <span className="rounded-md border border-slate-700 bg-slate-800/70 px-2 py-0.5 text-xs text-slate-300">
                  {activeOrganization.organization_type}
                </span>
              </div>
              <p className="mt-2 text-sm text-slate-300 max-w-2xl">
                {activeOrganization.description ||
                  'No description provided for this organization.'}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <Button to="/organization/documents" variant="primary" size="sm">
                <FileSearch className="h-4 w-4" />
                <span>Documents &amp; Sentinel</span>
              </Button>
              <Button to="/organization/members" variant="secondary" size="sm">
                <Users className="h-4 w-4" />
                <span>Members ({activeOrganization.member_count})</span>
              </Button>
              {isOwner && !editing && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setSaveError('')
                    setSaveSuccess('')
                    setEditing(true)
                  }}
                >
                  <Pencil className="h-3.5 w-3.5" />
                  <span>Edit</span>
                </Button>
              )}
            </div>
          </div>

          {saveError && (
            <div className="mt-5 flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{saveError}</span>
            </div>
          )}

          {saveSuccess && (
            <div className="mt-5 flex items-center gap-2.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-300">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>{saveSuccess}</span>
            </div>
          )}

          {editing && isOwner && (
            <form
              onSubmit={handleSave}
              className="mt-6 space-y-4 rounded-xl border border-slate-800 bg-slate-950/60 p-5"
              noValidate
            >
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="edit-org-name"
                    className="mb-1.5 block text-xs font-medium text-slate-300"
                  >
                    Organization Name
                  </label>
                  <input
                    id="edit-org-name"
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
                  />
                </div>
                <div>
                  <label
                    htmlFor="edit-org-website"
                    className="mb-1.5 block text-xs font-medium text-slate-300"
                  >
                    Website
                  </label>
                  <input
                    id="edit-org-website"
                    type="url"
                    value={website}
                    onChange={(e) => setWebsite(e.target.value)}
                    placeholder="https://example.com"
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
                  />
                </div>
              </div>
              <div>
                <label
                  htmlFor="edit-org-desc"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Description
                </label>
                <textarea
                  id="edit-org-desc"
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
                />
              </div>
              <div className="flex justify-end gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setEditing(false)}
                  disabled={saving}
                >
                  <X className="h-4 w-4" />
                  <span>Cancel</span>
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={saving}
                >
                  {saving ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Save className="h-4 w-4" />
                  )}
                  <span>Save Changes</span>
                </Button>
              </div>
            </form>
          )}

          <dl className="mt-6 grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-800/80 bg-slate-950/50 p-4">
              <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-slate-500">
                <Shield className="h-3.5 w-3.5" />
                <span>Your Role</span>
              </dt>
              <dd className="mt-1.5 text-sm font-medium capitalize text-white">
                {activeOrganization.role}
              </dd>
            </div>

            <div className="rounded-xl border border-slate-800/80 bg-slate-950/50 p-4">
              <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-slate-500">
                <Users className="h-3.5 w-3.5" />
                <span>Active Members</span>
              </dt>
              <dd className="mt-1.5 text-sm font-medium text-white">
                {activeOrganization.member_count}
              </dd>
            </div>

            <div className="rounded-xl border border-slate-800/80 bg-slate-950/50 p-4">
              <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-slate-500">
                <Globe className="h-3.5 w-3.5" />
                <span>Website</span>
              </dt>
              <dd className="mt-1.5 text-sm text-slate-200 truncate">
                {activeOrganization.website ? (
                  <a
                    href={activeOrganization.website}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300"
                  >
                    <span className="truncate">
                      {activeOrganization.website}
                    </span>
                    <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                  </a>
                ) : (
                  <span className="text-slate-500">Not set</span>
                )}
              </dd>
            </div>
          </dl>
        </div>
      )}

      <PendingInvitationsSection />
    </section>
  )
}
