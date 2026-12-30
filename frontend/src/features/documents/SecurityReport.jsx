import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useResource } from '../../hooks/useResource'
import api from '../../services/api/axios'

const label = (value) =>
  value?.replaceAll('_', ' ').toLowerCase() || 'not scanned'
const percent = (value) =>
  value == null ? 'Unavailable' : (value * 100).toFixed(2) + '%'
const when = (value) =>
  value ? new Date(value).toLocaleString() : 'Not scanned'
function Status({ value }) {
  const ok = [
    'SAFE', 'NONE', 'OCR_COMPLETED', 'CLEARED',
    'CLEAN',
    'VALID',
    'MATCH',
    'safe',
    'completed',
    'ELIGIBLE',
    'CLEAR',
  ].includes(value)
  const alert = [
    'BLOCKED', 'REJECT_UPLOAD', 'QUARANTINE',
    'INFECTED',
    'INVALID',
    'suspicious',
    'RESTRICTED_SECURITY_REVIEW',
  ].includes(value)
  return (
    <span
      className={
        'inline-flex rounded px-2 py-1 text-xs font-semibold capitalize ' +
        (['NOT_APPLICABLE', 'UNAVAILABLE', 'NOT_RUN', 'OCR_NOT_REQUIRED'].includes(value)
          ? 'bg-slate-100 text-slate-700'
          : ['PROCESSING_PENDING','PENDING','SCANNING','PROCESSING'].includes(value)
            ? 'bg-blue-100 text-blue-900'
          : value === 'MISMATCH'
            ? 'bg-orange-100 text-orange-900'
            : ok
              ? 'bg-emerald-100 text-emerald-900'
              : alert
                ? 'bg-red-100 text-red-900'
                : 'bg-amber-50 text-amber-900')
      }
    >
      {matches[value] || label(value)}
    </span>
  )
}

const title = (value) => label(value).replace(/^./, (c) => c.toUpperCase())
const matches = {
  SAFE: 'SAFE',
  REVIEW: 'REVIEW',
  BLOCKED: 'BLOCKED',
  PROCESSING: 'PROCESSING',
  MATCH: 'Matched',
  MISMATCH: 'Mismatch',
  UNCERTAIN: 'Uncertain',
  UNAVAILABLE: 'Identification unavailable',
  NOT_APPLICABLE: 'Not required',
}
const colors = {
  MATCH: 'text-emerald-800 bg-emerald-50',
  MISMATCH: 'text-orange-900 bg-orange-100',
  UNCERTAIN: 'text-amber-900 bg-amber-100',
}
const reasons = {
  INSUFFICIENT_TEXT: 'Insufficient readable text.',
  LOW_QUALITY_OCR: 'Low image quality.',
  CONFLICTING_EVIDENCE: 'Conflicting document indicators.',
  CLOSE_PREDICTIONS: 'The leading model predictions are too close.',
  INSUFFICIENT_EVIDENCE: 'Insufficient classification confidence.',
  UNAVAILABLE: 'Document identification is temporarily unavailable.',
  REFRESH_REQUIRED: 'Re-identify this document to update the result.',
  ML_AND_STRUCTURE: 'Model prediction and document structure agree.',
  CERTIFICATE_STRUCTURE: 'Strong certificate structure detected.',
  ML: 'High model confidence.',
}
const article = (kind) => (/^[aeiou]/i.test(kind) ? 'an ' : 'a ') + label(kind)
function Identification({ v }) {
  const detected = v.final_detected_type
  const required = v.expected_type && v.expected_type !== 'ANY_TYPE'
  return (
    <>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        <dt>Expected document</dt>
        <dd>{required ? title(v.expected_type) : 'Any document'}</dd>
        <dt>Detected document</dt>
        <dd>{detected ? title(detected) : v.decision_source === 'UNAVAILABLE'
          ? 'Unavailable' : v.policy_version ? 'Uncertain' : 'Not evaluated'}</dd>
        <dt>Document match</dt>
        <dd>{required ? (
          <span className={'inline-flex rounded px-2 py-0.5 font-medium ' +
            (colors[v.match_status] || 'bg-slate-100 text-slate-700')}>
            {matches[v.match_status]}
          </span>
        ) : 'Not required'}</dd>
      </dl>
      {v.after_approval && <small>Identification updated after approval. The original review is unchanged.</small>}
      {required && detected && v.match_status === 'MISMATCH' && (
        <p>The uploaded document appears to be {article(detected)}. Please upload {article(v.expected_type)}.</p>
      )}
      {!detected && v.decision_source && <p>{reasons[v.decision_source] || 'Document identification is uncertain.'}</p>}
    </>
  )
}
function Evidence({ v }) {
  const groups = v.structural_evidence || []
  return (
    <div className="space-y-1">
      {v.diagnostics && (
        <p>OCR / {title(v.diagnostics.ocr_status || v.ocr || (v.diagnostics.ocr ? 'performed' : 'not required'))} / {v.diagnostics.words} extracted words</p>
      )}
      {groups.length > 0 && (
        <ul className="list-disc pl-5">
          {groups.map((key) => (
            <li key={key}>
              {title(key)}{' '}
              {v.section_names?.includes(key) ? 'section' : 'indicator'}{' '}
              detected
            </li>
          ))}
        </ul>
      )}
      {v.decision_source && (
        <p>
          Decision basis /{' '}
          {reasons[v.decision_source] || title(v.decision_source)}
        </p>
      )}
      {v.confidence != null && (
        <p>
          Original ML prediction / {title(v.ml_predicted_type || v.predicted_type)} (
          {percent(v.ml_confidence ?? v.confidence)})
        </p>
      )}
      {v.prediction_margin != null && (
        <p>
          Lead over second prediction / {(100 * v.prediction_margin).toFixed(2)}{' '}
          percentage points
        </p>
      )}
    </div>
  )
}
export function Validation({ value: v, security, decision }) {
  const passed = ['SAFE', 'CLEARED'].includes(security)
  return (
    <div className="space-y-2 text-sm">
      {v ? (
        <Identification v={v} />
      ) : (
        <small>Document identification has not run.</small>
      )}
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt>Security screening</dt>
        <dd className={passed ? 'text-emerald-800' : 'text-amber-900'}>
          {passed ? 'Passed' : title(security)}
        </dd>
        <dt>Organization review</dt>
        <dd>
          {decision === 'ACCEPTED' ? (
            <span className="rounded bg-green-500/15 px-2 py-1 font-semibold text-success">
              Accepted
            </span>
          ) : decision === 'REPLACEMENT_REQUIRED' ? (
            'Replacement requested'
          ) : (
            title(decision)
          )}
        </dd>
      </dl>
      {!passed && v && <p role="status">{v.action}</p>}
      {v?.duplicate && (
        <p>
          {v.duplicate === 'APPLICATION'
            ? 'This file is already attached to the ' +
              (v.duplicate_requirement || 'another') +
              ' requirement.'
            : 'This replacement is unchanged.'}
        </p>
      )}
      {v?.decision_source && (
        <details>
          <summary>Identification details</summary>
          <Evidence v={v} />
          {v.top_predictions?.map((x) => (
            <p key={x.type}>
              {title(x.type)} / {percent(x.score)}
            </p>
          ))}
          <small>Model estimates do not verify authenticity.</small>
        </details>
      )}
    </div>
  )
}

export function SecurityReport({ file, report: r = file.report }) {
  const [copy, setCopy] = useState('')
  if (!r) return <p>Sentinel checks have not run for this version.</p>
  const c = r.classification,
    s = r.sentinel
  const scores = s.chunks?.filter((x) => Number.isFinite(x.suspicious_probability)) || []
  const checks = [
    ['Format', r.validation, r.validation === 'INVALID' ? r.error : r.mime],
    [
      'Malware',
      r.malware.status,
      [r.malware.version, r.malware.signature, r.malware.detection]
        .filter(Boolean)
        .join(' / ') || 'Verification required',
    ],
    [
      'Text extraction',
      r.extraction,
      r.error ||
        (r.characters != null
          ? r.characters +
            ' characters · ' +
            r.words +
            ' words · ' +
            r.pages_processed +
            ' page(s)'
          : 'Readable text is required for screening'),
    ],
    [
      'OCR',
      r.ocr,
      r.ocr_confidence != null
        ? 'Mean line confidence ' + percent(r.ocr_confidence)
        : 'Image and scanned page recognition',
    ],
    ['Prompt injection', s.scan_status, s.screening_summary],
    ['Document type', c.match_status, 'Advisory content prediction'],
    ['Duplicates', r.duplicate, r.duplicate === 'NONE' ? 'No duplicate reported' : 'Identical file fingerprint found. Check that this is intentional.'],
  ]
  return (
    <section
      className="panel stack min-w-0 text-sm"
      aria-label="Sentinel security report"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2>Sentinel security report</h2>
        <Status value={r.security_status} />
      </div>
      <div className="break-words">
        <strong>{file.filename || file.name}</strong> / {file.id} / v
        {file.version}
        <p>
          {file.type || r.mime} /{' '}
          {(file.size / 1024).toFixed(1)} KB
        </p>
        {file.requested_visibility && (
          <p>Requested visibility / {label(file.requested_visibility)}</p>
        )}
        {file.visibility && (
          <p>Current access / {label(file.visibility)} &middot; Publication / {label(file.publication_status)}</p>
        )}
        <small>
          Uploaded {when(file.created)} / Processed in {r.duration_ms} ms
        </small>
      </div>
      <dl className="divide-y divide-line">
        {checks.map(([name, status, explanation]) => (
          <div key={name} className="py-2">
            <div className="spread">
              <dt className="font-medium">{name}</dt>
              <dd>
                <Status value={status} />
              </dd>
            </div>
            <dd className="break-words text-muted">{explanation}</dd>
          </div>
        ))}
      </dl>
      <div className="space-y-2">
        <h3 className="font-semibold">Document classification</h3>
        <Identification v={c} />
        <details>
          <summary>Identification details</summary>
          <Evidence v={{...c, ocr:r.ocr}} />
        {c.diagnostics && (
          <small>
            {c.diagnostics.pages} pages / {c.diagnostics.characters} characters
            / Vocabulary coverage{' '}
            {percent(c.diagnostics.vocabulary_coverage)}
          </small>
        )}
        {c.top_predictions?.map((x) => (
          <div key={x.type}>
            <div className="spread">
              <span className="capitalize">{label(x.type)}</span>
              <span>{percent(x.score)}</span>
            </div>
            <progress
              className="w-full accent-teal-600"
              aria-label={label(x.type)}
              value={x.score}
              max="1"
            />
          </div>
        ))}
        <small>
          Confidence estimates the category. Authenticity remains unverified.
        </small>
        </details>
      </div>
      <div>
        <h3 className="font-semibold">
          {s.model_version === 'sentinel_distilbert_v3_1'
            ? 'Sentinel V3.1 / DistilBERT'
            : 'Sentinel / ' + (s.model_version || 'Unknown version')}
        </h3>
        <p>{title(s.result || s.scan_status)}</p>
        {r.review === 'clear' && <p>Cleared by a security reviewer</p>}
        {s.chunk_count != null && (
          <p>{s.chunk_count} chunks scanned / {s.flagged_count} flagged / {s.duration_ms} ms</p>
        )}
        <p className="tabular-nums">Highest injection score / {s.suspicious_probability ?? 'Unavailable'}</p>
        {s.review_threshold != null && <p className="tabular-nums">Review threshold / {s.review_threshold}</p>}
        <small>The score is an estimate. It does not prove malicious intent or document authenticity.</small>
        {scores.length > 0 && (
          <details>
            <summary>Chunk scores</summary>
            <div className="max-h-52 overflow-auto tabular-nums">
              {scores.map((x) => (
                <p key={x.chunk_index}>
                  Page {x.page} / Chunk {x.chunk_index + 1} / {x.suspicious_probability}
                </p>
              ))}
            </div>
          </details>
        )}
      </div>
      <div>
        <h3 className="font-semibold">File integrity</h3>
        <p>
          SHA-256{' '}
          <code>
            {r.sha256.slice(0, 12)}...{r.sha256.slice(-8)}
          </code>{' '}
          <button
            type="button"
            className="underline"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(r.sha256)
                setCopy('Copied')
              } catch {
                setCopy('Clipboard unavailable')
              }
            }}
          >
            {copy || 'Copy fingerprint'}
          </button>
        </p>
        <small>
          Last scan {when(file.scanned || file.at || r.started)} / Policy{' '}
          {r.policy_version}
        </small>
      </div>
      <div className="bg-soft p-3 rounded">
        <strong>Recommended action</strong>
        <p>{r.security_status === 'SAFE'
          ? 'Security checks passed.'
          : r.security_status === 'BLOCKED'
            ? 'Document blocked.'
            : r.security_status === 'PROCESSING'
              ? 'Screening in progress.'
              : r.action}</p>
        {r.security_status === 'BLOCKED' && <p>{r.action}</p>}
        {r.warnings.map((w) => (
          <p key={w} className="capitalize">
            {label(w)}
          </p>
        ))}
      </div>
      {r.history?.map((entry, i) => (
        <details key={i}>
          <summary>Previous scan / {when(entry.screened_at || entry.started)} / {entry.sentinel.model_version}</summary>
          <SecurityReport file={{...file, scanned: entry.screened_at || entry.started}} report={entry} />
        </details>
      ))}
    </section>
  )
}

export function DocumentReport({
  path,
  version,
  editable,
  manager,
  save,
  busy,
}) {
  const lookup = version ? '?version=' + version : ''
  const state = useResource(path + '/security-report' + lookup)
  if (!state.data)
    return <p role="status">{state.error || 'Loading report...'}</p>
  const query = '?version=' + state.data.version_id
  const r = state.data.report
  const retry = () =>
    save(
      () => api.post(path + '/rescan' + query, null, { timeout: 300000 }),
      'Run security checks again? Drafts will stay unpublished.',
    )
  return (
    <div className="stack">
      <SecurityReport file={state.data} />
      {editable && (
        <div className="actions">
          <button disabled={busy} className="btn" onClick={retry}>
            Rescan version
          </button>
          {manager && r?.final_decision === 'MANUAL_SECURITY_REVIEW' &&
            r.sentinel.model_version === 'sentinel_distilbert_v3_1' && (
              <button className="btn" disabled={busy} onClick={() => save(
                () => api.post(path + '/rescan' + query + '&clear_review=' + encodeURIComponent(r.started), null, { timeout: 300000 }),
                'Clear this prompt injection flag after review? All checks will run again. Drafts stay unpublished.',
              )}>Clear after security review</button>
            )}
        </div>
      )}
    </div>
  )
}

function Distribution({ title, values }) {
  const max = Math.max(1, ...Object.values(values))
  return (
    <div className="space-y-1">
      <h3 className="font-semibold">{title}</h3>
      {!Object.keys(values).length && <small>No observations</small>}
      {Object.entries(values).map(([k, n]) => (
        <div
          key={k}
          className="grid grid-cols-[1fr_30%_2rem] items-center gap-2 text-xs"
        >
          <span className="capitalize">{label(k)}</span>
          <progress
            aria-label={k}
            value={n}
            max={max}
            className="accent-teal-600 w-full"
          />
          <span>{n}</span>
        </div>
      ))}
    </div>
  )
}

export function SecurityOverview({ org }) {
  const [filter, set] = useState({
    page: 1,
    q: '',
    source: '',
    status: '',
    match: '',
    incidents: false,
  })
  const [active, open] = useState(null)
  const [revision, refresh] = useState(0)
  const [busy, wait] = useState(false)
  const [error, fail] = useState('')
  const base = '/api/organizations/' + org.organization_id
  const {
    data,
    error: loadError,
    loading,
  } = useResource(
    base + '/security/overview?' + new URLSearchParams(filter),
    revision,
    220,
  )
  const change = (key, v) => {
    open(null)
    set({ ...filter, page: 1, [key]: v })
  }
  const file = data?.items[active]
  const admin = org.permissions.includes('submissions.security')
  async function retry() {
    if (
      busy ||
      !confirm('Rescan this version? Drafts will stay unpublished.')
    )
      return
    wait(true)
    fail('')
    try {
      await api.post(
        base + '/documents/' + file.id + '/rescan?version=' + file.version_id,
        null,
        { timeout: 300000 },
      )
      open(null)
      refresh((v) => v + 1)
    } catch (e) {
      fail(e.message)
    } finally {
      wait(false)
    }
  }
  return (
    <div className="stack min-w-0">
      {data && (
        <>
          <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {Object.entries(data.metrics).map(([k, v]) => (
              <div className="rounded bg-soft p-2" key={k}>
                <dt className="text-xs capitalize">{label(k)}</dt>
                <dd className="font-semibold">{v ?? '--'}</dd>
              </div>
            ))}
          </dl>
          <div className="grid gap-5 md:grid-cols-2">
            {Object.entries(data.charts).map(([k, v]) => (
              <Distribution
                key={k}
                title={
                  {
                    decisions: 'Decisions',
                    types: 'Detected types',
                    activity: 'Recent screening days',
                    mismatches: 'Mismatches by detected type',
                  }[k]
                }
                values={v}
              />
            ))}
          </div>
        </>
      )}
      <div className="actions">
        <input
          className="control"
          placeholder="Filename or ID"
          aria-label="Search scans"
          value={filter.q}
          onChange={(e) => change('q', e.target.value)}
        />
        {Object.entries({
          source: ['member', 'external', 'submission'],
          match: [
            'MATCH',
            'MISMATCH',
            'UNCERTAIN',
            'NOT_APPLICABLE',
            'UNAVAILABLE',
          ],
          status: [
            'ELIGIBLE',
            'QUARANTINE',
            'SCAN_FAILED',
            'PROCESSING_PENDING',
            'RESTRICTED_SECURITY_REVIEW',
            'MANUAL_SECURITY_REVIEW',
            'BUSINESS_REVIEW',
            'CLASSIFICATION_REVIEW',
            'DUPLICATE_WARNING',
            'REJECT_UPLOAD',
          ],
        }).map(([k, list]) => (
          <select
            className="control"
            key={k}
            aria-label={k}
            value={filter[k]}
            onChange={(e) => change(k, e.target.value)}
          >
            <option value="">All {k} values</option>
            {list.map((v) => (
              <option key={v} value={v}>
                {label(v)}
              </option>
            ))}
          </select>
        ))}
        <label>
          <input
            type="checkbox"
            checked={filter.incidents}
            onChange={(e) => change('incidents', e.target.checked)}
          />{' '}
          Incidents only
        </label>
        {admin && (
          <Link className="btn" to="/organization/incoming/security">
            Pending security review
          </Link>
        )}
      </div>
      {(error || loadError) && <p role="alert">{error || loadError}</p>}
      {loading && <p role="status">Loading scans...</p>}
      {data && (
        <>
          <div className="overflow-x-auto">
            <table className="text-left text-sm w-full">
              <thead>
                <tr>
                  {[
                    'Document / ID',
                    'Source',
                    'Type',
                    'Decision',
                    'Match',
                    'Scanned',
                    'Actions',
                  ].map((h) => (
                    <th key={h} className="p-2">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.items.map((x, i) => (
                  <tr
                    key={x.source + x.version_id}
                    className="border-t border-line"
                  >
                    <td className="p-2 break-all">
                      {x.name}
                      <br />
                      {x.id} / v{x.version}
                    </td>
                    <td>{x.source}</td>
                    <td>{label(x.category)}</td>
                    <td>
                      <Status value={x.decision} />
                    </td>
                    <td>{label(x.match)}</td>
                    <td>{when(x.at)}</td>
                    <td>
                      <button
                        className="btn"
                        aria-expanded={active === i}
                        onClick={() => open(active === i ? null : i)}
                      >
                        Report
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!data.items.length && <p>No matching documents.</p>}
          <div className="actions">
            <button
              className="btn"
              disabled={filter.page === 1}
              onClick={() => change('page', filter.page - 1)}
            >
              Previous
            </button>{' '}
            Page {filter.page}{' '}
            <button
              className="btn"
              disabled={!data.more}
              onClick={() => change('page', filter.page + 1)}
            >
              Next
            </button>
          </div>
          {file && (
            <>
              <SecurityReport file={file} />
              <div className="actions">
                {file.submission ? (
                  <Link
                    className="btn"
                    to={
                      '/organization/incoming/' +
                      file.submission +
                      '?org=' +
                      org.organization_id
                    }
                  >
                    Review, request replacement or view history
                  </Link>
                ) : (
                  <>
                    <button
                      className="btn"
                      onClick={() => change('q', file.id)}
                    >
                      Version history
                    </button>
                    {org.permissions.includes('documents.update') && (
                      <button className="btn" disabled={busy} onClick={retry}>
                        Rescan version
                      </button>
                    )}
                  </>
                )}
              </div>
            </>
          )}
        </>
      )}
    </div>
  )
}
