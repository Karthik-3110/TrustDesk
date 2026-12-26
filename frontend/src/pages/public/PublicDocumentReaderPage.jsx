import { useEffect, useState } from 'react'
import { ArrowLeft, Building2, Download, FileText } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import {
  fetchPublicDocumentReader,
  getPublicDownloadUrl,
  getPublicPreviewUrl,
} from '../../services/api/public'
import { Button } from '../../components/ui/Button'

export function PublicDocumentReaderPage() {
  const { documentId } = useParams()
  const [doc, setDoc] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    setLoading(true)
    setError('')
    fetchPublicDocumentReader(documentId)
      .then((data) => setDoc(data))
      .catch((err) => {
        setError(
          err.response?.data?.detail ||
            'This document is not available or requires login.'
        )
      })
      .finally(() => setLoading(false))
  }, [documentId])

  if (loading) {
    return (
      <section className="mx-auto max-w-5xl px-4 py-12">
        <div className="h-96 rounded-2xl border border-slate-800 bg-slate-900/60 animate-pulse" />
      </section>
    )
  }

  if (error || !doc) {
    return (
      <section className="mx-auto max-w-3xl px-4 py-16 text-center space-y-4">
        <p className="text-red-300">{error || 'Document unavailable.'}</p>
        <Button to="/explore" variant="secondary">
          Explore Organizations
        </Button>
      </section>
    )
  }

  const isPdf = doc.file_type === 'PDF'
  const isImage = ['PNG', 'JPG', 'JPEG', 'WEBP', 'BMP', 'TIFF'].includes(
    doc.file_type
  )
  const previewUrl = getPublicPreviewUrl(doc.document_id)
  const downloadUrl = getPublicDownloadUrl(doc.document_id)

  return (
    <section className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to={`/explore/organizations/${doc.organization_slug}`}
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to {doc.organization_name}
        </Link>
        {doc.allow_public_download && (
          <a
            href={downloadUrl}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-500 transition-colors"
          >
            <Download className="h-3.5 w-3.5" />
            Download Document
          </a>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-4">
        {/* Document Metadata Sidebar */}
        <aside className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-4 h-fit text-xs">
          <div className="space-y-1">
            <span className="font-mono text-blue-300">{doc.document_id}</span>
            <h1 className="text-base font-semibold text-white">{doc.title}</h1>
            <p className="text-slate-400">{doc.description}</p>
          </div>
          <div className="border-t border-slate-800 pt-3 space-y-2 text-slate-300">
            <div className="flex items-center gap-1.5">
              <Building2 className="h-3.5 w-3.5 text-blue-400" />
              <Link
                to={`/explore/organizations/${doc.organization_slug}`}
                className="hover:text-white"
              >
                {doc.organization_name}
              </Link>
            </div>
            <p>
              <span className="text-slate-500">Category:</span>{' '}
              {doc.category_name || 'Uncategorized'}
            </p>
            <p>
              <span className="text-slate-500">Format:</span> {doc.file_type} ·{' '}
              {doc.page_count} page(s)
            </p>
            <p>
              <span className="text-slate-500">Version:</span> v
              {doc.version_number}
            </p>
            <p>
              <span className="text-slate-500">Published:</span>{' '}
              {doc.published_at
                ? new Date(doc.published_at).toLocaleDateString()
                : '—'}
            </p>
            {doc.tags?.length > 0 && (
              <div className="flex flex-wrap gap-1 pt-1">
                {doc.tags.map((t) => (
                  <span
                    key={t}
                    className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px]"
                  >
                    #{t}
                  </span>
                ))}
              </div>
            )}
          </div>
        </aside>

        {/* Main Reader Pane */}
        <div className="lg:col-span-3 rounded-2xl border border-slate-800 bg-slate-900/70 p-4 space-y-4">
          {isPdf ? (
            <iframe
              src={previewUrl}
              title={doc.title}
              className="h-[72vh] w-full rounded-xl border border-slate-800 bg-white"
            />
          ) : isImage ? (
            <div className="flex items-center justify-center rounded-xl border border-slate-800 bg-slate-950 p-4">
              <img
                src={previewUrl}
                alt={doc.title}
                className="max-h-[72vh] rounded-lg object-contain"
              />
            </div>
          ) : doc.sections?.length > 0 ? (
            <div className="space-y-4 p-2">
              {doc.sections.map((sec) => (
                <div
                  key={sec.chunk_index}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-1.5"
                >
                  <p className="text-[11px] font-mono text-slate-500">
                    Page {sec.page}
                  </p>
                  <p className="text-sm leading-relaxed text-slate-200 whitespace-pre-wrap">
                    {sec.text}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center py-20 text-center space-y-2 text-slate-400 text-sm">
              <FileText className="h-8 w-8 text-slate-600" />
              <p>Inline preview is unavailable for this document format.</p>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
