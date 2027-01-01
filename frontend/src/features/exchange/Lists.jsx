import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useResource } from '../../hooks/useResource'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'
import {
  base,
  orgPath,
  Loading,
  Pager,
  Identity,
  date,
  Badge,
  words,
  iso,
  local,
} from './Shared'
const titles = {
  available: 'Requests',
  invited: 'Requests',
  requests: 'Requests',
  mine: 'My Submissions',
  incoming: 'Submissions',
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
export function Directory({ mode = 'available', slug, initial }) {
  const { activeOrganization: org } = useOrganization(),
    { user } = useAuth(),
    [params] = useSearchParams()
  const [page, set] = useState(1),
    [fields, change] = useState(() => ({
      request: slug ? '' : params.get('request') || '',
      status: slug ? '' : params.get('status') || '',
    }))
  const manage = mode === 'requests',
    incoming = mode === 'incoming',
    apps = incoming || mode === 'mine',
    staff = manage || incoming
  const query = new URLSearchParams({ page })
  for (const [k, v] of Object.entries(fields))
    if (v && k !== 'soon')
      query.set(k, ['before', 'after'].includes(k) ? iso(v) : v)
  if (slug) query.set('org', slug)
  const first = initial && page === 1 && !Object.values(fields).some(Boolean)
  const filtered = useResource(
    first ? null : (staff ? orgPath(org) : base) + '/' + mode + '?' + query,
    0,
    fields.q ||
      fields.organization ||
      fields.category ||
      fields.industry ||
      fields.reviewer ||
      fields.request
      ? 220
      : 0,
  )
  const resource = first ? initial : filtered
  const data = resource.data
  function filter(k, label, options, type = 'text') {
    const props = {
      value: fields[k] || '',
      onChange: (e) => {
        set(1)
        change({
          ...fields,
          [k]: e.target.value,
          ...(k === 'before' ? { soon: false } : {}),
        })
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
                Create request
              </Link>
            )}
            {incoming && org.permissions.includes('submissions.security') && (
              <Link className="btn" to="/organization/incoming/security">
                Security review
              </Link>
            )}
            {apps && (
              <Link
                className="btn"
                to={
                  incoming
                    ? '/organization/incoming/direct'
                    : '/my-submissions/direct'
                }
              >
                {incoming ? 'Direct file inbox' : 'Direct uploads'}
              </Link>
            )}
          </div>
          {!apps && !manage ? (
            <nav className="tabs" aria-label="Request type">
              {['available', 'invited'].map((k) => (
                <Link
                  key={k}
                  aria-current={k === mode ? 'page' : undefined}
                  to={'/personal/requests/' + k}
                >
                  {k === 'available' ? 'Available' : 'Invited'}
                </Link>
              ))}
            </nav>
          ) : (
            staff && (
              <div className="tabs">
                {Object.entries({
                  '': 'All',
                  ...(manage
                    ? { OPEN: 'Open', DRAFT: 'Drafts', CLOSED: 'Closed' }
                    : {
                        PENDING: 'Pending review',
                        CORRECTION_REQUESTED: 'Replacement requested',
                        APPROVED: 'Accepted',
                        REJECTED: 'Rejected',
                      }),
                }).map(([status, label]) => (
                  <button
                    key={status}
                    aria-pressed={(fields.status || '') === status}
                    onClick={() => {
                      change({ ...fields, status })
                      set(1)
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
            )
          )}
        </>
      )}
      <div className="tools">
        <div className="grow">
          {filter('q', incoming ? 'Applicant or request' : 'Search')}
        </div>
        {incoming && filter('request', 'Request title or number')}
      </div>
      <details>
        <summary className="link">
          Filters and sorting{' '}
          {Object.entries(fields).some(
            ([k, v]) => v && !['q', 'request'].includes(k),
          )
            ? '(active)'
            : ''}
        </summary>
        <div className="grid gap-3 mt-3 sm:grid-cols-2 lg:grid-cols-4 items-end">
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
                : incoming
                  ? ['PENDING', ...statuses.slice(1)]
                  : statuses,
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
              {filter('reviewer', 'Reviewer')}
              {filter('security', 'Security', ['SAFE', 'CLEARED'])}
            </>
          )}
          {!apps && !manage && (
            <button
              className="btn"
              aria-pressed={!!fields.soon}
              onClick={() => {
                set(1)
                change({
                  ...fields,
                  soon: !fields.soon,
                  before: fields.soon
                    ? ''
                    : local(new Date(Date.now() + 7 * 86400000)),
                  sort: 'deadline',
                })
              }}
            >
              Closing within 7 days
            </button>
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
      </details>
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
                    ...(!incoming ? ['Updated'] : []),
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
                    {!incoming && <td>{date(s.updated)}</td>}
                    <td>
                      <Link
                        className="link"
                        to={
                          (incoming && s.user !== user?.id
                            ? '/organization/incoming/'
                            : '/my-submissions/') + s.id
                        }
                      >
                        {incoming && s.user !== user?.id
                          ? 'Review'
                          : appLabel(s.status)}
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
                {!manage && <Identity r={r} />}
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
      {data?.total === 0 ? (
        <p className="panel text-muted">
          {Object.values(fields).some(Boolean)
            ? 'No matches. Try clearing your filters.'
            : manage
              ? 'No requests yet. Create a request to start collecting documents.'
              : incoming
                ? 'Submitted applications will appear here.'
                : apps
                  ? 'Find a request to start your first application.'
                  : mode === 'invited'
                    ? 'No private request invitations yet.'
                    : 'No open requests right now.'}
        </p>
      ) : (
        <Pager data={data} page={page} set={set} />
      )}
    </section>
  )
}
