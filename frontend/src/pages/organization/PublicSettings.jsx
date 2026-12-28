import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useOrganization } from '../../hooks/useOrganization'
import { useResource } from '../../hooks/useResource'
import { Feedback } from '../../components/common/Controls'
import { updatePublicProfileSettings } from '../../services/api/documents'

export function PublicSettings() {
  const { activeOrganization: org, refreshOrganizations } = useOrganization()
  const state = useResource(
    '/api/organizations/' + org.organization_id + '/public-profile',
  )
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const fields = {
    slug: 'Public address',
    description: 'Description',
    industry: 'Industry',
    website: 'Website',
    logo_url: 'Logo URL',
    public_contact_email: 'Contact email',
  }
  const checks = {
    public_contact_enabled: 'Show contact email',
    public_discoverable: 'List this organization publicly',
    allow_anonymous_reading: 'Allow reading without sign-in where permitted',
  }
  async function submit(e) {
    e.preventDefault()
    if (!confirm('Apply these changes to the public library?')) return
    const body = new FormData(e.currentTarget)
    const data = Object.fromEntries(body)
    for (const key of Object.keys(checks)) data[key] = body.has(key)
    setSaving(true)
    setError('')
    setMsg('')
    try {
      await updatePublicProfileSettings(org.organization_id, data)
      await refreshOrganizations()
      setMsg('Settings saved.')
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }
  return (
    <section className="page stack" style={{ maxWidth: 810 }}>
      <Link className="link" to="/organization">
        ← {org.name}
      </Link>
      <h1>Public settings</h1>
      <Feedback state={state} />
      {state.data && (
        <form onSubmit={submit} className="panel stack">
          <div className="columns">
            {Object.entries(fields).map(([name, label]) => (
              <label key={name} className="field">
                {label}
                <input
                  name={name}
                  type={
                    name.includes('email')
                      ? 'email'
                      : ['website', 'logo_url'].includes(name)
                        ? 'url'
                        : 'text'
                  }
                  required={name === 'slug'}
                  defaultValue={state.data[name] || ''}
                />
              </label>
            ))}
          </div>
          {Object.entries(checks).map(([name, label]) => (
            <label className="check" key={name}>
              <input
                name={name}
                type="checkbox"
                defaultChecked={state.data[name]}
              />
              {label}
            </label>
          ))}
          {error && <p role="alert">{error}</p>}
          {msg && <p role="status">{msg}</p>}
          <button className="btn primary" disabled={saving}>
            Save settings
          </button>
        </form>
      )}
    </section>
  )
}
