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
      <section className="mx-auto max-w-3xl px-4 py-14 sm:px-6">
        <div className="h-64 rounded-2xl border border-slate-800 bg-slate-900/60 animate-pulse" />
      </section>
    )
  }

  if (error || !req) {
    return (
      <section className="mx-auto max-w-2xl px-4 py-14 sm:px-6">
        <div className="rounded-xl border border-red-500/30 bg-slate-900/80 p-6 flex items-start gap-3 text-red-300">
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <h1 className="font-semibold text-white">Request Unavailable</h1>
            <p className="mt-1 text-sm">{error || 'Request not found.'}</p>
          </div>
        </div>
      </section>
    )
  }

  return (
    <section className="mx-auto max-w-3xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="mb-6">
        <Link
          to="/requests"
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to My Requests</span>
        </Link>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-5">
          <div>
            <h1 className="text-2xl font-semibold text-white">
              {req.organization_name}
            </h1>
            <p className="mt-1 text-sm text-slate-400">
              {req.organization_type} · {req.official_email}
            </p>
          </div>
          {req.status === 'approved' ? (
            <span className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
              <CheckCircle2 className="h-4 w-4" />
              Approved
            </span>
          ) : req.status === 'rejected' ? (
            <span className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-1 text-xs font-medium text-red-300">
              <XCircle className="h-4 w-4" />
              Rejected
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-xs font-medium text-amber-300">
              <Clock className="h-4 w-4" />
              Pending Review
            </span>
          )}
        </div>

        {req.status === 'approved' && (
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="text-sm text-emerald-200">
              Provisioned as{' '}
              <span className="font-mono font-semibold text-white">
                {req.approved_organization_id}
              </span>{' '}
              (Tenant{' '}
              <span className="font-mono text-white">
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
          <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200">
            <p className="font-medium text-red-300">Rejection Reason</p>
            <p className="mt-1">{req.review_notes}</p>
          </div>
        )}

        <dl className="grid gap-4 sm:grid-cols-2 text-sm">
          <div>
            <dt className="text-xs uppercase tracking-wider text-slate-500">
              Contact Person
            </dt>
            <dd className="mt-1 text-slate-200">
              {req.contact_person || '—'} ({req.designation})
            </dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wider text-slate-500">
              Contact Email / Phone
            </dt>
            <dd className="mt-1 text-slate-200">
              {req.contact_email || '—'}
              {req.contact_number ? ` · ${req.contact_number}` : ''}
            </dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-xs uppercase tracking-wider text-slate-500">
              Description
            </dt>
            <dd className="mt-1 text-slate-300">{req.description || '—'}</dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-xs uppercase tracking-wider text-slate-500">
              Reason for Using TrustDesk
            </dt>
            <dd className="mt-1 text-slate-300">{req.purpose}</dd>
          </div>
        </dl>
      </div>
    </section>
  )
}
