import { useEffect, useState } from 'react'
import api from '../../services/api/axios'
import { superAdminApi } from '../../services/api/superadmin'
import { useResource } from '../../hooks/useResource'

const date = (x) => (x ? new Date(x).toLocaleString() : '—')
const timing = (x) => (x == null ? '—' : x.toFixed(2) + ' s')
function Totals({ values }) {
  return (
    <div className="grid gap-3 grid-cols-2 md:grid-cols-3 xl:grid-cols-6">
      {Object.entries(values).map(([key, value]) => (
        <div key={key} className="panel">
          <small className="capitalize">{key}</small>
          <div className="text-xl font-semibold">{value ?? '—'}</div>
        </div>
      ))}
    </div>
  )
}
function Bars({ title, values }) {
  const max = Math.max(1, ...Object.values(values).filter(Number.isFinite))
  return (
    <section className="panel space-y-2">
      <h2>{title}</h2>
      {Object.keys(values).length ? (
        Object.entries(values).map(([key, value]) => (
          <div key={key} className="text-xs">
            <div className="spread">
              <span>{key.replaceAll('_', ' ')}</span>
              <b>{value}</b>
            </div>
            <div className="h-2 rounded bg-teal-500/10">
              <div
                className="h-full rounded bg-teal-600"
                style={{ width: (100 * (Number(value) || 0)) / max + '%' }}
              />
            </div>
          </div>
        ))
      ) : (
        <small>No events recorded</small>
      )}
    </section>
  )
}
export function Monitoring() {
  const [data, set] = useState(),
    [error, fail] = useState(''),
    [revision, refresh] = useState(0)
  useEffect(() => {
    const c = new AbortController()
    superAdminApi
      .get('/api/admin/ai', { signal: c.signal })
      .then((r) => set(r.data))
      .catch((e) => {
        if (!c.signal.aborted) fail(e.message)
      })
    return () => c.abort()
  }, [revision])
  const series = (fn) =>
    Object.fromEntries(data.providers.map((p) => [p.name, fn(p)]))
  return (
    <div className="stack min-w-0">
      <div className="spread">
        <h1>AI monitoring</h1>
        <button
          className="btn"
          onClick={() => {
            fail('')
            refresh(revision + 1)
          }}
        >
          Refresh
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
      {data ? (
        <>
          <Totals
            values={{
              questions: data.questions,
              records: data.routes.database || 0,
              excerpts: data.routes.excerpts || 0,
              abstentions: data.routes.abstain || 0,
              'successful fallbacks': data.fallbacks,
              'failed attempts': data.providers.reduce(
                (n, p) => n + p.calls - p.verified,
                0,
              ),
              'rate limits': data.outcomes.RATE_LIMIT || 0,
              unsupported: data.outcomes.UNSUPPORTED || 0,
              'reported tokens': data.tokens,
              helpful: data.helpful,
              unhelpful: data.unhelpful,
              'index failures': data.failed,
            }}
          />
          <p>
            Response time · Mean {timing(data.latency[0])} · Median{' '}
            {timing(data.latency[1])} · P95 {timing(data.latency[2])}
          </p>
          <div className="columns">
            {data.providers.map((p) => (
              <div key={p.name} className="panel">
                <h2 className="capitalize">
                  {p.name} ·{' '}
                  {p.available
                    ? 'Available'
                    : p.configured
                      ? 'Cooling down'
                      : 'Not configured'}
                </h2>
                <small>{p.model}</small>
                <p>
                  {p.verified} verified / {p.calls} attempts
                </p>
              </div>
            ))}
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <Bars title="Provider requests" values={series((p) => p.calls)} />
            <Bars
              title="Verified responses (%)"
              values={series((p) =>
                p.calls ? +((100 * p.verified) / p.calls).toFixed(1) : '—',
              )}
            />
            <Bars
              title="Average latency (ms)"
              values={series((p) =>
                p.latency[0] == null ? '—' : Math.round(p.latency[0] * 1000),
              )}
            />
            <Bars title="Provider outcomes" values={data.outcomes} />
            <Bars title="Questions by day" values={data.daily} />
            <Bars title="Intent distribution" values={data.intents} />
          </div>
          <h2>Recent routing decisions</h2>
          <div className="overflow-auto">
            <table className="w-full text-left text-xs [&_td]:p-2">
              <thead>
                <tr>
                  {[
                    'Time',
                    'Intent',
                    'Selected',
                    'Reason',
                    'Sources',
                    'Fallback',
                    'Result',
                    'Verification',
                    'Time taken',
                  ].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.recent.map((d, i) => (
                  <tr key={i}>
                    <td>{date(d.time)}</td>
                    <td>{d.intent}</td>
                    <td>{d.selected || '—'}</td>
                    <td>{d.reason}</td>
                    <td>{d.documents}</td>
                    <td>{d.fallback || '—'}</td>
                    <td>{d.route}</td>
                    <td>{d.verification}</td>
                    <td>{timing(d.latency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        !error && 'Loading metrics…'
      )}
    </div>
  )
}

export function Knowledge({ org }) {
  const [q, search] = useState(''),
    [status, filter] = useState(''),
    [page, move] = useState(1),
    [revision, refresh] = useState(0),
    [notice, notify] = useState(''),
    [busy, lock] = useState(false)
  const base = '/api/organizations/' + org + '/knowledge-base'
  const { data, error, loading } = useResource(
    base + '?' + new URLSearchParams({ q, status, page }),
    revision,
    250,
    true,
  )
  useEffect(() => {
    if (!data?.totals.waiting) return
    const timer = setTimeout(() => refresh((r) => r + 1), 5000)
    return () => clearTimeout(timer)
  }, [data, revision])
  async function act(d, action) {
    if (
      action === 'approve-cloud' &&
      !confirm(
        'Confirm this published version contains no personal or confidential information and your organization permits processing by Groq and Gemini under their terms.',
      )
    )
      return
    lock(true)
    try {
      const r = await api.post(base + '/' + d.id + '/' + action)
      notify(d.title + ' · ' + action + ' · ' + r.data.status)
      refresh((r) => r + 1)
    } catch (e) {
      notify(e.message)
    } finally {
      lock(false)
    }
  }
  return (
    <section className="page stack min-w-0">
      <div className="spread">
        <h1>Knowledge Base</h1>
        <button className="btn" onClick={() => refresh(revision + 1)}>
          Refresh
        </button>
      </div>
      {data && (
        <>
          <Totals
            values={{
              'Eligible public documents': data.totals.eligible,
              Indexed: data.totals.indexed,
              Pending: data.totals.waiting,
              Failed: data.totals.failed,
              Excluded: data.totals.restricted,
            }}
          />
          <small>Last successful index · {date(data.last)}</small>
        </>
      )}
      <div className="tools">
        <input
          placeholder="Search documents"
          value={q}
          onChange={(e) => {
            search(e.target.value)
            move(1)
          }}
        />
        <select
          value={status}
          aria-label="Index status"
          onChange={(e) => {
            filter(e.target.value)
            move(1)
          }}
        >
          <option value="">All statuses</option>
          {[
            'NOT_INDEXED',
            'QUEUED',
            'PROCESSING',
            'READY',
            'FAILED',
            'RESTRICTED',
            'OUTDATED',
          ].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      </div>
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
      {loading && <small>Updating…</small>}
      {data && (
        <>
          <div className="panel overflow-auto">
            <table className="w-full text-left text-sm [&_td]:p-2 [&_tr]:border-b [&_tr]:border-line">
              <thead>
                <tr>
                  {[
                    'Document',
                    'Version',
                    'Visibility',
                    'Security',
                    'Index',
                    'Chunks',
                    'Last indexed',
                    'Actions',
                  ].map((k) => (
                    <th className="p-2" key={k}>
                      {k}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.items.map((d) => (
                  <tr key={d.id}>
                    <td>
                      <details>
                        <summary className="cursor-pointer text-brand">
                          {d.title}
                        </summary>
                        {d.id} · {d.attempts} attempts ·{' '}
                        {d.error || 'No recorded errors'} · Cloud{' '}
                        {d.cloud ? 'approved' : 'off'}
                      </details>
                    </td>
                    <td>{d.version || '—'}</td>
                    <td>{d.visibility}</td>
                    <td>{d.security}</td>
                    <td>{d.excluded ? 'Excluded' : d.status}</td>
                    <td>{d.chunks}</td>
                    <td>{date(d.indexed)}</td>
                    <td>
                      <div className="actions">
                        {(d.excluded
                          ? ['restore']
                          : [
                              ...(d.status === 'RESTRICTED'
                                ? []
                                : [
                                    d.status === 'FAILED'
                                      ? 'retry'
                                      : d.status === 'READY'
                                        ? 'reindex'
                                        : 'index',
                                  ]),
                              'exclude',
                              ...(d.visibility === 'public_anonymous' &&
                              d.status === 'READY'
                                ? [d.cloud ? 'disable-cloud' : 'approve-cloud']
                                : []),
                            ]
                        ).map((x) => (
                          <button
                            key={x}
                            disabled={busy}
                            className="text-brand capitalize"
                            onClick={() => act(d, x)}
                          >
                            {x === 'restore'
                              ? 'Include in AI'
                              : x === 'exclude'
                                ? 'Exclude from AI'
                                : x.replace('-', ' ')}
                          </button>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!data.items.length && (
              <p className="py-4">No matching documents</p>
            )}
          </div>
          <div className="actions">
            <button
              className="btn"
              disabled={page === 1}
              onClick={() => move(page - 1)}
            >
              Previous
            </button>
            Page {page}
            <button
              className="btn"
              disabled={page * 20 >= data.count}
              onClick={() => move(page + 1)}
            >
              Next
            </button>
          </div>
        </>
      )}
    </section>
  )
}
