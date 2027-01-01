import { useRegistration, RegistrationNotice } from './Registration'
import { useEffect, useState } from 'react'
import {
  Link,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router-dom'
import api from '../../services/api/axios'
import { useAuth } from '../../hooks/useAuth'
import {
  extractFieldErrors,
  focusFieldByName,
  normalizeWebsiteUrl,
} from '../../utils/validation'

const steps = [
  'Organization details',
  'Applicant & email verification',
  'Review & submit',
]

const stepFields = [
  [
    'legal_name',
    'display_name',
    'organization_type',
    'industry',
    'country',
    'address',
    'description',
    'contact_email',
    'website',
    'logo_url',
    'phone',
    'identifier_type',
    'identifier',
    'domain',
  ],
  ['applicant', 'designation', 'email'],
]

const requiredFields = {
  legal_name: 'Organization legal name',
  display_name: 'Display name',
  organization_type: 'Organization type',
  industry: 'Industry',
  country: 'Country',
  address: 'Registered address',
  description: 'Organization description',
  contact_email: 'Contact email',
  applicant: 'Applicant name',
  designation: 'Applicant designation',
  email: 'Applicant email',
}

const choices = {
  organization_type: [
    'Private company',
    'Public company',
    'LLP',
    'Educational institution',
    'Startup',
    'NGO',
    'Other registered organization',
  ],
  identifier_type: [
    'CIN',
    'LLPIN',
    'GSTIN',
    'Affiliation',
    'Other',
    'Not applicable',
  ],
}

const labels = {
  legal_name: 'Organization legal name',
  display_name: 'Display name',
  organization_type: 'Organization type',
  industry: 'Industry',
  country: 'Country (two-letter code, e.g. IN)',
  address: 'Registered address',
  description: 'Organization description',
  contact_email: 'Contact email',
  website: 'Official website (optional)',
  logo_url: 'Organization logo URL (optional)',
  phone: 'Contact number (optional)',
  identifier_type: 'Registration type (optional)',
  identifier: 'Registration number (optional)',
  domain: 'Official domain (optional)',
  applicant: 'Applicant name',
  designation: 'Applicant designation',
  email: 'Applicant email (Gmail, Outlook, Yahoo, college, or work)',
}

const label = (k) => labels[k] || k.replaceAll('_', ' ')

const stageLabel = (stage, status) => {
  if (status === 'approved' || stage === 'approved') return 'Approved'
  if (status === 'rejected' || stage === 'rejected') return 'Rejected'
  if (stage === 'additional_information_required') return 'Information requested'
  if (stage === 'draft') return 'Draft'
  if (stage === 'email_pending') return 'Email verification pending'
  if (stage === 'ready') return 'Ready to submit'
  if (stage === 'legacy') return status === 'pending' ? 'Pending' : status
  return 'Pending review'
}

export function Summary({ item }) {
  const app = item.stage === 'legacy'
    ? {
        organization_name: item.organization_name,
        organization_type: item.organization_type,
        official_email: item.official_email,
        website: item.website,
        description: item.description,
        applicant: item.contact_person,
        email: item.contact_email || item.official_email,
        designation: item.designation,
        phone: item.contact_number,
      }
    : item.application || {}

  return (
    <div className="stack">
      <div className="flex flex-wrap items-center gap-2">
        <strong className="text-brand">
          {stageLabel(item.stage, item.status)}
        </strong>
        {item.checks?.verification_method === 'SUPERADMIN_MANUAL' && (
          <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-xs text-success">
            Manually verified by Superadmin
          </span>
        )}
      </div>
      {item.target_id && (
        <p className="text-sm text-muted">Reverification of {item.target_id}</p>
      )}
      {item.warnings?.length > 0 && (
        <div
          role="status"
          className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 space-y-1"
        >
          {item.warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
        </div>
      )}
      <dl className="grid gap-3 sm:grid-cols-2">
        {Object.entries(app)
          .filter(([, v]) => v !== null && v !== undefined && String(v).trim() !== '')
          .map(([k, v]) => (
            <div key={k} className="min-w-0">
              <dt className="text-muted text-xs capitalize">{label(k)}</dt>
              <dd className="break-words text-sm text-ink">{String(v)}</dd>
            </div>
          ))}
        <div className="min-w-0">
          <dt className="text-muted text-xs">Email verification</dt>
          <dd className="text-sm text-ink">
            {item.checks?.email ? 'Verified' : 'Not verified'}
          </dd>
        </div>
      </dl>
      {item.evidence?.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs font-medium text-muted">Supporting documents</p>
          {item.evidence.map((e) => (
            <p key={e.id} className="text-sm">
              {e.name} · Sentinel {e.scan.replaceAll('_', ' ')}
            </p>
          ))}
        </div>
      )}
      {item.review_notes && (
        <div className="rounded-md border border-line bg-soft p-3 text-sm">
          <strong className="block text-xs text-muted mb-1">Reviewer note</strong>
          {item.review_notes}
        </div>
      )}
      {item.history?.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm text-muted">
            Application history
          </summary>
          {item.history.map((h, i) => (
            <div className="py-2 border-b border-line text-sm" key={i}>
              {new Date(h.at).toLocaleString()} · {h.action.replaceAll('_', ' ')}
              {h.note && (
                <p className="break-words text-muted mt-0.5">
                  {typeof h.note === 'string'
                    ? h.note
                    : Object.values(h.note).filter(Boolean).join(' / ')}
                </p>
              )}
            </div>
          ))}
        </details>
      )}
    </div>
  )
}

export function RequestOrganizationPage() {
  const { user } = useAuth()
  const route = useLocation()
  const { requestId } = useParams()
  const navigate = useNavigate()
  const [query] = useSearchParams()

  const [step, setStep] = useState(0)
  const [fields, setFields] = useState({ country: 'IN' })
  const [fieldErrors, setFieldErrors] = useState({})
  const [item, setItem] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [code, setCode] = useState('')
  const [codeError, setCodeError] = useState('')
  const [challenge, setChallenge] = useState(null)
  const [resendIn, setResendIn] = useState(0)

  const base = '/api/applications'
  const path = base + '/' + requestId
  const stage = item?.stage
  const pending = item?.status === 'pending'
  const emailVerified = Boolean(item?.checks?.email)
  const submitted =
    item &&
    ['under_review', 'legal_review_pending', 'authorization_review_pending', 'approved', 'rejected'].includes(
      stage,
    )
  const editing =
    !item ||
    (pending &&
      ['draft', 'legacy', 'additional_information_required', 'email_pending', 'ready'].includes(
        stage,
      ))

  const registration = useRegistration(editing)

  // Pre-populate applicant name and email from logged-in user for new drafts
  useEffect(() => {
    if (!requestId && user) {
      setFields((prev) => ({
        ...prev,
        applicant: prev.applicant || user.full_name || '',
        email: prev.email || user.email || '',
        contact_email: prev.contact_email || user.email || '',
      }))
    }
  }, [requestId, user])

  async function load() {
    const { data } = await api.get('/api/organization-requests/' + requestId)
    setItem(data)
    setFields((prev) => ({
      ...prev,
      ...(data.application || {}),
      applicant: data.application?.applicant || user?.full_name || '',
      email: data.application?.email || user?.email || '',
    }))
    if (data.stage === 'email_pending') {
      setStep(1)
    } else if (
      data.stage === 'ready' ||
      ['under_review', 'legal_review_pending', 'authorization_review_pending', 'approved', 'rejected'].includes(
        data.stage,
      )
    ) {
      setStep(2)
    } else {
      setStep(0)
    }
  }

  useEffect(() => {
    setError(route.state?.validation || '')
    if (route.state?.notice) {
      setNotice(route.state.notice)
    }
    if (route.state?.fieldErrors) {
      applyFieldErrors(route.state.fieldErrors)
    }
    if (requestId) load().catch((e) => setError(e.message))
  }, [requestId])

  useEffect(() => {
    if (resendIn <= 0) return undefined
    const timer = window.setInterval(() => {
      setResendIn((prev) => (prev > 1 ? prev - 1 : 0))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [resendIn])

  function applyFieldErrors(nextErrors) {
    const clean = nextErrors || {}
    setFieldErrors(clean)
    const keys = Object.keys(clean)
    if (!keys.length) return
    const firstKey = keys[0]
    const targetStep = stepFields.findIndex((g) => g.includes(firstKey))
    if (targetStep >= 0) {
      setStep(targetStep)
    }
    window.setTimeout(() => focusFieldByName(firstKey), 60)
  }

  function validateStep(index, currentFields) {
    const errs = {}
    for (const key of stepFields[index] || []) {
      if (requiredFields[key] && !String(currentFields[key] || '').trim()) {
        errs[key] = `${requiredFields[key]} is required.`
      }
    }
    if (index === 0) {
      if (currentFields.website) {
        const { error: webErr } = normalizeWebsiteUrl(currentFields.website)
        if (webErr) errs.website = webErr
      }
      if (currentFields.logo_url) {
        const { error: logoErr } = normalizeWebsiteUrl(currentFields.logo_url)
        if (logoErr) errs.logo_url = 'Enter a valid image URL, for example https://example.com/logo.png.'
      }
      if (
        currentFields.contact_email &&
        !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(currentFields.contact_email.trim())
      ) {
        errs.contact_email = 'Enter a valid email address.'
      }
    }
    if (index === 1) {
      if (
        currentFields.email &&
        !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(currentFields.email.trim())
      ) {
        errs.email = 'Enter a valid email address.'
      }
    }
    return errs
  }

  function sanitizePayload(raw) {
    const payload = { ...raw }
    for (const key of ['website', 'logo_url']) {
      if (payload[key] !== undefined && String(payload[key]).trim()) {
        const { value } = normalizeWebsiteUrl(payload[key])
        payload[key] = value || ''
      }
    }
    // Keep only known Identity fields
    const allowed = new Set([...stepFields[0], ...stepFields[1], 'relationship'])
    const clean = {}
    for (const [k, v] of Object.entries(payload)) {
      if (allowed.has(k) && v !== null && v !== undefined) {
        clean[k] = String(v)
      }
    }
    return clean
  }

  async function run(fn) {
    if (busy) return
    setError('')
    setNotice('')
    setBusy(true)
    try {
      await fn()
    } catch (e) {
      if (registration.handlePause(e)) return
      const { fieldErrors: parsed, formError } = extractFieldErrors(e)
      if (Object.keys(parsed).length) {
        applyFieldErrors(parsed)
        setError('Please fix the highlighted fields.')
      } else {
        setError(formError || e.message)
      }
    } finally {
      setBusy(false)
    }
  }

  async function saveDraft(nextStepAfterBegin = false) {
    const step0Errs = nextStepAfterBegin ? validateStep(0, fields) : {}
    const step1Errs = nextStepAfterBegin ? validateStep(1, fields) : {}
    const combined = { ...step0Errs, ...step1Errs }
    if (nextStepAfterBegin && Object.keys(combined).length) {
      applyFieldErrors(combined)
      setError('Please fix the highlighted fields.')
      return null
    }
    const payload = sanitizePayload(fields)
    setFieldErrors({})

    let id = requestId
    if (!id) {
      const created = await api.post(
        base,
        { fields: payload },
        { params: { organization_id: query.get('organization') } },
      )
      id = created.data.id
    } else {
      await api.put(base + '/' + id, { fields: payload })
    }

    if (nextStepAfterBegin) {
      await api.post(base + '/' + id + '/begin')
      if (!requestId) {
        navigate('/requests/' + id, {
          replace: true,
          state: { notice: 'Send a 4-digit OTP to verify your email address.' },
        })
        return id
      }
      await load()
      setNotice('Send a 4-digit OTP to verify your email address.')
      return id
    }

    if (!requestId) {
      navigate('/requests/' + id, {
        replace: true,
        state: { notice: 'Draft saved.' },
      })
      return id
    }
    await load()
    setNotice('Draft saved.')
    return id
  }

  async function handleSendOtp() {
    let id = requestId
    if (!id || stage === 'draft' || stage === 'additional_information_required' || stage === 'legacy') {
      const errs = { ...validateStep(0, fields), ...validateStep(1, fields) }
      if (Object.keys(errs).length) {
        applyFieldErrors(errs)
        setError('Please fix the highlighted fields before sending a code.')
        return
      }
      const payload = sanitizePayload(fields)
      if (!id) {
        const created = await api.post(
          base,
          { fields: payload },
          { params: { organization_id: query.get('organization') } },
        )
        id = created.data.id
      } else {
        await api.put(base + '/' + id, { fields: payload })
      }
      await api.post(base + '/' + id + '/begin')
    }
    const { data } = await api.post(base + '/' + id + '/email/issue')
    setChallenge(data)
    setCodeError('')
    setResendIn(data.resend_after_seconds || 60)
    if (!requestId) {
      navigate('/requests/' + id, {
        replace: true,
        state: { notice: 'A 4-digit verification code has been sent.' },
      })
    } else {
      await load()
      setStep(1)
      setNotice('A 4-digit verification code has been sent.')
    }
  }

  async function handleVerifyOtp() {
    if (!/^[0-9]{4}$/.test(code)) {
      setCodeError('Enter the 4-digit verification code sent to your email.')
      focusFieldByName('code')
      return
    }
    setCodeError('')
    await api.post(path + '/email/verify', { code })
    setCode('')
    setChallenge(null)
    await load()
    setStep(2)
    setNotice('Email verified successfully. Review your details and submit.')
  }

  async function handleSubmitApplication() {
    await api.post(path + '/submit')
    await load()
    setNotice(
      'Your organization application has been submitted successfully and is awaiting Superadmin approval.',
    )
  }

  async function handleWithdraw() {
    if (!window.confirm('Withdraw this application?')) return
    await api.post(path + '/withdraw')
    await load()
  }

  function renderField(k) {
    const errMsg = fieldErrors[k]
    const errId = errMsg ? 'err-' + k : undefined
    const isRequired = Boolean(requiredFields[k])
    const inputClasses = errMsg
      ? 'border-red-500 focus:border-red-500 focus:ring-red-500'
      : ''
    const props = {
      name: k,
      id: 'field-' + k,
      value: fields[k] || '',
      'aria-invalid': errMsg ? 'true' : 'false',
      'aria-describedby': errId,
      className: inputClasses,
      onChange: (e) => {
        setFields((prev) => ({ ...prev, [k]: e.target.value }))
        if (fieldErrors[k]) {
          setFieldErrors((prev) => {
            const next = { ...prev }
            delete next[k]
            return next
          })
        }
      },
    }
    return (
      <label
        className={'field' + (k === 'description' || k === 'address' ? ' sm:col-span-2' : '')}
        key={k}
        htmlFor={'field-' + k}
      >
        <span>
          {label(k)}
          {isRequired && <span className="text-red-600 ml-0.5">*</span>}
        </span>
        {choices[k] ? (
          <select {...props}>
            <option value="">Select</option>
            {choices[k].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        ) : k === 'description' ? (
          <textarea {...props} rows={3} maxLength={1500} />
        ) : (
          <input
            {...props}
            type={
              k === 'email' || k === 'contact_email'
                ? 'email'
                : 'text'
            }
            maxLength={k === 'logo_url' ? 500 : 150}
          />
        )}
        {errMsg && (
          <p id={errId} role="alert" className="text-sm text-red-600">
            {errMsg}
          </p>
        )}
      </label>
    )
  }

  if (editing && registration.status !== 'open') {
    return (
      <section className="page stack">
        <h1>Organization registration</h1>
        <div className="panel stack">
          <RegistrationNotice {...registration} />
          <Link className="btn" to="/personal">Back to dashboard</Link>
        </div>
        {item && <div className="panel stack"><Summary item={item} /></div>}
        {error && <p role="alert">{error}</p>}
      </section>
    )
  }

  return (
    <section className="page stack">
      <Link className="kicker" to="/personal#applications">
        Personal / Organization applications
      </Link>
      <h1>
        {query.get('organization')
          ? 'Reverify organization'
          : item?.organization_name && item.organization_name !== 'Draft'
            ? item.organization_name
            : 'Apply for an organization'}
      </h1>
      <ol className="grid gap-2 sm:grid-cols-3">
        {steps.map((s, i) => (
          <li
            key={s}
            aria-current={i === step ? 'step' : undefined}
            className={
              'border-t-2 pt-2 text-sm ' +
              (i <= step ? 'border-brand text-brand' : 'border-line text-muted')
            }
          >
            {i + 1}. {s}
          </li>
        ))}
      </ol>
      {error && (
        <p
          role="alert"
          className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      )}
      {notice && (
        <p
          role="status"
          className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm text-emerald-800"
        >
          {notice}
        </p>
      )}
      {requestId && !item ? (
        <p>{error ? 'Unable to open application.' : 'Loading application...'}</p>
      ) : (
        <fieldset disabled={busy} className="panel stack min-w-0">
          {!editing && <Summary item={item} />}

          {!submitted && editing && step === 0 && (
            <>
              <h2>Step 1 — Organization Details</h2>
              {item?.review_notes && (
                <div
                  role="status"
                  className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
                >
                  <strong>Reviewer message:</strong> {item.review_notes}
                </div>
              )}
              <div className="grid sm:grid-cols-2 gap-4">
                {stepFields[0].map(renderField)}
              </div>
              <div className="tools">
                <button
                  type="button"
                  className="btn"
                  onClick={() => run(() => saveDraft(false))}
                >
                  Save draft
                </button>
                <button
                  type="button"
                  className="btn primary"
                  onClick={() => {
                    const errs = validateStep(0, fields)
                    if (Object.keys(errs).length) {
                      applyFieldErrors(errs)
                      setError('Please fix the highlighted fields.')
                      return
                    }
                    setError('')
                    setStep(1)
                  }}
                >
                  Continue
                </button>
              </div>
            </>
          )}

          {!submitted && editing && step === 1 && (
            <>
              <h2>Step 2 — Applicant and Email Verification</h2>
              <p className="text-sm text-muted">
                You may use Gmail, Outlook, Yahoo, college email, or any valid
                email address. Verify your email with a 4-digit OTP.
              </p>
              <div className="grid sm:grid-cols-2 gap-4">
                {stepFields[1].map(renderField)}
              </div>

              <div className="rounded-md border border-line bg-soft p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <strong className="text-sm">Email verification</strong>
                    <p className="text-xs text-muted">
                      {emailVerified
                        ? 'Your email address is verified.'
                        : 'Send a 4-digit code to ' +
                          (challenge?.masked_recipient || fields.email || 'your email') +
                          '.'}
                    </p>
                  </div>
                  {emailVerified ? (
                    <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-success">
                      Verified
                    </span>
                  ) : (
                    <button
                      type="button"
                      className="btn"
                      disabled={resendIn > 0}
                      onClick={() => run(handleSendOtp)}
                    >
                      {resendIn > 0
                        ? `Resend code in ${resendIn}s`
                        : challenge
                          ? 'Resend code'
                          : 'Send 4-digit code'}
                    </button>
                  )}
                </div>

                {!emailVerified && challenge && (
                  <p className="text-xs text-muted" role="status">
                    Code sent to {challenge.masked_recipient}. Expires{' '}
                    {new Date(challenge.expires_at).toLocaleString()}.
                  </p>
                )}

                {!emailVerified && (stage === 'email_pending' || challenge) && (
                  <div className="flex flex-col sm:flex-row sm:items-end gap-3">
                    <label className="field flex-1" htmlFor="email-otp">
                      4-digit verification code
                      <input
                        id="email-otp"
                        name="code"
                        type="text"
                        inputMode="numeric"
                        pattern="[0-9]{4}"
                        maxLength={4}
                        autoComplete="one-time-code"
                        placeholder="0000"
                        aria-invalid={codeError ? 'true' : 'false'}
                        aria-describedby={codeError ? 'email-otp-error' : undefined}
                        className={
                          codeError
                            ? 'border-red-500 focus:border-red-500 focus:ring-red-500 tracking-widest'
                            : 'tracking-widest'
                        }
                        value={code}
                        onPaste={(e) => {
                          const digits = e.clipboardData
                            .getData('text')
                            .replace(/\D/g, '')
                            .slice(0, 4)
                          if (digits) {
                            e.preventDefault()
                            setCode(digits)
                            setCodeError('')
                          }
                        }}
                        onChange={(e) => {
                          const digits = e.target.value.replace(/\D/g, '').slice(0, 4)
                          setCode(digits)
                          if (codeError) setCodeError('')
                        }}
                      />
                      {codeError && (
                        <p
                          id="email-otp-error"
                          role="alert"
                          className="text-sm text-red-600"
                        >
                          {codeError}
                        </p>
                      )}
                    </label>
                    <button
                      type="button"
                      className="btn primary"
                      onClick={() => run(handleVerifyOtp)}
                    >
                      Verify code
                    </button>
                  </div>
                )}
              </div>

              <div className="tools">
                <button
                  type="button"
                  className="btn"
                  onClick={() => setStep(0)}
                >
                  Back
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => run(() => saveDraft(false))}
                >
                  Save draft
                </button>
                <button
                  type="button"
                  className="btn primary"
                  onClick={() => {
                    const errs = validateStep(1, fields)
                    if (Object.keys(errs).length) {
                      applyFieldErrors(errs)
                      setError('Please fix the highlighted fields.')
                      return
                    }
                    if (!emailVerified) {
                      setError('Please verify your email with the 4-digit OTP before continuing.')
                      return
                    }
                    setError('')
                    setStep(2)
                  }}
                >
                  Continue to review
                </button>
              </div>
            </>
          )}

          {!submitted && editing && step === 2 && (
            <>
              <h2>Step 3 — Review and Submit</h2>
              <dl className="grid gap-3 sm:grid-cols-2">
                {[...stepFields[0], ...stepFields[1]]
                  .filter((k) => String(fields[k] || '').trim() !== '')
                  .map((k) => (
                    <div key={k} className="min-w-0">
                      <dt className="text-xs text-muted">{label(k)}</dt>
                      <dd className="text-sm break-words">{fields[k]}</dd>
                    </div>
                  ))}
                <div>
                  <dt className="text-xs text-muted">Email verification</dt>
                  <dd className="text-sm font-medium text-success">
                    {emailVerified ? 'Verified' : 'Not verified'}
                  </dd>
                </div>
              </dl>

              {requestId && (
                <div className="rounded-md border border-line bg-soft p-4 space-y-2">
                  <label className="field">
                    Supporting documents (optional)
                    <input
                      type="file"
                      onChange={(e) => {
                        const file = e.target.files?.[0]
                        if (file) {
                          run(async () => {
                            const form = new FormData()
                            form.append('file', file)
                            await api.post(path + '/evidence', form, {
                              headers: { 'Content-Type': 'multipart/form-data' },
                              timeout: 180000,
                            })
                            await load()
                            setNotice('Supporting document uploaded and screened.')
                          })
                        }
                      }}
                    />
                  </label>
                  {item?.evidence?.map((e) => (
                    <p key={e.id} className="text-xs text-muted">
                      {e.retryable && (
                        <button
                          type="button"
                          className="btn"
                          onClick={() =>
                            run(async () => {
                              await api.post(
                                path + '/evidence/' + e.id + '/rescan',
                                null,
                                { timeout: 180000 },
                              )
                              await load()
                            })
                          }
                        >
                          Retry verification
                        </button>
                      )}
                      {e.name} · Sentinel {e.action || e.scan.replaceAll('_', ' ')}
                    </p>
                  ))}
                </div>
              )}

              <div className="tools">
                <button
                  type="button"
                  className="btn"
                  onClick={() => setStep(0)}
                >
                  Edit details
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => run(() => saveDraft(false))}
                >
                  Save draft
                </button>
                <button
                  type="button"
                  className="btn primary"
                  disabled={!emailVerified || busy}
                  onClick={() => run(handleSubmitApplication)}
                >
                  Submit application
                </button>
              </div>
            </>
          )}

          {pending && requestId && (
            <button
              type="button"
              className="link text-left"
              onClick={() => run(handleWithdraw)}
            >
              Withdraw application
            </button>
          )}
          {busy && <p role="status">Working...</p>}
        </fieldset>
      )}
    </section>
  )
}
