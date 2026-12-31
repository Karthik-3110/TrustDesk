import { useEffect, useRef, useState } from 'react'
import { FilePreview } from '../documents/FilePreview'
import { Link } from 'react-router-dom'
import Markdown from 'react-markdown'
import gfm from 'remark-gfm'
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
const label = {
  database: 'Application records',
  excerpts: 'Document knowledge base',
  combined: 'Application request and document knowledge base',
  abstain: 'Assistant',
  groq: 'Generated with Groq',
  gemini: 'Generated with Gemini',
}
const prompts = {
  public: [
    'Which requests are currently open?',
    'What is the application deadline?',
    'Which documents are required?',
    'What are the eligibility requirements?',
    'How can I apply?',
  ],
  personal: [
    'What is my application status?',
    'Which documents are missing?',
    'What feedback did the reviewer provide?',
    'What are the published eligibility requirements?',
  ],
  internal: [
    'Find the annual leave policy',
    'Summarize the published guidelines',
    'Compare eligibility requirements',
  ],
}
const date = (value) => new Date(value).toLocaleString()
const cite = (s) =>
  s.title +
  ' · v' +
  s.version +
  (s.page ? ' · p. ' + s.page : '') +
  (s.section ? ' · ' + s.section : '') +
  (s.published
    ? ' · Published ' + new Date(s.published).toLocaleDateString()
    : '')

async function stream(body, signal, progress) {
  const { data } = await api.post('/api/ai/stream', body, {
    signal,
    adapter: 'fetch',
    responseType: 'stream',
    timeout: 100000,
  })
  const reader = data.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) throw Error('Connection interrupted. Please retry.')
    const parts = (pending + value).split('\n')
    pending = parts.pop()
    for (const line of parts) {
      const event = JSON.parse(line)
      if (event.error) throw Error(event.error)
      if (event.progress) progress(event.progress)
      if (event.result) return event.result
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
          {item.link.startsWith('/my-submissions/')
            ? 'View application'
            : 'View request'}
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

function Response({ message: m, preview, notice, follow }) {
  const [feedback, vote] = useState(m.helpful)
  async function rate(helpful) {
    try {
      await api.post('/api/ai/messages/' + m.id + '/feedback', { helpful })
      vote(helpful)
      notice('Feedback saved')
    } catch (e) {
      notice(e.message)
    }
  }
  const safe = m.answer.replace(/\[(\d+)\]/g, (text, n) =>
    m.sources[n - 1] ? '[' + n + '](#citation-' + n + ')' : text,
  )
  return (
    <article className="space-y-3 py-4 text-sm [overflow-wrap:anywhere]">
      <p className="ml-auto w-fit max-w-[90%] rounded-xl bg-teal-500/10 px-4 py-3 whitespace-pre-wrap">
        {m.question}
      </p>
      <div className="flex gap-2 items-center text-muted text-xs">
        <Sparkles size={15} className="text-brand" />
        {m.provider === 'combined'
          ? label.combined
          : m.label || label[m.provider]}{' '}
        · {date(m.created)}
      </div>
      <div className="space-y-2 overflow-x-auto [&_li]:ml-5 [&_ul]:list-disc [&_ol]:list-decimal [&_td]:p-2 [&_td]:border [&_th]:p-2">
        <Markdown
          skipHtml
          remarkPlugins={[gfm]}
          disallowedElements={['img', 'input']}
          components={{
            a: ({ href, children }) => {
              const n = Number(href?.match(/^#citation-(\d+)$/)?.[1])
              return m.sources[n - 1] ? (
                <button
                  type="button"
                  className="text-brand font-semibold"
                  onClick={() => preview(m.sources[n - 1], m.question)}
                >
                  [{n}]
                </button>
              ) : (
                <span>{children}</span>
              )
            },
          }}
        >
          {safe}
        </Markdown>
      </div>
      {m.cards?.map((item) => (
        <RequestCard
          key={item.id}
          item={item}
          choose={m.cards.length > 1 ? follow : null}
        />
      ))}
      {m.sources.map((s, i) => (
        <button
          key={s.id}
          type="button"
          className="block text-left w-full rounded-md border border-line p-3 hover:border-teal-500"
          onClick={() => preview(s, m.question)}
        >
          <span className="text-brand font-medium">
            [{i + 1}] {cite(s)}
          </span>
          <span className="mt-1 block text-xs text-muted line-clamp-2">
            {s.excerpt}
          </span>
        </button>
      ))}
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
        await api.delete(chats + '/' + c.id)
      } else {
        const title = prompt('Conversation name', c.title)?.trim()
        if (!title) return
        await api.patch(chats + '/' + c.id, { title })
      }
      select(remove && current === c.id ? null : current, true)
    } catch (e) {
      notify(e.message)
    }
  }
  return (
    <fieldset disabled={disabled} className="min-w-0 space-y-3">
      <button type="button" className="btn w-full" onClick={() => select(null)}>
        <MessageSquarePlus />
        New chat
      </button>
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

export function Assistant({ org, scope = 'internal', application }) {
  const { isAuthenticated: signed } = useAuth()
  const context = { org, scope, ...(application ? { application } : {}) }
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
  const pending = useRef(),
    end = useRef(),
    dialog = useRef(),
    previewRequest = useRef()
  useEffect(
    () => () => {
      pending.current?.abort()
      previewRequest.current?.abort()
    },
    [],
  )
  useEffect(() => {
    if (messages.length || progress)
      end.current?.scrollIntoView({ block: 'nearest' })
  }, [messages, progress])
  async function select(id, changed = false, p = 1) {
    if (changed) {
      bump((n) => n + 1)
      if (id === chat) return
    }
    if (p === 1) {
      setMessages([])
      write('')
      setChat(id)
      older(false)
      allow(false)
    }
    fail('')
    notify('')
    move(p)
    if (!id) return
    status('Opening conversation')
    try {
      const { data } = await api.get(chats + '/' + id + '?page=' + p)
      older(data.length === 20)
      setMessages((old) => (p === 1 ? data : [...data, ...old]))
    } catch (e) {
      fail(e.message)
      setChat(null)
    } finally {
      status('')
    }
  }
  async function send(value) {
    if (!org) {
      fail('Open an organization or application before asking a question.')
      return
    }
    const question = value.trim()
    if (question.length < 2 || pending.current || progress) return
    const controller = new AbortController()
    pending.current = controller
    write('')
    fail('')
    notify('')
    status('Connecting')
    try {
      let id = chat
      if (signed && !id) {
        id = (await api.post(chats, context, { signal: controller.signal }))
          .data.id
        setChat(id)
      }
      const result = await stream(
        {
          ...context,
          chat: id,
          question,
          consent,
          selected_request: signed ? null : (messages.at(-1)?.selected ?? null),
          previous: signed ? '' : messages.at(-1)?.question || '',
        },
        controller.signal,
        status,
      )
      if (!controller.signal.aborted) {
        setMessages((old) => [...old, result])
        bump((n) => n + 1)
      }
    } catch (e) {
      write(question)
      if (!controller.signal.aborted) fail(e.message)
    } finally {
      pending.current = null
      status('')
      allow(false)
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
    } catch (e) {
      if (!ctrl.signal.aborted) notify(e.message)
    }
  }
  return (
    <section
      className={
        'panel grid gap-5 min-w-0 ' +
        (signed ? 'md:grid-cols-[13rem_minmax(0,1fr)]' : '')
      }
    >
      {signed && (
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
        <div className="spread">
          <h2 className="flex items-center gap-2">
            <BookOpen size={18} className="text-brand" />
            {scope === 'personal'
              ? 'Application assistant'
              : scope === 'public'
                ? 'Ask AI'
                : 'AI Assistant'}
          </h2>
          {!signed && (
            <button
              type="button"
              className="btn"
              disabled={!!progress}
              onClick={() => select(null)}
            >
              New chat
            </button>
          )}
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
              <p className="text-sm text-muted">
                {scope === 'personal'
                  ? 'Check your records or search your files and published guidance.'
                  : scope === 'public'
                    ? 'Ask about this organization, its applications and published documents.'
                    : 'Search documents available to you in this workspace.'}{' '}
                {!signed && 'This conversation is temporary.'}
              </p>
              <div className="actions">
                {prompts[scope].map((q) => (
                  <button
                    type="button"
                    key={q}
                    className="btn text-left"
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
              onClick={() => send(messages.at(-1).question)}
            >
              Regenerate
            </button>
          )}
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
            {draft && (
              <button type="button" className="btn" onClick={() => send(draft)}>
                Retry
              </button>
            )}
          </p>
        )}
        {note && <small role="status">{note}</small>}
        <label className="field">
          <textarea
            rows={3}
            value={draft}
            disabled={!!progress}
            maxLength={600}
            placeholder="Ask a question…  Shift + Enter for a new line"
            onChange={(e) => write(e.target.value)}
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
            Allow AI-generated answers using public documents
            <span className="block mt-1">
              Without this option, you can still search documents and ask about
              applications, deadlines and requirements.
            </span>
          </label>
          {progress ? (
            <button
              type="button"
              className="btn"
              disabled={!pending.current}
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
              {source.preview && (
                <FilePreview
                  path={source.preview}
                  type={source.mime}
                  name={source.filename || source.title}
                />
              )}
              <div className="actions">
                {source.reader && (
                  <Link className="btn" to={source.reader}>
                    Open reader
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
