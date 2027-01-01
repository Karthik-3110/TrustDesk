import { categoriesByType } from './documentTypes'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useOrganization } from '../../hooks/useOrganization'
import { useResource } from '../../hooks/useResource'
import { focusFieldByName, extractFieldErrors } from '../../utils/validation'
import api from '../../services/api/axios'
import {
  base,
  orgPath,
  Preview,
  date,
  local,
  iso,
  Loading,
  useTask,
} from './Shared'

function suggest(name, aliases) {
  const normalized =
    ' ' +
    name
      .toLowerCase()
      .normalize('NFKD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]+/g, ' ')
      .trim() +
    ' '
  return Object.keys(aliases).filter((type) =>
    aliases[type].some((term) => normalized.includes(' ' + term + ' ')),
  )
}
function TypePicker({ value, onChange, name }) {
  return (
    <label className="field">
      Expected document type
      <select
        name={name}
        value={value || ''}
        onChange={(e) => onChange(e.target.value || null)}
      >
        <option value="">Suggest from name</option>
        {Object.entries(categoriesByType).map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  )
}
function Correction({ requirement, index, url, task, aliases }) {
  const options = suggest(requirement.name, aliases)
  const [value, set] = useState(
    requirement.expected_type || (options.length === 1 ? options[0] : null),
  )
  return (
    <div className="stack">
      <strong>{requirement.name}</strong>
      <TypePicker value={value} onChange={set} />
      <button
        className="btn"
        disabled={!value || value === requirement.expected_type || task.busy}
        onClick={() => {
          if (
            confirm(
              'Change advisory matching for current and future files? Finalized applications retain their original requirements.',
            )
          )
            task.run(
              () =>
                api.put(url + '/requirements/' + index + '/type', {
                  expected_type: value,
                  previous: requirement.expected_type ?? null,
                }),
              'Matching updated. Older files may need a document type refresh.',
            )
        }}
      >
        Update matching
      </button>
    </div>
  )
}
const presets = [
  'Resume',
  'Academic marksheet',
  'College ID',
  'Certificate',
  'Cover letter',
  'Signed declaration',
  'Photograph',
  'Business registration certificate',
  'Custom document',
]
const categories = [
  'Recruitment',
  'Internship application',
  'Employee onboarding',
  'College admission',
  'Scholarship',
  'Vendor registration',
  'Compliance',
  'Document verification',
  'General document collection',
  'Other',
]
const blank = {
  title: '',
  description: '',
  category: '',
  department: '',
  instructions: '',
  contact: '',
  start: null,
  deadline: null,
  capacity: null,
  resubmit: true,
  attempts: null,
  withdrawal: false,
  visibility: 'PRIVATE',
  requirements: [],
}
const steps = ['Basic information', 'Documents', 'Preview']
export function Requests() {
  const { id } = useParams(),
    { activeOrganization: org } = useOrganization(),
    t = useTask(),
    nav = useNavigate()
  const path = orgPath(org) + '/requests',
    url = path + '/' + id
  const [editing, edit] = useState(id === 'new'),
    [email, setEmail] = useState(''),
    [days, setDays] = useState(7)
  const resource = useResource(id === 'new' ? null : url, t.rev),
    limits = useResource(base + '/limits')
  const r = resource.data
  if (!limits.data || (!r && id !== 'new'))
    return (
      <div className="page">
        <Loading resource={limits} />
        <Loading resource={resource} />
      </div>
    )
  if (editing)
    return (
      <Builder
        org={org}
        path={path}
        r={r}
        limits={limits.data}
        close={(released) => {
          edit(false)
          t.run(
            async () => {},
            released ? 'Request published.' : 'Draft saved.',
          )
        }}
      />
    )
  const share = location.origin + '/apply/' + id
  const actions = {
    DRAFT: ['publish', 'delete'],
    OPEN: ['pause', 'close'],
    SCHEDULED: ['pause', 'close'],
    PAUSED: ['resume', 'close'],
    CLOSED: ['archive'],
    EXPIRED: ['archive'],
  }
  function act(x) {
    if (!confirm(x + ' this request?')) return
    t.run(async () => {
      const { data } = await api.post(url + '/' + x)
      if (x === 'duplicate') nav('/organization/requests/' + data.id)
      if (x === 'delete') nav('/organization/requests')
    }, 'Request updated.')
  }
  function invite(address, action) {
    t.run(
      async () => {
        await api.post(orgPath(org) + '/invitations/' + id, {
          email: address,
          action,
          days,
        })
        setEmail('')
      },
      action === 'revoke'
        ? 'Access revoked.'
        : 'Invitation saved. Check delivery below or refresh.',
    )
  }
  return (
    <section className="page stack">
      <Link className="link" to="/organization/requests">
        ← Requests
      </Link>
      <h1>Request preview</h1>
      <Preview r={r} />
      {org.role === 'owner' &&
        ['OPEN', 'PAUSED', 'SCHEDULED'].includes(r.status) && (
          <details className="panel">
            <summary>Adjust document matching</summary>
            {r.requirements.map((d, i) => (
              <Correction
                key={i + ':' + d.expected_type}
                requirement={d}
                index={i}
                url={url}
                task={t}
                aliases={limits.data.type_aliases}
              />
            ))}
          </details>
        )}
      {t.notice}
      <fieldset disabled={t.busy} className="actions">
        {r.status === 'DRAFT' && (
          <button className="btn primary" onClick={() => edit(true)}>
            Edit request
          </button>
        )}
        {[...(actions[r.status] || []), 'duplicate'].map((x) => (
          <button className="btn capitalize" key={x} onClick={() => act(x)}>
            {x}
          </button>
        ))}
        {org.permissions.includes('submissions.read') && (
          <Link className="btn" to={'/organization/incoming?request=' + id}>
            View submissions
          </Link>
        )}
        {r.visibility === 'PUBLIC' && r.status !== 'DRAFT' && (
          <>
            <Link to={'/apply/' + id} className="btn">
              Open public preview
            </Link>
            <button
              className="btn"
              onClick={() =>
                t.run(
                  () => navigator.clipboard.writeText(share),
                  'Link copied.',
                  false,
                )
              }
            >
              Copy link
            </button>
            <a
              className="link"
              href={'mailto:?body=' + encodeURIComponent(share)}
            >
              Share via email
            </a>
          </>
        )}
      </fieldset>
      {r.visibility === 'PRIVATE' && r.status !== 'DRAFT' && (
        <fieldset className="panel stack" disabled={t.busy}>
          <h2>Submission invitations</h2>
          <p>
            Only the invited verified email can access the request. No
            membership is created.
          </p>
          {!['CLOSED', 'ARCHIVED'].includes(r.status) && (
            <form
              className="actions"
              onSubmit={(e) => {
                e.preventDefault()
                invite(email, 'invite')
              }}
            >
              <label className="field">
                Email
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </label>
              <label className="field">
                Expires in days
                <input
                  required
                  type="number"
                  min="1"
                  max="90"
                  value={days}
                  onChange={(e) => setDays(e.target.value)}
                />
              </label>
              <button className="btn primary">Invite</button>
            </form>
          )}
          {r.invitations.map((i) => (
            <div className="spread" key={i.email}>
              <span>
                {i.email} ·{' '}
                {i.revoked ? 'Revoked' : i.delivery + ' · ' + date(i.expires)}
              </span>
              <div className="actions">
                {!['CLOSED', 'ARCHIVED'].includes(r.status) && (
                  <button
                    className="btn"
                    onClick={() => invite(i.email, 'resend')}
                  >
                    Resend
                  </button>
                )}
                {!i.revoked && (
                  <button
                    className="btn"
                    onClick={() => invite(i.email, 'revoke')}
                  >
                    Revoke
                  </button>
                )}
              </div>
            </div>
          ))}
        </fieldset>
      )}
    </section>
  )
}
function Builder({ org, path, r, limits, close }) {
  const [p, set] = useState(() =>
      Object.fromEntries(
        Object.keys(blank).map((k) => [
          k,
          k === 'requirements'
            ? (r?.requirements || []).map((d) =>
                d.suggested_type && d.expected_type !== 'ANY_TYPE'
                  ? { ...d, expected_type: null }
                  : d,
              )
            : (r?.[k] ?? blank[k]),
        ]),
      ),
    ),
    [step, go] = useState(0),
    [errors, show] = useState({}),
    [preset, pick] = useState(presets[0])
  const nav = useNavigate(),
    t = useTask(),
    docs = p.requirements
  function resolved(d) {
    const options = suggest(d.name, limits.type_aliases)
    return d.expected_type || (options.length === 1 ? options[0] : null)
  }
  const payload = {
    ...p,
    requirements: docs.map((d) => ({
      ...d,
      autoFormats: undefined,
      expected_type: resolved(d),
      suggested_type: !d.expected_type && !!resolved(d),
    })),
  }
  function update(k, v, i) {
    set(
      i == null
        ? { ...p, [k]: v }
        : {
            ...p,
            requirements: docs.map((d, n) => {
              if (n !== i) return d
              const next = { ...d, [k]: v }
              if (k === 'formats') next.autoFormats = false
              if (next.autoFormats && ['name', 'expected_type'].includes(k))
                next.formats =
                  resolved(next) === 'CERTIFICATE'
                    ? ['pdf', 'png', 'jpg', 'jpeg']
                    : ['pdf']
              return next
            }),
          },
    )
    show({ ...errors, [(i ?? '') + k]: null, requirements: null })
  }
  function field(k, label, type = 'text', i, max) {
    const v = (i == null ? p : docs[i])[k],
      name = (i ?? '') + k,
      error = errors[name]
    const props = {
      name,
      value: type === 'datetime-local' ? local(v) : (v ?? ''),
      onChange: (e) =>
        update(
          k,
          type === 'datetime-local'
            ? iso(e.target.value)
            : type === 'number'
              ? e.target.value || null
              : e.target.value,
          i,
        ),
      'aria-invalid': !!error,
    }
    if (type === 'checkbox')
      return (
        <label className="check">
          <input
            type="checkbox"
            checked={v}
            onChange={(e) => update(k, e.target.checked, i)}
          />
          {label}
        </label>
      )
    return (
      <label className="field">
        {label}
        {Array.isArray(type) ? (
          <select {...props}>
            <option value="">Choose…</option>
            {type.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        ) : type === 'area' ? (
          <textarea {...props} maxLength={4000} rows={3} />
        ) : (
          <input
            {...props}
            type={type}
            maxLength={max}
            min={type === 'number' ? 1 : undefined}
            max={type === 'number' ? max : undefined}
          />
        )}
        {error && <small role="alert">{error}</small>}
      </label>
    )
  }
  function invalid(err) {
    const key = Object.keys(err)[0]
    show(err)
    go(/^\d|requirements/.test(key) ? 1 : 0)
    setTimeout(() => focusFieldByName(key), 0)
  }
  function save(release) {
    const e = {}
    if (release) {
      for (const k of ['title', 'description', 'category'])
        if (!p[k].trim()) e[k] = 'This field is required.'
      if (
        !p.deadline ||
        +new Date(p.deadline) <= Date.now() ||
        (p.start && +new Date(p.deadline) <= +new Date(p.start))
      )
        e.deadline = 'Choose a future deadline after the start.'
      if (!docs.some((d) => d.required))
        e.requirements = 'Add at least one required document.'
    }
    if (p.contact && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(p.contact))
      e.contact = 'Enter a valid email.'
    function number(k, v, max) {
      if (!Number.isInteger(+v) || v < 1 || v > max)
        e[k] = 'Enter a whole number from 1 to ' + max
    }
    if (p.capacity != null) number('capacity', p.capacity, 1000000)
    if (p.attempts != null) number('attempts', p.attempts, 100)
    docs.forEach((d, i) => {
      if (release && !d.name.trim()) e[i + 'name'] = 'Enter a document name.'
      if (
        release &&
        !d.expected_type &&
        suggest(d.name, limits.type_aliases).length > 1
      )
        e[i + 'expected_type'] = 'Select the intended type before publishing.'
      number(i + 'mb', d.mb, limits.mb)
      number(i + 'files', d.files, limits.files)
      if (!d.formats.length) e[i + 'formats'] = 'Choose an accepted format.'
    })
    if (Object.keys(e).length) return invalid(e)
    t.run(
      async () => {
        try {
          const { data } = await api({
            url: path + (r ? '/' + r.id : '') + '?release=' + release,
            method: r ? 'put' : 'post',
            data: payload,
          })
          if (r) close(release)
          else nav('/organization/requests/' + data.id, { replace: true })
        } catch (err) {
          const { fieldErrors } = extractFieldErrors(err)
          if (Object.keys(fieldErrors).length) {
            invalid(fieldErrors)
            throw new Error('Check the highlighted fields and try again.')
          }
          throw err
        }
      },
      '',
      false,
    )
  }
  function add() {
    update('requirements', [
      ...docs,
      {
        expected_type: null,
        name: preset === 'Custom document' ? '' : preset,
        required: true,
        autoFormats: preset !== 'Photograph',
        formats:
          preset === 'Photograph'
            ? ['jpg', 'png']
            : suggest(preset, limits.type_aliases).includes('CERTIFICATE')
              ? ['pdf', 'png', 'jpg', 'jpeg']
              : ['pdf'],
        mb: Math.min(5, limits.mb),
        files: 1,
        description: '',
        instructions: '',
      },
    ])
  }
  function move(i, j) {
    const a = [...docs]
    a.splice(j, 0, ...a.splice(i, 1))
    update('requirements', a)
  }
  return (
    <section className="page stack">
      <small>
        {org.name} · {org.organization_id}
      </small>
      <h1>{r ? 'Edit' : 'Create'} request</h1>
      <fieldset disabled={t.busy} className="stack min-w-0">
        <div className="actions">
          {steps.map((x, i) => (
            <button
              key={x}
              className={'btn ' + (i === step ? 'primary' : '')}
              onClick={() => go(i)}
            >
              {i + 1}. {x}
            </button>
          ))}
        </div>
        {step === 0 && (
          <div className="panel stack">
            {field('title', 'Request title', 'text', null, 160)}
            {field('description', 'Description', 'area')}
            <div className="columns">
              {field('category', 'Category', categories)}
              {field('deadline', 'Submission deadline', 'datetime-local')}
            </div>
            {field('visibility', 'Visibility', ['PRIVATE', 'PUBLIC'])}
            <p>
              {p.visibility === 'PRIVATE'
                ? 'Invite verified recipients by email after publication.'
                : 'Visible to everyone through your verified public profile. Applicants must sign in.'}
            </p>
            <details
              open={
                !!(
                  errors.contact ||
                  errors.capacity ||
                  errors.attempts ||
                  errors.start
                )
              }
            >
              <summary>Advanced settings</summary>
              <div className="stack mt-3">
                {field('department', 'Department', 'text', null, 120)}
                {field('contact', 'Contact email', 'email')}
                {field('instructions', 'Applicant instructions', 'area')}
                {field('start', 'Start (optional)', 'datetime-local')}
                {field(
                  'capacity',
                  'Maximum submissions (optional)',
                  'number',
                  null,
                  1000000,
                )}
              </div>
              {field('resubmit', 'Allow resubmission', 'checkbox')}
              {p.resubmit &&
                field(
                  'attempts',
                  'Maximum attempts (optional)',
                  'number',
                  null,
                  100,
                )}
              {field('withdrawal', 'Allow withdrawal', 'checkbox')}
            </details>
          </div>
        )}
        {step === 1 && (
          <>
            <div className="actions">
              <select
                className="control"
                name="requirements"
                aria-label="Preset"
                value={preset}
                onChange={(e) => pick(e.target.value)}
              >
                {presets.map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
              <button
                className="btn"
                disabled={docs.length >= 50}
                onClick={add}
              >
                Add Document Requirement
              </button>
              {errors.requirements && <p role="alert">{errors.requirements}</p>}
            </div>
            {docs.map((d, i) => (
              <article key={i} className="panel stack">
                <div className="spread">
                  <h2>Document {i + 1}</h2>
                  <div className="actions">
                    <button
                      className="btn"
                      disabled={!i}
                      onClick={() => move(i, i - 1)}
                    >
                      Up
                    </button>
                    <button
                      className="btn"
                      disabled={i === docs.length - 1}
                      onClick={() => move(i, i + 1)}
                    >
                      Down
                    </button>
                    <button
                      className="btn"
                      onClick={() =>
                        update(
                          'requirements',
                          docs.filter((_, n) => n !== i),
                        )
                      }
                    >
                      Remove
                    </button>
                  </div>
                </div>
                {field('name', 'Document name', 'text', i, 120)}
                <TypePicker
                  name={i + 'expected_type'}
                  value={resolved(d)}
                  onChange={(v) => update('expected_type', v, i)}
                />
                {!d.expected_type &&
                  (resolved(d) ? (
                    <small>
                      Suggested from the name.{' '}
                      <button
                        type="button"
                        className="link"
                        onClick={() => update('expected_type', resolved(d), i)}
                      >
                        Keep this type when renaming
                      </button>
                    </small>
                  ) : suggest(d.name, limits.type_aliases).length > 1 ? (
                    <small role="alert">
                      Multiple document types found. Select the intended type.
                    </small>
                  ) : (
                    <small>
                      No suggestion. Choose a type or select Any type for
                      unrestricted uploads.
                    </small>
                  ))}
                {errors[i + 'expected_type'] && (
                  <small role="alert">{errors[i + 'expected_type']}</small>
                )}
                {field('description', 'Document description', 'area', i)}
                {field('required', 'Required', 'checkbox', i)}
                <div className="actions">
                  Accepted formats{' '}
                  {limits.formats.map((x) => (
                    <label className="check" key={x}>
                      <input
                        name={i + 'formats'}
                        type="checkbox"
                        checked={d.formats.includes(x)}
                        onChange={(e) =>
                          update(
                            'formats',
                            e.target.checked
                              ? [...d.formats, x]
                              : d.formats.filter((v) => v !== x),
                            i,
                          )
                        }
                      />
                      {x.toUpperCase()}
                    </label>
                  ))}
                </div>
                {errors[i + 'formats'] && (
                  <p role="alert">{errors[i + 'formats']}</p>
                )}
                <div className="columns">
                  {field('mb', 'MB per file', 'number', i, limits.mb)}
                  {field('files', 'Maximum files', 'number', i, limits.files)}
                </div>
                {field('instructions', 'Upload instructions', 'area', i)}
              </article>
            ))}
          </>
        )}
        {step === 2 && (
          <>
            <Preview
              r={{
                ...payload,
                organization: org.name,
                org: org.organization_id,
                verification: org.verification,
                status: 'DRAFT',
              }}
            />
            <p>
              Publishing locks the requested files and formats. Owners can still
              adjust advisory type matching.
            </p>
          </>
        )}
        {t.notice}
        <div className="actions">
          <button className="btn" disabled={!step} onClick={() => go(step - 1)}>
            Previous
          </button>
          <button className="btn" onClick={() => save(false)}>
            Save as Draft
          </button>
          {step === 2 ? (
            <button className="btn primary" onClick={() => save(true)}>
              Publish Request
            </button>
          ) : (
            <button className="btn primary" onClick={() => go(step + 1)}>
              Next
            </button>
          )}
        </div>
      </fieldset>
    </section>
  )
}
