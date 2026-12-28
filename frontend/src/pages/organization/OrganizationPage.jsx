import { Overview } from '../Workspaces'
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
      setSaveSuccess(
        'Organization details updated. Identity changes require reverification.',
      )
    } catch (err) {
      setSaveError(err?.message || 'Unable to update organization.')
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return (
      <section className="mx-auto max-w-4xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="rounded-md border border-line bg-surface p-5 animate-pulse space-y-4">
          <div className="h-6 w-48 rounded bg-soft" />
          <div className="h-4 w-80 rounded bg-soft" />
          <div className="grid gap-4 sm:grid-cols-3 pt-4">
            <div className="h-20 rounded-md bg-soft" />
            <div className="h-20 rounded-md bg-soft" />
            <div className="h-20 rounded-md bg-soft" />
          </div>
        </div>
      </section>
    )
  }

  if (error) {
    return (
      <section className="mx-auto max-w-2xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="rounded-md border border-red-500/30 bg-surface p-6 flex items-start gap-3 text-danger">
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <h1 className="font-semibold text-ink">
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
      <section className="mx-auto max-w-3xl px-4 py-8 sm:px-6 lg:px-8 space-y-6">
        <PendingInvitationsSection />
        <div className="rounded-md border border-line bg-surface p-5 text-center">
          <div className="mx-auto mb-4 inline-flex h-12 w-12 items-center justify-center rounded-md border border-teal-500/30 bg-teal-600/15 text-brand">
            <Building2 className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-semibold text-ink">
            No Organizations Yet
          </h1>
          <p className="mt-2 text-sm text-muted max-w-md mx-auto">
            Accept an invitation or request approval for your organization.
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
    <section className="mx-auto max-w-5xl px-4 py-8 sm:px-6 lg:px-8 space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Workspace dashboard
          </h1>
          <p className="mt-1 text-sm text-muted">
            Manage files and access for {activeOrganization?.name}.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {activeOrganization?.permissions.includes('documents.upload') && (
            <Button to="/organization/documents?upload=1" size="sm">
              Upload files
            </Button>
          )}
          <Button to="/requests/new" variant="secondary" size="sm">
            <Plus className="h-4 w-4" />
            <span>Request Organization</span>
          </Button>
        </div>
      </div>

      {activeOrganization && (
        <Overview
          key={activeOrganization.organization_id}
          org={activeOrganization}
        />
      )}
      {activeOrganization && (
        <div className="rounded-md border border-line bg-surface p-6 sm:p-6  ">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between border-b border-line pb-6">
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-xl font-semibold text-ink">
                  {activeOrganization.name}
                </h2>
                <span className="rounded-md border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 font-mono text-xs font-semibold text-brand">
                  {activeOrganization.organization_id}
                </span>
                <span className="rounded-md border border-line bg-soft px-2 py-0.5 font-mono text-xs text-muted">
                  {activeOrganization.tenant_id}
                </span>
                <span className="rounded-md border border-teal-500/30 bg-teal-500/10 px-2.5 py-0.5 text-xs font-medium capitalize text-brand">
                  {activeOrganization.role}
                </span>
                <span className="rounded-md border border-line bg-soft px-2 py-0.5 text-xs text-muted">
                  {activeOrganization.organization_type}
                </span>
              </div>
              <p className="mt-2 text-sm text-muted max-w-2xl">
                {activeOrganization.description ||
                  'No description provided for this organization.'}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <Button to="/organization/documents" variant="primary" size="sm">
                <FileSearch className="h-4 w-4" />
                <span>Documents</span>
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
            <div className="mt-5 flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{saveError}</span>
            </div>
          )}

          {saveSuccess && (
            <div className="mt-5 flex items-center gap-2.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-success">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>{saveSuccess}</span>
            </div>
          )}

          {editing && isOwner && (
            <form
              onSubmit={handleSave}
              className="mt-6 space-y-4 rounded-md border border-line bg-canvas p-5"
              noValidate
            >
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="edit-org-name"
                    className="mb-1.5 block text-xs font-medium text-muted"
                  >
                    Organization Name
                  </label>
                  <input
                    id="edit-org-name"
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label
                    htmlFor="edit-org-website"
                    className="mb-1.5 block text-xs font-medium text-muted"
                  >
                    Website
                  </label>
                  <input
                    id="edit-org-website"
                    type="url"
                    value={website}
                    onChange={(e) => setWebsite(e.target.value)}
                    placeholder="https://example.com"
                    className="w-full rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
                  />
                </div>
              </div>
              <div>
                <label
                  htmlFor="edit-org-desc"
                  className="mb-1.5 block text-xs font-medium text-muted"
                >
                  Description
                </label>
                <textarea
                  id="edit-org-desc"
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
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
            <div className="rounded-md border border-line bg-canvas p-4">
              <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-muted">
                <Shield className="h-3.5 w-3.5" />
                <span>Your Role</span>
              </dt>
              <dd className="mt-1.5 text-sm font-medium capitalize text-ink">
                {activeOrganization.role}
              </dd>
            </div>

            <div className="rounded-md border border-line bg-canvas p-4">
              <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-muted">
                <Users className="h-3.5 w-3.5" />
                <span>Active Members</span>
              </dt>
              <dd className="mt-1.5 text-sm font-medium text-ink">
                {activeOrganization.member_count}
              </dd>
            </div>

            <div className="rounded-md border border-line bg-canvas p-4">
              <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-muted">
                <Globe className="h-3.5 w-3.5" />
                <span>Website</span>
              </dt>
              <dd className="mt-1.5 text-sm text-ink truncate">
                {activeOrganization.website ? (
                  <a
                    href={activeOrganization.website}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-brand hover:text-brand"
                  >
                    <span className="truncate">
                      {activeOrganization.website}
                    </span>
                    <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                  </a>
                ) : (
                  <span className="text-muted">Not set</span>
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
