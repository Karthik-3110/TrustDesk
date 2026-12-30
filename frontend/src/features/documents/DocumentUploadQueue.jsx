import { useState, useRef, useEffect } from 'react'
import { Upload, X } from 'lucide-react'
import api from '../../services/api/axios'
import { useResource } from '../../hooks/useResource'
import { Feedback } from '../../components/common/Controls'
import { DocumentFields, formatBytes, scanLabel } from './DocumentFields'

export const formats = '.pdf,.docx,.png,.jpg,.jpeg,.webp,.bmp,.tiff'

function outcome(doc) {
  if (doc.scan_status === 'failed') return 'Verification failed'
  if (doc.extraction_status !== 'completed') return 'Extraction failed'
  if (doc.scan_status === 'suspicious') return 'Blocked'
  if (doc.scan_status !== 'safe') return 'Pending security review'
  if (doc.origin === 'external') return 'Submitted privately'
  return doc.publication_status === 'published'
    ? 'Published successfully'
    : doc.intended_visibility === 'public'
      ? 'Public upload — Publication blocked'
      : 'Internal'
}

export function DocumentUploadQueue({
  org,
  slug,
  categories = [],
  onComplete,
}) {
  const limits = useResource('/api/uploads/limits')
  const [queue, setQueue] = useState([])
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const active = useRef(false)
  const cancelled = useRef(new Set())
  const uploads = useRef(new Set())
  const canPublish = ['owner', 'admin'].includes(org?.role)
  useEffect(
    () => () => {
      for (const controller of uploads.current) controller.abort()
      active.current = false
    },
    [],
  )
  function update(id, patch) {
    setQueue((rows) =>
      rows.map((row) => (row.id === id ? { ...row, ...patch } : row)),
    )
  }
  function remove(id) {
    if (active.current) cancelled.current.add(id)
    setQueue((rows) => rows.filter((row) => row.id !== id))
  }
  function add(files) {
    if (active.current || !limits.data) return
    const rows = [...queue],
      errors = []
    for (const file of files) {
      if (rows.length >= limits.data.files) {
        errors.push('Queue limit reached.')
        break
      }
      const key = [file.name, file.size, file.lastModified].join(':')
      if (rows.some((r) => r.key === key)) {
        errors.push(file.name + ' is already in the queue.')
        continue
      }
      if (
        !file.size ||
        file.size > limits.data.bytes ||
        !formats.split(',').some((ext) => file.name.toLowerCase().endsWith(ext))
      ) {
        errors.push(file.name + ' can’t be added. Check the size and format.')
        continue
      }
      rows.push({
        key,
        file,
        id: crypto.randomUUID(),
        stage: 'Waiting',
        intended_visibility: 'internal',
        public_title: file.name.replace(/\.[^.]+$/, ''),
      })
    }
    setNotice(errors.join(' '))
    setQueue(rows)
  }
  async function upload(row) {
    const { file, id } = row
    const form = new FormData()
    form.append('file', file)
    form.append('request_id', id)
    const fields = ['intended_visibility', 'category_id']
    if (row.intended_visibility === 'public')
      fields.push(
        'public_title',
        'public_description',
        'tags',
        'allow_public_download',
        'require_visitor_login',
      )
    if (!slug)
      for (const key of fields) if (row[key]) form.append(key, row[key])
    const controller = new AbortController()
    uploads.current.add(controller)
    const signal = controller.signal
    let timer,
      done = false
    update(id, {
      stage: 'Uploading',
      notice: null,
      error: null,
      result: null,
      progress: null,
    })
    async function poll() {
      if (done || signal.aborted) return
      try {
        const { data } = await api.get('/api/uploads/' + id, { signal })
        if (!done && data.stage) update(id, { stage: data.stage })
      } catch {
        /* Progress is optional. The upload response is authoritative. */
      }
      if (!done && !signal.aborted) timer = setTimeout(poll, 1250)
    }
    timer = setTimeout(poll, 900)
    try {
      const path = slug
        ? '/api/public/organizations/' + slug + '/submissions'
        : '/api/organizations/' + org.organization_id + '/documents/upload'
      const { data } = await api.post(path, form, {
        signal,
        timeout: 300000,
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: ({ loaded, total }) => {
          if (!done && total)
            update(id, { progress: Math.floor((100 * loaded) / total) })
        },
      })
      const result = outcome(data)
      const blockedReason =
        result === 'Public upload — Publication blocked'
          ? data.publication_block_reason ||
            'Organization eligibility or verification blocked publication.'
          : null
      update(id, {
        stage: result.endsWith('failed') ? 'Failed' : 'Completed',
        result,
        scan: scanLabel(data),
        notice: data.validation?.duplicate
          ? 'This replacement is identical to an earlier version.'
          : null,
        error: result.endsWith('failed') || data.scan_status === 'requires_review'
          ? data.validation?.action || data.screening_summary
          : blockedReason,
      })
    } catch (err) {
      update(id, {
        stage: 'Failed',
        error: err.message,
        result: 'Request failed',
      })
    } finally {
      done = true
      controller.abort()
      clearTimeout(timer)
      uploads.current.delete(controller)
    }
  }
  async function run(rows) {
    if (active.current || !rows.length) return
    if (
      rows.some((r) => r.intended_visibility === 'public') &&
      !confirm(
        'Publish the selected public files automatically if their security checks pass?',
      )
    )
      return
    active.current = true
    setBusy(true)
    setNotice('')
    const pending = rows.slice()
    async function worker() {
      while (active.current && pending.length) {
        const row = pending.shift()
        if (!cancelled.current.has(row.id)) await upload(row)
      }
    }
    try {
      await Promise.all(
        Array.from(
          { length: Math.min(rows.length, limits.data.concurrency) },
          worker,
        ),
      )
    } finally {
      cancelled.current.clear()
      if (active.current) onComplete?.()
      active.current = false
      setBusy(false)
    }
  }
  const waiting = queue.filter((r) => r.stage === 'Waiting')
  const summary = queue.reduce((counts, row) => {
    if (row.result) counts[row.result] = (counts[row.result] || 0) + 1
    return counts
  }, {})
  return (
    <form
      className="panel stack"
      onSubmit={(e) => {
        e.preventDefault()
        run(waiting)
      }}
    >
      <Feedback state={limits} />
      {limits.data && (
        <div
          className="drop"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault()
            add(e.dataTransfer.files)
          }}
        >
          <label>
            <strong>
              {slug
                ? 'Submit files privately'
                : 'Drop files here or choose from your device'}
            </strong>
            <input
              aria-label="Choose files"
              type="file"
              multiple
              accept={formats}
              disabled={busy}
              onChange={(e) => {
                add(e.target.files)
                e.target.value = ''
              }}
            />
          </label>
          <p className="muted">
            PDF, DOCX, PNG, JPG, JPEG, WEBP, BMP or TIFF ·{' '}
            {formatBytes(limits.data.bytes)} each · Up to {limits.data.files}{' '}
            files
          </p>
        </div>
      )}
      {notice && <p role="alert">{notice}</p>}
      {queue.map((row) => (
        <div className="panel stack queue-item" key={row.id}>
          <div className="spread">
            <div>
              <strong>{row.file.name}</strong>
              <p className="muted">
                {row.file.name.split('.').pop().toUpperCase()} ·{' '}
                {formatBytes(row.file.size)} ·{' '}
                {slug ? 'Private submission' : row.intended_visibility} ·{' '}
                {categories.find((c) => c.id === row.category_id)?.name ||
                  'Uncategorized'}
              </p>
            </div>
            <div className="actions">
              {row.stage === 'Failed' && !busy && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => run([row])}
                >
                  Retry
                </button>
              )}
              {(!busy || row.stage === 'Waiting') && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => remove(row.id)}
                >
                  <X />
                  {busy ? 'Cancel' : 'Remove'}
                </button>
              )}
            </div>
          </div>
          {row.stage === 'Waiting' && !busy && !slug && (
            <div className="queue-fields">
              {canPublish && (
                <label className="field">
                  Visibility
                  <select
                    value={row.intended_visibility}
                    onChange={(e) =>
                      update(row.id, { intended_visibility: e.target.value })
                    }
                  >
                    <option value="internal">Internal document</option>
                    <option value="public">Public document</option>
                  </select>
                </label>
              )}
              <DocumentFields
                fields={row}
                patch={(p) => update(row.id, p)}
                categories={categories}
                publish={row.intended_visibility === 'public'}
              />
            </div>
          )}
          <p role="status">
            <strong>{row.stage}</strong>
            {row.result ? ' · ' + row.result : ''}
            {row.scan ? ' · Sentinel ' + row.scan : ''}
          </p>
          {row.stage === 'Uploading' && row.progress != null && (
            <label>
              File transfer {row.progress}%
              <progress value={row.progress} max="100" />
            </label>
          )}
          {row.notice && <p role="status">{row.notice}</p>}
          {row.error && <p role="alert">{row.error}</p>}
        </div>
      ))}
      {!busy && Object.keys(summary).length > 0 && (
        <p role="status">
          {Object.entries(summary)
            .map(([name, n]) => name + ' ' + n)
            .join(' · ')}
        </p>
      )}
      {waiting.length > 0 && !busy && (
        <button className="btn primary">
          <Upload />
          Upload {waiting.length} {waiting.length === 1 ? 'file' : 'files'}
        </button>
      )}
    </form>
  )
}
