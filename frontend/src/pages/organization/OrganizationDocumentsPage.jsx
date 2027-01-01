import { lazy, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Upload, Files } from 'lucide-react'
import api from '../../services/api/axios'
import { useOrganization } from '../../hooks/useOrganization'
import { useResource } from '../../hooks/useResource'
import { Feedback, Pager } from '../../components/common/Controls'
import { DocumentUploadQueue } from '../../features/documents/DocumentUploadQueue'

import { formatBytes, scanLabel } from '../../features/documents/DocumentFields'
import {
  unpublishDocument,
  deleteOrganizationDocument,
  createDocumentCategory,
} from '../../services/api/documents'

const DocumentDetails = lazy(() =>
  import('../../features/documents/DocumentDetails').then((m) => ({
    default: m.DocumentDetails,
  })),
)

export function OrganizationDocumentsPage({ external = false }) {
  const { activeOrganization: org } = useOrganization()
  const [params] = useSearchParams()
  const [upload, setUpload] = useState(params.has('upload'))
  const [mounted, setMounted] = useState(upload)
  const [section, setSection] = useState(
    external
      ? 'external'
      : params.get('section') === 'review'
        ? 'review'
        : 'all',
  )
  const [category, setCategory] = useState('')
  const [order, setOrder] = useState('newest')
  const [q, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [revision, bump] = useState(0)
  const [catRevision, bumpCat] = useState(0)
  const [detail, setDetail] = useState(null)
  const [selected, setSelected] = useState([])
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const id = org.organization_id
  const base = '/api/organizations/' + id + '/documents'
  const manager = ['owner', 'admin'].includes(org.role)
  const cats = useResource(base + '/categories', catRevision)
  const docs = useResource(
    base +
      '?' +
      new URLSearchParams({
        section,
        q,
        order,
        ...(category ? { category_id: category } : {}),
        page,
        page_size: 20,
      }),
    revision,
    q ? 250 : 0,
  )
  const rows = docs.data || []
  const chosen = rows.filter((r) => selected.includes(r.document_id))
  const tabs = {
    all: 'All documents',
    published: 'Published',
    internal: 'Internal',
    drafts: 'Drafts & blocked',
    review: 'Security review',
    archived: 'Archived',
  }
  function refresh(msg = '') {
    bump((n) => n + 1)
    setSelected([])
    setNotice(msg)
    setDetail(null)
  }
  async function action(label, items) {
    if (
      busy ||
      !confirm(
        label +
          ' ' +
          items.length +
          ' document(s)? ' +
          (label === 'Delete'
            ? 'All versions will be permanently deleted.'
            : label === 'Restore'
              ? 'Restored files stay private.'
              : 'Public access will be revoked.'),
      )
    )
      return
    setBusy(true)
    setError('')
    setDetail(null)
    const failures = []
    for (const { document_id: key } of items) {
      try {
        if (label === 'Delete') await deleteOrganizationDocument(id, key)
        else if (label === 'Unpublish') await unpublishDocument(id, key)
        else
          await api.post(
            base + '/' + key + '/archive?archived=' + (label === 'Archive'),
          )
      } catch (err) {
        failures.push(key + ' — ' + err.message)
      }
    }
    setError(failures.join(' '))
    setBusy(false)
    if (page > 1 && items.length === rows.length && !failures.length)
      setPage(page - 1)
    refresh(
      items.length - failures.length + ' of ' + items.length + ' updated.',
    )
  }
  async function create(e) {
    e.preventDefault()
    const form = e.currentTarget
    if (busy) return
    setBusy(true)
    try {
      await createDocumentCategory(id, { name: form.category.value.trim() })
      form.reset()
      bumpCat((n) => n + 1)
      setNotice('Category added.')
      setError('')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  function change(set, value) {
    set(value)
    setPage(1)
    setSelected([])
    setNotice('')
    setError('')
  }
  return (
    <section className="page stack">
      <div className="spread">
        <div>
          <Link
            className="kicker"
            to={external ? '/organization/incoming' : '/organization'}
          >
            {org.name} / {external ? 'Submissions' : 'Dashboard'}
          </Link>
          <h1>{external ? 'Direct file inbox' : 'Documents'}</h1>
        </div>
        {!external && manager && (
          <Link className="link ml-auto" to="/organization/documents/knowledge">
            Manage Knowledge Base
          </Link>
        )}
        {!external && org.permissions.includes('documents.upload') && (
          <button
            className="btn primary"
            aria-expanded={upload}
            onClick={() => {
              setMounted(true)
              setUpload(!upload)
            }}
          >
            <Upload />
            {upload ? 'Hide queue' : 'Upload document'}
          </button>
        )}
      </div>
      {org.permissions.includes('documents.update') && !external && (
        <details>
          <summary className="link cursor-pointer">Add category</summary>
          <form className="tools mt-2" onSubmit={create}>
            <input
              name="category"
              required
              minLength={2}
              maxLength={80}
              aria-label="Category name"
              placeholder="Category name"
            />
            <button className="btn" disabled={busy}>
              Add category
            </button>
          </form>
        </details>
      )}
      {!external && org.permissions.includes('documents.upload') && (
        <div hidden={!upload}>
          {mounted ? (
            <DocumentUploadQueue
              org={org}
              categories={cats.data}
              onComplete={() => refresh()}
            />
          ) : null}
        </div>
      )}
      {!external && (
        <div className="tabs">
          {Object.entries(tabs).map(([key, name]) => (
            <button
              key={key}
              aria-pressed={section === key}
              onClick={() => change(setSection, key)}
            >
              {name}
            </button>
          ))}
        </div>
      )}
      <div className="tools">
        <input
          value={q}
          onChange={(e) => change(setQuery, e.target.value)}
          type="search"
          maxLength={150}
          aria-label="Search documents"
          placeholder="Search by title, file name or ID"
        />
        {!external && (
          <select
            aria-label="Filter by category"
            value={category}
            onChange={(e) => change(setCategory, e.target.value)}
          >
            <option value="">All categories</option>
            {cats.data?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        )}
        <select
          aria-label="Sort documents"
          value={order}
          onChange={(e) => change(setOrder, e.target.value)}
        >
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="name">Title A–Z</option>
          <option value="size">Largest first</option>
        </select>
      </div>
      {notice && (
        <p role="status" className="success">
          {notice}
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <Feedback state={docs} />
      <Feedback state={cats} />
      {chosen.length > 0 && (
        <div className="actions">
          <strong>{chosen.length} selected</strong>
          {[
            section === 'archived' ? 'Restore' : 'Archive',
            ...(chosen.every((d) => d.publication_status === 'published')
              ? ['Unpublish']
              : []),
            'Delete',
          ].map((label) => (
            <button
              key={label}
              className="btn"
              disabled={busy}
              onClick={() => action(label, chosen)}
            >
              {label}
            </button>
          ))}
        </div>
      )}
      {docs.data &&
        (!rows.length ? (
          <div className="panel empty">
            <Files />
            <h2>{q ? 'No matching documents' : 'No documents here yet'}</h2>
            {q ? (
              <button className="btn" onClick={() => change(setQuery, '')}>
                Clear search
              </button>
            ) : external ? (
              'Private submissions will appear here.'
            ) : section === 'all' ? (
              org.permissions.includes('documents.upload') ? (
                'Choose Upload document to get started.'
              ) : (
                'Your team has not uploaded documents yet.'
              )
            ) : (
              'Choose another section to view other files.'
            )}
          </div>
        ) : (
          <div className="directory">
            <div className="list-head doc-grid">
              <span>
                {manager && (
                  <input
                    type="checkbox"
                    aria-label="Select all on this page"
                    checked={chosen.length === rows.length}
                    onChange={(e) =>
                      setSelected(
                        e.target.checked ? rows.map((d) => d.document_id) : [],
                      )
                    }
                  />
                )}
              </span>
              <span>Document</span>
              <span>Security</span>
              <span>Visibility</span>
              <span className="doc-date">Updated</span>
              <span>Actions</span>
            </div>
            {rows.map((d) => (
              <div className="doc-grid" key={d.document_id}>
                <span>
                  {manager && (
                    <input
                      type="checkbox"
                      aria-label={'Select ' + d.filename}
                      checked={selected.includes(d.document_id)}
                      onChange={(e) =>
                        setSelected(
                          e.target.checked
                            ? [...selected, d.document_id]
                            : selected.filter((v) => v !== d.document_id),
                        )
                      }
                    />
                  )}
                </span>
                <div>
                  <button
                    className="link text-left"
                    onClick={() => setDetail(d)}
                  >
                    {d.public_title || d.filename}
                  </button>
                  <small>
                    {d.filename.split('.').pop().toUpperCase()} ·{' '}
                    {formatBytes(d.file_size_bytes)} ·{' '}
                    {d.version_number ? 'v' + d.version_number : 'Legacy'}
                  </small>
                  <small>
                    {cats.data?.find((c) => c.id === d.category_id)?.name ||
                      'Uncategorized'}
                  </small>
                </div>
                <span className={'status ' + d.scan_status}>
                  {scanLabel(d)}
                </span>
                <div className="capitalize">
                  {d.origin === 'external'
                    ? 'Submission'
                    : d.publication_status}
                  <small>
                    {d.origin === 'external'
                      ? d.review_status
                      : d.publication_status === 'published'
                        ? d.visibility === 'public_authenticated'
                          ? 'Login required'
                          : 'Anyone can read'
                        : d.intended_visibility === 'public'
                          ? 'Public requested / Private'
                          : d.publication_status === 'internal'
                            ? 'Members only'
                            : 'Private'}
                  </small>
                </div>
                <div className="doc-date">
                  {new Date(d.updated_at).toLocaleDateString()}
                </div>
                <button className="btn" onClick={() => setDetail(d)}>
                  View
                </button>
              </div>
            ))}
          </div>
        ))}
      <Pager
        page={page}
        setPage={(n) => {
          setPage(n)
          setSelected([])
        }}
        more={docs.more}
      />
      {detail && (
        <DocumentDetails
          doc={detail}
          org={org}
          categories={cats.data || []}
          close={() => setDetail(null)}
          refresh={refresh}
          action={action}
        />
      )}
    </section>
  )
}
