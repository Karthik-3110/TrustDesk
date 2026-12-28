import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Building2, ChevronRight, FileText, Search } from 'lucide-react'
import { useResource } from '../../hooks/useResource'
import { Feedback, Pager } from '../../components/common/Controls'

export function Directory() {
  const [q, setQ] = useState('')
  const [industry, setIndustry] = useState('')
  const [page, setPage] = useState(1)
  const [retry, setRetry] = useState(0)
  const orgs = useResource(
    '/api/public/organizations?' +
      new URLSearchParams({ q: q.trim(), industry, page, page_size: 12 }),
    retry,
    250,
  )
  const docs = useResource(
    q.trim() ? '/api/public/search?q=' + encodeURIComponent(q.trim()) : null,
    retry,
    250,
  )
  return (
    <div className="stack">
      <form
        className="tools"
        role="search"
        onSubmit={(e) => {
          e.preventDefault()
          setPage(1)
        }}
      >
        <Search className="desktop text-muted" />
        <input
          type="search"
          maxLength="150"
          aria-label="Search library"
          placeholder="Search names, titles or contents"
          value={q}
          onChange={(e) => {
            setQ(e.target.value)
            setPage(1)
          }}
        />
        <input
          type="search"
          className="industry"
          aria-label="Filter organizations by industry"
          placeholder="Industry"
          maxLength="100"
          value={industry}
          onChange={(e) => {
            setIndustry(e.target.value)
            setPage(1)
          }}
        />
      </form>
      <Feedback state={docs} />
      {docs.data && (
        <div className="directory">
          <div className="list-head">Documents across all industries</div>
          {docs.data.documents.map((doc) => (
            <Link
              className="row"
              key={doc.document_id}
              to={'/explore/documents/' + doc.document_id}
            >
              <FileText className="text-brand" />
              <div className="growcol">
                <strong>{doc.title}</strong>
                <p className="muted">
                  {doc.organization_name} · {doc.file_type}
                </p>
                {doc.excerpt}
              </div>
              <ChevronRight size={16} />
            </Link>
          ))}
          {!docs.data.documents.length && (
            <p className="p-4 muted">No matching documents.</p>
          )}
        </div>
      )}
      <Feedback state={orgs} />
      {(orgs.error || docs.error) && (
        <button className="btn" onClick={() => setRetry(retry + 1)}>
          Try again
        </button>
      )}
      {orgs.data && (
        <>
          <div className="directory">
            <div className="list-head">
              <span className="growcol">Organizations ({orgs.data.total})</span>
              <span>Published documents</span>
            </div>
            {orgs.data.items.map((org) => (
              <Link
                className="row"
                to={'/explore/organizations/' + org.slug}
                key={org.organization_id}
              >
                <div className="avatar">
                  {org.logo_url ? (
                    <img
                      alt=""
                      loading="lazy"
                      referrerPolicy="no-referrer"
                      src={org.logo_url}
                    />
                  ) : (
                    org.name.slice(0, 1).toUpperCase()
                  )}
                </div>
                <div className="growcol">
                  <strong>{org.name}</strong>
                  <p className="muted">
                    Verified / {org.industry || org.organization_type}
                  </p>
                </div>
                <span>{org.published_document_count}</span>
                <ChevronRight size={16} className="text-muted" />
              </Link>
            ))}
            {!orgs.data.items.length && (
              <div className="empty">
                <Building2 />
                <h2>
                  {q || industry
                    ? 'No matching organizations'
                    : 'No public organizations yet'}
                </h2>
                {q || industry ? (
                  <button
                    className="btn"
                    onClick={() => {
                      setQ('')
                      setIndustry('')
                      setPage(1)
                    }}
                  >
                    Clear filters
                  </button>
                ) : (
                  <p>
                    Verified organizations appear here when they enable
                    discovery.
                  </p>
                )}
              </div>
            )}
          </div>
          <Pager
            page={page}
            setPage={setPage}
            more={page * 12 < orgs.data.total}
          />
        </>
      )}
    </div>
  )
}

export function ExploreOrganizationsPage() {
  return (
    <section className="page stack">
      <h1>Explore organizations</h1>
      <Directory />
    </section>
  )
}
