import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertCircle, ArrowLeft, Building2, Loader2 } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useOrganization } from '../../hooks/useOrganization'

const ORGANIZATION_TYPES = [
  'Enterprise',
  'Startup',
  'Financial Services',
  'Healthcare',
  'Government',
  'Education',
  'Non-Profit',
  'Other',
]

export function OrganizationCreatePage() {
  const { createOrganization } = useOrganization()
  const navigate = useNavigate()

  const [name, setName] = useState('')
  const [organizationType, setOrganizationType] = useState('Enterprise')
  const [description, setDescription] = useState('')
  const [website, setWebsite] = useState('')
  const [officialEmail, setOfficialEmail] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')

    const trimmedName = name.trim()
    if (trimmedName.length < 2) {
      setError('Organization name must be at least 2 characters.')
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
      setError('Website URL must start with http:// or https://.')
      return
    }

    setSubmitting(true)
    try {
      await createOrganization({
        name: trimmedName,
        organization_type: organizationType,
        description: description.trim() || null,
        website: trimmedWebsite || null,
        official_email: officialEmail.trim() || null,
      })
      navigate('/organization', { replace: true })
    } catch (err) {
      setError(
        err?.message || 'Unable to create organization. Please try again.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="mx-auto max-w-2xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6">
        <Link
          to="/organization"
          className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to Organizations</span>
        </Link>
      </div>

      <div className="rounded-md border border-line bg-surface p-6 sm:p-6  ">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-md border border-teal-500/30 bg-teal-600/15 text-brand">
            <Building2 className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-ink">
              Create Organization
            </h1>
            <p className="text-sm text-muted">
              Set up an isolated tenant workspace in TrustDesk.
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-5 flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          <div>
            <label
              htmlFor="org-name"
              className="mb-1.5 block text-sm font-medium text-muted"
            >
              Organization Name <span className="text-danger">*</span>
            </label>
            <input
              id="org-name"
              type="text"
              required
              maxLength={150}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. ABC Technologies"
              className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="org-type"
                className="mb-1.5 block text-sm font-medium text-muted"
              >
                Organization Type <span className="text-danger">*</span>
              </label>
              <select
                id="org-type"
                value={organizationType}
                onChange={(e) => setOrganizationType(e.target.value)}
                className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
              >
                {ORGANIZATION_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {type}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="org-email"
                className="mb-1.5 block text-sm font-medium text-muted"
              >
                Official Email (optional)
              </label>
              <input
                id="org-email"
                type="email"
                maxLength={320}
                value={officialEmail}
                onChange={(e) => setOfficialEmail(e.target.value)}
                placeholder="contact@abctech.com"
                className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="org-website"
              className="mb-1.5 block text-sm font-medium text-muted"
            >
              Website (optional)
            </label>
            <input
              id="org-website"
              type="url"
              maxLength={255}
              value={website}
              onChange={(e) => setWebsite(e.target.value)}
              placeholder="https://abctech.com"
              className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
            />
          </div>

          <div>
            <label
              htmlFor="org-description"
              className="mb-1.5 block text-sm font-medium text-muted"
            >
              Description
            </label>
            <textarea
              id="org-description"
              rows={3}
              maxLength={1000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Brief overview of your organization and workspace purpose..."
              className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
            />
          </div>

          <div className="pt-2 flex items-center justify-end gap-3">
            <Button
              to="/organization"
              variant="secondary"
              size="md"
              disabled={submitting}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="md"
              disabled={submitting}
            >
              {submitting ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Building2 className="h-4 w-4" />
              )}
              <span>{submitting ? 'Creating...' : 'Create Organization'}</span>
            </Button>
          </div>
        </form>
      </div>
    </section>
  )
}
