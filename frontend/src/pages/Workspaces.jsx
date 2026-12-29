import { SecurityOverview } from '../features/documents/SecurityReport'
import { Stats } from '../features/exchange/Shared'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useResource } from '../hooks/useResource'
import { useOrganization } from '../hooks/useOrganization'
import { PendingInvitationsSection } from '../components/common/PendingInvitationsSection'
import api from '../services/api/axios'

function Feedback({ resource }) {
  return resource.loading ? (
    <p role="status">Loading...</p>
  ) : resource.error ? (
    <p role="alert">{resource.error}</p>
  ) : null
}

export function Personal() {
  const { organizations, selectOrganization, pendingInvitations, error } =
    useOrganization()
  const feed = useResource('/api/me/feed'),
    applications = useResource('/api/organization-requests/my')
  return (
    <section className="page stack">
      <div className="spread">
        <div>
          <p className="kicker">Personal workspace</p>
          <h1>Overview</h1>
        </div>
        <Link className="btn primary" to="/requests/new">
          Apply for an organization
        </Link>
      </div>
      {error && <p role="alert">{error}</p>}
      <Stats />
      <div className="grid sm:grid-cols-2 gap-4">
        <div className="panel stack">
          <h2>My organizations</h2>
          {!organizations.length && (
            <Link to="/explore" className="link">
              Explore verified organizations
            </Link>
          )}
          {organizations.map((o) => (
            <Link
              className="spread border-b border-line pb-3"
              key={o.organization_id}
              to="/organization"
              onClick={() => selectOrganization(o.organization_id)}
            >
              <strong>{o.name}</strong>
              <small>
                {o.organization_id} / {o.role}
              </small>
            </Link>
          ))}
        </div>
        <div className="panel stack">
          <h2>Applications</h2>
          <Feedback resource={applications} />
          {applications.data?.length === 0 && <p>No applications yet.</p>}
          {applications.data?.map((r) => (
            <Link key={r.id} to={'/requests/' + r.id} className="spread">
              <span>{r.organization_name}</span>
              <small className="text-brand capitalize">
                {(r.stage === 'legacy' ? r.status : r.stage).replaceAll(
                  '_',
                  ' ',
                )}
              </small>
            </Link>
          ))}
        </div>
      </div>
      <div className="panel stack">
        <h2>Invitations ({pendingInvitations.length})</h2>
        {pendingInvitations.length ? (
          <PendingInvitationsSection />
        ) : (
          <p>No pending invitations.</p>
        )}
      </div>
      <Feedback resource={feed} />
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="panel stack">
          <h2>Recently read</h2>
          {feed.data?.recent.length === 0 && (
            <Link to="/explore" className="link">
              Browse the public library
            </Link>
          )}
          {feed.data?.recent.map((d) => (
            <Link key={d.id} to={'/explore/documents/' + d.id}>
              {d.public_title}
            </Link>
          ))}
        </div>
        <div className="panel stack">
          <h2>Notifications</h2>
          {feed.data?.notifications.length === 0 && <p>No new activity.</p>}
          {feed.data?.notifications.map((n, i) => (
            <div className="break-words" key={i}>
              <small>{new Date(n.at).toLocaleString()}</small>
              <p>{n.message}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

export function Overview({ org }) {
  const base = '/api/organizations/' + org.organization_id
  const stats = useResource(base + '/overview')
  const [page, setPage] = useState(1),
    [open, toggle] = useState(false),
    [error, setError] = useState('')
  const logs = useResource(open ? base + '/audit?page=' + page : null)
  const data = stats.data
  return (
    <section className="panel stack">
      <div className="spread">
        <h2>Organization verification</h2>
        <strong className="text-brand capitalize">
          {(data?.verification || org.verification).replaceAll('_', ' ')}
        </strong>
      </div>
      {(org.permissions.includes('requests.read') ||
        org.permissions.includes('submissions.read')) && <Stats org={org} />}
      {org.role === 'owner' ? (
        <Link
          className="link"
          to={'/requests/new?organization=' + org.organization_id}
        >
          Apply for verification or update identity
        </Link>
      ) : (
        <button
          className="btn"
          onClick={async () => {
            if (confirm('Leave ' + org.name + '?'))
              try {
                await api.post(base + '/leave')
                location.assign('/personal')
              } catch (e) {
                setError(e.message)
              }
          }}
        >
          Leave organization
        </button>
      )}
      {error && <p role="alert">{error}</p>}
      <Feedback resource={stats} />
      {data && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {Object.entries({
              members: org.member_count,
              published: data.published,
              internal: data.internal,
              'pending reviews': data.pending,
            }).map(([k, v]) => (
              <div className="rounded-md bg-soft p-3" key={k}>
                <small className="capitalize">{k}</small>
                <h2>{v}</h2>
              </div>
            ))}
          </div>
          <h2>Sentinel security</h2>
          {org.permissions.includes('sentinel.read') && (
            <SecurityOverview key={org.organization_id} org={org} />
          )}
          <p>
            {Object.entries(data.screening)
              .map(([k, v]) => k.replaceAll('_', ' ') + ' ' + v)
              .join(' / ') || 'No files screened.'}
          </p>
          <details>
            <summary>Recent activity</summary>
            {data.activity.map((e, i) => (
              <p key={i}>
                {new Date(e.at).toLocaleString()} / {e.action}
              </p>
            ))}
          </details>
        </>
      )}
      {org.permissions.includes('audit.read') && (
        <button className="btn" onClick={() => toggle(!open)}>
          {open ? 'Hide' : 'View'} audit log
        </button>
      )}
      {open && (
        <>
          <Feedback resource={logs} />
          {logs.data?.map((e, i) => (
            <p className="break-words" key={i}>
              {new Date(e.at).toLocaleString()} / {e.actor} / {e.action} /{' '}
              {e.resource}
            </p>
          ))}
          <div className="tools">
            <button
              className="btn"
              disabled={page === 1}
              onClick={() => setPage(page - 1)}
            >
              Previous
            </button>
            <button
              className="btn"
              disabled={logs.data?.length !== 50}
              onClick={() => setPage(page + 1)}
            >
              Next
            </button>
          </div>
        </>
      )}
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
