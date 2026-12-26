import { useEffect, useState } from 'react'
import {
  ArrowLeft,
  Building2,
  Download,
  ExternalLink,
  FileText,
  Loader2,
  Mail,
  Search,
  Sparkles,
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
  const [asking, setAsking] = useState(false)

  async function loadProfileAndDocs(
    nextPage = 1,
    qVal = query,
    catVal = categoryId,
    sortVal = sort
  ) {
    setLoading(true)
    setError('')
    try {
      const [profile, docPage] = await Promise.all([
        fetchPublicOrganizationProfile(slug),
        fetchPublicOrganizationDocuments(slug, {
          q: qVal.trim() || undefined,
          category_id: catVal || undefined,
          sort: sortVal,
          page: nextPage,
          page_size: 12,
        }),
      ])
      setOrg(profile)
      setDocs(docPage.items || [])
      setTotal(docPage.total || 0)
      setPage(nextPage)
    } catch (err) {
      setError(
        err.response?.data?.detail || 'Public organization portal not found.'
      )
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadProfileAndDocs(1, '', '', 'newest')
  }, [slug])

  async function handleAsk(e) {
    e.preventDefault()
    if (question.trim().length < 3) return
    setAsking(true)
    setAiResult(null)
    try {
      const res = await askPublicQuestion({
        question: question.trim(),
        organizationSlug: slug,
      })
      setAiResult(res)
    } finally {
      setAsking(false)
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / 12))

  if (loading && !org) {
    return (
      <section className="mx-auto max-w-6xl px-4 py-12">
        <div className="h-44 rounded-2xl border border-slate-800 bg-slate-900/60 animate-pulse" />
      </section>
    )
  }

  if (error && !org) {
    return (
      <section className="mx-auto max-w-4xl px-4 py-16 text-center space-y-4">
        <p className="text-red-300">{error}</p>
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
        className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Explore Organizations
      </Link>

      {/* Organization Header */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-4">
          {org.logo_url ? (
            <img
              src={org.logo_url}
              alt={org.name}
              className="h-14 w-14 rounded-2xl border border-slate-700 object-cover"
            />
          ) : (
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-blue-500/30 bg-blue-500/10 text-blue-400 shrink-0">
              <Building2 className="h-7 w-7" />
            </div>
          )}
          <div className="space-y-1.5">
            <h1 className="text-2xl font-bold text-white">{org.name}</h1>
            <p className="text-xs text-slate-400">
              {org.industry} ·{' '}
              <span className="font-mono text-blue-300">
                {org.organization_id}
              </span>{' '}
              · {org.published_document_count} published document(s)
            </p>
            <p className="text-sm text-slate-300 max-w-2xl">
              {org.description || 'Verified organization portal on TrustDesk.'}
            </p>
            <div className="flex flex-wrap gap-4 pt-1 text-xs text-slate-400">
              {org.website && (
                <a
                  href={org.website}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  Website
                </a>
              )}
              {org.public_contact_email && (
                <a
                  href={`mailto:${org.public_contact_email}`}
                  className="inline-flex items-center gap-1 text-slate-300 hover:text-white"
                >
                  <Mail className="h-3.5 w-3.5" />
                  {org.public_contact_email}
                </a>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Scoped AI Question Answering */}
      <div className="rounded-2xl border border-blue-500/20 bg-slate-900/70 p-5 space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-white">
          <Sparkles className="h-4 w-4 text-blue-400" />
          Ask AI about {org.name}&apos;s published documents
        </div>
        <form onSubmit={handleAsk} className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            placeholder="Ask a question grounded in this organization's public library..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <Button type="submit" variant="primary" size="sm" disabled={asking}>
            {asking ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Ask'}
          </Button>
        </form>
        {aiResult && (
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-xs text-slate-200 space-y-2">
            <p className="whitespace-pre-wrap leading-relaxed">
              {aiResult.answer}
            </p>
            {aiResult.citations?.length > 0 && (
              <div className="flex flex-wrap gap-2 border-t border-slate-800 pt-2">
                {aiResult.citations.map((c) => (
                  <Link
                    key={c.citation_id}
                    to={`/explore/documents/${c.document_id}`}
                    className="rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-blue-200"
                  >
                    [{c.citation_id}] {c.title} (p.{c.page})
                  </Link>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Filters */}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          loadProfileAndDocs(1, query, categoryId, sort)
        }}
        className="flex flex-col gap-3 sm:flex-row sm:items-center"
      >
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            placeholder="Search published documents..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-sm text-white"
          />
        </div>
        <select
          value={categoryId}
          onChange={(e) => {
            setCategoryId(e.target.value)
            loadProfileAndDocs(1, query, e.target.value, sort)
          }}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          <option value="">All Categories</option>
          {(org.categories || []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <select
          value={sort}
          onChange={(e) => {
            setSort(e.target.value)
            loadProfileAndDocs(1, query, categoryId, e.target.value)
          }}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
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
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-center text-sm text-slate-400">
          No published documents are currently available for your access level.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {docs.map((doc) => (
            <Link
              key={doc.document_id}
              to={`/explore/documents/${doc.document_id}`}
              className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/70 p-5 hover:border-blue-500/40 transition-colors space-y-3"
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <span className="font-semibold text-white flex items-center gap-1.5">
                    <FileText className="h-4 w-4 text-blue-400 shrink-0" />
                    <span className="line-clamp-2">{doc.title}</span>
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300 shrink-0">
                    {doc.file_type}
                  </span>
                </div>
                {doc.category_name && (
                  <p className="text-[11px] font-medium text-blue-300">
                    {doc.category_name}
                  </p>
                )}
                <p className="text-xs text-slate-400 line-clamp-3">
                  {doc.description}
                </p>
              </div>
              <div className="flex items-center justify-between border-t border-slate-800 pt-3 text-[11px] text-slate-500">
                <span>
                  {doc.published_at
                    ? new Date(doc.published_at).toLocaleDateString()
                    : '—'}
                </span>
                <span className="inline-flex items-center gap-1">
                  {doc.allow_public_download ? (
                    <>
                      <Download className="h-3 w-3 text-emerald-400" />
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
          <span className="text-xs text-slate-400">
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
    </section>
  )
}
