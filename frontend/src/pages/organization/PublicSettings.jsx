import { RegistrationLink } from '../onboarding/Registration'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Globe2, Lock, ShieldAlert, CheckCircle2 } from 'lucide-react'
import { useOrganization } from '../../hooks/useOrganization'
import { useResource } from '../../hooks/useResource'
import { Feedback } from '../../components/common/Controls'
import { updatePublicProfileSettings } from '../../services/api/documents'
import {
  extractFieldErrors,
  focusFieldByName,
  normalizeWebsiteUrl,
} from '../../utils/validation'

export function PublicSettings() {
  const {
    activeOrganization: org,
    refreshOrganizations,
    updateOrganization,
  } = useOrganization()
  const [renaming, rename] = useState(false)
  const [name, setName] = useState(org.name)
  const [nameMessage, notify] = useState('')
  const [revision, bump] = useState(0)
  const state = useResource(
    '/api/organizations/' + org.organization_id + '/public-profile',
    revision,
  )
  const [saved, setSaved] = useState(null)
  const profile = saved || state.data
  const [draft, setForm] = useState(null)
  const [fieldErrors, setFieldErrors] = useState({})
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const form =
    draft ||
    (profile && {
      ...profile,
      ...Object.fromEntries(
        [
          'slug',
          'description',
          'industry',
          'website',
          'logo_url',
          'public_contact_email',
        ].map((k) => [k, profile[k] || '']),
      ),
    })

  function setField(key, value) {
    setForm({
      ...form,
      [key]: value,
      ...(key === 'public_discoverable' && !value
        ? { allow_anonymous_reading: false }
        : {}),
    })
    setFieldErrors((prev) => {
      if (!prev[key]) return prev
      const next = { ...prev }
      delete next[key]
      return next
    })
  }

  async function submit(e) {
    e.preventDefault()
    if (!form || saving) return
    const nextErrors = {}

    if (!form.slug.trim()) {
      nextErrors.slug = 'Enter a public address slug.'
    }
    if (form.public_contact_enabled && !form.public_contact_email.trim())
      nextErrors.public_contact_email =
        'Enter an email or turn off public contact.'
    const webCheck = normalizeWebsiteUrl(form.website)
    if (!webCheck.valid) {
      nextErrors.website = webCheck.error
    }
    const logoCheck = normalizeWebsiteUrl(form.logo_url)
    if (!logoCheck.valid) {
      nextErrors.logo_url =
        'Enter a valid logo URL, for example https://example.com/logo.png.'
    }
    if (
      form.public_contact_email.trim() &&
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.public_contact_email.trim())
    ) {
      nextErrors.public_contact_email = 'Enter a valid email address.'
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors)
      setError('')
      setMsg('')
      focusFieldByName(Object.keys(nextErrors)[0])
      return
    }

    const wasPublic = Boolean(profile?.public_discoverable)
    if (wasPublic && !form.public_discoverable) {
      if (
        !window.confirm(
          'Switch to Private Organization? This immediately hides your organization and published documents from public discovery. No files will be deleted.',
        )
      ) {
        return
      }
    } else if (!wasPublic && form.public_discoverable) {
      if (
        !window.confirm(
          'Switch to Public Organization? Your organization profile and eligible published documents can appear in the public directory.',
        )
      ) {
        return
      }
    }

    const payload = {
      slug: form.slug.trim(),
      description: form.description.trim(),
      industry: form.industry.trim(),
      website: webCheck.value,
      logo_url: logoCheck.value,
      public_contact_email: form.public_contact_email.trim(),
      public_contact_enabled: Boolean(form.public_contact_enabled),
      public_discoverable: Boolean(form.public_discoverable),
      allow_anonymous_reading: Boolean(
        form.public_discoverable && form.allow_anonymous_reading,
      ),
    }

    setSaving(true)
    setError('')
    setMsg('')
    setFieldErrors({})
    try {
      const updated = await updatePublicProfileSettings(
        org.organization_id,
        payload,
      )
      setSaved(updated)
      setForm(null)
      await refreshOrganizations()
      setMsg('Settings saved.')
    } catch (err) {
      const mapped = extractFieldErrors(err)
      setFieldErrors(mapped.fieldErrors)
      setError(mapped.formError)
      const first = Object.keys(mapped.fieldErrors)[0]
      if (first) focusFieldByName(first)
    } finally {
      setSaving(false)
    }
  }

  const inputClass = (name) =>
    'w-full rounded-md border bg-canvas px-3 py-2 text-sm text-ink focus:outline-none ' +
    (fieldErrors[name]
      ? 'border-red-500 focus:border-red-500 focus:ring-1 focus:ring-red-500'
      : 'border-line focus:border-teal-500')

  const verification = profile?.verification
  const portalEligible = profile?.portal_eligible
  const blockers = profile?.portal_blockers || []

  return (
    <section className="page stack" style={{ maxWidth: 840 }}>
      <Link className="link" to="/organization">
        ← {org.name}
      </Link>
      <div>
        <h1>Settings</h1>
        <p className="muted text-sm">
          Control whether your organization appears in the public directory and
          choose who can read published documents.
        </p>
      </div>
      <section className="panel stack">
        <h2>General</h2>
        {org.role === 'owner' ? (
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault()
              if (renaming) return
              if (
                !window.confirm(
                  'Rename the organization? Identity changes require reverification.',
                )
              )
                return
              rename(true)
              try {
                await updateOrganization(org.organization_id, {
                  name: name.trim(),
                })
                setSaved(null)
                bump((n) => n + 1)
                notify('Name saved. Identity changes require reverification.')
              } catch (err) {
                notify(err.message)
              } finally {
                rename(false)
              }
            }}
          >
            <label className="field">
              Organization name
              <input
                required
                minLength={2}
                maxLength={150}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            {name.trim() !== org.name && (
              <button className="btn" disabled={renaming || saving}>
                Save name
              </button>
            )}
            {nameMessage && <p role="status">{nameMessage}</p>}
          </form>
        ) : (
          <strong>{org.name}</strong>
        )}
        <p>
          {org.organization_type} · {org.official_email}
        </p>
      </section>
      <Feedback state={state} />
      {profile && form && (
        <form onSubmit={submit} className="panel stack" noValidate>
          <h2>Visibility and permissions</h2>
          <div className="flex flex-wrap gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-soft px-3 py-1">
              {profile.status === 'active' ? (
                <CheckCircle2 className="h-3.5 w-3.5 text-success" />
              ) : (
                <ShieldAlert className="h-3.5 w-3.5 text-danger" />
              )}
              Status: <strong className="capitalize">{profile.status}</strong>
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-soft px-3 py-1">
              {verification === 'verified' ? (
                <CheckCircle2 className="h-3.5 w-3.5 text-success" />
              ) : (
                <ShieldAlert className="h-3.5 w-3.5 text-warning" />
              )}
              Verification:{' '}
              <strong className="capitalize">
                {String(verification || 'unverified').replaceAll('_', ' ')}
              </strong>
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-soft px-3 py-1">
              Visibility:{' '}
              <strong>
                {form.public_discoverable
                  ? 'Public Organization'
                  : 'Private Organization'}
              </strong>
            </span>
          </div>

          {!portalEligible && blockers.length > 0 && (
            <div
              role="status"
              className="rounded-md border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-warning space-y-1"
            >
              <strong className="block">Publication currently blocked:</strong>
              {blockers.map((b) => (
                <p key={b.code}>• {b.message}</p>
              ))}
              {org.role === 'owner' && verification !== 'verified' && (
                <RegistrationLink
                  className="underline font-medium inline-block mt-1"
                  to={'/requests/new?organization=' + org.organization_id}
                >
                  Start organization reverification →
                </RegistrationLink>
              )}
            </div>
          )}

          <div className="space-y-2">
            <span className="text-sm font-medium text-ink">
              Organization Visibility
            </span>
            <div className="grid gap-3 sm:grid-cols-2">
              <label
                className={
                  'flex items-start gap-3 rounded-lg border p-4 cursor-pointer transition-colors ' +
                  (form.public_discoverable
                    ? 'border-teal-500/60 bg-teal-500/10'
                    : 'border-line bg-canvas hover:border-line')
                }
              >
                <input
                  type="radio"
                  name="org_visibility"
                  checked={form.public_discoverable === true}
                  onChange={() => setField('public_discoverable', true)}
                  className="mt-1"
                />
                <div className="space-y-1">
                  <div className="flex items-center gap-1.5 font-semibold text-sm text-ink">
                    <Globe2 className="h-4 w-4 text-brand" />
                    PUBLIC ORGANIZATION
                  </div>
                  <p className="text-xs text-muted">
                    Your organization profile and eligible published documents
                    can appear in the public directory and document library.
                  </p>
                </div>
              </label>

              <label
                className={
                  'flex items-start gap-3 rounded-lg border p-4 cursor-pointer transition-colors ' +
                  (!form.public_discoverable
                    ? 'border-teal-500/60 bg-teal-500/10'
                    : 'border-line bg-canvas hover:border-line')
                }
              >
                <input
                  type="radio"
                  name="org_visibility"
                  checked={form.public_discoverable === false}
                  onChange={() => setField('public_discoverable', false)}
                  className="mt-1"
                />
                <div className="space-y-1">
                  <div className="flex items-center gap-1.5 font-semibold text-sm text-ink">
                    <Lock className="h-4 w-4 text-muted" />
                    PRIVATE ORGANIZATION
                  </div>
                  <p className="text-xs text-muted">
                    Your organization is hidden from public discovery. Only
                    authorized members can access its workspace and internal
                    resources.
                  </p>
                </div>
              </label>
            </div>
          </div>

          <h2 id="public-profile">Public profile</h2>
          {portalEligible && (
            <Link
              className="link"
              to={'/explore/organizations/' + profile.slug}
            >
              View published profile
            </Link>
          )}
          <div className="columns">
            {[
              { name: 'slug', label: 'Public address', required: true },
              { name: 'description', label: 'Description' },
              { name: 'industry', label: 'Industry' },
              {
                name: 'website',
                label: 'Website (optional)',
                placeholder: 'https://example.com',
              },
              {
                name: 'logo_url',
                label: 'Logo URL (optional)',
                placeholder: 'https://example.com/logo.png',
              },
              {
                name: 'public_contact_email',
                label: 'Contact email (optional)',
                type: 'email',
              },
            ].map(({ name, label, required, type = 'text', placeholder }) => (
              <div key={name} className="field">
                <label htmlFor={'ps-' + name}>{label}</label>
                <input
                  id={'ps-' + name}
                  name={name}
                  data-field={name}
                  type={type}
                  required={required}
                  placeholder={placeholder}
                  value={form[name]}
                  onChange={(e) => setField(name, e.target.value)}
                  aria-invalid={Boolean(fieldErrors[name])}
                  aria-describedby={
                    fieldErrors[name] ? 'ps-err-' + name : undefined
                  }
                  className={inputClass(name)}
                />
                {fieldErrors[name] && (
                  <p
                    id={'ps-err-' + name}
                    role="alert"
                    className="mt-1 text-xs text-red-600"
                  >
                    {fieldErrors[name]}
                  </p>
                )}
              </div>
            ))}
          </div>

          <div className="space-y-2 border-t border-line pt-4">
            <label className="check">
              <input
                name="public_contact_enabled"
                type="checkbox"
                checked={form.public_contact_enabled}
                onChange={(e) =>
                  setField('public_contact_enabled', e.target.checked)
                }
              />
              Show contact email on public profile
            </label>
            <label className="check">
              <input
                name="allow_anonymous_reading"
                type="checkbox"
                disabled={!form.public_discoverable}
                checked={
                  form.public_discoverable && form.allow_anonymous_reading
                }
                onChange={(e) =>
                  setField('allow_anonymous_reading', e.target.checked)
                }
              />
              Allow reading without sign-in for public documents that permit it
            </label>
          </div>

          {error && (
            <p role="alert" className="text-sm text-red-600">
              {error}
            </p>
          )}
          {msg && (
            <p role="status" className="text-sm text-success">
              {msg}
            </p>
          )}
          <div className="actions">
            <button className="btn primary" disabled={renaming || saving}>
              {saving ? 'Saving…' : 'Save settings'}
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
