import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Feedback, Pager } from '../../components/common/Controls'
import { useResource } from '../../hooks/useResource'

export function OutsiderPage() {
  const [page, setPage] = useState(1)
  const [retry, setRetry] = useState(0)

  const result = useResource('/api/me/submissions?page=' + page, retry)
  return (
    <section className="page stack">
      <div className="spread">
        <div>
          <Link className="link" to="/my-submissions">
            My Submissions
          </Link>
          <h1>Direct uploads</h1>
        </div>
        <Link className="btn primary" to="/explore">
          Find an organization
        </Link>
      </div>
      <Feedback state={result} />
      {result.data?.length === 0 && (
        <p className="panel">
          No submissions yet. Open an organization’s public page to send a
          private file.
        </p>
      )}
      {result.data?.slice(0, 20).map((doc) => (
        <div className="panel spread" key={doc.id}>
          <div>
            <strong>{doc.filename}</strong>
            <p className="muted">
              {doc.name} · {new Date(doc.created_at).toLocaleString()}
            </p>
          </div>
          <span className={'status ' + doc.scan_status}>
            {doc.extraction_status === 'completed'
              ? doc.scan_status.replaceAll('_', ' ')
              : 'Could not read file'}
          </span>
          <span className="capitalize">{doc.review_status}</span>
        </div>
      ))}
      <div className="spread">
        <button
          className="btn"
          onClick={() => {
            setRetry(retry + 1)
          }}
        >
          Refresh
        </button>
        <Pager page={page} setPage={setPage} more={result.data?.length > 20} />
      </div>
    </section>
  )
}
