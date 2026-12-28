import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'

export function Modal({ title, close, children }) {
  const ref = useRef()
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      aria-label={title}
    >
      <div className="spread">
        <h2>{title}</h2>
        <button aria-label="Close" className="icon" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  )
}

export function Pager({ page, setPage, more }) {
  if (page === 1 && !more) return null
  return (
    <div className="actions">
      <button
        className="btn"
        disabled={page === 1}
        onClick={() => setPage(page - 1)}
      >
        Previous
      </button>
      Page {page}
      <button
        className="btn"
        disabled={!more}
        onClick={() => setPage(page + 1)}
      >
        Next
      </button>
    </div>
  )
}

export function Feedback({ state }) {
  if (state.loading)
    return (
      <p role="status" className="muted">
        Loading…
      </p>
    )
  return state.error ? <p role="alert">{state.error}</p> : null
}
