import {Directory} from '../../features/exchange/Lists'
import {useResource} from '../../hooks/useResource'
import { Report } from '../Workspaces'
import { DocumentUploadQueue } from '../../features/documents/DocumentUploadQueue'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'
import { useEffect, useState, useRef } from 'react'
import {
  ArrowLeft,
  Building2,
  Download,
  ExternalLink,
  FileText,
  Loader2,
  Mail,
  Search,
  MessagesSquare,
} from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import {
  askPublicQuestion,
  fetchPublicOrganizationDocuments,
  fetchPublicOrganizationProfile,
} from '../../services/api/public'
import { Button } from '../../components/ui/Button'

export function PublicOrganizationPage() {
  const { slug } = useParams()
  const [tab,choose]=useState('Overview')
  const requests=useResource('/api/exchange/available?org='+encodeURIComponent(slug))
  const { isAuthenticated } = useAuth()
  const { organizations } = useOrganization()
  const [submitting, setSubmitting] = useState(false)
  const [mounted, setMounted] = useState(false)
  const [org, setOrg] = useState(null)
  const [docs, setDocs] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [sort, setSort] = useState('newest')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  // Scoped AI Q&A
  const [question, setQuestion] = useState('')
  const [aiResult, setAiResult] = useState(null)
  const pending = useRef(null)
  const [asking, setAsking] = useState(false)

  async function loadProfileAndDocs(
    nextPage = 1,
    qVal = query,
    catVal = categoryId,
    sortVal = sort,
  ) {
    pending.current?.abort()
    const controller = new AbortController()
    pending.current = controller
    setLoading(true)
    setError('')
    try {
      const [profile, docPage] = await Promise.all([
        fetchPublicOrganizationProfile(slug, controller.signal),
        fetchPublicOrganizationDocuments(
          slug,
          {
            q: qVal.trim() || undefined,
            category_id: catVal || undefined,
            sort: sortVal,
            page: nextPage,
            page_size: 12,
          },
          controller.signal,
        ),
      ])
      if (controller.signal.aborted) return
      setOrg(profile)
      setDocs(docPage.items || [])
      setTotal(docPage.total || 0)
      setPage(nextPage)
    } catch (err) {
      if (controller.signal.aborted) return
      setOrg(null)
      setDocs([])
      setError(err.message || 'Public organization portal not found.')
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  useEffect(() => {
    const timer = setTimeout(() => loadProfileAndDocs(1, '', '', 'newest'), 0)
    return () => {
      clearTimeout(timer)
      pending.current?.abort()
    }
  }, [slug])

  async function handleAsk(e) {
    e.preventDefault()
    if (question.trim().length < 3) return
    setError('')
    setAsking(true)
    setAiResult(null)
    try {
      const res = await askPublicQuestion({
        question: question.trim(),
        organizationSlug: slug,
      })
      setAiResult(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setAsking(false)
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / 12))

  if (loading && !org) {
    return (
      <section className="mx-auto max-w-6xl px-4 py-8">
        <div className="h-44 rounded-md border border-line bg-surface animate-pulse" />
      </section>
    )
  }

  if (error && !org) {
    return (
      <section className="mx-auto max-w-4xl px-4 py-10 text-center space-y-4">
        <p className="text-danger">{error}</p>
        <Button to="/explore" variant="secondary">
          Back to Explore Organizations
        </Button>
      </section>
    )
  }

  return (
    <section className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8 space-y-6">
      <Link
        to="/explore"
        className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Explore Organizations
      </Link>

      {/* Organization Header */}
      <div className="rounded-md border border-line bg-surface p-6 sm:p-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-4">
          {org.logo_url ? (
            <img
              src={org.logo_url}
              alt={org.name}
              className="h-14 w-14 rounded-md border border-line object-cover"
            />
          ) : (
            <div className="flex h-14 w-14 items-center justify-center rounded-md border border-teal-500/30 bg-teal-500/10 text-brand shrink-0">
              <Building2 className="h-7 w-7" />
            </div>
          )}
          <div className="space-y-1.5">
            <h1 className="text-2xl font-bold text-ink">{org.name}</h1>
            <p className="text-xs text-muted">
              {org.industry} ·{' '}
              <span className="font-mono text-brand">
                {org.organization_id}
              </span>{' '}
              · {org.published_document_count} published document(s)
            </p>
            <p className="text-sm text-muted max-w-2xl">
              {org.description || 'Verified organization portal on TrustDesk.'}
            </p>
            <div className="flex flex-wrap gap-4 pt-1 text-xs text-muted">
              {org.website && (
                <a
                  href={org.website}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-brand hover:text-brand"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  Website
                </a>
              )}
              {org.public_contact_email && (
                <a
                  href={`mailto:${org.public_contact_email}`}
                  className="inline-flex items-center gap-1 text-muted hover:text-ink"
                >
                  <Mail className="h-3.5 w-3.5" />
                  {org.public_contact_email}
                </a>
              )}
            </div>
          </div>
        </div>
      </div>

      {error && <p role="alert">{error}</p>}
      <p className="text-brand">
        Verified organization / {org.organization_type}
      </p>
      <div className="actions">{['Overview','Public Documents','Open Requests'].map(x=><button key={x} className={'btn '+(x===tab?'primary':'')} onClick={()=>choose(x)}>{x}{x==='Open Requests'&&requests.data?' ('+requests.data.total+')':''}</button>)}</div>
      {tab==='Open Requests'&&<Directory slug={slug}/>}
      <div className="space-y-4" hidden={tab!=='Overview'}>
      {isAuthenticated && <Report slug={slug} />}
      {!organizations.some((o) => o.organization_id === org.organization_id) &&
        (isAuthenticated ? (
          <button
            className="btn primary"
            onClick={() => {
              setMounted(true)
              setSubmitting(!submitting)
            }}
          >
            {submitting ? 'Hide queue' : 'Submit files privately'}
          </button>
        ) : (
          <Link
            to="/login"
            className="btn primary"
            state={{ from: { pathname: '/explore/organizations/' + slug } }}
          >
            Sign in to submit files
          </Link>
        ))}
      {isAuthenticated && (
        <div hidden={!submitting}>
          {mounted && <DocumentUploadQueue slug={slug} />}
        </div>
      )}
      {/* Scoped AI Question Answering */}
      <div className="rounded-md border border-teal-500/20 bg-surface p-5 space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-ink">
          <MessagesSquare className="h-4 w-4 text-brand" />
          Ask about {org.name}&apos;s published documents
        </div>
        <form onSubmit={handleAsk} className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            placeholder="Ask a question grounded in this organization's public library..."
            required
            minLength={3}
            maxLength={600}
            aria-label="Question"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="flex-1 rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
          />
          <Button type="submit" variant="primary" size="sm" disabled={asking}>
            {asking ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Ask'}
          </Button>
        </form>
        {aiResult && (
          <div className="rounded-md border border-line bg-canvas p-4 text-xs text-ink space-y-2">
            <p className="whitespace-pre-wrap leading-relaxed">
              {aiResult.answer}
            </p>
            {aiResult.citations?.length > 0 && (
              <div className="flex flex-wrap gap-2 border-t border-line pt-2">
                {aiResult.citations.map((c) => (
                  <Link
                    key={c.citation_id}
                    to={`/explore/documents/${c.document_id}`}
                    className="rounded border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 text-brand"
                  >
                    [{c.citation_id}] {c.title} (p.{c.page})
                  </Link>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      </div>
      {tab==='Public Documents'&&<>
      {/* Filters */}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          loadProfileAndDocs(1, query, categoryId, sort)
        }}
        className="flex flex-col gap-3 sm:flex-row sm:items-center"
      >
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
          <input
            type="text"
            placeholder="Search published documents..."
            aria-label="Search published documents"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-md border border-line bg-canvas py-2 pl-9 pr-3 text-sm text-ink"
          />
        </div>
        <select
          aria-label="Category"
          value={categoryId}
          onChange={(e) => {
            setCategoryId(e.target.value)
            loadProfileAndDocs(1, query, e.target.value, sort)
          }}
          className="rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
        >
          <option value="">All Categories</option>
          {(org.categories || []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <select
          aria-label="Sort"
          value={sort}
          onChange={(e) => {
            setSort(e.target.value)
            loadProfileAndDocs(1, query, categoryId, e.target.value)
          }}
          className="rounded-md border border-line bg-canvas px-3 py-2 text-sm text-ink"
        >
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
        </select>
        <Button type="submit" variant="secondary" size="sm">
          Filter
        </Button>
      </form>

      {/* Published Documents Grid */}
      {docs.length === 0 ? (
        <div className="rounded-md border border-line bg-surface p-10 text-center text-sm text-muted">
          No published documents are currently available for your access level.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {docs.map((doc) => (
            <Link
              key={doc.document_id}
              to={`/explore/documents/${doc.document_id}`}
              className="flex flex-col justify-between rounded-md border border-line bg-surface p-5 hover:border-teal-500/40 transition-colors space-y-3"
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <span className="font-semibold text-ink flex items-center gap-1.5">
                    <FileText className="h-4 w-4 text-brand shrink-0" />
                    <span className="line-clamp-2">{doc.title}</span>
                  </span>
                  <span className="rounded bg-soft px-2 py-0.5 font-mono text-xs text-muted shrink-0">
                    {doc.file_type}
                  </span>
                </div>
                {doc.category_name && (
                  <p className="text-xs font-medium text-brand">
                    {doc.category_name}
                  </p>
                )}
                <p className="text-xs text-muted line-clamp-3">
                  {doc.description}
                </p>
              </div>
              <div className="flex items-center justify-between border-t border-line pt-3 text-xs text-muted">
                <span>
                  {doc.published_at
                    ? new Date(doc.published_at).toLocaleDateString()
                    : '—'}
                </span>
                <span className="inline-flex items-center gap-1">
                  {doc.allow_public_download ? (
                    <>
                      <Download className="h-3 w-3 text-success" />
                      Downloadable
                    </>
                  ) : (
                    'Read-only'
                  )}
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-3 pt-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={page <= 1}
            onClick={() => loadProfileAndDocs(page - 1)}
          >
            Previous
          </Button>
          <span className="text-xs text-muted">
            Page {page} of {totalPages}
          </span>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={page >= totalPages}
            onClick={() => loadProfileAndDocs(page + 1)}
          >
            Next
          </Button>
        </div>
      )}
      </>}
    </section>
  )
}
