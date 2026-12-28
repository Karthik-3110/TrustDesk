import api from '../../services/api/axios'
import { useState } from 'react'
import { Feedback, Pager } from '../../components/common/Controls'
import { useResource } from '../../hooks/useResource'

export function AdminOverview({ tab }) {
  const [revision, bump] = useState(0)
  const [error, setError] = useState('')
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState('')
  const path = {
    overview: 'overview',
    users: 'users',
    activity: 'activity?page=' + page,
    security: 'activity?security=true&page=' + page,
  }[tab]
  const state = useResource('/api/admin/' + path, revision)
  const { data } = state
  if (!data) return <Feedback state={state} />
  if (tab === 'overview')
    return (
      <div className="stack">
        <div className="panel stack">
          <h2>Platform overview</h2>
          <p>
            {data.organizations} organizations · {data.pending} pending requests
            · {data.users} registered users
          </p>
        </div>
        <div className="panel stack">
          <h2>Document screening</h2>
          {!Object.keys(data.screening).length && <p>No scans recorded yet.</p>}
          {Object.entries(data.screening).map(([status, n]) => (
            <div key={status} className="spread">
              <span className={'status ' + status}>
                {status.replaceAll('_', ' ')}
              </span>
              <strong>{n}</strong>
            </div>
          ))}
        </div>
        <div className="panel stack">
          <h2>Platform settings</h2>
          <label className="check">
            <input
              type="checkbox"
              checked={data.accept_requests}
              onChange={async (e) => {
                const next = e.target.checked
                if (
                  !confirm(
                    next
                      ? 'Resume new organization requests?'
                      : 'Pause new organization requests?',
                  )
                )
                  return
                try {
                  await api.patch('/api/admin/settings?accept_requests=' + next)
                  bump((n) => n + 1)
                  setError('')
                } catch (err) {
                  setError(err.message)
                }
              }}
            />
            Accept new organization requests
          </label>
          {error && <p role="alert">{error}</p>}
          <p>
            Uploads up to {data.limits.upload_mb} MB · {data.limits.files} files
            per queue
          </p>
          <p>
            Two-step verification{' '}
            {data.limits.mfa_required ? 'required' : 'optional'} · Production
            session limit {data.limits.session_seconds / 60} minutes
          </p>
          <small>These controls are managed in the server environment.</small>
        </div>
      </div>
    )
  if (tab === 'users')
    return (
      <div className="stack">
        <input
          className="control"
          aria-label="Find users"
          placeholder="Search registered users"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <div className="directory">
          {data
            .filter((u) =>
              (u.full_name + ' ' + u.email)
                .toLowerCase()
                .includes(query.toLowerCase()),
            )
            .map((u) => (
              <div className="row" key={u.id}>
                <div className="growcol">
                  <strong>{u.full_name}</strong>
                  <p>{u.email}</p>
                </div>
                {u.is_active ? 'Active' : 'Inactive'}
              </div>
            ))}
        </div>
      </div>
    )
  return (
    <div className="stack">
      <h2>{tab === 'security' ? 'Security events' : 'Activity history'}</h2>
      <div className="directory">
        {!data.length && <p className="empty">No events recorded.</p>}
        {data.slice(0, 25).map((event, i) => (
          <div key={i} className="row">
            <div className="growcol">
              <strong>{event.action.replaceAll(/[._]/g, ' ')}</strong>
              <p className="muted">
                {event.actor_user_id || 'System'} ·{' '}
                {event.tenant_id || 'Platform'} · {event.entity_id}
              </p>
            </div>
            <small>{new Date(event.created_at).toLocaleString()}</small>
          </div>
        ))}
      </div>
      <Pager page={page} setPage={setPage} more={data.length > 25} />
    </div>
  )
}
