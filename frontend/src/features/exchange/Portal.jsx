import {Assistant} from '../ai/Assistant'
import { categoriesByType } from './documentTypes'
import { Validation, SecurityReport } from '../documents/SecurityReport'
import { useState, useEffect, useRef } from 'react'
import { Link, useParams, useNavigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'
import { useResource } from '../../hooks/useResource'
import { FilePreview } from '../documents/FilePreview'
import api from '../../services/api/axios'
import {
  base,
  orgPath,
  Preview,
  Loading,
  useTask,
  Badge,
  date,
  words,
  iso,
  Pager,
} from './Shared'

export function Apply() {
  const { id } = useParams(),
    { isAuthenticated } = useAuth(),
    loc = useLocation(),
    nav = useNavigate(),
    t = useTask()
  const [data, set] = useState(),
    url = base + '/apply/' + id
  useEffect(() => {
    let alive = true
    const token = new URLSearchParams(loc.hash.slice(1)).get('invite')
    const timer = setTimeout(
      () =>
        t.run(
          async () => {
            const res = isAuthenticated
              ? await api.post(url, { token })
              : await api.get(url)
            if (alive) set(res.data)
          },
          '',
          false,
        ),
      0,
    )
    return () => {
      alive = false
      clearTimeout(timer)
    }
  }, [url, isAuthenticated, loc.hash])
  return (
    <section className="page stack">
      <h1>Document request</h1>
      {t.notice}
      {data && <Preview r={data} />}
      {!isAuthenticated ? (
        <Link className="btn primary" to="/login" state={{ from: loc }}>
          Sign in to apply
        </Link>
      ) : data?.application ? (
        <Link className="btn" to={'/my-submissions/' + data.application}>
          Open application
        </Link>
      ) : (
        data?.status === 'OPEN' && (
          <button
            type="button"
            disabled={t.busy}
            className="btn primary"
            onClick={() =>
              t.run(async () =>
                nav(
                  '/my-submissions/' + (await api.post(url + '/start')).data.id,
                ),
              )
            }
          >
            Start Application
          </button>
        )
      )}
    </section>
  )
}

function Picker({ upload, d, old, busy }) {
  const [over, hover] = useState(false)
  return (
    <label
      className={
        'block border border-dashed rounded-md p-4 ' +
        (over ? 'border-brand bg-soft' : 'border-line')
      }
      onDragOver={(e) => {
        e.preventDefault()
        hover(true)
      }}
      onDragLeave={() => hover(false)}
      onDrop={(e) => {
        e.preventDefault()
        hover(false)
        if (!busy) upload(e.dataTransfer.files[0], old)
      }}
    >
      {old ? 'Replace ' + old.filename : 'Upload ' + d.name} · Drop a file or
      browse
      <input
        className="block mt-2 max-w-full"
        type="file"
        disabled={busy}
        accept={d.formats.map((x) => '.' + x).join(',')}
        onChange={(e) => {
          upload(e.target.files[0], old)
          e.target.value = ''
        }}
      />
    </label>
  )
}
const cleared = (d) => ['SAFE', 'CLEARED'].includes(d.security)
function SecurePreview({ url, d }) {
  const image = d.type.startsWith('image/') && d.type !== 'image/tiff'
  const path = url + '/files/' + d.id
  const text = useResource(image ? null : path + '?text_only=true')
  return (
    <div className="stack">
      <Loading resource={text} />
      {text.data && (
        <pre className="whitespace-pre-wrap break-words max-h-96 overflow-auto bg-soft p-4">
          {text.data.text}
        </pre>
      )}
      <FilePreview
        path={path}
        name={d.filename}
        type={image ? d.type : undefined}
      />
    </div>
  )
}
function Attachment({
  d,
  url,
  actions = [],
  history,
  act,
  children,
  securityReview,
  feedbackStatus,
  due,
}) {
  const [category, choose] = useState('')
  const [replacing, replace] = useState(false)
  const entries = history.filter(
    (e) => e.file === d.id && (e.feedback || e.confirmed_type),
  )
  const allowed = (x) => actions.includes(x)
  const [open, toggle] = useState(false),
    [feedback, write] = useState('')
  return (
    <div
      className={
        'stack border-l-2 pl-4 ' +
        (d.decision === 'REPLACEMENT_REQUIRED'
          ? 'border-amber-500'
          : 'border-line')
      }
    >
      <div className="spread">
        <strong>
          {d.filename} · v{d.version}
        </strong>
        <small>
          {(d.size / 1024).toFixed(1)} KB · {date(d.created)}
        </small>
      </div>
      {!d.current && <small>Previous version</small>}
      <Validation
        value={d.validation}
        security={d.security}
        decision={d.decision}
      />
      {d.report && (
        <details>
          <summary>Sentinel security report</summary>
          <SecurityReport file={d} />
        </details>
      )}
      {entries.map((e) => (
        <div key={e.id}>
          <small>
            {e.reviewer} · {date(e.at)} · v{d.version}
          </small>
          {e.confirmed_type && (
            <p>Reviewer confirmed {categoriesByType[e.confirmed_type]}</p>
          )}
          {e.feedback && <p>{e.feedback}</p>}
        </div>
      ))}
      {!entries.length && d.feedback && <p>{d.feedback}</p>}
      {d.current && d.decision === 'REPLACEMENT_REQUIRED' && (
        <p>Awaiting applicant replacement.</p>
      )}
      {d.current && d.locked && d.version > 1 && d.decision === 'PENDING' && (
        <p>New version received.</p>
      )}
      {securityReview && d.current && d.security === 'REVIEW' && (
        <Link className="link" to="/organization/incoming/security">
          Open security review
        </Link>
      )}
      {cleared(d) ? (
        <>
          <button
            type="button"
            className="btn justify-self-start"
            onClick={() => toggle(!open)}
          >
            {open ? 'Hide file' : 'Preview / download'}
          </button>
          {open && <SecurePreview url={url} d={d} />}
        </>
      ) : d.validation ? null : (
        <p>
          {d.security === 'REVIEW'
            ? 'Awaiting security review. Refresh to check clearance.'
            : 'Unable to use this file. Replace it with a readable, safe document.'}
        </p>
      )}
      {allowed('confirm_type') && (
        <div className="actions">
          <select
            className="control"
            aria-label="Actual document type"
            value={category}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="">Select actual type</option>
            {Object.entries(categoriesByType)
              .filter(([k]) => k !== 'ANY_TYPE')
              .map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
          </select>
          <button
            type="button"
            className="btn"
            disabled={!category}
            onClick={() =>
              act('confirm_type', { file: d.id, confirmed_type: category })
            }
          >
            Confirm type
          </button>
        </div>
      )}
      {allowed('feedback') && (
        <>
          <label className="field">
            Document feedback
            <textarea
              value={feedback}
              maxLength={4000}
              onChange={(e) => write(e.target.value)}
            />
          </label>
          {feedback && !feedback.trim() && (
            <small role="alert">Enter document feedback.</small>
          )}
          <div className="actions">
            {allowed('accept') && (
              <button
                type="button"
                className="btn"
                onClick={() => act('accept', { file: d.id })}
              >
                {feedbackStatus?.pending === 'accept'
                  ? 'Accepting...'
                  : 'Accept document'}
              </button>
            )}
            {allowed('reopen') && (
              <button
                type="button"
                className="btn"
                onClick={() => act('reopen', { file: d.id })}
              >
                Reopen review
              </button>
            )}
            {allowed('replace') && (
              <button
                type="button"
                className="btn"
                onClick={() => replace(true)}
              >
                Request replacement
              </button>
            )}
            <button
              type="button"
              className="btn"
              disabled={!feedback.trim()}
              onClick={() =>
                act('feedback', { file: d.id, feedback }, () => write(''))
              }
            >
              {feedbackStatus?.pending === 'feedback'
                ? 'Saving...'
                : 'Add feedback'}
            </button>
          </div>
          {replacing && (
            <dialog
              ref={(el) => {
                if (el && !el.open) el.showModal()
              }}
              onCancel={() => replace(false)}
              className="panel stack m-auto max-w-md"
            >
              <h3>Request a replacement for {d.filename}?</h3>
              <p>
                The applicant will receive this reason and can replace this file
                only.
              </p>
              {due && <p>Correction deadline {date(due)}</p>}
              <label className="field">
                Replacement reason
                <textarea
                  maxLength={4000}
                  value={feedback}
                  onChange={(e) => write(e.target.value)}
                />
              </label>
              {feedback.trim().length < 5 && (
                <small>Explain the reason in at least five characters.</small>
              )}
              {feedbackStatus?.error && (
                <p role="alert">{feedbackStatus.error}</p>
              )}
              <div className="actions">
                <button
                  type="button"
                  className="btn"
                  onClick={() => replace(false)}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  className="btn primary"
                  disabled={feedback.trim().length < 5}
                  onClick={() =>
                    act(
                      'replace',
                      { file: d.id, feedback, due: iso(due) },
                      () => replace(false),
                    )
                  }
                >
                  {feedbackStatus?.pending === 'replace'
                    ? 'Requesting...'
                    : 'Confirm replacement'}
                </button>
              </div>
            </dialog>
          )}
        </>
      )}
      {feedbackStatus?.message && (
        <p role="status" className="text-success">
          {feedbackStatus.message}
        </p>
      )}
      {feedbackStatus?.error && !replacing && (
        <p role="alert">{feedbackStatus.error}</p>
      )}
      {children}
    </div>
  )
}

export function Application({ staff = false }) {
  const { id } = useParams()
  const { activeOrganization: org } = useOrganization()
  return (
    <Submission
      key={(staff ? org.organization_id : 'mine') + '-' + id}
      staff={staff}
    />
  )
}

function Submission({ staff }) {
  const { id } = useParams(),
    { activeOrganization: org } = useOrganization(),
    nav = useNavigate(),
    t = useTask()
  const url = (staff ? orgPath(org) + '/incoming/' : base + '/mine/') + id
  const [operation, report] = useState(null)
  const resource = useResource(url, t.rev, 0, true),
    s = resource.data
  const [rejectError, markReject] = useState(false)
  const [profile, set] = useState({}),
    [review, show] = useState(false),
    [confirmed, confirmAccuracy] = useState(false),
    [success, complete] = useState(false)
  const uploadController = useRef(null)
  useEffect(() => () => uploadController.current?.abort(), [])

  const [pending, stage] = useState(null),
    [notes, note] = useState(''),
    [feedback, write] = useState(''),
    [due, deadline] = useState(''),
    [reviewer, assign] = useState('')
  if (!s)
    return (
      <section className="page">
        <Loading resource={resource} />
      </section>
    )
  const r = s.spec,
    correction = s.status === 'CORRECTION_REQUESTED',
    draft = s.status === 'DRAFT',
    editing =
      !staff &&
      (draft || correction) &&
      (r.status === 'OPEN' ||
        (r.status === 'EXPIRED' &&
          correction &&
          s.due &&
          +new Date(s.due) > Date.now())),
    reviewing = staff && s.review.reviewing
  const files = (i) => s.files.filter((d) => d.requirement === i && d.current)
  const needed = r.requirements.filter((d) => d.required).length
  const ready = (d) => cleared(d) && d.decision !== 'REPLACEMENT_REQUIRED'
  const count = r.requirements.filter(
    (d, i) => d.required && files(i).length && files(i).every(ready),
  ).length
  const valid = s.eligibility?.eligible
  const values = { message: s.message, phone: s.phone, ...profile }
  const phoneError = !/^[0-9+() .-]*$/.test(values.phone)
  function act(x, extra = {}, onSuccess) {
    if (x === 'reject' && feedback.trim().length < 5) {
      markReject(true)
      document.getElementById('rejection')?.focus()
      return
    }
    if (x === 'save' && phoneError) {
      document.getElementById('contact-number')?.focus()
      return
    }
    if (
      ['withdraw', 'reject', 'approve', 'corrections'].includes(x) &&
      !confirm('Confirm ' + x + ' for ' + s.code + '?')
    )
      return
    const message =
      {
        feedback: 'Feedback added successfully.',
        accept: 'Document accepted successfully.',
        replace: 'Replacement requested.',
        reopen: 'Document review reopened.',
        confirm_type: 'Document type confirmed.',
        approve: 'Submission approved successfully.',
        reject: 'Submission rejected.',
        start: 'Review started.',
        assign: 'Reviewer assigned.',
      }[x] || 'Changes saved.'
    t.run(
      async () => {
        report({ file: extra.file, pending: x })
        try {
          const data = staff
            ? {
                ...(['reject', 'approve', 'corrections'].includes(x)
                  ? { notes, feedback }
                  : {}),
                ...extra,
              }
            : { ...values, confirm: confirmed }
          const result = await api.post(url + '/' + x, {
            version: s.version,
            ...data,
          })
          if (staff) resource.replace(result.data)
          if (['submit', 'resubmit'].includes(x)) {
            resource.replace({
              ...s,
              ...result.data,
              eligibility: {
                eligible: false,
                message: 'Application submitted successfully.',
              },
            })
            complete(true)
          }
          onSuccess?.()
          report({ file: extra.file, message })
        } catch (err) {
          report({ file: extra.file, error: err.message })
          throw err
        }
      },
      extra.file ? '' : message,
      !staff,
    )
  }
  function upload(file, i, d, old) {
    if (!file || t.busy) return
    t.run(async () => {
      if (!file.size) throw Error('This file is empty.')
      if (file.size > d.mb * 1048576)
        throw Error(
          'File exceeds the ' + d.mb + ' MB limit for ' + d.name + '.',
        )
      if (!d.formats.includes(file.name.split('.').pop().toLowerCase()))
        throw Error(
          'Accepted formats for ' +
            d.name +
            ' are ' +
            d.formats.join(', ').toUpperCase() +
            '.',
        )
      const progress = crypto.randomUUID(),
        form = new FormData()
      for (const [k, v] of Object.entries({
        file,
        progress,
        requirement: i,
        version: s.version,
      }))
        form.append(k, v)
      if (old) form.append('replace', old.id)
      const controller = new AbortController()
      uploadController.current = controller
      const { signal } = controller
      const update = (label) => {
        if (!signal.aborted) stage({ i, label: file.name + ' · ' + label })
      }
      update('Uploading')
      let polling = false
      const timer = setInterval(async () => {
        if (polling) return
        polling = true
        try {
          const res = await api.get('/api/uploads/' + progress, { signal })
          if (res.data.stage)
            update(
              res.data.stage === 'Scanning'
                ? 'Security screening'
                : 'Processing · ' + res.data.stage,
            )
        } catch {
          /* upload reports errors */
        } finally {
          polling = false
        }
      }, 1300)
      signal.addEventListener('abort', () => clearInterval(timer), { once: true })
      try {
        await api.post(url + '/upload', form, {
          signal,
          timeout: 240000,
          headers: { 'Content-Type': 'multipart/form-data' },
          onUploadProgress: (e) =>
            update(
              e.loaded === e.total
                ? 'Processing'
                : Math.round(e.progress * 100) + '% uploaded',
            ),
        })
      } finally {
        controller.abort()
        uploadController.current = null
        stage(null)
      }
    }, 'File processed. Check its Sentinel status below.')
  }
  if (success && s.status !== 'DRAFT' && !correction)
    return (
      <section className="page stack">
        <h1>Application submitted successfully.</h1>
        <article className="panel stack">
          <strong>
            {s.code} · {r.title}
          </strong>
          <p>
            {s.organization} · {date(s.submitted)}
          </p>
          <Badge value={s.status} />
          <button
            type="button"
            className="btn primary"
            onClick={() => {
              complete(false)
              show(false)
            }}
          >
            View Submission
          </button>
        </article>
      </section>
    )
  return (
    <section className="page stack break-words">
      <Link
        className="link"
        to={staff ? '/organization/incoming' : '/my-submissions'}
      >
        ← {staff ? 'Incoming Submissions' : 'My Submissions'}
      </Link>
      <div className="spread">
        <h1>{review ? 'Review Application' : s.code + ' · ' + s.request}</h1>
        <Badge value={s.status} />
      </div>
      <small>
        Submitted {date(s.submitted)} · Revision {s.revision}{' '}
        {staff && ' · Reviewer ' + (s.reviewer || 'unassigned')}
      </small>
      {t.notice}
      {operation?.pending && <p role="status">Saving changes...</p>}
      {resource.error && <p role="alert">{resource.error}</p>}
      {(resource.error ||
        t.error ||
        (!staff &&
          s.files.some((d) => d.current && d.security === 'REVIEW'))) && (
        <button
          type="button"
          className="btn"
          disabled={t.busy || resource.loading}
          onClick={t.refresh}
        >
          Refresh status
        </button>
      )}
      {!staff && <details className="min-w-0"><summary className="text-brand cursor-pointer">Application assistant</summary><Assistant scope="personal" org={r.org} application={s.id}/></details>}
      {resource.loading && <p role="status">Updating application...</p>}
      {!staff && !editing && s.eligibility?.message && (
        <p>{s.eligibility.message}</p>
      )}
      <Preview r={r} short />
      {editing && (
        <small>
          Uploads are private. Authorized security staff can inspect flagged
          files before submission.
        </small>
      )}
      {!staff && (draft || correction) && !editing && (
        <p role="status">
          This request is currently outside its submission window.
        </p>
      )}
      {correction && (
        <div className="panel stack border-amber-500">
          <h2>Corrections requested</h2>
          <p>
            {
              s.history
                .filter((e) => ['corrections', 'replace'].includes(e.action))
                .at(-1)?.feedback
            }
          </p>
          <p>
            Due {date(s.due || r.deadline)} ·{' '}
            {r.attempts ? r.attempts - s.revision : 'Unlimited'} attempts
            remaining
          </p>
        </div>
      )}
      <fieldset disabled={t.busy || resource.loading} className="stack min-w-0">
        <div className="panel stack">
          <h2>Applicant information</h2>
          <p>
            {s.name} · {s.user} · {s.email}
          </p>
          {editing && draft && !review ? (
            <>
              <label className="field">
                Contact number (optional)
                <input
                  id="contact-number"
                  type="tel"
                  aria-invalid={phoneError}
                  maxLength={32}
                  value={values.phone}
                  onChange={(e) => set({ ...profile, phone: e.target.value })}
                />
                {phoneError && (
                  <small role="alert">
                    Use numbers, spaces and phone punctuation only.
                  </small>
                )}
              </label>
              <label className="field">
                Message (optional)
                <textarea
                  maxLength={4000}
                  value={values.message}
                  onChange={(e) => set({ ...profile, message: e.target.value })}
                />
              </label>
            </>
          ) : (
            <p>
              {values.phone} {values.message}
            </p>
          )}
        </div>
        {staff &&
          ['SUBMITTED', 'RESUBMITTED', 'UNDER_REVIEW'].includes(s.status) && (
            <div className="actions">
              {s.reviewers && (
                <>
                  <select
                    className="control"
                    aria-label="Reviewer"
                    value={reviewer}
                    onChange={(e) => assign(e.target.value)}
                  >
                    <option value="">Select reviewer</option>
                    {s.reviewers.map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.name} · {x.id}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="btn"
                    disabled={!reviewer}
                    onClick={() => act('assign', { reviewer })}
                  >
                    Assign reviewer
                  </button>
                </>
              )}
              {s.review.can_start && (
                <button
                  type="button"
                  className="btn primary"
                  onClick={() => act('start')}
                >
                  Start review
                </button>
              )}
            </div>
          )}
        {!staff && (
          <div>
            <strong>
              {count} of {needed} required documents completed ·{' '}
              {Math.round((count / needed) * 100)}%
            </strong>
            <progress
              className="w-full accent-teal-600"
              max={needed}
              value={count}
            />
          </div>
        )}
        {r.requirements.map((d, i) => {
          const pick = (file, old) => upload(file, i, d, old)
          return (
            <article className="panel stack min-w-0" key={i}>
              <div className="spread">
                <h2>{d.name}</h2>
                <Badge value={d.required ? 'Required' : 'Optional'} />
              </div>
              <p>
                {d.description} {d.instructions}
              </p>
              <small>
                {d.formats.join(', ').toUpperCase()} · {d.mb} MB per file · Up
                to {d.files}
              </small>
              {!files(i).length && <p>Not uploaded</p>}
              {s.files
                .filter((x) => x.requirement === i)
                .map((x) => (
                  <Attachment
                    key={x.id}
                    d={x}
                    url={url}
                    actions={s.review?.actions[x.id]}
                    securityReview={s.review?.security}
                    history={s.history}
                    due={due}
                    feedbackStatus={operation?.file === x.id ? operation : null}
                    act={act}
                  >
                    {x.refresh_type &&
                      (staff && s.status === 'APPROVED' || !['APPROVED', 'REJECTED', 'WITHDRAWN'].includes(s.status)) && (
                        <button
                          type="button"
                          className="btn"
                          disabled={t.busy}
                          onClick={() =>
                            t.run(
                              () =>
                                api.post(
                                  url + '/files/' + x.id + '/reclassify',
                                  null,
                                  { timeout: 300000 },
                                ),
                              'Document matching refreshed.',
                            )
                          }
                        >
                          Re-identify document
                        </button>
                      )}
                    {staff &&
                      s.reviewers &&
                      x.current &&
                      x.locked &&
                      (!x.report || x.report.sentinel?.model_version !== 'sentinel_distilbert_v3_1' ||
                        ['PENDING', 'FAILED'].includes(
                          x.report.processing_status,
                        )) &&
                      ['SUBMITTED', 'RESUBMITTED', 'UNDER_REVIEW'].includes(
                        s.status,
                      ) && (
                        <button
                          type="button"
                          className="btn"
                          disabled={t.busy}
                          onClick={() =>
                            t.run(
                              () =>
                                api.post(
                                  url + '/files/' + x.id + '/rescan',
                                  null,
                                  { timeout: 300000 },
                                ),
                              'Verification finished.',
                            )
                          }
                        >
                          Rescan submitted file
                        </button>
                      )}
                    {editing &&
                      !review &&
                      x.current &&
                      (!x.locked || x.decision === 'REPLACEMENT_REQUIRED') && (
                        <>
                          <Picker upload={pick} d={d} old={x} busy={t.busy} />
                          {!x.locked &&
                            (x.security === 'FAILED' || !x.validation) && (
                              <button
                                type="button"
                                disabled={t.busy}
                                className="btn"
                                onClick={() =>
                                  t.run(
                                    () =>
                                      api.post(
                                        url + '/files/' + x.id + '/rescan',
                                        null,
                                        { timeout: 300000 },
                                      ),
                                    'Verification finished.',
                                  )
                                }
                              >
                                Retry scan
                              </button>
                            )}
                          {!x.locked && (
                            <button
                              type="button"
                              className="btn justify-self-start"
                              onClick={() =>
                                confirm('Remove this file?') &&
                                t.run(
                                  () =>
                                    api.delete(
                                      url +
                                        '/files/' +
                                        x.id +
                                        '?version=' +
                                        s.version,
                                    ),
                                  'File removed.',
                                )
                              }
                            >
                              Remove
                            </button>
                          )}
                        </>
                      )}
                  </Attachment>
                ))}
              {editing && draft && !review && files(i).length < d.files && (
                <Picker upload={pick} d={d} busy={t.busy} />
              )}
              {pending?.i === i && <p role="status">{pending.label}</p>}
            </article>
          )
        })}
        {editing && !review && (
          <div className="actions">
            <button type="button" className="btn" onClick={() => act('save')}>
              Save Draft
            </button>
            <button
              type="button"
              className="btn"
              onClick={() =>
                t.run(async () => {
                  await api.post(url + '/save', {
                    version: s.version,
                    ...values,
                  })
                  nav('/my-submissions')
                })
              }
            >
              Continue Later
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={!valid || phoneError}
              onClick={() => {
                show(true)
                window.scrollTo(0, 0)
              }}
            >
              Review Application
            </button>
            <small>{s.eligibility.message}</small>
          </div>
        )}
        {editing && review && (
          <div className="panel stack">
            <p>
              Your files are private. Authorized security staff may inspect
              flagged uploads. Submitted versions are retained for review by{' '}
              {r.organization}.
            </p>
            <label className="check">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(e) => confirmAccuracy(e.target.checked)}
              />
              I confirm that the submitted information and documents are
              accurate to the best of my knowledge.
            </label>
            <div className="actions">
              <button
                type="button"
                className="btn"
                onClick={() => {
                  show(false)
                  confirmAccuracy(false)
                }}
              >
                Back
              </button>
              <button
                type="button"
                className="btn primary"
                disabled={!confirmed || !valid}
                onClick={() => act(correction ? 'resubmit' : 'submit')}
              >
                {s.eligibility.manual
                  ? 'Submit for manual review'
                  : correction
                    ? 'Resubmit Documents'
                    : 'Submit application'}
              </button>
            </div>
          </div>
        )}
        {!staff &&
          r.withdrawal &&
          [
            'SUBMITTED',
            'UNDER_REVIEW',
            'CORRECTION_REQUESTED',
            'RESUBMITTED',
          ].includes(s.status) && (
            <button
              type="button"
              className="btn"
              onClick={() => act('withdraw')}
            >
              Withdraw application
            </button>
          )}
        {staff && (
          <div className="panel stack">
            <h2>Document review progress</h2>
            <p>
              Required documents {s.review.required} · Accepted documents{' '}
              {s.review.accepted} · Pending review {s.review.pending} ·
              Replacement required {s.review.replacements}
            </p>
            {s.review.approval_reason &&
              ['UNDER_REVIEW', 'SUBMITTED', 'RESUBMITTED'].includes(
                s.status,
              ) && <p>{s.review.approval_reason}</p>}
          </div>
        )}
        {reviewing && (
          <div className="panel stack">
            <h2>Final decision</h2>
            <label className="field">
              Internal notes (private)
              <textarea
                value={notes}
                maxLength={4000}
                onChange={(e) => note(e.target.value)}
              />
            </label>
            <label className="field">
              Applicant feedback or rejection reason
              <textarea
                maxLength={4000}
                value={feedback}
                id="rejection"
                aria-invalid={rejectError}
                onChange={(e) => {
                  write(e.target.value)
                  markReject(false)
                }}
              />
              {rejectError && (
                <small role="alert">
                  Explain the rejection in at least five characters.
                </small>
              )}
            </label>
            {r.resubmit && (
              <label className="field">
                Correction deadline (optional)
                <input
                  type="datetime-local"
                  value={due}
                  onChange={(e) => deadline(e.target.value)}
                />
              </label>
            )}
            <div className="actions">
              <button
                type="button"
                className="btn primary"
                disabled={!s.review.can_approve}
                onClick={() => act('approve')}
              >
                {operation?.pending === 'approve'
                  ? 'Approving...'
                  : 'Approve Submission'}
              </button>
              {s.review.replacements > 0 && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => act('corrections', { due: iso(due) })}
                >
                  Send pending corrections
                </button>
              )}
              <button
                type="button"
                className="btn"
                onClick={() => act('reject')}
              >
                Reject Submission
              </button>
            </div>
          </div>
        )}
        {t.error && <p role="alert">{t.error}</p>}
      </fieldset>
      <article className="panel stack">
        <h2>Application history</h2>
        <ol className="border-l border-line pl-4 space-y-4">
          {s.history.map((e, i) => (
            <li key={i}>
              <strong className="capitalize">{words(e.action)}</strong>{' '}
              <small>
                {date(e.at)} {e.actor}{' '}
                {s.files.find((x) => x.id === e.file)?.filename}
              </small>
              <p>{e.feedback}</p>
              {e.notes && <small>Internal · {e.notes}</small>}
            </li>
          ))}
        </ol>
      </article>
    </section>
  )
}

export function Security() {
  const { activeOrganization: org } = useOrganization(),
    t = useTask(),
    [page, set] = useState(1),
    [id, select] = useState(null)
  const path = orgPath(org) + '/security',
    r = useResource(path + '?page=' + page, t.rev),
    inspection = useResource(id ? path + '/' + id : null)
  return (
    <section className="page stack">
      <h1>Pending security review</h1>
      <p>
        Review extracted text only. Clearance allows submission and does not
        approve the application.
      </p>
      {t.notice}
      <Loading resource={r} />
      {r.data?.items.map((d) => (
        <article className="panel stack" key={d.id}>
          <h2>{d.filename}</h2>
          <details>
            <summary>Sentinel security report</summary>
            <SecurityReport file={d} />
          </details>
          <small>
            {d.model} · {d.risk}
          </small>
          <button type="button" className="btn" onClick={() => select(d.id)}>
            Inspect text
          </button>
          {id === d.id && (
            <>
              <Loading resource={inspection} />
              {inspection.data && (
                <>
                  <pre className="whitespace-pre-wrap break-words max-h-96 overflow-auto">
                    {inspection.data.text}
                  </pre>
                  <div className="actions">
                    {['clear', 'block'].map((x) => (
                      <button
                        type="button"
                        className="btn capitalize"
                        key={x}
                        disabled={t.busy}
                        onClick={() =>
                          confirm(x + ' this file?') &&
                          t.run(
                            () => api.post(path + '/' + id + '/' + x),
                            'Decision recorded.',
                          )
                        }
                      >
                        {x}
                      </button>
                    ))}
                  </div>
                </>
              )}
            </>
          )}
        </article>
      ))}
      <Pager page={page} set={set} data={r.data} />
    </section>
  )
}
