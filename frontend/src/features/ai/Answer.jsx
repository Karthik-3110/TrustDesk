import Markdown from 'react-markdown'
import gfm from 'remark-gfm'

export default function Answer({ message: m, preview }) {
  const safe = m.answer.replace(/\[(\d+)\]/g, (text, n) =>
    m.sources[n - 1] ? '[' + n + '](#citation-' + n + ')' : text,
  )
  return (
    <div className="space-y-2 overflow-x-auto leading-7 max-w-prose [&_th]:bg-soft [&_h2]:font-semibold [&_li]:ml-5 [&_ul]:list-disc [&_ol]:list-decimal [&_td]:p-2 [&_td]:border [&_th]:p-2">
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
  )
}
