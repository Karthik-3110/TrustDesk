import { useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Edit3,
  Eye,
  FileText,
  Globe,
  History,
  Loader2,
  Lock,
  Plus,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { useOrganization } from '../../hooks/useOrganization'
import {
  approveDocumentVersion,
  createDocumentCategory,
  deleteOrganizationDocument,
  fetchDocumentCategories,
  fetchDocumentVersions,
  fetchOrganizationDocuments,
  fetchPublicProfileSettings,
  markDocumentInternal,
  publishDocument,
  unpublishDocument,
  updateDocumentMetadata,
  updatePublicProfileSettings,
  uploadDocumentForScan,
  uploadDocumentVersion,
} from '../../services/api/documents'
import { Button } from '../../components/ui/Button'

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function getFileType(filename) {
  const parts = String(filename || '').split('.')
  return parts.length > 1 ? parts.pop().toUpperCase() : 'FILE'
}

function ScanBadge({ doc }) {
  if (doc.extraction_status !== 'completed') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-xs font-medium text-amber-300">
        <AlertTriangle className="h-3.5 w-3.5" />
        Extraction Failed
      </span>
    )
  }
  if (doc.scan_status === 'pending' || doc.scan_status === 'processing') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-blue-500/30 bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300">
        <Clock className="h-3.5 w-3.5" />
        {doc.scan_status === 'pending' ? 'Pending' : 'Processing'}
      </span>
    )
  }
  if (doc.scan_status === 'failed') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-xs font-medium text-amber-300">
        <AlertTriangle className="h-3.5 w-3.5" />
        Scan Failed
      </span>
    )
  }
  if (doc.scan_status === 'suspicious' || doc.risk_level === 'HIGH') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-red-500/30 bg-red-500/10 px-2.5 py-0.5 text-xs font-medium text-red-300">
        <ShieldAlert className="h-3.5 w-3.5" />
        Suspicious
      </span>
    )
  }
  if (doc.scan_status === 'requires_review' || doc.risk_level === 'REVIEW') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-xs font-medium text-amber-300">
        <AlertTriangle className="h-3.5 w-3.5" />
        Requires Review
      </span>
    )
  }
  if (doc.publication_status === 'published') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-blue-500/30 bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-300">
        <Globe className="h-3.5 w-3.5" />
        Published
      </span>
    )
  }
  if (doc.publication_status === 'internal') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-slate-600 bg-slate-800 px-2.5 py-0.5 text-xs font-medium text-slate-300">
        <Lock className="h-3.5 w-3.5" />
        Internal (SAFE)
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
      <CheckCircle2 className="h-3.5 w-3.5" />
      SAFE
    </span>
  )
}

export function OrganizationDocumentsPage() {
  const { activeOrganization } = useOrganization()
  const [documents, setDocuments] = useState([])
  const [categories, setCategories] = useState([])
  const [activeTab, setActiveTab] = useState('queue') // queue | published | internal
  const [selectedDoc, setSelectedDoc] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  // Upload state
  const [file, setFile] = useState(null)
  const [uploadVisibility, setUploadVisibility] = useState('internal') // 'public' | 'internal'
  const [uploadMeta, setUploadMeta] = useState({
    public_title: '',
    public_description: '',
    category_id: '',
    tags: '',
    allow_public_download: false,
    require_visitor_login: false,
  })
  const [uploading, setUploading] = useState(false)
  const [phaseLabel, setPhaseLabel] = useState('')

  // Modals & drawers
  const [publishModalDoc, setPublishModalDoc] = useState(null)
  const [editMode, setEditMode] = useState(false)
  const [pubForm, setPubForm] = useState({
    public_title: '',
    public_description: '',
    category_id: '',
    tags: '',
    allow_public_download: false,
    access_mode: 'anonymous',
  })
  const [newCategoryName, setNewCategoryName] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // Version modal
  const [versionDoc, setVersionDoc] = useState(null)
  const [versions, setVersions] = useState([])
  const [versionFile, setVersionFile] = useState(null)
  const [versionNotes, setVersionNotes] = useState('')
  const [versionLoading, setVersionLoading] = useState(false)

  // Public portal settings modal
  const [showPortalSettings, setShowPortalSettings] = useState(false)
  const [portalForm, setPortalForm] = useState(null)

  const canPublish =
    activeOrganization?.role === 'owner' || activeOrganization?.role === 'admin'

  async function loadAll(orgId) {
    setLoading(true)
    setError('')
    try {
      const [docs, cats] = await Promise.all([
        fetchOrganizationDocuments(orgId),
        fetchDocumentCategories(orgId),
      ])
      setDocuments(docs)
      setCategories(cats)
      setSelectedDoc((prev) =>
        prev ? docs.find((d) => d.document_id === prev.document_id) || docs[0] || null : docs[0] || null
      )
    } catch (err) {
      setError(
        err.response?.data?.detail || 'Failed to load organization documents.'
      )
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!activeOrganization?.organization_id) {
      setLoading(false)
      return
    }
    loadAll(activeOrganization.organization_id)
  }, [activeOrganization?.organization_id])

  const grouped = useMemo(() => {
    const queue = []
    const published = []
    const internal = []
    for (const doc of documents) {
      if (doc.publication_status === 'published' && doc.scan_status === 'safe') {
        published.push(doc)
      } else if (doc.publication_status === 'internal') {
        internal.push(doc)
      } else {
        queue.push(doc)
      }
    }
    return { queue, published, internal }
  }, [documents])

  const visibleDocs = grouped[activeTab] || []
  const categoryNameById = useMemo(() => {
    const map = {}
    for (const c of categories) map[c.id] = c.name
    return map
  }, [categories])

  function flash(msg) {
    setNotice(msg)
    setTimeout(() => setNotice(''), 4500)
  }

  async function handleUpload(e) {
    e.preventDefault()
    if (!file || !activeOrganization?.organization_id) return
    if (uploadVisibility === 'public' && !uploadMeta.public_title.trim()) {
      setError('Please enter a public document title.')
      return
    }
    if (
      uploadVisibility === 'public' &&
      uploadMeta.public_description.trim().length < 5
    ) {
      setError('Please enter a brief public description (at least 5 characters).')
      return
    }
    setUploading(true)
    setError('')
    setPhaseLabel('Extracting & screening via Sentinel...')
    try {
      const result = await uploadDocumentForScan(
        activeOrganization.organization_id,
        file,
        {
          intended_visibility: uploadVisibility,
          public_title:
            uploadVisibility === 'public' ? uploadMeta.public_title.trim() : '',
          public_description:
            uploadVisibility === 'public'
              ? uploadMeta.public_description.trim()
              : '',
          category_id:
            uploadVisibility === 'public' ? uploadMeta.category_id : '',
          tags: uploadVisibility === 'public' ? uploadMeta.tags : '',
          allow_public_download:
            uploadVisibility === 'public' && uploadMeta.allow_public_download,
          require_visitor_login:
            uploadVisibility === 'public' && uploadMeta.require_visitor_login,
        }
      )
      setDocuments((prev) => [result, ...prev])
      setSelectedDoc(result)
      if (result.publication_status === 'published') {
        setActiveTab('published')
        flash(
          `${result.document_id} passed Sentinel and was automatically published.`
        )
      } else if (result.publication_status === 'internal') {
        setActiveTab('internal')
        flash(
          `${result.document_id} passed Sentinel and was stored in Internal Documents.`
        )
      } else {
        setActiveTab('queue')
        flash(
          `${result.document_id} was kept private (${result.risk_level}) and NOT published.`
        )
      }
      setFile(null)
      setUploadMeta({
        public_title: '',
        public_description: '',
        category_id: '',
        tags: '',
        allow_public_download: false,
        require_visitor_login: false,
      })
      e.target.reset()
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          'Document upload or Sentinel screening failed.'
      )
    } finally {
      setUploading(false)
      setPhaseLabel('')
    }
  }

  function openPublishModal(doc, isEdit = false) {
    setEditMode(isEdit)
    setPublishModalDoc(doc)
    setPubForm({
      public_title: doc.public_title || doc.filename.replace(/\.[^.]+$/, ''),
      public_description: doc.public_description || '',
      category_id: doc.category_id || (categories[0]?.id ?? ''),
      tags: (doc.tags || []).join(', '),
      allow_public_download: Boolean(doc.allow_public_download),
      access_mode:
        doc.visibility === 'public_authenticated' ? 'authenticated' : 'anonymous',
    })
  }

  async function handleCreateCategory() {
    if (!newCategoryName.trim() || !activeOrganization) return
    setError('')
    try {
      const cat = await createDocumentCategory(activeOrganization.organization_id, {
        name: newCategoryName.trim(),
      })
      setCategories((prev) => [...prev, cat])
      setPubForm((f) => ({ ...f, category_id: cat.id }))
      setNewCategoryName('')
      flash(`Created custom category "${cat.name}".`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not create category.')
    }
  }

  async function handlePublishSubmit(e) {
    e.preventDefault()
    if (!publishModalDoc || !activeOrganization) return
    setSubmitting(true)
    setError('')
    const payload = {
      public_title: pubForm.public_title.trim(),
      public_description: pubForm.public_description.trim(),
      category_id: pubForm.category_id || null,
      tags: pubForm.tags
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean),
      allow_public_download: pubForm.allow_public_download,
      access_mode: pubForm.access_mode,
    }
    try {
      const updated = editMode
        ? await updateDocumentMetadata(
            activeOrganization.organization_id,
            publishModalDoc.document_id,
            payload
          )
        : await publishDocument(
            activeOrganization.organization_id,
            publishModalDoc.document_id,
            payload
          )
      setDocuments((prev) =>
        prev.map((d) => (d.document_id === updated.document_id ? updated : d))
      )
      setSelectedDoc(updated)
      setPublishModalDoc(null)
      if (!editMode) setActiveTab('published')
      flash(
        editMode
          ? `Updated metadata for ${updated.document_id}.`
          : `${updated.document_id} is now published to the public portal.`
      )
    } catch (err) {
      setError(err.response?.data?.detail || 'Publication action failed.')
    } finally {
      setSubmitting(false)
    }
  }

  async function handleMarkInternal(doc) {
    if (!activeOrganization) return
    setError('')
    try {
      const updated = await markDocumentInternal(
        activeOrganization.organization_id,
        doc.document_id
      )
      setDocuments((prev) =>
        prev.map((d) => (d.document_id === updated.document_id ? updated : d))
      )
      setSelectedDoc(updated)
      setActiveTab('internal')
      flash(`${updated.document_id} moved to Internal Documents.`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not update document status.')
    }
  }

  async function handleUnpublish(doc) {
    if (
      !activeOrganization ||
      !window.confirm(
        `Unpublish "${doc.public_title || doc.filename}"? Public URLs and AI search access will stop immediately.`
      )
    ) {
      return
    }
    setError('')
    try {
      const updated = await unpublishDocument(
        activeOrganization.organization_id,
        doc.document_id
      )
      setDocuments((prev) =>
        prev.map((d) => (d.document_id === updated.document_id ? updated : d))
      )
      setSelectedDoc(updated)
      setActiveTab('queue')
      flash(`${updated.document_id} unpublished and removed from public access.`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to unpublish document.')
    }
  }

  async function handleDelete(doc) {
    if (
      !activeOrganization ||
      !window.confirm(`Permanently delete ${doc.document_id} (${doc.filename})?`)
    ) {
      return
    }
    setError('')
    try {
      await deleteOrganizationDocument(
        activeOrganization.organization_id,
        doc.document_id
      )
      const remaining = documents.filter((d) => d.document_id !== doc.document_id)
      setDocuments(remaining)
      setSelectedDoc(remaining[0] || null)
      flash(`Deleted ${doc.document_id}.`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to delete document.')
    }
  }

  async function openVersionsModal(doc) {
    setVersionDoc(doc)
    setVersionLoading(true)
    setVersions([])
    try {
      const list = await fetchDocumentVersions(
        activeOrganization.organization_id,
        doc.document_id
      )
      setVersions(list)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load version history.')
    } finally {
      setVersionLoading(false)
    }
  }

  async function handleUploadVersion(e) {
    e.preventDefault()
    if (!versionFile || !versionDoc || !activeOrganization) return
    setVersionLoading(true)
    setError('')
    try {
      const ver = await uploadDocumentVersion(
        activeOrganization.organization_id,
        versionDoc.document_id,
        versionFile,
        versionNotes
      )
      setVersions((prev) => [ver, ...prev])
      setVersionFile(null)
      setVersionNotes('')
      flash(
        `Version ${ver.version_number} screened (${ver.scan_status.toUpperCase()}). Current published version is unchanged until approved.`
      )
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to upload new version.')
    } finally {
      setVersionLoading(false)
    }
  }

  async function handleApproveVersion(ver) {
    if (!versionDoc || !activeOrganization) return
    setVersionLoading(true)
    setError('')
    try {
      const updatedDoc = await approveDocumentVersion(
        activeOrganization.organization_id,
        versionDoc.document_id,
        ver.id
      )
      setDocuments((prev) =>
        prev.map((d) => (d.document_id === updatedDoc.document_id ? updatedDoc : d))
      )
      setSelectedDoc(updatedDoc)
      const list = await fetchDocumentVersions(
        activeOrganization.organization_id,
        versionDoc.document_id
      )
      setVersions(list)
      flash(`Version ${ver.version_number} is now the active approved version.`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to approve version.')
    } finally {
      setVersionLoading(false)
    }
  }

  async function openPortalSettings() {
    if (!activeOrganization) return
    try {
      const data = await fetchPublicProfileSettings(
        activeOrganization.organization_id
      )
      setPortalForm(data)
      setShowPortalSettings(true)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load portal settings.')
    }
  }

  async function handleSavePortalSettings(e) {
    e.preventDefault()
    if (!portalForm || !activeOrganization) return
    setSubmitting(true)
    setError('')
    try {
      const updated = await updatePublicProfileSettings(
        activeOrganization.organization_id,
        {
          description: portalForm.description,
          industry: portalForm.industry,
          website: portalForm.website,
          logo_url: portalForm.logo_url,
          public_contact_email: portalForm.public_contact_email,
          public_contact_enabled: portalForm.public_contact_enabled,
          public_discoverable: portalForm.public_discoverable,
          allow_anonymous_reading: portalForm.allow_anonymous_reading,
          slug: portalForm.slug,
        }
      )
      setPortalForm(updated)
      setShowPortalSettings(false)
      flash('Updated public organization portal settings.')
    } catch (err) {
      setError(
        err.response?.data?.detail || 'Failed to update public portal settings.'
      )
    } finally {
      setSubmitting(false)
    }
  }

  if (!activeOrganization) {
    return (
      <section className="mx-auto max-w-4xl px-4 py-16 text-center space-y-4">
        <p className="text-slate-400">
          Select or join an active organization to manage documents.
        </p>
        <Button to="/organization" variant="secondary">
          Go to Organizations
        </Button>
      </section>
    )
  }

  return (
    <section className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/organization"
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Organization Workspace
        </Link>
        <div className="flex items-center gap-2">
          <Link
            to={`/explore/organizations/${activeOrganization.slug}`}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:border-blue-500/40"
          >
            <Globe className="h-3.5 w-3.5 text-blue-400" />
            View Public Portal
          </Link>
          {canPublish && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={openPortalSettings}
            >
              <Settings className="h-3.5 w-3.5" />
              <span>Portal Settings</span>
            </Button>
          )}
        </div>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 space-y-5">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-500/10 text-blue-400">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-white">
              Document Screening &amp; Publishing
            </h1>
            <p className="text-xs text-slate-400">
              {activeOrganization.name} ·{' '}
              <span className="font-mono text-blue-300">
                {activeOrganization.organization_id}
              </span>{' '}
              · Tenant{' '}
              <span className="font-mono text-blue-300">
                {activeOrganization.tenant_id}
              </span>{' '}
              · SAFE + PUBLIC auto-publishes; non-SAFE and INTERNAL stay private.
            </p>
          </div>
        </div>

        {notice && (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-300">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{notice}</span>
          </div>
        )}

        {error && (
          <div className="flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form
          onSubmit={handleUpload}
          className="space-y-4 rounded-xl border border-slate-800 bg-slate-950/60 p-4"
        >
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <input
              type="file"
              accept=".pdf,.docx,.png,.jpg,.jpeg,.webp,.bmp,.tiff"
              onChange={(e) => {
                const picked = e.target.files?.[0] || null
                setFile(picked)
                if (picked && !uploadMeta.public_title) {
                  setUploadMeta((m) => ({
                    ...m,
                    public_title: picked.name.replace(/\.[^.]+$/, ''),
                  }))
                }
              }}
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
              <span>{uploading ? phaseLabel : 'Upload & Screen'}</span>
            </Button>
          </div>

          <div className="space-y-2">
            <p className="text-xs font-medium text-slate-300">
              Document Visibility *
            </p>
            <div className="grid gap-2.5 sm:grid-cols-2">
              <label
                className={`flex items-start gap-2.5 rounded-lg border p-3 text-xs cursor-pointer transition-colors ${
                  uploadVisibility === 'public'
                    ? 'border-blue-500/60 bg-blue-500/10 text-blue-100'
                    : 'border-slate-800 bg-slate-900/50 text-slate-400 hover:border-slate-700'
                }`}
              >
                <input
                  type="radio"
                  name="visibility"
                  value="public"
                  checked={uploadVisibility === 'public'}
                  onChange={() => setUploadVisibility('public')}
                  className="mt-0.5"
                />
                <span>
                  <strong className="block text-white">PUBLIC DOCUMENT</strong>
                  Automatically published if Sentinel screens it as SAFE.
                </span>
              </label>
              <label
                className={`flex items-start gap-2.5 rounded-lg border p-3 text-xs cursor-pointer transition-colors ${
                  uploadVisibility === 'internal'
                    ? 'border-blue-500/60 bg-blue-500/10 text-blue-100'
                    : 'border-slate-800 bg-slate-900/50 text-slate-400 hover:border-slate-700'
                }`}
              >
                <input
                  type="radio"
                  name="visibility"
                  value="internal"
                  checked={uploadVisibility === 'internal'}
                  onChange={() => setUploadVisibility('internal')}
                  className="mt-0.5"
                />
                <span>
                  <strong className="block text-white">INTERNAL DOCUMENT</strong>
                  Always kept private to authorized organization members.
                </span>
              </label>
            </div>
          </div>

          {uploadVisibility === 'public' && (
            <div className="grid gap-3 border-t border-slate-800 pt-4 text-xs sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label className="mb-1 block text-slate-400">
                  Public Document Title *
                </label>
                <input
                  required
                  placeholder="e.g. Employee Leave Policy 2026"
                  value={uploadMeta.public_title}
                  onChange={(e) =>
                    setUploadMeta((m) => ({ ...m, public_title: e.target.value }))
                  }
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-white focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-slate-400">
                  Description *
                </label>
                <textarea
                  required
                  rows={2}
                  placeholder="Short summary displayed on the public portal..."
                  value={uploadMeta.public_description}
                  onChange={(e) =>
                    setUploadMeta((m) => ({
                      ...m,
                      public_description: e.target.value,
                    }))
                  }
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-white focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-slate-400">Category</label>
                <select
                  value={uploadMeta.category_id}
                  onChange={(e) =>
                    setUploadMeta((m) => ({ ...m, category_id: e.target.value }))
                  }
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-white focus:border-blue-500 focus:outline-none"
                >
                  <option value="">Uncategorized</option>
                  {categories.map((cat) => (
                    <option key={cat.id} value={cat.id}>
                      {cat.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-slate-400">
                  Tags (comma-separated)
                </label>
                <input
                  placeholder="policy, hr, 2026"
                  value={uploadMeta.tags}
                  onChange={(e) =>
                    setUploadMeta((m) => ({ ...m, tags: e.target.value }))
                  }
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-white focus:border-blue-500 focus:outline-none"
                />
              </div>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={uploadMeta.allow_public_download}
                  onChange={(e) =>
                    setUploadMeta((m) => ({
                      ...m,
                      allow_public_download: e.target.checked,
                    }))
                  }
                />
                Allow public downloads
              </label>
              <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={uploadMeta.require_visitor_login}
                  onChange={(e) =>
                    setUploadMeta((m) => ({
                      ...m,
                      require_visitor_login: e.target.checked,
                    }))
                  }
                />
                Require visitor login
              </label>
            </div>
          )}
        </form>

        {/* Three Primary Sections */}
        <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
          {[
            { id: 'queue', label: 'Screening Queue', count: grouped.queue.length },
            {
              id: 'published',
              label: 'Published Documents',
              count: grouped.published.length,
            },
            {
              id: 'internal',
              label: 'Internal Documents',
              count: grouped.internal.length,
            },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => {
                setActiveTab(tab.id)
                const first = grouped[tab.id]?.[0] || null
                setSelectedDoc(first)
              }}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition-colors cursor-pointer ${
                activeTab === tab.id
                  ? 'border border-blue-500/40 bg-blue-500/15 text-blue-200'
                  : 'border border-transparent bg-slate-950/40 text-slate-400 hover:text-white'
              }`}
            >
              <span>{tab.label}</span>
              <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">
                {tab.count}
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-2 space-y-2.5">
          {loading ? (
            <div className="h-40 rounded-xl border border-slate-800 bg-slate-900/60 animate-pulse" />
          ) : visibleDocs.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-center text-sm text-slate-400">
              No documents in this section yet.
            </div>
          ) : (
            visibleDocs.map((doc) => (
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
                    <span className="truncate">
                      {doc.public_title || doc.filename}
                    </span>
                  </span>
                  <span className="font-mono text-xs text-blue-300 shrink-0">
                    {doc.document_id}
                  </span>
                </div>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <ScanBadge doc={doc} />
                  <span className="text-xs text-slate-500">
                    {getFileType(doc.filename)} · {formatBytes(doc.file_size_bytes)}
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
                      {selectedDoc.public_title || selectedDoc.filename}
                    </h2>
                    <span className="rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 font-mono text-xs text-blue-300">
                      {selectedDoc.document_id}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    File: {selectedDoc.filename} · Model{' '}
                    {selectedDoc.model_version} · Uploaded by{' '}
                    <span className="font-mono">
                      {selectedDoc.uploaded_by_user_id}
                    </span>
                  </p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Uploaded{' '}
                    {selectedDoc.created_at
                      ? new Date(selectedDoc.created_at).toLocaleString()
                      : '—'}{' '}
                    · {selectedDoc.page_count} page(s) ·{' '}
                    {selectedDoc.chunk_count} chunk(s)
                    {selectedDoc.category_id &&
                      categoryNameById[selectedDoc.category_id] && (
                        <> · {categoryNameById[selectedDoc.category_id]}</>
                      )}
                  </p>
                </div>
                <ScanBadge doc={selectedDoc} />
              </div>

              {/* Action Bar — strictly respects Sentinel SAFE and RBAC */}
              <div className="flex flex-wrap gap-2">
                {selectedDoc.publication_status === 'published' && (
                  <Link
                    to={`/explore/documents/${selectedDoc.document_id}`}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/40 bg-blue-500/10 px-3 py-1.5 text-xs font-medium text-blue-200 hover:bg-blue-500/20"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Public Preview
                  </Link>
                )}

                {canPublish &&
                  selectedDoc.publication_status === 'published' && (
                    <>
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => openPublishModal(selectedDoc, true)}
                      >
                        <Edit3 className="h-3.5 w-3.5" />
                        <span>Edit Metadata</span>
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => handleUnpublish(selectedDoc)}
                      >
                        <Lock className="h-3.5 w-3.5" />
                        <span>Unpublish</span>
                      </Button>
                    </>
                  )}

                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => openVersionsModal(selectedDoc)}
                >
                  <History className="h-3.5 w-3.5" />
                  <span>Versions</span>
                </Button>

                {canPublish && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => handleDelete(selectedDoc)}
                    className="text-red-300 hover:bg-red-500/10 hover:text-red-200"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    <span>Delete</span>
                  </Button>
                )}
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
                    Held for manual review. REVIEW documents cannot be published
                    or enter automated public AI/RAG retrieval.
                  </p>
                )}
                {selectedDoc.risk_level === 'HIGH' && (
                  <p className="mt-1.5 text-xs text-red-300/90">
                    Flagged as suspicious by Sentinel. Publication is blocked.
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
                    Safe Score
                  </dt>
                  <dd className="mt-1 font-mono text-emerald-300">
                    {selectedDoc.safe_probability !== null
                      ? `${(selectedDoc.safe_probability * 100).toFixed(1)}%`
                      : '—'}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800/80 bg-slate-950/40 p-3.5">
                  <dt className="text-xs uppercase tracking-wider text-slate-500">
                    Suspicious Score
                  </dt>
                  <dd className="mt-1 font-mono text-red-300">
                    {selectedDoc.suspicious_probability !== null
                      ? `${(selectedDoc.suspicious_probability * 100).toFixed(1)}%`
                      : '—'}
                  </dd>
                </div>
              </dl>

              {selectedDoc.publication_status === 'published' && (
                <div className="rounded-xl border border-blue-500/20 bg-blue-500/5 p-4 text-xs text-slate-300 space-y-1">
                  <p>
                    <strong className="text-white">Visibility:</strong>{' '}
                    {selectedDoc.visibility === 'public_anonymous'
                      ? 'Public (anonymous & signed-in)'
                      : 'Public (login required)'}{' '}
                    · <strong className="text-white">Downloads:</strong>{' '}
                    {selectedDoc.allow_public_download ? 'Allowed' : 'Disabled'}
                  </p>
                  {selectedDoc.public_description && (
                    <p className="text-slate-400">
                      {selectedDoc.public_description}
                    </p>
                  )}
                  {selectedDoc.tags?.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {selectedDoc.tags.map((tag) => (
                        <span
                          key={tag}
                          className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-300"
                        >
                          #{tag}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {selectedDoc.suspicious_chunks?.length > 0 && (
                <div className="space-y-2 border-t border-slate-800 pt-4">
                  <h3 className="text-xs font-medium uppercase tracking-wider text-slate-400">
                    Flagged Sections ({selectedDoc.suspicious_chunks.length})
                  </h3>
                  <div className="divide-y divide-slate-800/70 rounded-xl border border-slate-800 bg-slate-950/40">
                    {selectedDoc.suspicious_chunks.map((chunk) => (
                      <div
                        key={chunk.chunk_index}
                        className="space-y-1.5 px-4 py-3 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-slate-300">
                            Page {chunk.page ?? '—'} · Chunk #{chunk.chunk_index}
                            {chunk.truncated ? ' · truncated' : ''}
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
                        {chunk.text_excerpt && (
                          <p className="rounded-lg border border-slate-800/80 bg-slate-900/70 px-3 py-2 font-mono text-[11px] leading-relaxed text-slate-300 whitespace-pre-wrap break-words">
                            {chunk.text_excerpt}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-center text-sm text-slate-500">
              Select a document to view its Sentinel screening and publication
              details.
            </div>
          )}
        </div>
      </div>

      {/* Publish / Edit Metadata Modal */}
      {publishModalDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-white">
                {editMode ? 'Edit Published Metadata' : 'Publish SAFE Document'}
              </h2>
              <button
                type="button"
                onClick={() => setPublishModalDoc(null)}
                className="text-slate-400 hover:text-white cursor-pointer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={handlePublishSubmit} className="space-y-4 text-sm">
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  Public Title *
                </label>
                <input
                  required
                  value={pubForm.public_title}
                  onChange={(e) =>
                    setPubForm((f) => ({ ...f, public_title: e.target.value }))
                  }
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  Description *
                </label>
                <textarea
                  required
                  rows={3}
                  value={pubForm.public_description}
                  onChange={(e) =>
                    setPubForm((f) => ({
                      ...f,
                      public_description: e.target.value,
                    }))
                  }
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  Category
                </label>
                <div className="flex gap-2">
                  <select
                    value={pubForm.category_id}
                    onChange={(e) =>
                      setPubForm((f) => ({ ...f, category_id: e.target.value }))
                    }
                    className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white focus:border-blue-500 focus:outline-none"
                  >
                    <option value="">Uncategorized</option>
                    {categories.map((cat) => (
                      <option key={cat.id} value={cat.id}>
                        {cat.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="mt-2 flex gap-2">
                  <input
                    placeholder="New custom category..."
                    value={newCategoryName}
                    onChange={(e) => setNewCategoryName(e.target.value)}
                    className="flex-1 rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-white"
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={handleCreateCategory}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    <span>Add</span>
                  </Button>
                </div>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  Tags (comma-separated)
                </label>
                <input
                  placeholder="policy, hr, 2026"
                  value={pubForm.tags}
                  onChange={(e) =>
                    setPubForm((f) => ({ ...f, tags: e.target.value }))
                  }
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">
                    Access Requirement
                  </label>
                  <select
                    value={pubForm.access_mode}
                    onChange={(e) =>
                      setPubForm((f) => ({ ...f, access_mode: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
                  >
                    <option value="anonymous">Anonymous &amp; Signed-in</option>
                    <option value="authenticated">Signed-in Users Only</option>
                  </select>
                </div>
                <label className="flex items-center gap-2 pt-5 text-xs text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={pubForm.allow_public_download}
                    onChange={(e) =>
                      setPubForm((f) => ({
                        ...f,
                        allow_public_download: e.target.checked,
                      }))
                    }
                    className="rounded border-slate-700"
                  />
                  Allow public download
                </label>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => setPublishModalDoc(null)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={submitting}
                >
                  {submitting
                    ? 'Saving...'
                    : editMode
                      ? 'Save Changes'
                      : 'Approve & Publish'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Version History Modal */}
      {versionDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
          <div className="w-full max-w-2xl rounded-2xl border border-slate-800 bg-slate-900 p-6 space-y-4 max-h-[85vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-white">
                Version History — {versionDoc.document_id}
              </h2>
              <button
                type="button"
                onClick={() => setVersionDoc(null)}
                className="text-slate-400 hover:text-white cursor-pointer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form
              onSubmit={handleUploadVersion}
              className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-3 text-xs"
            >
              <p className="font-medium text-slate-200">
                Upload New Version (screened independently before replacing)
              </p>
              <input
                type="file"
                accept=".pdf,.docx,.png,.jpg,.jpeg,.webp,.bmp,.tiff"
                onChange={(e) => setVersionFile(e.target.files?.[0] || null)}
                className="w-full text-slate-300"
              />
              <input
                placeholder="Change notes (optional)"
                value={versionNotes}
                onChange={(e) => setVersionNotes(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-white"
              />
              <Button
                type="submit"
                variant="primary"
                size="sm"
                disabled={!versionFile || versionLoading}
              >
                Upload &amp; Screen New Version
              </Button>
            </form>

            {versionLoading ? (
              <div className="py-6 text-center text-sm text-slate-400">
                Loading versions...
              </div>
            ) : (
              <div className="divide-y divide-slate-800 rounded-xl border border-slate-800 bg-slate-950/40">
                {versions.map((ver) => (
                  <div
                    key={ver.id}
                    className="flex flex-wrap items-center justify-between gap-3 p-4 text-xs"
                  >
                    <div className="space-y-0.5">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-white">
                          Version {ver.version_number}
                        </span>
                        {ver.is_current_published && (
                          <span className="rounded-full border border-blue-500/40 bg-blue-500/15 px-2 py-0.5 text-[10px] text-blue-300">
                            Current Published
                          </span>
                        )}
                        <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-[10px] text-slate-300">
                          {ver.scan_status} ({ver.risk_level})
                        </span>
                      </div>
                      <p className="text-slate-400">
                        {ver.filename} · {formatBytes(ver.file_size_bytes)} ·{' '}
                        {new Date(ver.uploaded_at).toLocaleString()}
                      </p>
                      {ver.change_notes && (
                        <p className="text-slate-500">{ver.change_notes}</p>
                      )}
                    </div>
                    {canPublish &&
                      ver.scan_status === 'safe' &&
                      !ver.is_current_published && (
                        <Button
                          type="button"
                          variant="primary"
                          size="sm"
                          onClick={() => handleApproveVersion(ver)}
                        >
                          Approve Version
                        </Button>
                      )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Public Portal Settings Modal */}
      {showPortalSettings && portalForm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-white">
                Public Organization Portal Settings
              </h2>
              <button
                type="button"
                onClick={() => setShowPortalSettings(false)}
                className="text-slate-400 hover:text-white cursor-pointer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <form
              onSubmit={handleSavePortalSettings}
              className="space-y-3 text-sm"
            >
              <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={portalForm.public_discoverable}
                  onChange={(e) =>
                    setPortalForm((p) => ({
                      ...p,
                      public_discoverable: e.target.checked,
                    }))
                  }
                />
                List organization in Explore Organizations
              </label>
              <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={portalForm.allow_anonymous_reading}
                  onChange={(e) =>
                    setPortalForm((p) => ({
                      ...p,
                      allow_anonymous_reading: e.target.checked,
                    }))
                  }
                />
                Allow anonymous outsiders to read public documents
              </label>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">
                    Public Slug
                  </label>
                  <input
                    value={portalForm.slug || ''}
                    onChange={(e) =>
                      setPortalForm((p) => ({ ...p, slug: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">
                    Industry
                  </label>
                  <input
                    value={portalForm.industry || ''}
                    onChange={(e) =>
                      setPortalForm((p) => ({ ...p, industry: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-white"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  Public Description
                </label>
                <textarea
                  rows={2}
                  value={portalForm.description || ''}
                  onChange={(e) =>
                    setPortalForm((p) => ({
                      ...p,
                      description: e.target.value,
                    }))
                  }
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-white"
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">
                    Website
                  </label>
                  <input
                    value={portalForm.website || ''}
                    onChange={(e) =>
                      setPortalForm((p) => ({ ...p, website: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">
                    Logo URL
                  </label>
                  <input
                    value={portalForm.logo_url || ''}
                    onChange={(e) =>
                      setPortalForm((p) => ({ ...p, logo_url: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-white"
                  />
                </div>
              </div>
              <div className="grid gap-3 sm:grid-cols-2 items-end">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">
                    Public Contact Email
                  </label>
                  <input
                    value={portalForm.public_contact_email || ''}
                    onChange={(e) =>
                      setPortalForm((p) => ({
                        ...p,
                        public_contact_email: e.target.value,
                      }))
                    }
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-white"
                  />
                </div>
                <label className="flex items-center gap-2 pb-2 text-xs text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={portalForm.public_contact_enabled}
                    onChange={(e) =>
                      setPortalForm((p) => ({
                        ...p,
                        public_contact_enabled: e.target.checked,
                      }))
                    }
                  />
                  Show contact publicly
                </label>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => setShowPortalSettings(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={submitting}
                >
                  {submitting ? 'Saving...' : 'Save Settings'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  )
}
