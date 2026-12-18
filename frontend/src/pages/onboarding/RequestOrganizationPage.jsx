import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertCircle, ArrowLeft, ClipboardList, Loader2 } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useAuth } from '../../hooks/useAuth'
import { submitOrganizationRequest } from '../../services/api/onboarding'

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

export function RequestOrganizationPage() {
  const { user } = useAuth()
  const navigate = useNavigate()

  const [organizationName, setOrganizationName] = useState('')
  const [organizationType, setOrganizationType] = useState('Enterprise')
  const [officialEmail, setOfficialEmail] = useState('')
  const [website, setWebsite] = useState('')
  const [contactPerson, setContactPerson] = useState(user?.full_name || '')
  const [contactEmail, setContactEmail] = useState(user?.email || '')
  const [contactNumber, setContactNumber] = useState('')
  const [designation, setDesignation] = useState('')
  const [description, setDescription] = useState('')
  const [purpose, setPurpose] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')

    if (organizationName.trim().length < 2) {
      setError('Organization name must be at least 2 characters.')
      return
    }
    if (!officialEmail.trim().includes('@')) {
      setError('Please enter a valid official email address.')
      return
    }
    if (designation.trim().length < 2) {
      setError('Please enter your designation or title.')
      return
    }
    if (purpose.trim().length < 5) {
      setError('Please describe your reason for using TrustDesk.')
      return
    }

    setSubmitting(true)
    try {
      const created = await submitOrganizationRequest({
        organization_name: organizationName.trim(),
        organization_type: organizationType,
        official_email: officialEmail.trim(),
        website: website.trim() || null,
        contact_person: contactPerson.trim() || null,
        contact_email: contactEmail.trim() || null,
        contact_number: contactNumber.trim() || null,
        description: description.trim() || null,
        designation: designation.trim(),
        purpose: purpose.trim(),
      })
      navigate(`/requests/${created.id}`, { replace: true })
    } catch (err) {
      setError(
        err?.message || 'Unable to submit organization request. Please try again.'
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="mx-auto max-w-2xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="mb-6">
        <Link
          to="/requests"
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>My Organization Requests</span>
        </Link>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 shadow-xl shadow-slate-950/50">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-600/15 text-blue-400">
            <ClipboardList className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-white">
              Request Organization Onboarding
            </h1>
            <p className="text-sm text-slate-400">
              Submit your organization for platform administrator review and
              tenant provisioning.
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-5 flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="req-org-name"
                className="mb-1.5 block text-sm font-medium text-slate-300"
              >
                Organization Name <span className="text-red-400">*</span>
              </label>
              <input
                id="req-org-name"
                type="text"
                required
                value={organizationName}
                onChange={(e) => setOrganizationName(e.target.value)}
                placeholder="ABC Technologies"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>

            <div>
              <label
                htmlFor="req-org-type"
                className="mb-1.5 block text-sm font-medium text-slate-300"
              >
                Organization Type <span className="text-red-400">*</span>
              </label>
              <select
                id="req-org-type"
                value={organizationType}
                onChange={(e) => setOrganizationType(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              >
                {ORGANIZATION_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {type}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="req-official-email"
                className="mb-1.5 block text-sm font-medium text-slate-300"
              >
                Official Email <span className="text-red-400">*</span>
              </label>
              <input
                id="req-official-email"
                type="email"
                required
                value={officialEmail}
                onChange={(e) => setOfficialEmail(e.target.value)}
                placeholder="security@abctech.com"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>

            <div>
              <label
                htmlFor="req-website"
                className="mb-1.5 block text-sm font-medium text-slate-300"
              >
                Website (optional)
              </label>
              <input
                id="req-website"
                type="url"
                value={website}
                onChange={(e) => setWebsite(e.target.value)}
                placeholder="https://abctech.com"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label
                htmlFor="req-contact-person"
                className="mb-1.5 block text-sm font-medium text-slate-300"
              >
                Contact Person
              </label>
              <input
                id="req-contact-person"
                type="text"
                value={contactPerson}
                onChange={(e) => setContactPerson(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
            <div>
              <label
                htmlFor="req-contact-email"
                className="mb-1.5 block text-sm font-medium text-slate-300"
              >
                Contact Email
              </label>
              <input
                id="req-contact-email"
                type="email"
                value={contactEmail}
                onChange={(e) => setContactEmail(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
            <div>
              <label
                htmlFor="req-contact-number"
                className="mb-1.5 block text-sm font-medium text-slate-300"
              >
                Contact Number
              </label>
              <input
                id="req-contact-number"
                type="text"
                value={contactNumber}
                onChange={(e) => setContactNumber(e.target.value)}
                placeholder="+1 555 0100"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="req-designation"
              className="mb-1.5 block text-sm font-medium text-slate-300"
            >
              Your Designation <span className="text-red-400">*</span>
            </label>
            <input
              id="req-designation"
              type="text"
              required
              value={designation}
              onChange={(e) => setDesignation(e.target.value)}
              placeholder="e.g. Head of Compliance"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          <div>
            <label
              htmlFor="req-description"
              className="mb-1.5 block text-sm font-medium text-slate-300"
            >
              Organization Description
            </label>
            <textarea
              id="req-description"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Overview of your organization..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          <div>
            <label
              htmlFor="req-purpose"
              className="mb-1.5 block text-sm font-medium text-slate-300"
            >
              Reason for Using TrustDesk <span className="text-red-400">*</span>
            </label>
            <textarea
              id="req-purpose"
              rows={3}
              required
              value={purpose}
              onChange={(e) => setPurpose(e.target.value)}
              placeholder="Describe how your organization plans to use TrustDesk..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          <div className="pt-2 flex justify-end gap-3">
            <Button to="/requests" variant="secondary" size="md">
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
                <ClipboardList className="h-4 w-4" />
              )}
              <span>{submitting ? 'Submitting...' : 'Submit Request'}</span>
            </Button>
          </div>
        </form>
      </div>
    </section>
  )
}
