import { useState, useEffect } from 'react'
import { superAdminApi as api } from '../../services/api/superadmin'

export function Reports() {
  const [rows, set] = useState()
  const [error, fail] = useState('')
  useEffect(() => {
    api
      .get('/api/admin/reports')
      .then((r) => set(r.data))
      .catch((e) => fail(e.message))
  }, [])
  return (
    <section className="stack">
      <h1>Reported organizations</h1>
      {error ||
        (!rows
          ? 'Loading reports...'
          : !rows.length
            ? 'No reports.'
            : rows.map((r, i) => (
                <article key={i} className="panel break-words">
                  <h2>
                    {r.organization} / {r.kind}
                  </h2>
                  <p>{r.message}</p>
                  <small>
                    {r.reporter} / {new Date(r.at).toLocaleString()}
                  </small>
                </article>
              )))}
    </section>
  )
}

const statusLabel = (item) => {
  if (item.status === 'approved') return 'Approved'
  if (item.status === 'rejected') return 'Rejected'
  if (item.stage === 'additional_information_required') return 'Information requested'
  return 'Pending'
}

export function Verification({ item, refresh, onMessage }) {
  const [mode, setMode] = useState(null) // null | 'reject' | 'more'
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const app = item.application || {}
  const base = '/api/admin/applications/' + item.id

  async function run(task) {
    setBusy(true)
    setError('')
    try {
      await task()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  function download(e) {
    run(async () => {
      const { data } = await api.get(base + '/evidence/' + e.id, {
        responseType: 'blob',
      })
      const a = document.createElement('a')
      a.href = URL.createObjectURL(data)
      a.download = e.name
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 30000)
    })
  }

  function handleApprove() {
    if (!window.confirm(`Verify and approve "${item.organization_name}"?`)) return
    run(async () => {
      const { data } = await api.post(
        '/api/admin/organization-requests/' + item.id + '/approve',
        { review_notes: null },
      )
      onMessage?.(
        `Approved ${data.organization_name} (${data.approved_organization_id} / ${data.approved_tenant_id}).`,
      )
      await refresh()
    })
  }

  function handleReject(e) {
    e.preventDefault()
    if (note.trim().length < 5) {
      setError('Enter a rejection reason (at least 5 characters).')
      return
    }
    run(async () => {
      const { data } = await api.post(
        '/api/admin/organization-requests/' + item.id + '/reject',
        { review_notes: note.trim() },
      )
      setMode(null)
      setNote('')
      onMessage?.(`Rejected ${data.organization_name}.`)
      await refresh()
    })
  }

  function handleRequestInfo(e) {
    e.preventDefault()
    if (note.trim().length < 5) {
      setError('Specify what information is needed (at least 5 characters).')
      return
    }
    run(async () => {
      await api.post(base + '/review', { action: 'more', note: note.trim() })
      setMode(null)
      setNote('')
      onMessage?.(`Requested additional information for ${item.organization_name}.`)
      await refresh()
    })
  }

  const emailVerified = Boolean(item.checks?.email)
  const canDecide = item.status === 'pending'
  const blocked = item.blockers?.length > 0

  return (
    <div className="space-y-5">
      {item.warnings?.length > 0 && (
        <div
          role="status"
          className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 space-y-1"
        >
          {item.warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
        </div>
      )}

      {blocked && (
        <div
          role="status"
          className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 space-y-1"
        >
          <strong>Before approving:</strong>
          <ul className="list-disc pl-5">
            {item.blockers.map((b) => (
              <li key={b.code + ':' + b.field}>{b.message}</li>
            ))}
          </ul>
        </div>
      )}

      {/* A. Organization Information */}
      <div className="space-y-2">
        <h3 className="text-sm font-semibold text-ink">Organization information</h3>
        <dl className="grid gap-3 sm:grid-cols-2 text-sm">
          <div>
            <dt className="text-xs text-muted">Organization name</dt>
            <dd className="text-ink">{app.legal_name || item.organization_name}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Display name</dt>
            <dd className="text-ink">{app.display_name || item.organization_name}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Organization type</dt>
            <dd className="text-ink">{app.organization_type || item.organization_type}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Industry</dt>
            <dd className="text-ink">{app.industry || '—'}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Website</dt>
            <dd className="text-ink break-all">
              {app.website || item.website ? (
                <a
                  href={app.website || item.website}
                  target="_blank"
                  rel="noreferrer"
                  className="text-brand underline"
                >
                  {app.website || item.website}
                </a>
              ) : (
                '—'
              )}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Country</dt>
            <dd className="text-ink">{app.country || '—'}</dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-xs text-muted">Address</dt>
            <dd className="text-ink">{app.address || '—'}</dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-xs text-muted">Description</dt>
            <dd className="text-ink">{app.description || item.description || '—'}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Contact email</dt>
            <dd className="text-ink">{app.contact_email || item.official_email}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Contact number</dt>
            <dd className="text-ink">{app.phone || item.contact_number || '—'}</dd>
          </div>
          {app.identifier && (
            <div>
              <dt className="text-xs text-muted">Registration number</dt>
              <dd className="text-ink">
                {app.identifier_type ? `${app.identifier_type}: ` : ''}
                {app.identifier}
              </dd>
            </div>
          )}
          {app.logo_url && (
            <div>
              <dt className="text-xs text-muted">Organization logo</dt>
              <dd>
                <img
                  src={app.logo_url}
                  alt={item.organization_name}
                  className="h-10 w-10 rounded border border-line object-cover mt-1"
                />
              </dd>
            </div>
          )}
        </dl>
      </div>

      {/* B. Applicant Information */}
      <div className="space-y-2 border-t border-line pt-4">
        <h3 className="text-sm font-semibold text-ink">Applicant information</h3>
        <dl className="grid gap-3 sm:grid-cols-2 text-sm">
          <div>
            <dt className="text-xs text-muted">Applicant name</dt>
            <dd className="text-ink">{app.applicant || item.contact_person || '—'}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">User code</dt>
            <dd className="font-mono text-ink">{item.requested_by_user_id}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Applicant email</dt>
            <dd className="text-ink">{app.email || item.contact_email || item.official_email}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Designation</dt>
            <dd className="text-ink">{app.designation || item.designation || '—'}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Email verification</dt>
            <dd className={emailVerified ? 'text-success font-medium' : 'text-muted'}>
              {emailVerified ? 'Verified (OTP)' : item.stage === 'legacy' ? 'Legacy application' : 'Not verified'}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Application date</dt>
            <dd className="text-ink">
              {item.submitted_at ? new Date(item.submitted_at).toLocaleString() : '—'}
            </dd>
          </div>
        </dl>
      </div>

      {/* C. Supporting Documents */}
      {item.evidence?.length > 0 && (
        <div className="space-y-2 border-t border-line pt-4">
          <h3 className="text-sm font-semibold text-ink">Supporting documents</h3>
          <div className="space-y-2">
            {item.evidence.map((e) => (
              <div
                key={e.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-line bg-canvas px-3 py-2 text-sm"
              >
                <span>
                  {e.name} ·{' '}
                  <span className={'status ' + e.scan}>{e.scan.replaceAll('_', ' ')}</span>
                </span>
                {e.scan === 'safe' ? (
                  <button
                    type="button"
                    className="btn"
                    disabled={busy}
                    onClick={() => download(e)}
                  >
                    Download
                  </button>
                ) : (
                  <span className="text-xs text-muted">Restricted by Sentinel</span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* D. Application Status */}
      <div className="border-t border-line pt-4 text-sm">
        <span className="text-xs text-muted">Status: </span>
        <strong className="text-ink">{statusLabel(item)}</strong>
        {item.review_notes && (
          <p className="mt-2 rounded bg-soft p-2 text-xs text-muted">
            Note: {item.review_notes}
          </p>
        )}
      </div>

      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}

      {canDecide && (
        <div className="space-y-3 border-t border-line pt-4">
          {mode === null && (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn primary"
                disabled={busy || blocked}
                onClick={handleApprove}
              >
                VERIFY &amp; APPROVE
              </button>
              <button
                type="button"
                className="btn danger"
                disabled={busy}
                onClick={() => {
                  setMode('reject')
                  setError('')
                }}
              >
                REJECT
              </button>
              <button
                type="button"
                className="btn"
                disabled={busy}
                onClick={() => {
                  setMode('more')
                  setError('')
                }}
              >
                REQUEST INFORMATION
              </button>
            </div>
          )}

          {mode === 'reject' && (
            <form onSubmit={handleReject} className="space-y-2">
              <label className="field">
                Rejection reason
                <textarea
                  rows={3}
                  required
                  minLength={5}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Explain why this application is rejected..."
                  className="w-full rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
                />
              </label>
              <div className="flex gap-2">
                <button type="submit" className="btn danger" disabled={busy}>
                  Confirm Rejection
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={busy}
                  onClick={() => {
                    setMode(null)
                    setNote('')
                    setError('')
                  }}
                >
                  Cancel
                </button>
              </div>
            </form>
          )}

          {mode === 'more' && (
            <form onSubmit={handleRequestInfo} className="space-y-2">
              <label className="field">
                Message for applicant
                <textarea
                  rows={3}
                  required
                  minLength={5}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Specify what missing information the applicant should provide..."
                  className="w-full rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
                />
              </label>
              <div className="flex gap-2">
                <button type="submit" className="btn primary" disabled={busy}>
                  Send Request
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={busy}
                  onClick={() => {
                    setMode(null)
                    setNote('')
                    setError('')
                  }}
                >
                  Cancel
                </button>
              </div>
            </form>
          )}
        </div>
      )}
    </div>
  )
}
