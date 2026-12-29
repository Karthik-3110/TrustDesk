import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useResource } from '../../hooks/useResource'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'
import {
  base,
  orgPath,
  Stats,
  Loading,
  Pager,
  Identity,
  date,
  Badge,
  words,
  iso,
} from './Shared'
const titles = {
  available: 'Available Requests',
  invited: 'Invited Requests',
  requests: 'Document Requests',
  mine: 'My Submissions',
  incoming: 'Incoming Submissions',
}
const appLabel = (status) =>
  status === 'DRAFT'
    ? 'Continue Application'
    : status === 'CORRECTION_REQUESTED'
      ? 'Resubmit Documents'
      : status
        ? 'View Submission'
        : 'View Details'
const statuses = [
  'DRAFT',
  'SUBMITTED',
  'UNDER_REVIEW',
  'CORRECTION_REQUESTED',
  'RESUBMITTED',
  'APPROVED',
  'REJECTED',
  'WITHDRAWN',
]
export function Directory({ mode = 'available', slug }) {
  const { activeOrganization: org } = useOrganization(),
    { user } = useAuth(),
    [params] = useSearchParams()
  const [page, set] = useState(1),
    [fields, change] = useState(() => ({
      request: params.get('request') || '',
    }))
  const manage = mode === 'requests',
    incoming = mode === 'incoming',
    apps = incoming || mode === 'mine',
    staff = manage || incoming
  const query = new URLSearchParams({ page })
  for (const [k, v] of Object.entries(fields))
    if (v) query.set(k, ['before', 'after'].includes(k) ? iso(v) : v)
  if (slug) query.set('org', slug)
  const resource = useResource(
    (staff ? orgPath(org) : base) + '/' + mode + '?' + query,
    0,
    220,
  )
  const data = resource.data
  function filter(k, label, options, type = 'text') {
    const props = {
      value: fields[k] || '',
      onChange: (e) => {
        set(1)
        change({ ...fields, [k]: e.target.value })
      },
    }
    return (
      <label className="field text-xs">
        {label}
        {options ? (
          <select {...props}>
            <option value="">All</option>
            {options.map((x) => (
              <option key={x} value={x}>
                {words(x)}
              </option>
            ))}
          </select>
        ) : (
          <input type={type} {...props} />
        )}
      </label>
    )
  }
  return (
    <section className={slug ? 'stack' : 'page stack'}>
      {!slug && (
        <>
          <div className="spread">
            <div>
              <h1>{titles[mode]}</h1>
              <p className="text-muted">
                {manage
                  ? 'Configure requirements, publish requests and track responses.'
                  : staff
                    ? org.name
                    : apps
                      ? 'Track applications and respond to feedback.'
                      : 'Find a request and review its requirements.'}
              </p>
            </div>
            {manage && (
              <Link className="btn primary" to="/organization/requests/new">
                Create Request
              </Link>
            )}
            {incoming && org.permissions.includes('submissions.security') && (
              <Link className="btn" to="/organization/incoming/security">
                Security review
              </Link>
            )}
            {!staff && !apps && (
              <Link
                className="btn"
                to={mode === 'available' ? '/invited' : '/available'}
              >
                {mode === 'available' ? titles.invited : titles.available}
              </Link>
            )}
          </div>
          {(staff || apps) && <Stats org={staff ? org : null} compact />}
        </>
      )}
      <div className="panel grid gap-3 sm:grid-cols-2 lg:grid-cols-4 items-end">
        {filter('q', 'Search')}
        {(apps || manage) &&
          filter(
            'status',
            'Status',
            manage
              ? [
                  'DRAFT',
                  'SCHEDULED',
                  'OPEN',
                  'PAUSED',
                  'CLOSED',
                  'EXPIRED',
                  'ARCHIVED',
                ]
              : statuses.slice(incoming ? 1 : 0),
          )}
        {manage && filter('visibility', 'Visibility', ['PUBLIC', 'PRIVATE'])}
        {!apps && !manage && (
          <>
            {!slug && filter('organization', 'Organization name')}
            {filter('category', 'Category')}
            {filter('industry', 'Industry')}
          </>
        )}
        {incoming && (
          <>
            {filter('request', 'Request title or number')}
            {filter('reviewer', 'Reviewer')}
            {filter('security', 'Security', ['SAFE', 'CLEARED'])}
          </>
        )}
        {(apps || manage) &&
          filter(
            'after',
            apps ? 'Submitted after' : 'Created after',
            null,
            'datetime-local',
          )}
        {filter(
          'before',
          apps ? 'Submitted before' : 'Deadline before',
          null,
          'datetime-local',
        )}
        {filter(
          'sort',
          'Sort',
          apps
            ? ['newest', 'oldest', 'submitted', 'name']
            : ['newest', 'oldest', 'deadline', 'title'],
        )}
        <button
          className="btn"
          onClick={() => {
            set(1)
            change({})
          }}
        >
          Clear filters
        </button>
      </div>
      <Loading resource={resource} />
      {data?.items.length > 0 &&
        (apps ? (
          <div className="panel overflow-x-auto min-w-0">
            <table className="w-full text-left text-sm">
              <thead>
                <tr>
                  {[
                    'Submission',
                    incoming ? 'Applicant' : 'Organization',
                    'Request',
                    ...(incoming ? ['Files · Security', 'Reviewer'] : []),
                    'Status',
                    'Submitted',
                    'Updated',
                    'Action',
                  ].map((x) => (
                    <th className="px-3 py-2" key={x}>
                      {x}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.items.map((s) => (
                  <tr key={s.id} className="border-t border-line [&>td]:p-3">
                    <td>{s.code}</td>
                    <td>
                      {incoming ? (
                        <>
                          {s.name}
                          <br />
                          <small>{s.email}</small>
                        </>
                      ) : (
                        s.organization
                      )}
                    </td>
                    <td>{s.request}</td>
                    {incoming && (
                      <>
                        <td>
                          {s.security.length} ·{' '}
                          {[...new Set(s.security)].join(', ')}
                        </td>
                        <td>{s.reviewer || 'Unassigned'}</td>
                      </>
                    )}
                    <td>
                      <Badge value={s.status} />
                    </td>
                    <td>{date(s.submitted)}</td>
                    <td>{date(s.updated)}</td>
                    <td>
                      <Link
                        className="link"
                        to={
                          (incoming && s.user !== user?.id
                            ? '/organization/incoming/'
                            : '/my-submissions/') + s.id
                        }
                      >
                        {incoming ? 'View' : appLabel(s.status)}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            {data.items.map((r) => (
              <article className="panel stack break-words" key={r.id}>
                <Identity r={r} />
                <div className="spread">
                  <h2>{r.title || 'Untitled request'}</h2>
                  <Badge value={r.status} />
                </div>
                <small>
                  {r.category} ·{' '}
                  {r.requirements.filter((d) => d.required).length} required ·
                  Due {date(r.deadline)}
                </small>
                <p className="line-clamp-3">{r.description}</p>
                {manage && (
                  <small>
                    {r.department} · {r.visibility} · {r.count} submissions ·
                    Created {date(r.created)}
                  </small>
                )}
                <div className="actions">
                  <Link
                    className="btn primary"
                    to={
                      manage
                        ? '/organization/requests/' + r.id
                        : r.application
                          ? '/my-submissions/' + r.application
                          : '/apply/' + r.id
                    }
                  >
                    {manage ? 'Manage request' : appLabel(r.progress)}
                  </Link>
                  {manage && org.permissions.includes('submissions.read') && (
                    <Link
                      className="link"
                      to={'/organization/incoming?request=' + r.id}
                    >
                      View submissions
                    </Link>
                  )}
                </div>
              </article>
            ))}
          </div>
        ))}
      <Pager data={data} page={page} set={set} />
    </section>
  )
}
