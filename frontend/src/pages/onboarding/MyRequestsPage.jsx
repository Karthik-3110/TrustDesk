import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  CheckCircle2,
  ClipboardList,
  Clock,
  Plus,
  XCircle,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { fetchMyOrganizationRequests } from '../../services/api/onboarding'

function StatusBadge({ status }) {
  if (status === 'approved') {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-xs font-medium text-emerald-300">
        <CheckCircle2 className="h-3 w-3" />
        Approved
      </span>
    )
  }
  if (status === 'rejected') {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-red-500/30 bg-red-500/10 px-2 py-0.5 text-xs font-medium text-red-300">
        <XCircle className="h-3 w-3" />
        Rejected
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-xs font-medium text-amber-300">
      <Clock className="h-3 w-3" />
      Pending
    </span>
  )
}

export function MyRequestsPage() {
  const [requests, setRequests] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const list = await fetchMyOrganizationRequests()
        if (active) setRequests(list)
      } catch (err) {
        if (active) {
          setError(err?.message || 'Unable to load your organization requests.')
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => {
      active = false
    }
  }, [])

  return (
    <section className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8 space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            My Organization Requests
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Track onboarding submissions and administrator review decisions.
          </p>
        </div>
        <Button to="/requests/new" variant="primary" size="sm">
          <Plus className="h-4 w-4" />
          <span>New Request</span>
        </Button>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="space-y-3 animate-pulse">
          <div className="h-20 rounded-xl bg-slate-900/70 border border-slate-800" />
          <div className="h-20 rounded-xl bg-slate-900/70 border border-slate-800" />
        </div>
      ) : requests.length === 0 ? (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center">
          <div className="mx-auto mb-4 inline-flex h-12 w-12 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-600/15 text-blue-400">
            <ClipboardList className="h-6 w-6" />
          </div>
          <h2 className="text-lg font-semibold text-white">
            No Organization Requests Yet
          </h2>
          <p className="mt-1.5 text-sm text-slate-400">
            Submit an organization registration request for administrator
            approval.
          </p>
          <div className="mt-5">
            <Button to="/requests/new" variant="primary" size="sm">
              <Plus className="h-4 w-4" />
              <span>Request Organization</span>
            </Button>
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          {requests.map((req) => (
            <Link
              key={req.id}
              to={`/requests/${req.id}`}
              className="block rounded-xl border border-slate-800 bg-slate-900/70 p-5 hover:border-blue-500/40 transition-colors"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <h2 className="text-base font-semibold text-white">
                      {req.organization_name}
                    </h2>
                    <StatusBadge status={req.status} />
                    {req.approved_organization_id && (
                      <span className="rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 font-mono text-xs text-blue-300">
                        {req.approved_organization_id}
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    {req.organization_type} · {req.official_email}
                  </p>
                </div>
                <span className="text-xs text-slate-500">
                  {new Date(req.submitted_at).toLocaleDateString()}
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </section>
  )
}
