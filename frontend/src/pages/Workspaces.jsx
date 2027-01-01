import { RegistrationLink } from './onboarding/Registration'
import { Badge, date, base, Loading } from '../features/exchange/Shared'
import { useState, useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useResource } from '../hooks/useResource'
import { useOrganization } from '../hooks/useOrganization'
import { PendingInvitationsSection } from '../components/common/PendingInvitationsSection'
import api from '../services/api/axios'

export function Personal() {
  const { error, loading } = useOrganization()
  const { hash } = useLocation()
  const [expanded, expand] = useState(false)
  const all = expanded || hash === '#applications'
  const feed = useResource('/api/me/feed')
  const applications = useResource('/api/organization-requests/my')
  const exchange = useResource(base + '/stats')
  const data = exchange.data
  const stats = data?.stats
  useEffect(() => {
    if (
      !loading &&
      !applications.loading &&
      !feed.loading &&
      !exchange.loading &&
      ['#applications', '#invitations'].includes(hash)
    )
      document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [loading, applications.loading, feed.loading, exchange.loading, hash])

  return (
    <section className="page stack">
      <div className="spread">
        <h1>Overview</h1>
        <div className="actions">
          <Link className="btn" to="/explore">
            Explore organizations
          </Link>
          <Link className="btn primary" to="/personal/requests/available">
            Find requests
          </Link>
        </div>
      </div>
      {error && <p role="alert">{error}</p>}
      <Loading resource={exchange} />
      {stats?.correction_requested > 0 && (
        <Link
          className="panel link"
          to="/my-submissions?status=CORRECTION_REQUESTED"
        >
          Replace documents in {stats.correction_requested} application(s) →
        </Link>
      )}
      {stats?.invited > 0 && (
        <Link className="link" to="/personal/requests/invited">
          View private request invitations ({stats.invited})
        </Link>
      )}
      {data && (
        <div className="panel stack">
          <div className="spread">
            <h2>My applications</h2>
            <Link className="link" to="/my-submissions">
              View my submissions
            </Link>
          </div>
          {!data.recent.length && (
            <p>
              Find a request to start your first application. Your progress and
              feedback will appear here.
            </p>
          )}
          {data.recent.map((item) => (
            <Link
              className="spread border-t border-line pt-3"
              to={item.to}
              key={item.to}
            >
              <strong>{item.title}</strong>
              <Badge value={item.status} />
            </Link>
          ))}
          {data.deadlines?.length > 0 && (
            <>
              <h2>Upcoming deadlines</h2>
              {data.deadlines.map((item) => (
                <Link className="spread" key={item.to} to={item.to}>
                  <span>
                    {item.status === 'DRAFT'
                      ? 'Continue'
                      : 'Replace documents for'}{' '}
                    {item.title}
                  </span>
                  <small>{date(item.at)}</small>
                </Link>
              ))}
            </>
          )}
        </div>
      )}
      <PendingInvitationsSection compact={hash !== '#invitations'} />
      <Loading resource={feed} />
      {feed.data && (
        <section className="stack">
          <h2>Recent activity</h2>
          {!feed.data.notifications.length && !feed.data.recent.length && (
            <p className="text-muted">No recent activity.</p>
          )}
          {feed.data.notifications.slice(0, 3).map((n, i) => (
            <div className="spread" key={i}>
              {n.message}
              <small>{date(n.at)}</small>
            </div>
          ))}
          {feed.data.recent.slice(0, 3).map((d) => (
            <Link className="link" key={d.id} to={'/explore/documents/' + d.id}>
              Recently read · {d.public_title}
            </Link>
          ))}
        </section>
      )}
      <section id="applications" className="panel stack">
        <div className="spread">
          <h2>Organization applications</h2>
          <RegistrationLink />
        </div>
        <Loading resource={applications} />
        {applications.data?.slice(0, all ? undefined : 3).map((r) => (
          <Link key={r.id} className="spread" to={'/requests/' + r.id}>
            <div>
              <strong>{r.organization_name}</strong>
              <small className="block">
                {r.organization_type} · {r.official_email} ·{' '}
                {new Date(r.submitted_at).toLocaleDateString()}{' '}
                {r.approved_organization_id}
              </small>
            </div>
            <Badge value={r.stage === 'legacy' ? r.status : r.stage} />
          </Link>
        ))}
        {applications.data?.length > 3 && hash !== '#applications' && (
          <button
            className="link text-left"
            aria-expanded={expanded}
            onClick={() => expand(!expanded)}
          >
            {expanded ? 'Show fewer' : 'View all organization applications'}
          </button>
        )}
      </section>
    </section>
  )
}

export function Report({ slug }) {
  const [message, set] = useState('')
  return (
    <details className="panel">
      <summary>Contact, request membership or report organization</summary>
      <form
        className="stack mt-3"
        onSubmit={async (e) => {
          e.preventDefault()
          try {
            await api.post(
              '/api/public/organizations/' + slug + '/reports',
              Object.fromEntries(new FormData(e.currentTarget)),
            )
            set('Request recorded.')
          } catch (err) {
            set(err.message)
          }
        }}
      >
        <label className="field">
          Reason
          <select name="kind">
            <option value="membership">Request membership</option>
            <option value="contact">Contact administrator</option>
            <option value="ownership dispute">Ownership dispute</option>
            <option value="impersonation">Report impersonation</option>
          </select>
        </label>
        <label className="field">
          Message
          <textarea name="message" minLength={5} maxLength={1000} required />
        </label>
        <p>
          Contact and membership requests share your email with organization
          administrators. Disputes and reports go to TrustDesk.
        </p>
        <button className="btn">Send</button>
        <p role="status">{message}</p>
      </form>
    </details>
  )
}
