import { RegistrationLink } from '../onboarding/Registration'
import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router-dom'
import { useOrganization } from '../../hooks/useOrganization'
import { useResource } from '../../hooks/useResource'
import { Badge, date, Loading, orgPath } from '../../features/exchange/Shared'
import api from '../../services/api/axios'

const SecurityOverview = lazy(() =>
  import('../../features/documents/SecurityReport').then((m) => ({
    default: m.SecurityOverview,
  })),
)

export function OrganizationPage() {
  const { activeOrganization: org } = useOrganization()
  const can = (k) => org.permissions.includes(k)
  const requests = can('requests.read')
  const reviews = can('submissions.read')
  const exchange = useResource(
    requests || reviews ? orgPath(org) + '/stats' : null,
  )
  const [security, showSecurity] = useState(false)
  const summary = exchange.data
  const base = '/api/organizations/' + org.organization_id
  const stats = useResource(base + '/overview')
  const [page, setPage] = useState(1),
    [open, toggle] = useState(false),
    [error, setError] = useState('')
  const logs = useResource(open ? base + '/audit?page=' + page : null)
  const data = stats.data
  const counts = data?.screening || {}
  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  const metrics = [
    ['Documents', total, '/organization/documents'],
    ...(requests
      ? [
          [
            'Active requests',
            summary?.stats.open,
            '/organization/requests?status=OPEN',
          ],
        ]
      : []),
    ...(reviews
      ? [
          [
            'Pending submissions',
            summary?.stats.pending_reviews,
            '/organization/incoming?status=PENDING',
          ],
        ]
      : []),
    [
      'Documents to review',
      total - (counts.safe || 0),
      '/organization/documents?section=review',
    ],
  ]
  return (
    <section className="page stack">
      <div>
        <p className="kicker">Dashboard</p>
        <h1>{org.name}</h1>
      </div>
      <div className="actions">
        {can('documents.upload') && (
          <Link className="btn primary" to="/organization/documents?upload=1">
            Upload document
          </Link>
        )}
        {requests && (
          <Link className="btn" to="/organization/requests/new">
            Create request
          </Link>
        )}
        {reviews && (
          <Link className="btn" to="/organization/incoming?status=PENDING">
            Review submissions
          </Link>
        )}
      </div>
      <Loading resource={stats} />
      <Loading resource={exchange} />
      {data && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {metrics.map(([label, value, to]) => (
            <Link className="panel hover:border-brand" key={label} to={to}>
              <small>{label}</small>
              <strong className="block text-2xl">{value ?? '—'}</strong>
            </Link>
          ))}
        </div>
      )}
      {data && !total && (
        <p>
          No documents yet.{' '}
          {can('documents.upload')
            ? 'Upload your first document to get started.'
            : ''}
        </p>
      )}
      {reviews && data?.pending > 0 && (
        <Link className="link" to="/organization/incoming/direct">
          Review {data.pending} new direct upload(s)
        </Link>
      )}
      {requests && summary?.stats.requests === 0 && (
        <p>No requests yet. Create a request to collect documents.</p>
      )}
      {summary?.recent.length > 0 && (
        <section className="panel stack">
          <h2>
            {reviews && requests
              ? 'Recent submissions and requests'
              : reviews
                ? 'Recent submissions'
                : 'Recent requests'}
          </h2>
          {summary.recent.map((x) => (
            <Link
              className="spread border-t border-line pt-3"
              key={x.to}
              to={x.to}
            >
              {x.title}
              <Badge value={x.status} />
            </Link>
          ))}
        </section>
      )}
      {summary?.deadlines?.length > 0 && (
        <section className="panel stack">
          <h2>Upcoming deadlines</h2>
          {summary.deadlines.map((x) => (
            <Link key={x.to} to={x.to} className="spread">
              {x.title}
              <small>{date(x.at)}</small>
            </Link>
          ))}
        </section>
      )}
      <div className="panel stack">
        <div className="spread">
          <h2>Organization verification</h2>
          <strong className="text-brand capitalize">
            {(data?.verification || org.verification).replaceAll('_', ' ')}
          </strong>
        </div>
        {org.role === 'owner' ? (
          <RegistrationLink
            className="link"
            to={'/requests/new?organization=' + org.organization_id}
          >
            Apply for verification or update identity
          </RegistrationLink>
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
        {!can('members.invite') && (
          <Link className="link" to="/organization/team">
            View team directory
          </Link>
        )}
        {data && (
          <>
            {can('sentinel.read') && (
              <details onToggle={(e) => showSecurity(e.currentTarget.open)}>
                <summary>Sentinel security</summary>
                {security && (
                  <Suspense fallback={<p>Loading security reports...</p>}>
                    <SecurityOverview org={org} />
                  </Suspense>
                )}
              </details>
            )}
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
            <Loading resource={logs} />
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
      </div>
    </section>
  )
}
