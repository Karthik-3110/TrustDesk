import { useState } from 'react'
import { Link } from 'react-router-dom'
import { askPublicQuestion } from '../../services/api/public'

export function LibraryAssistant() {
  const [answer, setAnswer] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function ask(e) {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    setAnswer(null)
    try {
      setAnswer(
        await askPublicQuestion({ question: e.target.question.value.trim() }),
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="page stack" style={{ maxWidth: 850 }}>
      <h1>Library assistant</h1>
      <p className="muted">
        Ask a question to find relevant passages in published documents you can
        read.
      </p>
      <form className="tools" onSubmit={ask}>
        <input
          name="question"
          aria-label="Question"
          placeholder="What are the application requirements?"
          minLength={3}
          maxLength={600}
          required
        />
        <button className="btn primary" disabled={busy}>
          {busy ? 'Searching…' : 'Ask'}
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      {answer && (
        <article className="panel stack" aria-live="polite">
          <h2>{answer.question}</h2>
          {!answer.grounded && <p>{answer.answer}</p>}
          {answer.citations.map((c) => (
            <div key={c.citation_id}>
              <blockquote>{c.excerpt}</blockquote>
              <Link className="link" to={'/explore/documents/' + c.document_id}>
                {c.organization_name} · {c.title}, v{c.version_number}{c.page ? ', page ' + c.page : ''}
              </Link>
            </div>
          ))}
        </article>
      )}
    </section>
  )
}
