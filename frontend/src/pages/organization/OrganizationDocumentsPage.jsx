import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  FileText,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useOrganization } from '../../hooks/useOrganization'
import {
  fetchOrganizationDocuments,
  uploadDocumentForScan,
} from '../../services/api/documents'

function ScanBadge({ doc }) {
  if (doc.extraction_status !== 'completed') {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-red-500/30 bg-red-500/10 px-2 py-0.5 text-xs font-medium text-red-300">
        <AlertCircle className="h-3 w-3" />
        Extraction Failed
      </span>
    )
  }
  if (doc.scan_status === 'suspicious' || doc.risk_level === 'HIGH') {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-red-500/30 bg-red-500/10 px-2 py-0.5 text-xs font-medium text-red-300">
        <ShieldAlert className="h-3 w-3" />
        Suspicious
      </span>
    )
  }
  if (doc.scan_status === 'requires_review' || doc.risk_level === 'REVIEW') {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-xs font-medium text-amber-300">
        <AlertTriangle className="h-3 w-3" />
        Requires Review
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-xs font-medium text-emerald-300">
      <CheckCircle2 className="h-3 w-3" />
      Safe
    </span>
  )
}

export function OrganizationDocumentsPage() {
  const { activeOrganization, loading: orgLoading } = useOrganization()
  const [documents, setDocuments] = useState([])
  const [selectedDoc, setSelectedDoc] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [file, setFile] = useState(null)
  const [phaseLabel, setPhaseLabel] = useState('')
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState('')

  const orgId = activeOrganization?.organization_id

  const loadDocuments = useCallback(async () => {
    if (!orgId) {
      setDocuments([])
      return
    }
    setLoading(true)
    setError('')
    try {
      const list = await fetchOrganizationDocuments(orgId)
      setDocuments(list)
      setSelectedDoc((prev) =>
        prev
          ? list.find((d) => d.document_id === prev.document_id) || list[0] || null
          : list[0] || null
      )
    } catch (err) {
      setError(err?.message || 'Unable to load organization documents.')
    } finally {
      setLoading(false)
    }
  }, [orgId])

  useEffect(() => {
    loadDocuments()
  }, [loadDocuments])

  async function handleUpload(event) {
    event.preventDefault()
    if (!orgId || !file) return
    setUploadError('')
    setUploading(true)
    setPhaseLabel('Uploading...')

    const t1 = setTimeout(() => setPhaseLabel('Extracting text...'), 350)
    const t2 = setTimeout(() => setPhaseLabel('Scanning with Sentinel...'), 900)

    try {
      const result = await uploadDocumentForScan(orgId, file)
      setFile(null)
      setDocuments((prev) => [result, ...prev])
      setSelectedDoc(result)
    } catch (err) {
      setUploadError(
        err?.message || 'Document upload or Sentinel screening failed.'
      )
    } finally {
      clearTimeout(t1)
      clearTimeout(t2)
      setUploading(false)
      setPhaseLabel('')
    }
  }

  if (orgLoading) return null

  if (!activeOrganization) {
    return (
      <section className="mx-auto max-w-2xl px-4 py-16 sm:px-6">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center">
          <h1 className="text-xl font-semibold text-white">
            No Active Organization
          </h1>
          <p className="mt-2 text-sm text-slate-400">
            Select an organization to upload and screen documents.
          </p>
          <div className="mt-6">
            <Button to="/organization" variant="primary" size="sm">
              Go to Organizations
            </Button>
          </div>
        </div>
      </section>
    )
  }

  return (
    <section className="mx-auto max-w-5xl px-4 py-12 sm:px-6 lg:px-8 space-y-6">
      <div>
        <Link
          to="/organization"
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to {activeOrganization.name}</span>
        </Link>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 shadow-xl shadow-slate-950/50 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-600/15 text-blue-400">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-semibold text-white">
                Sentinel Document Screening
              </h1>
              <p className="text-xs text-slate-400">
                {activeOrganization.name} ·{' '}
                <span className="font-mono text-blue-300">
                  {activeOrganization.organization_id}
                </span>{' '}
                /{' '}
                <span className="font-mono text-slate-300">
                  {activeOrganization.tenant_id}
                </span>
              </p>
            </div>
          </div>
        </div>

        {uploadError && (
          <div className="flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{uploadError}</span>
          </div>
        )}

        <form
          onSubmit={handleUpload}
          className="flex flex-col gap-3 sm:flex-row sm:items-center rounded-xl border border-slate-800 bg-slate-950/60 p-4"
        >
          <input
            type="file"
            accept=".pdf,.docx,.png,.jpg,.jpeg,.webp,.bmp,.tiff"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            className="flex-1 text-sm text-slate-300 file:mr-3 file:rounded-lg file:border file:border-slate-700 file:bg-slate-900 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-slate-200 hover:file:bg-slate-800"
          />
          <Button
            type="submit"
            variant="primary"
            size="sm"
            disabled={uploading || !file}
          >
            {uploading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Upload className="h-4 w-4" />
            )}
            <span>{uploading ? phaseLabel : 'Upload & Scan'}</span>
          </Button>
        </form>
        <p className="text-xs text-slate-500">
          Supported formats: PDF (native &amp; scanned), DOCX, PNG, JPG, WEBP,
          BMP, TIFF (max 15 MB). Model predictions assist review and do not
          guarantee document safety.
        </p>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-2 space-y-2.5">
          {loading ? (
            <div className="h-40 rounded-xl border border-slate-800 bg-slate-900/60 animate-pulse" />
          ) : documents.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-center text-sm text-slate-400">
              No documents screened yet.
            </div>
          ) : (
            documents.map((doc) => (
              <button
                key={doc.document_id}
                type="button"
                onClick={() => setSelectedDoc(doc)}
                className={`w-full text-left rounded-xl border p-4 transition-colors cursor-pointer ${
                  selectedDoc?.document_id === doc.document_id
                    ? 'border-blue-500/60 bg-slate-900'
                    : 'border-slate-800 bg-slate-900/50 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-white truncate flex items-center gap-1.5">
                    <FileText className="h-4 w-4 text-blue-400 shrink-0" />
                    <span className="truncate">{doc.filename}</span>
                  </span>
                  <span className="font-mono text-xs text-blue-300 shrink-0">
                    {doc.document_id}
                  </span>
                </div>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <ScanBadge doc={doc} />
                  <span className="text-xs text-slate-500">
                    {doc.page_count}p · {doc.chunk_count} chunks
                  </span>
                </div>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-3">
          {selectedDoc ? (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-lg font-semibold text-white">
                      {selectedDoc.filename}
                    </h2>
                    <span className="rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 font-mono text-xs text-blue-300">
                      {selectedDoc.document_id}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    Model {selectedDoc.model_version} · Extraction:{' '}
                    <span className="capitalize">
                      {selectedDoc.extraction_status.replace('_', ' ')}
                    </span>
                  </p>
                </div>
                <ScanBadge doc={selectedDoc} />
              </div>

              <div
                className={`rounded-xl border p-4 text-sm ${
                  selectedDoc.risk_level === 'HIGH'
                    ? 'border-red-500/30 bg-red-500/10 text-red-200'
                    : selectedDoc.risk_level === 'REVIEW'
                      ? 'border-amber-500/30 bg-amber-500/10 text-amber-200'
                      : 'border-slate-800 bg-slate-950/60 text-slate-200'
                }`}
              >
                <p>{selectedDoc.screening_summary}</p>
                {selectedDoc.risk_level === 'REVIEW' && (
                  <p className="mt-1.5 text-xs text-amber-300/90">
                    Held for manual review. Documents in REVIEW are not treated
                    as safe and are excluded from automated knowledge-base or
                    AI/RAG use.
                  </p>
                )}
              </div>

              <dl className="grid gap-4 sm:grid-cols-3 text-sm">
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-3.5">
                  <dt className="text-xs uppercase tracking-wider text-slate-500">
                    Risk Level
                  </dt>
                  <dd className="mt-1 font-semibold text-white">
                    {selectedDoc.risk_level}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-3.5">
                  <dt className="text-xs uppercase tracking-wider text-slate-500">
                    Safe Probability
                  </dt>
                  <dd className="mt-1 font-mono text-emerald-300">
                    {selectedDoc.safe_probability !== null
                      ? `${(selectedDoc.safe_probability * 100).toFixed(1)}%`
                      : '—'}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-3.5">
                  <dt className="text-xs uppercase tracking-wider text-slate-500">
                    Suspicious Prob.
                  </dt>
                  <dd className="mt-1 font-mono text-red-300">
                    {selectedDoc.suspicious_probability !== null
                      ? `${(selectedDoc.suspicious_probability * 100).toFixed(1)}%`
                      : '—'}
                  </dd>
                </div>
              </dl>

              {selectedDoc.suspicious_chunks?.length > 0 && (
                <div className="space-y-2 border-t border-slate-800 pt-4">
                  <h3 className="text-xs font-medium uppercase tracking-wider text-slate-400">
                    Flagged Sections
                  </h3>
                  <div className="divide-y divide-slate-800/70 rounded-xl border border-slate-800 bg-slate-950/40">
                    {selectedDoc.suspicious_chunks.map((chunk) => (
                      <div
                        key={chunk.chunk_index}
                        className="flex items-center justify-between px-4 py-2.5 text-xs"
                      >
                        <span className="text-slate-300">
                          Page {chunk.page ?? '—'} · Chunk #{chunk.chunk_index}
                        </span>
                        <span
                          className={`font-mono ${
                            chunk.risk_level === 'HIGH'
                              ? 'text-red-300'
                              : 'text-amber-300'
                          }`}
                        >
                          {chunk.risk_level} (
                          {(chunk.suspicious_probability * 100).toFixed(1)}%)
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-center text-sm text-slate-500">
              Select a document to view its Sentinel screening details.
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
