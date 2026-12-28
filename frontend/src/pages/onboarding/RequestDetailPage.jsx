import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  XCircle,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { fetchMyOrganizationRequest } from '../../services/api/onboarding'

export function RequestDetailPage() {
  const { requestId } = useParams()
  const [req, setReq] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const data = await fetchMyOrganizationRequest(requestId)
        if (active) setReq(data)
      } catch (err) {
        if (active) {
          setError(err?.message || 'Unable to load organization request.')
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => {
      active = false
    }
  }, [requestId])

  if (loading) {
    return (
      <section className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
        <div className="h-64 rounded-md border border-line bg-surface animate-pulse" />
      </section>
    )
  }

  if (error || !req) {
    return (
      <section className="mx-auto max-w-2xl px-4 py-8 sm:px-6">
        <div className="rounded-md border border-red-500/30 bg-surface p-6 flex items-start gap-3 text-danger">
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <h1 className="font-semibold text-ink">Request Unavailable</h1>
            <p className="mt-1 text-sm">{error || 'Request not found.'}</p>
          </div>
        </div>
      </section>
    )
  }

  return (
    <section className="mx-auto max-w-3xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6">
        <Link
          to="/requests"
          className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to My Requests</span>
        </Link>
      </div>

      <div className="rounded-md border border-line bg-surface p-6 sm:p-6 space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-5">
          <div>
            <h1 className="text-2xl font-semibold text-ink">
              {req.organization_name}
            </h1>
            <p className="mt-1 text-sm text-muted">
              {req.organization_type} · {req.official_email}
            </p>
          </div>
          {req.status === 'approved' ? (
            <span className="inline-flex items-center gap-1.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-success">
              <CheckCircle2 className="h-4 w-4" />
              Approved
            </span>
          ) : req.status === 'rejected' ? (
            <span className="inline-flex items-center gap-1.5 rounded-md border border-red-500/30 bg-red-500/10 px-3 py-1 text-xs font-medium text-danger">
              <XCircle className="h-4 w-4" />
              Rejected
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-xs font-medium text-warning">
              <Clock className="h-4 w-4" />
              Pending Review
            </span>
          )}
        </div>

        {req.status === 'approved' && (
          <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="text-sm text-success">
              Provisioned as{' '}
              <span className="font-mono font-semibold text-ink">
                {req.approved_organization_id}
              </span>{' '}
              (Tenant{' '}
              <span className="font-mono text-ink">
                {req.approved_tenant_id}
              </span>
              ). You are the organization owner.
            </div>
            <Button to="/organization" variant="primary" size="sm">
              Open Organization
            </Button>
          </div>
        )}

        {req.status === 'rejected' && req.review_notes && (
          <div className="rounded-md border border-red-500/30 bg-red-500/10 p-4 text-sm text-danger">
            <p className="font-medium text-danger">Rejection Reason</p>
            <p className="mt-1">{req.review_notes}</p>
          </div>
        )}

        <dl className="grid gap-4 sm:grid-cols-2 text-sm">
          <div>
            <dt className="text-xs uppercase tracking-wider text-muted">
              Contact Person
            </dt>
            <dd className="mt-1 text-ink">
              {req.contact_person || '—'} ({req.designation})
            </dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wider text-muted">
              Contact Email / Phone
            </dt>
            <dd className="mt-1 text-ink">
              {req.contact_email || '—'}
              {req.contact_number ? ` · ${req.contact_number}` : ''}
            </dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-xs uppercase tracking-wider text-muted">
              Description
            </dt>
            <dd className="mt-1 text-muted">{req.description || '—'}</dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-xs uppercase tracking-wider text-muted">
              Reason for Using TrustDesk
            </dt>
            <dd className="mt-1 text-muted">{req.purpose}</dd>
          </div>
        </dl>
      </div>
    </section>
  )
}
