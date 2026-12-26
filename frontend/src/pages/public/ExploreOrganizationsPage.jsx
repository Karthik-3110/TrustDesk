import { useEffect, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  Building2,
  ExternalLink,
  FileText,
  Loader2,
  Search,
  Sparkles,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import {
  askPublicQuestion,
  fetchPublicOrganizations,
  globalPublicSearch,
} from '../../services/api/public'
import { Button } from '../../components/ui/Button'

export function ExploreOrganizationsPage() {
  const [orgs, setOrgs] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState('')
  const [industry, setIndustry] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  // Global document search state
  const [searchResults, setSearchResults] = useState(null)
  const [searching, setSearching] = useState(false)

  // Public AI Q&A state
  const [question, setQuestion] = useState('')
  const [aiResult, setAiResult] = useState(null)
  const [asking, setAsking] = useState(false)
  const [aiError, setAiError] = useState('')

  async function loadOrgs(nextPage = 1, qVal = query, indVal = industry) {
    setLoading(true)
    setError('')
    try {
      const data = await fetchPublicOrganizations({
        q: qVal.trim() || undefined,
        industry: indVal.trim() || undefined,
        page: nextPage,
        page_size: 9,
      })
      setOrgs(data.items || [])
      setTotal(data.total || 0)
      setPage(nextPage)
    } catch (err) {
      setError(
        err.response?.data?.detail || 'Could not load public organizations.'
      )
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadOrgs(1, '', '')
  }, [])

  async function handleSearch(e) {
    e.preventDefault()
    loadOrgs(1, query, industry)
    if (query.trim().length >= 2) {
      setSearching(true)
      try {
        const res = await globalPublicSearch(query.trim())
        setSearchResults(res)
      } catch {
        setSearchResults(null)
      } finally {
        setSearching(false)
      }
    } else {
      setSearchResults(null)
    }
  }

  async function handleAsk(e) {
    e.preventDefault()
    if (question.trim().length < 3) return
    setAsking(true)
    setAiError('')
    setAiResult(null)
    try {
      const res = await askPublicQuestion({ question: question.trim() })
      setAiResult(res)
    } catch (err) {
      setAiError(
        err.response?.data?.detail || 'Could not process your question.'
      )
    } finally {
      setAsking(false)
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / 9))

  return (
    <section className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8 space-y-8">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold text-white">Explore Organizations</h1>
        <p className="text-sm text-slate-400">
          Discover approved organizations on TrustDesk, read published documents,
          and ask grounded questions across accessible public libraries.
        </p>
      </div>

      {/* Unified Search Bar */}
      <form
        onSubmit={handleSearch}
        className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/70 p-4 sm:flex-row sm:items-center"
      >
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            placeholder="Search organizations or published document content..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
          />
        </div>
        <input
          type="text"
          placeholder="Industry / type filter"
          value={industry}
          onChange={(e) => setIndustry(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-500 sm:w-48 focus:border-blue-500 focus:outline-none"
        />
        <Button type="submit" variant="primary" size="sm" disabled={searching}>
          {searching ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Search'}
        </Button>
      </form>

      {/* Public AI Q&A Panel */}
      <div className="rounded-2xl border border-blue-500/20 bg-slate-900/70 p-6 space-y-4">
        <div className="flex items-center gap-2 text-blue-300">
          <Sparkles className="h-4 w-4" />
          <h2 className="text-sm font-semibold text-white">
            Ask Public AI (Published SAFE Documents Only)
          </h2>
        </div>
        <form onSubmit={handleAsk} className="flex flex-col gap-3 sm:flex-row">
          <input
            type="text"
            placeholder='e.g. "What is the leave policy of ABC Company?"'
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
          />
          <Button
            type="submit"
            variant="primary"
            size="sm"
            disabled={asking || question.trim().length < 3}
          >
            {asking ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Sparkles className="h-4 w-4" />
            )}
            <span>Ask</span>
          </Button>
        </form>
        {aiError && (
          <p className="text-xs text-red-300 flex items-center gap-1.5">
            <AlertCircle className="h-3.5 w-3.5" />
            {aiError}
          </p>
        )}
        {aiResult && (
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-sm text-slate-200">
            <p className="whitespace-pre-wrap leading-relaxed">
              {aiResult.answer}
            </p>
            {aiResult.citations?.length > 0 && (
              <div className="border-t border-slate-800 pt-3 space-y-1.5">
                <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
                  Sources &amp; Citations
                </p>
                <div className="flex flex-wrap gap-2">
                  {aiResult.citations.map((c) => (
                    <Link
                      key={`${c.document_id}-${c.citation_id}`}
                      to={`/explore/documents/${c.document_id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 text-xs text-blue-200 hover:bg-blue-500/20"
                    >
                      <span>[{c.citation_id}]</span>
                      <span>
                        {c.organization_name}: {c.title} (p.{c.page})
                      </span>
                    </Link>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Matching Published Documents from Global Search */}
      {searchResults?.documents?.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-lg font-semibold text-white">
            Matching Published Documents ({searchResults.documents.length})
          </h2>
          <div className="grid gap-3 md:grid-cols-2">
            {searchResults.documents.map((doc) => (
              <Link
                key={doc.document_id}
                to={`/explore/documents/${doc.document_id}`}
                className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 hover:border-blue-500/40 transition-colors space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-white truncate flex items-center gap-1.5">
                    <FileText className="h-4 w-4 text-blue-400 shrink-0" />
                    <span className="truncate">{doc.title}</span>
                  </span>
                  <span className="text-[11px] font-mono text-slate-500">
                    {doc.file_type}
                  </span>
                </div>
                <p className="text-xs text-blue-300">
                  {doc.organization_name}
                  {doc.category_name ? ` · ${doc.category_name}` : ''}
                </p>
                {doc.excerpt && (
                  <p className="text-xs text-slate-400 line-clamp-2">
                    {doc.excerpt}
                  </p>
                )}
              </Link>
            ))}
          </div>
        </div>
      )}

      {/* Organizations Directory */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-white">
            Organizations ({total})
          </h2>
        </div>

        {error && (
          <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300">
            {error}
          </div>
        )}

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-44 rounded-2xl border border-slate-800 bg-slate-900/60 animate-pulse"
              />
            ))}
          </div>
        ) : orgs.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-center text-sm text-slate-400">
            No public organizations match your filters.
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {orgs.map((org) => (
              <div
                key={org.organization_id}
                className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/70 p-5 hover:border-blue-500/40 transition-colors space-y-4"
              >
                <div className="space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      {org.logo_url ? (
                        <img
                          src={org.logo_url}
                          alt={org.name}
                          className="h-10 w-10 rounded-xl border border-slate-700 object-cover"
                        />
                      ) : (
                        <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-500/10 text-blue-400">
                          <Building2 className="h-5 w-5" />
                        </div>
                      )}
                      <div>
                        <h3 className="font-semibold text-white">{org.name}</h3>
                        <p className="text-[11px] text-slate-400">
                          {org.industry}
                        </p>
                      </div>
                    </div>
                  </div>
                  <p className="text-xs text-slate-400 line-clamp-3">
                    {org.description || 'Verified organization on TrustDesk.'}
                  </p>
                </div>

                <div className="flex items-center justify-between border-t border-slate-800 pt-3 text-xs">
                  <span className="text-slate-400">
                    {org.published_document_count} published doc(s)
                  </span>
                  <div className="flex items-center gap-3">
                    {org.website && (
                      <a
                        href={org.website}
                        target="_blank"
                        rel="noreferrer"
                        className="text-slate-400 hover:text-white"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                    <Link
                      to={`/explore/organizations/${org.slug}`}
                      className="inline-flex items-center gap-1 font-medium text-blue-400 hover:text-blue-300"
                    >
                      Open
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </div>
              </div>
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
              onClick={() => loadOrgs(page - 1)}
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
              onClick={() => loadOrgs(page + 1)}
            >
              Next
            </Button>
          </div>
        )}
      </div>
    </section>
  )
}
