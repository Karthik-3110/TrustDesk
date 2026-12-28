import { Link, useParams } from 'react-router-dom'
import { useResource } from '../../hooks/useResource'
import { FilePreview } from '../../features/documents/FilePreview'
import { Feedback } from '../../components/common/Controls'

export function PublicDocumentReaderPage() {
  const { documentId } = useParams()
  const path = '/api/public/documents/' + documentId
  const state = useResource(path)
  const doc = state.data
  return (
    <section className="page stack" style={{ maxWidth: 900 }}>
      <Link
        to={
          doc ? '/explore/organizations/' + doc.organization_slug : '/explore'
        }
        className="link"
      >
        ← {doc?.organization_name || 'Explore organizations'}
      </Link>
      <Feedback state={state} />
      {state.error && (
        <Link
          className="btn"
          to="/login"
          state={{ from: { pathname: '/explore/documents/' + documentId } }}
        >
          Sign in for restricted documents
        </Link>
      )}
      {doc && (
        <>
          <div>
            <span className="kicker">
              {doc.category_name || 'Published document'} · {doc.file_type} ·
              Version {doc.version_number}
            </span>
            <h1>{doc.title}</h1>
            <p className="mt-2 muted">{doc.description}</p>
            <small>
              {doc.document_id} ·{' '}
              {new Date(doc.published_at).toLocaleDateString()} ·{' '}
              {doc.tags.join(' · ')}
            </small>
          </div>
          {doc.file_available && doc.allow_public_download && (
            <FilePreview
              path={path + '/download'}
              name={doc.title + '.' + doc.file_type.toLowerCase()}
              type={doc.content_type}
            />
          )}
          {!doc.file_available && (
            <p>
              The original file is unavailable. Contact the organization for a
              new copy.
            </p>
          )}
          <article className="panel stack">
            {doc.sections.map((s) => (
              <div key={s.chunk_index}>
                <small>Page {s.page}</small>
                <p className="whitespace-pre-wrap leading-7">{s.text}</p>
              </div>
            ))}
          </article>
        </>
      )}
    </section>
  )
}
