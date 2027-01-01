import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import {
  BookOpen,
  MessageSquarePlus,
  Send,
  Square,
  Sparkles,
} from 'lucide-react'
import api from '../../services/api/axios'
import { useAuth } from '../../hooks/useAuth'
import { useResource } from '../../hooks/useResource'

const chats = '/api/ai/conversations'
const loadAnswer = () => import('./Answer')
const Answer = lazy(loadAnswer)
const errors = {
  401: 'Sign in again to continue.',
  403: 'You do not have permission to view this information.',
  404: 'This organization or conversation is unavailable.',
  409: 'The information changed. Please ask again.',
  422: 'Check your question and try again.',
  429: 'Too many requests. Please wait a moment.',
}
const date = (value) => new Date(value).toLocaleString()
const cite = (s) =>
  s.title + ' · v' + s.version + (s.page ? ' · p. ' + s.page : '')

async function stream(body, signal, progress) {
  const { data } = await api.post('/api/ai/stream', body, {
    signal,
    adapter: 'fetch',
    responseType: 'stream',
    timeout: 100000,
  })
  const reader = data.pipeThrough(new TextDecoderStream()).getReader()
  const cancel = () => void reader.cancel().catch(() => {})
  signal.addEventListener('abort', cancel)
  let pending = ''
  try {
    while (!signal.aborted) {
      const { value = '', done } = await reader.read()
      const lines = (pending + value).split('\n')
      pending = done ? '' : lines.pop()
      if (pending.length > 2_000_000) break
      for (const line of lines) {
        if (!line.trim()) continue
        const { progress: step, result, error } = JSON.parse(line)
        if (error) throw new Error('Service unavailable', { cause: 'service' })
        if (typeof step === 'string') progress(step)
        if (result) {
          if (result.question !== body.question || !result.answer?.trim() || !Array.isArray(result.sources))
            throw new SyntaxError()
          return result
        }
      }
      if (done) break
    }
    throw new SyntaxError()
  } finally {
    signal.removeEventListener('abort', cancel)
    cancel()
    try {
      reader.releaseLock()
    } catch {
      // Stream may already be released or cancelling after abort
    }
  }
}

function RequestCard({ item, choose }) {
  return (
    <div className="rounded-lg border border-line p-4 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <strong>{item.title}</strong>
        <span className="text-xs font-medium text-brand">
          {item.code} · {item.status}
        </span>
      </div>
      {item.description && (
        <p className="text-muted text-xs">{item.description}</p>
      )}
      {item.start && (
        <div>
          Opens · <time dateTime={item.start}>{date(item.start)}</time>
        </div>
      )}
      <div>
        Deadline ·{' '}
        {item.deadline ? (
          <time dateTime={item.deadline}>
            {new Date(item.deadline).toLocaleString(undefined, {
              dateStyle: 'medium',
              timeStyle: 'long',
            })}
          </time>
        ) : (
          'Not specified'
        )}
      </div>
      <div className="actions">
        <Link className="btn" to={item.link}>
          View request
        </Link>
        {item.can_apply && (
          <Link className="btn primary" to={item.link}>
            Apply now
          </Link>
        )}
        {choose && (
          <button
            type="button"
            className="btn"
            onClick={() => choose(item.code)}
          >
            Choose {item.code}
          </button>
        )}
      </div>
    </div>
  )
}

function Response({ params, message: m, preview, notice, follow }) {
  const grouped = m.sources.reduce((acc, source) => {
    const key = source.document
    if (!acc[key]) acc[key] = []
    acc[key].push(source)
    return acc
  }, {})
  const [feedback, vote] = useState(m.helpful)
  async function rate(helpful) {
    try {
      await api.post('/api/ai/messages/' + m.id + '/feedback?' + params, {
        helpful,
      })
      vote(helpful)
      notice('Feedback saved')
    } catch (e) {
      notice(e.message)
    }
  }
  return (
    <article className="space-y-3 py-4 text-sm [overflow-wrap:anywhere]">
      <p className="ml-auto w-fit max-w-[90%] rounded-xl bg-teal-500/10 px-4 py-3 whitespace-pre-wrap">
        {m.question}
      </p>
      <div className="flex gap-2 items-center text-muted text-xs">
        <Sparkles size={15} className="text-brand" />
        {m.label || 'Assistant'} &middot; {date(m.created)}
      </div>
      <Suspense fallback={<p>{m.answer}</p>}>
        <Answer message={m} preview={preview} />
      </Suspense>
      {m.clarify && follow && (
        <div className="actions">
          {m.sources.map((s) => (
            <button
              className="btn"
              key={s.id}
              onClick={() => follow(m.question, s.document)}
            >
              {s.title}
            </button>
          ))}
        </div>
      )}
      {m.cards?.map((item) => (
        <RequestCard
          key={item.id}
          item={item}
          choose={m.cards.length > 1 ? follow : null}
        />
      ))}
      {!!m.sources.length && (
        <details className="rounded-lg border border-line px-3 py-2">
          <summary className="cursor-pointer text-xs font-semibold text-brand">
            Sources ({Object.keys(grouped).length})
          </summary>
          {Object.values(grouped).map((group) => (
            <div
              key={group[0].document}
              className="mt-2 space-y-1 border-t border-line pt-2"
            >
              <strong>{group[0].title}</strong>
              {group.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  className="flex w-full gap-2 text-left text-sm text-brand hover:underline"
                  onClick={() => preview(s, m.question)}
                >
                  [{m.sources.indexOf(s) + 1}] Preview{' '}
                  {s.page ? 'page ' + s.page : 'passage'} &middot; v{s.version}
                </button>
              ))}
              <Link
                className="text-xs underline"
                to={'/explore/documents/' + group[0].document}
              >
                Open document
              </Link>
            </div>
          ))}
        </details>
      )}
      <div className="actions text-xs text-muted">
        <button
          type="button"
          onClick={() =>
            navigator.clipboard
              .writeText(m.answer)
              .then(() => notice('Copied'))
              .catch(() => notice('Copy unavailable'))
          }
        >
          Copy
        </button>
        {m.id &&
          [true, false].map((v) => (
            <button
              type="button"
              key={String(v)}
              className={feedback === v ? 'text-brand font-semibold' : ''}
              aria-pressed={feedback === v}
              onClick={() => rate(v)}
            >
              {v ? 'Helpful' : 'Unhelpful'}
            </button>
          ))}
      </div>
    </article>
  )
}

function History({ params, revision, select, current, disabled, notify }) {
  const [q, search] = useState('')
  const [page, move] = useState(1)
  const { data, error, loading } = useResource(
    chats + '?' + params + '&page=' + page + '&q=' + encodeURIComponent(q),
    revision,
    250,
  )
  async function change(c, remove) {
    try {
      if (remove) {
        if (!confirm('Delete this conversation?')) return
        await api.delete(chats + '/' + c.id + '?' + params)
      } else {
        const title = prompt('Conversation name', c.title)?.trim()
        if (!title) return
        await api.patch(chats + '/' + c.id + '?' + params, { title })
      }
      select(remove && current === c.id ? null : current, true)
    } catch (e) {
      notify(e.message)
    }
  }
  return (
    <fieldset disabled={disabled} className="min-w-0 space-y-3">
      <label className="field">
        <input
          type="search"
          placeholder="Search conversations"
          maxLength={90}
          value={q}
          onChange={(e) => {
            search(e.target.value)
            move(1)
          }}
        />
      </label>
      <div className="max-h-40 overflow-y-auto md:max-h-[55vh] space-y-2">
        {loading
          ? 'Loading…'
          : error || (!data?.length ? 'No conversations yet' : null)}
        {data?.map((c) => (
          <div
            key={c.id}
            className={
              'p-2 rounded-md text-xs ' +
              (current === c.id ? 'bg-teal-500/10' : '')
            }
          >
            <button
              type="button"
              className="text-left block w-full truncate font-medium"
              onClick={() => select(c.id)}
            >
              {c.title}
            </button>
            <small>{date(c.updated)}</small>
            <div className="actions text-muted">
              <button type="button" onClick={() => change(c, false)}>
                Rename
              </button>
              <button type="button" onClick={() => change(c, true)}>
                Delete
              </button>
            </div>
          </div>
        ))}
      </div>
      <div className="actions text-xs">
        {page > 1 && (
          <button type="button" onClick={() => move(page - 1)}>
            Previous
          </button>
        )}
        {data?.length === 20 && (
          <button type="button" onClick={() => move(page + 1)}>
            More chats
          </button>
        )}
      </div>
    </fieldset>
  )
}

export default function Assistant({ profile, requests, latest }) {
  const { isAuthenticated: signed } = useAuth()
  const org = profile.organization_id
  const context = { org, scope: 'public' }
  const [history, toggle] = useState(false)
  const prompts = [
    'What does this organization do?',
    ...(requests
      ? [
          'Which applications are open?',
          'What documents are required?',
          'What is the application deadline?',
          'How can I apply?',
        ]
      : []),
    ...(latest ? [('Summarize ' + latest.title).slice(0, 600)] : []),
  ]
  const params = new URLSearchParams(context).toString()
  const [chat, setChat] = useState(null),
    [messages, setMessages] = useState([]),
    [draft, write] = useState(''),
    [progress, status] = useState(''),
    [error, fail] = useState(''),
    [note, notify] = useState(''),
    [consent, allow] = useState(false),
    [revision, bump] = useState(0),
    [source, show] = useState(null),
    [page, move] = useState(1),
    [more, older] = useState(false)
  const [sending, setSending] = useState('')
  const retry = useRef(), pending = useRef(),
    end = useRef(),
    dialog = useRef(),
    previewRequest = useRef()
  useEffect(
    () => () => {
      pending.current?.abort()
      pending.current = null
      previewRequest.current?.abort()
    },
    [],
  )
  useEffect(() => {
    if (messages.length || progress)
      end.current?.scrollIntoView({ block: 'nearest' })
  }, [messages, progress])
  async function select(id, changed = false, p = 1) {
    if (pending.current) return
    retry.current = null
    if (changed) {
      bump((n) => n + 1)
      if (id === chat) return
    }
    previewRequest.current?.abort()
    dialog.current?.close()
    if (p === 1) {
      setMessages([])
      write('')
      setChat(id)
      older(false)
      allow(false)
    }
    fail('')
    notify('')
    if (!id) return
    const ctrl = (pending.current = new AbortController())
    status('Opening conversation')
    try {
      const { data } = await api.get(
        chats + '/' + id + '?' + params + '&page=' + p,
        {
          signal: ctrl.signal,
        },
      )
      if (ctrl.signal.aborted) return
      move(p)
      older(data.length === 20)
      setMessages((old) => (p === 1 ? data : [...data, ...old]))
    } catch (e) {
      if (pending.current !== ctrl) return
      if (p === 1) setChat(null)
      if (!ctrl.signal.aborted) {
        retry.current = { open: id, page: p }
        fail(errors[e.status] || 'Could not load messages. Please retry.')
      } else notify('Request cancelled.')
    } finally {
      if (pending.current === ctrl) {
        pending.current = null
        status('')
      }
    }
  }

  async function send(value, documentId = null) {
    const question = value.trim()
    if (question.length < 2 || pending.current || progress) return
    const controller = new AbortController()
    const { signal } = controller
    pending.current = controller
    const attempt = retry.current?.question === question && !documentId
      ? retry.current
      : { question, documentId, requestId: crypto.randomUUID?.() }
    retry.current = null
    setSending(question)
    write('')
    fail('')
    notify('')
    void loadAnswer().catch(() => {})
    status('Connecting')
    let id = chat
    let expired = false
    // Also bounds time spent waiting for a token or a stalled response body.
    const timer = setTimeout(() => {
      expired = true
      controller.abort()
    }, 95000)
    const cancelled = new Promise((_, reject) => {
      signal.addEventListener('abort', () => reject(signal.reason), { once: true })
    })
    try {
      if (signed && !id) {
        const response = await Promise.race([api.post(chats, context, { signal }), cancelled])
        signal.throwIfAborted()
        id = response.data.id
        setChat(id)
      }
      const last = messages.at(-1)
      const recent = []
      if (!signed) {
        for (const m of messages.slice(-6).reverse()) {
          if (m.cards?.length) break
          for (const s of m.sources) if (!recent.includes(s.document)) recent.push(s.document)
          if (recent.length >= 2) break
        }
      }
      let lastSources = null
      for (let i = messages.length - 1; i >= 0; i -= 1) {
        if (messages[i].sources?.length) {
          lastSources = messages[i].sources
          break
        }
      }
      const recentAmbiguous =
        !signed &&
        Boolean(lastSources) &&
        new Set(lastSources.map((s) => s.document)).size > 1
      const result = await Promise.race([stream(
        {
          ...context,
          chat: id,
          request_id: signed ? attempt.requestId : undefined,
          question,
          consent,
          selected_document: attempt.documentId,
          recent_documents: recent.slice(0, 5),
          recent_ambiguous: recentAmbiguous,
          selected_request: signed ? null : (last?.selected ?? null),
          previous: signed ? '' : last?.question || '',
        },
        signal,
        (step) => { if (pending.current === controller && !signal.aborted) status(step) },
      ), cancelled])
      signal.throwIfAborted()
      setMessages((old) => [...old, result])
      bump((n) => n + 1)
    } catch (e) {
      if (pending.current !== controller) return
      write(question)
      retry.current = attempt
      if (e.status === 404 && id) {
        setChat(null)
        setMessages([])
        older(false)
        retry.current = { ...attempt, requestId: crypto.randomUUID?.() }
      }
      if (signal.aborted && !expired) notify('Request cancelled.')
      else fail(errors[e.status] || (expired || e.status >= 500 || e.cause === 'service'
        ? 'The assistant is temporarily unavailable. Please retry.'
        : 'Unable to connect. Please check your connection and try again.'))
    } finally {
      clearTimeout(timer)
      if (pending.current === controller) {
        pending.current = null
        setSending('')
        status('')
        allow(false)
      }
    }
  }
  async function preview(s, q) {
    previewRequest.current?.abort()
    const ctrl = (previewRequest.current = new AbortController())
    try {
      const { data } = await api.get(s.link + '?' + params, {
        signal: ctrl.signal,
      })
      if (ctrl.signal.aborted) return
      show({ ...data, q })
      dialog.current.showModal()
    } catch {
      if (!ctrl.signal.aborted) notify('This source is no longer available.')
    }
  }
  return (
    <section
      className={
        'panel grid gap-5 min-w-0 [overflow-wrap:anywhere] ' +
        (signed && history ? 'md:grid-cols-[13rem_minmax(0,1fr)]' : '')
      }
    >
      {signed && history && (
        <History
          params={params}
          current={chat}
          select={select}
          revision={revision}
          disabled={!!progress}
          notify={notify}
        />
      )}
      <div className="min-w-0 space-y-4">
        <div className="spread flex-wrap gap-2">
          <h2 className="flex items-center gap-2">
            {profile.logo_url ? (
              <img
                alt=""
                className="size-8 rounded-md object-cover"
                src={profile.logo_url}
              />
            ) : (
              <BookOpen size={18} className="text-brand" />
            )}
            Ask {profile.name}
          </h2>
          <div className="actions">
            <small className="text-brand flex items-center gap-1">
              <Sparkles size={14} /> AI assistant
            </small>
            {signed && (
              <button
                className="btn"
                aria-expanded={history}
                onClick={() => toggle(!history)}
              >
                History
              </button>
            )}
            <button
              type="button"
              className="btn"
              disabled={!!progress}
              onClick={() => select(null)}
            >
              <MessageSquarePlus size={16} />
              New chat
            </button>
          </div>
        </div>
        <div className="overflow-y-auto max-h-[55vh] pr-1" aria-live="polite">
          {more && (
            <button
              type="button"
              className="btn"
              disabled={!!progress}
              onClick={() => select(chat, false, page + 1)}
            >
              Earlier messages
            </button>
          )}
          {!messages.length && !progress && (
            <div className="py-6 space-y-4">
              <h3 className="font-semibold text-lg">
                How can I help you with {profile.name}?
              </h3>
              <p className="text-sm text-muted">
                Ask about this organization
                {latest ? ', its published documents' : ''}
                {requests ? ' and application requirements' : ''}.{' '}
                {!signed && 'This conversation is temporary.'}
              </p>
              <div className="actions">
                {prompts.map((q) => (
                  <button
                    type="button"
                    key={q}
                    className="btn text-left whitespace-normal max-w-full"
                    onClick={() => send(q)}
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <Response
              params={params}
              key={m.id || i}
              message={m}
              preview={preview}
              notice={notify}
              follow={!progress && i === messages.length - 1 ? send : null}
            />
          ))}
          {!progress && messages.at(-1)?.selected && (
            <div className="actions mb-3">
              {messages
                .at(-1)
                .suggestions?.filter((q) => q !== messages.at(-1).question)
                .map((q) => (
                  <button
                    className="btn"
                    type="button"
                    key={q}
                    onClick={() => send(q)}
                  >
                    {q}
                  </button>
                ))}
            </div>
          )}
          {messages.length > 0 && !progress && (
            <button
              type="button"
              className="text-xs text-brand"
              onClick={() => {
                const last = messages.at(-1)
                send(last.question, last.sources.length && !last.cards && !last.clarify && new Set(last.sources.map(s => s.document)).size === 1 ? last.sources[0].document : null)
              }}
            >
              Regenerate
            </button>
          )}
          {sending && <p className="ml-auto w-fit rounded-xl bg-teal-500/10 px-4 py-3 text-sm">{sending}</p>}
          {progress && (
            <p role="status" className="text-sm text-brand">
              {progress}…
            </p>
          )}
          <div ref={end} />
        </div>
        {error && (
          <p role="alert" className="text-danger">
            {error}{' '}
            {retry.current?.open && <button type="button" className="btn" onClick={() => select(retry.current.open,false,retry.current.page)}>Retry</button>}
            {draft && (
              <button type="button" className="btn" onClick={() => send(draft)}>
                Retry
              </button>
            )}
          </p>
        )}
        {note && <small role="status">{note}</small>}
        <div className="sticky bottom-0 bg-surface space-y-2 py-2">
          <label className="field">
            <textarea
              aria-label="Ask a question"
              className="[field-sizing:content] max-h-36 min-h-12 resize-none"
              rows={1}
              value={draft}
              disabled={!!progress}
              maxLength={600}
              placeholder="Ask a question…  Shift + Enter for a new line"
              onChange={(e) => { retry.current = null; fail(''); write(e.target.value) }}
              onKeyDown={(e) => {
                if (
                  e.key === 'Enter' &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault()
                  send(draft)
                }
              }}
            />
          </label>
          <div className="spread gap-3 flex-wrap">
            <label className="text-xs text-muted max-w-md">
              <input
                type="checkbox"
                checked={consent}
                disabled={!!progress}
                onChange={(e) => allow(e.target.checked)}
              />{' '}
              Use AI-generated answers
              <span className="block mt-1">
                Allow Groq or Gemini to process this question and approved
                public information.
              </span>
            </label>
            {progress ? (
              <button
                type="button"
                className="btn"
                onClick={() => pending.current?.abort()}
              >
                <Square />
                Stop
              </button>
            ) : (
              <button
                type="button"
                className="btn primary"
                disabled={draft.trim().length < 2}
                onClick={() => send(draft)}
              >
                <Send />
                Send
              </button>
            )}
          </div>
        </div>
        <dialog
          ref={dialog}
          className="m-auto w-11/12 max-w-xl p-6 rounded-xl bg-surface text-ink backdrop:bg-black/50"
          onClose={() => show(null)}
        >
          {source && (
            <div className="stack">
              <h2>{cite(source)}</h2>
              <p className="whitespace-pre-wrap break-words">
                {source.excerpt
                  .split(/(\w+)/)
                  .map((w, i) =>
                    w.length > 3 &&
                    source.q.toLowerCase().includes(w.toLowerCase()) ? (
                      <mark key={i}>{w}</mark>
                    ) : (
                      w
                    ),
                  )}
              </p>
              <div className="actions">
                {source.reader && (
                  <Link className="btn" to={source.reader}>
                    Open document
                  </Link>
                )}
                <button
                  type="button"
                  className="btn"
                  onClick={() => dialog.current.close()}
                >
                  Close
                </button>
              </div>
            </div>
          )}
        </dialog>
      </div>
    </section>
  )
}
