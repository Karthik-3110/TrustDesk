import { useEffect, useState, useRef } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Bell, Building2, BadgeCheck } from 'lucide-react'
import api from '../../services/api/axios'
import { useResource } from '../../hooks/useResource'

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
export const words = (x) =>
  ({
    CORRECTION_REQUESTED: 'Replacement requested',
    APPROVED: 'Accepted',
    PENDING: 'Pending review',
  })[x] || x?.toLowerCase().replaceAll('_', ' ')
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
export function BellLink({ accountUrl }) {
  const [rev, set] = useState(0)
  useEffect(() => {
    const tick = () => {
      if (!document.hidden) set((x) => x + 1)
    }
    const id = setInterval(tick, 60000)
    window.addEventListener('read', tick)
    document.addEventListener('visibilitychange', tick)
    return () => {
      clearInterval(id)
      window.removeEventListener('read', tick)
      document.removeEventListener('visibilitychange', tick)
    }
  }, [])
  const r = useResource(base + '/notifications', rev)
  const unread = r.data?.unread || 0
  return (
    <>
      <button
        className="icon relative"
        aria-label={
          unread ? 'Notifications, ' + unread + ' unread' : 'Notifications'
        }
        title="Notifications"
        popoverTarget="recent-notices"
      >
        <Bell />
        {unread > 0 && <span className="unread">{unread}</span>}
      </button>
      <div id="recent-notices" popover="auto" className="flyout">
        <Notices preview={r} accountUrl={accountUrl} />
      </div>
    </>
  )
}
export function Notices({ preview, accountUrl }) {
  const [page, set] = useState(1),
    t = useTask(),
    nav = useNavigate()
  const full = useResource(
    preview ? null : base + '/notifications?page=' + page,
    t.rev,
  )
  const r = preview || full
  function mark(n) {
    t.run(async () => {
      await api.post(base + '/notifications/read' + (n ? '?nid=' + n.id : ''))
      window.dispatchEvent(new Event('read'))
      if (n?.link) {
        const url = new URL(n.link, location.origin)
        if (url.origin === location.origin)
          nav(url.pathname + url.search + url.hash)
      }
    })
  }
  return (
    <section className={preview ? 'stack' : 'page stack'}>
      <div className="spread">
        {preview ? <h2>Notifications</h2> : <h1>Notifications</h1>}
        <button className="btn" disabled={t.busy} onClick={() => mark()}>
          Mark all as read
        </button>
      </div>
      {t.notice}
      <Loading resource={r} />
      {preview && r.data?.total === 0 && <p>No notifications yet.</p>}
      {r.data?.items.slice(0, preview ? 4 : undefined).map((n) => (
        <article className="border-t border-line pt-3 spread" key={n.id}>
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
      {preview ? (
        <Link className="link" to={accountUrl}>
          View all notifications
        </Link>
      ) : (
        <Pager data={r.data} page={page} set={set} />
      )}
    </section>
  )
}
