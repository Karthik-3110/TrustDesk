import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, ClipboardList, Plus } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { fetchMyOrganizationRequests } from '../../services/api/onboarding'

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
    <section className="mx-auto max-w-4xl px-4 py-8 sm:px-6 lg:px-8 space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            My Organization Requests
          </h1>
          <p className="mt-1 text-sm text-muted">
            Track onboarding submissions and administrator review decisions.
          </p>
        </div>
        <Button to="/requests/new" variant="primary" size="sm">
          <Plus className="h-4 w-4" />
          <span>New Request</span>
        </Button>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="space-y-3 animate-pulse">
          <div className="h-20 rounded-md bg-surface border border-line" />
          <div className="h-20 rounded-md bg-surface border border-line" />
        </div>
      ) : requests.length === 0 ? (
        <div className="rounded-md border border-line bg-surface p-5 text-center">
          <div className="mx-auto mb-4 inline-flex h-12 w-12 items-center justify-center rounded-md border border-teal-500/30 bg-teal-600/15 text-brand">
            <ClipboardList className="h-6 w-6" />
          </div>
          <h2 className="text-lg font-semibold text-ink">
            No Organization Requests Yet
          </h2>
          <p className="mt-1.5 text-sm text-muted">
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
              className="block rounded-md border border-line bg-surface p-5 hover:border-teal-500/40 transition-colors"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <h2 className="text-base font-semibold text-ink">
                      {req.organization_name}
                    </h2>
                    <span className="text-brand capitalize">
                      {req.stage === 'legacy'
                        ? req.status
                        : req.stage.replaceAll('_', ' ')}
                    </span>
                    {req.approved_organization_id && (
                      <span className="rounded border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 font-mono text-xs text-brand">
                        {req.approved_organization_id}
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    {req.organization_type} · {req.official_email}
                  </p>
                </div>
                <span className="text-xs text-muted">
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
