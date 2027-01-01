import { DocumentReport } from './SecurityReport'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Feedback, Modal } from '../../components/common/Controls'
import { useResource } from '../../hooks/useResource'
import { FilePreview } from './FilePreview'
import { DocumentFields, formatBytes, scanLabel } from './DocumentFields'
import { formats } from './DocumentUploadQueue'
import * as service from '../../services/api/documents'
import api from '../../services/api/axios'

export function DocumentDetails({
  doc,
  org,
  categories,
  close,
  refresh,
  action,
}) {
  const [reportOpen, showReport] = useState(false)
  const [expanded, expand] = useState(null)
  const [mode, setMode] = useState('details')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [fields, setFields] = useState({
    ...doc,
    public_title: doc.public_title || doc.filename,
    tags: doc.tags.join(', '),
    require_visitor_login: doc.visibility === 'public_authenticated',
  })
  const manager = ['owner', 'admin'].includes(org.role)
  const published = doc.publication_status === 'published'
  const external = doc.origin === 'external'
  const path =
    '/api/organizations/' +
    org.organization_id +
    '/documents/' +
    doc.document_id
  const versions = useResource(mode === 'versions' ? path + '/versions' : null)
  const args = [org.organization_id, doc.document_id]
  async function save(task, message) {
    if (busy || (message && !confirm(message))) return
    setBusy(true)
    setError('')
    try {
      const data = await task()
      refresh(
        data?.version_number
          ? 'Version ' + data.version_number + ' · ' + scanLabel(data)
          : 'Changes saved.',
      )
      close()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  function metadata(e) {
    e.preventDefault()
    const payload = {
      public_title: fields.public_title,
      public_description: fields.public_description || '',
      category_id: fields.category_id || null,
      tags: fields.tags.split(','),
      allow_public_download: fields.allow_public_download,
      access_mode: fields.require_visitor_login ? 'authenticated' : 'anonymous',
    }
    if (org.role === 'document_manager') {
      delete payload.allow_public_download
      delete payload.access_mode
    }
    save(
      () =>
        mode === 'publish'
          ? service.publishDocument(...args, payload)
          : service.updateDocumentMetadata(...args, payload),
      mode === 'publish' || published
        ? 'Make these changes visible to visitors?'
        : null,
    )
  }
  function upload(e) {
    e.preventDefault()
    const inputs = e.currentTarget.elements
    save(
      () =>
        service.uploadDocumentVersion(
          ...args,
          inputs.file.files[0],
          inputs.notes.value,
        ),
      published
        ? 'Replace the published file if the new version passes screening?'
        : null,
    )
  }
  return (
    <Modal title={doc.public_title || doc.filename} close={close}>
      <fieldset disabled={busy} className="stack">
        {mode !== 'details' && (
          <button
            className="link text-left"
            onClick={() => {
              setMode('details')
              setError('')
            }}
          >
            ← Document details
          </button>
        )}
        {error && <p role="alert">{error}</p>}
        {mode === 'details' && (
          <>
            <div>
              <h2>Overview</h2>
              <p>
                {doc.document_id} · {doc.filename} ·{' '}
                {formatBytes(doc.file_size_bytes)} · {doc.page_count} pages
              </p>
              <p className="muted">
                Uploaded by {doc.uploaded_by_user_id} on{' '}
                {new Date(doc.created_at).toLocaleString()} · Updated{' '}
                {new Date(doc.updated_at).toLocaleString()}
              </p>
              {external ? (
                <p>Private submission / {doc.review_status}</p>
              ) : (
                <>
                  <p>Requested visibility / {doc.intended_visibility}</p>
                  <p>
                    Current access / {doc.visibility.replaceAll('_', ' ')}{' '}
                    &middot; Publication /{' '}
                    {doc.publication_status.replaceAll('_', ' ')}
                  </p>
                </>
              )}
              {doc.intended_visibility === 'public' &&
                doc.scan_status === 'safe' &&
                doc.publication_status !== 'published' &&
                doc.publication_block_reason && (
                  <div
                    role="status"
                    className="mt-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900"
                  >
                    <p>{doc.publication_block_reason}</p>
                    {manager && (
                      <Link
                        to="/organization/settings"
                        className="mt-1 inline-block font-medium underline"
                      >
                        Manage visibility
                      </Link>
                    )}
                  </div>
                )}
            </div>
            {org.permissions.includes('sentinel.read') && (
              <details onToggle={(e) => showReport(e.currentTarget.open)}>
                <summary>Security report</summary>
                {reportOpen && (
                  <DocumentReport
                    path={path}
                    editable={
                      org.permissions.includes('documents.update') &&
                      !doc.archived
                    }
                    manager={manager}
                    save={save}
                    busy={busy}
                  />
                )}
              </details>
            )}
            {!doc.file_available && (
              <p>
                Original unavailable.{' '}
                {manager
                  ? 'Open Version history to upload a replacement.'
                  : 'Ask the organization owner to upload a replacement.'}
              </p>
            )}
            {!doc.archived && (
              <div className="actions">
                {doc.file_available && doc.scan_status === 'safe' && (
                  <button
                    className="btn primary"
                    onClick={() => setMode('preview')}
                  >
                    Preview &amp; download
                  </button>
                )}
                {external ? (
                  <>
                    {['reviewed', 'declined'].map((decision) => (
                      <button
                        className="btn"
                        key={decision}
                        onClick={() =>
                          save(
                            () =>
                              api.post(path + '/review?decision=' + decision),
                            'Update the status shown to the submitter?',
                          )
                        }
                      >
                        Mark {decision}
                      </button>
                    ))}
                  </>
                ) : (
                  <>
                    {org.role !== 'member' && (
                      <button
                        className="btn"
                        onClick={() => setMode('versions')}
                      >
                        Version history
                      </button>
                    )}
                    {org.permissions.includes('documents.update') &&
                      (manager || !published) && (
                        <button className="btn" onClick={() => setMode('edit')}>
                          Edit metadata
                        </button>
                      )}
                    {org.permissions.includes('documents.publish') && (
                      <>
                        {published ? (
                          <button
                            className="btn"
                            onClick={() => action('Unpublish', [doc])}
                          >
                            Unpublish
                          </button>
                        ) : (
                          doc.scan_status === 'safe' &&
                          doc.file_available && (
                            <button
                              className="btn"
                              onClick={() => setMode('publish')}
                            >
                              Publish
                            </button>
                          )
                        )}
                        {doc.publication_status !== 'internal' && (
                          <button
                            className="btn"
                            onClick={() =>
                              save(
                                () => service.markDocumentInternal(...args),
                                'Make this document internal and revoke public access?',
                              )
                            }
                          >
                            Make internal
                          </button>
                        )}
                      </>
                    )}
                  </>
                )}
              </div>
            )}
            {manager && (
              <div className="actions">
                <button
                  className="btn"
                  onClick={() =>
                    action(doc.archived ? 'Restore' : 'Archive', [doc])
                  }
                >
                  {doc.archived ? 'Restore' : 'Archive'}
                </button>
                <button
                  className="btn danger"
                  onClick={() => action('Delete', [doc])}
                >
                  Delete
                </button>
              </div>
            )}
          </>
        )}
        {mode === 'preview' && (
          <FilePreview
            path={path + '/preview'}
            type={doc.content_type}
            name={doc.filename}
          />
        )}
        {(mode === 'edit' || mode === 'publish') && (
          <form className="stack" onSubmit={metadata}>
            <DocumentFields
              editing
              publish={published || mode === 'publish'}
              fields={fields}
              patch={(patch) => setFields({ ...fields, ...patch })}
              categories={categories}
            />
            <button className="btn primary">
              {mode === 'publish' ? 'Publish document' : 'Save changes'}
            </button>
          </form>
        )}
        {mode === 'versions' && (
          <>
            {org.permissions.includes('documents.upload') &&
              (!published || manager) && (
                <form className="stack" onSubmit={upload}>
                  <label className="field">
                    New version
                    <input name="file" type="file" required accept={formats} />
                  </label>
                  <input
                    name="notes"
                    aria-label="Change notes"
                    placeholder="Change notes"
                    className="control"
                  />
                  <button className="btn primary">Upload new version</button>
                </form>
              )}
            <Feedback state={versions} />
            {versions.data?.map((v) => (
              <div className="panel stack" key={v.id}>
                <strong>
                  Version {v.version_number} · {v.filename}{' '}
                  {v.id === doc.current_version_id ? '(current)' : ''}
                </strong>
                <span className={'status ' + v.scan_status}>
                  {scanLabel(v)}
                </span>
                <p>{v.change_notes}</p>
                <small>{v.screening_summary}</small>
                {org.permissions.includes('sentinel.read') && (
                  <button
                    className="btn"
                    aria-expanded={expanded === v.id}
                    onClick={() => expand(expanded === v.id ? null : v.id)}
                  >
                    Security report
                  </button>
                )}
                {expanded === v.id && (
                  <DocumentReport
                    path={path}
                    version={v.id}
                    editable={org.permissions.includes('documents.update')}
                    manager={manager}
                    save={save}
                    busy={busy}
                  />
                )}
                {org.permissions.includes('documents.publish') &&
                  v.scan_status === 'safe' &&
                  v.id !== doc.current_version_id && (
                    <button
                      className="btn"
                      onClick={() =>
                        save(
                          () => service.approveDocumentVersion(...args, v.id),
                          published
                            ? 'Replace the published version?'
                            : 'Make this version current?',
                        )
                      }
                    >
                      Approve version
                    </button>
                  )}
              </div>
            ))}
          </>
        )}
      </fieldset>
    </Modal>
  )
}
