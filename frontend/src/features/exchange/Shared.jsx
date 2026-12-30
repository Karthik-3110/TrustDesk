import { useEffect, useState, useRef } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Bell, Building2, BadgeCheck } from 'lucide-react'
import api from '../../services/api/axios'
import { useResource } from '../../hooks/useResource'
import { useOrganization } from '../../hooks/useOrganization'

export const base = '/api/exchange'
export const orgPath = (o) => base + '/organizations/' + o.organization_id
export const date = (x) => (x ? new Date(x).toLocaleString() : '—')
export const local = (x) =>
  x
    ? new Date(+new Date(x) - new Date(x).getTimezoneOffset() * 60000)
        .toISOString()
        .slice(0, 16)
    : ''
export const iso = (x) => (x ? new Date(x).toISOString() : null)
export const words = (x) => x?.toLowerCase().replaceAll('_', ' ')
export function Badge({ value }) {
  const color = ['OPEN', 'APPROVED', 'CLEARED', 'SAFE', 'ACCEPTED'].includes(
    value,
  )
    ? 'bg-green-500/15 text-success'
    : ['FAILED', 'REJECTED', 'SUSPICIOUS', 'REPLACEMENT_REQUIRED'].includes(
          value,
        )
      ? 'bg-red-500/10 text-danger'
      : ['UNDER_REVIEW', 'REVIEW', 'CORRECTION_REQUESTED'].includes(value)
        ? 'bg-amber-500/20 text-ink'
        : ['SUBMITTED', 'RESUBMITTED'].includes(value)
          ? 'bg-blue-500/15 text-ink'
          : 'bg-soft text-muted'
  return (
    <span
      className={
        'inline-block rounded px-2 py-1 text-xs font-semibold capitalize ' +
        color
      }
    >
      {words(value)}
    </span>
  )
}
export function useTask() {
  const [busy, set] = useState(false),
    [error, fail] = useState(''),
    [success, done] = useState(''),
    [rev, refresh] = useState(0),
    lock = useRef(false)
  async function run(fn, msg = '', reload = true) {
    if (lock.current) return
    lock.current = true
    set(true)
    fail('')
    done('')
    try {
      await fn()
      done(msg)
      if (reload) refresh((x) => x + 1)
    } catch (e) {
      fail(e.message || 'Unable to complete this action.')
    } finally {
      set(false)
      lock.current = false
    }
  }
  return {
    busy,
    run,
    refresh: () => refresh((x) => x + 1),
    rev,
    error,
    notice: (
      <>
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
        {success && (
          <p role="status" className="text-brand">
            {success}
          </p>
        )}
      </>
    ),
  }
}
export function Loading({ resource: r }) {
  return r.error ? (
    <p role="alert">{r.error}</p>
  ) : r.loading ? (
    <div role="status" className="panel animate-pulse">
      Loading…
    </div>
  ) : null
}
export function Pager({ data, page, set }) {
  if (!data) return null
  if (!data.total) return <p className="panel text-muted">No results yet.</p>
  return (
    <div className="spread">
      <small>
        {data.total} results · Page {page} of{' '}
        {Math.ceil(data.total / data.size)}
      </small>
      <div className="actions">
        <button
          className="btn"
          disabled={page <= 1}
          onClick={() => set(page - 1)}
        >
          Previous
        </button>
        <button
          className="btn"
          disabled={page * data.size >= data.total}
          onClick={() => set(page + 1)}
        >
          Next
        </button>
      </div>
    </div>
  )
}
export function Stats({ org, compact = false, rev = 0 }) {
  const r = useResource((org ? orgPath(org) : base) + '/stats', rev)
  if (!r.data) return <Loading resource={r} />
  return (
    <section className="panel stack">
      <h2>Document exchange</h2>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
        {Object.entries(r.data.stats).map(([k, v]) => (
          <div key={k} className="border-l-2 border-line pl-3">
            <strong className="block text-xl">{v}</strong>
            <small className="capitalize">
              {{
                total: org ? 'Incoming submissions' : 'Applications',
                open: 'Active requests',
                security_review: 'Pending security review',
                available: 'Available requests',
                invited: 'Invited requests',
                correction_requested: 'Corrections requested',
              }[k] || words(k)}
            </small>
          </div>
        ))}
      </div>
      {!compact &&
        r.data.recent.map((x) => (
          <Link
            className="spread border-t border-line pt-2"
            key={x.to}
            to={x.to}
          >
            <span>{x.title}</span>
            <small>
              {date(x.at)} <Badge value={x.status} />
            </small>
          </Link>
        ))}
    </section>
  )
}
export function Identity({ r }) {
  return (
    <div className="actions">
      {r.logo ? (
        <img src={r.logo} alt="" className="size-9 rounded object-cover" />
      ) : (
        <Building2 size={20} />
      )}
      <strong>{r.organization}</strong>
      {r.verification === 'verified' ? (
        <span className="actions text-brand text-xs">
          <BadgeCheck size={16} />
          Verified
        </span>
      ) : (
        <Badge value={r.verification} />
      )}
      <small>
        {r.org} · {r.code}
      </small>
    </div>
  )
}
export function Preview({ r, short = false }) {
  return (
    <article className="panel stack break-words">
      <Identity r={r} />
      <div className="spread">
        <h2>{r.title || 'Untitled request'}</h2>
        <Badge value={r.status} />
      </div>
      <p>
        {r.category} · {r.department} · {r.visibility}
      </p>
      <p className="whitespace-pre-wrap">{r.description}</p>
      <p className="whitespace-pre-wrap">{r.instructions}</p>
      <div className="columns">
        <div>
          Starts <strong>{r.start ? date(r.start) : 'on publication'}</strong>
        </div>
        <div>
          Deadline <strong>{date(r.deadline)}</strong>
        </div>
        <div>
          Capacity <strong>{r.capacity || 'Unlimited'}</strong>
        </div>
      </div>
      <small>
        Corrections {r.resubmit ? r.attempts || 'allowed' : 'disabled'} ·
        Withdrawal {r.withdrawal ? 'allowed' : 'disabled'} · {r.contact}
      </small>
      {!short &&
        r.requirements.map((d, i) => (
          <div key={i} className="border-t border-line pt-3">
            <strong>{d.name}</strong> · {d.required ? 'Required' : 'Optional'}
            <p>
              {d.description} {d.instructions}
            </p>
            <small>
              {d.expected_type === 'ANY_TYPE'
                ? 'No type restriction'
                : d.expected_type
                  ? 'Expected ' +
                    d.expected_type.toLowerCase().replaceAll('_', ' ')
                  : 'Type not configured'}{' '}
              / {d.formats.join(', ').toUpperCase()} · {d.mb} MB per file · Up
              to {d.files}
            </small>
          </div>
        ))}
    </article>
  )
}
export function BellLink() {
  const loc = useLocation(),
    [rev, set] = useState(0)
  useEffect(() => {
    const tick = () => set((x) => x + 1)
    const id = setInterval(tick, 60000)
    window.addEventListener('read', tick)
    return () => {
      clearInterval(id)
      window.removeEventListener('read', tick)
    }
  }, [])
  const r = useResource(base + '/notifications', loc.key + rev)
  return (
    <Link className="navlink" to="/notifications">
      <Bell /> Notifications {r.data?.unread || 0}
    </Link>
  )
}
export function Notices() {
  const [page, set] = useState(1),
    t = useTask(),
    nav = useNavigate(),
    { selectOrganization } = useOrganization()
  const r = useResource(base + '/notifications?page=' + page, t.rev)
  function mark(n) {
    t.run(async () => {
      await api.post(base + '/notifications/read' + (n ? '?nid=' + n.id : ''))
      window.dispatchEvent(new Event('read'))
      if (n?.link) {
        const url = new URL(n.link, location.origin),
          org = url.searchParams.get('org')
        if (org) selectOrganization(org)
        nav(url.pathname)
      }
    })
  }
  return (
    <section className="page stack">
      <div className="spread">
        <h1>Notifications</h1>
        <button className="btn" disabled={t.busy} onClick={() => mark()}>
          Mark all as read
        </button>
      </div>
      {t.notice}
      <Loading resource={r} />
      {r.data?.items.map((n) => (
        <article className="panel spread" key={n.id}>
          <div>
            <small>
              {date(n.at)} {!n.read && ' · Unread'}
            </small>
            <p>{n.message}</p>
          </div>
          {(n.link || !n.read) && (
            <button className="btn" disabled={t.busy} onClick={() => mark(n)}>
              {n.link ? 'Open' : 'Mark as read'}
            </button>
          )}
        </article>
      ))}
      <Pager data={r.data} page={page} set={set} />
    </section>
  )
}
