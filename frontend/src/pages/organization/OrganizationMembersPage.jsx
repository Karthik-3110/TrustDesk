import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, ArrowLeft, Shield, Users } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useOrganization } from '../../hooks/useOrganization'
import { fetchOrganizationMembers } from '../../services/api/organizations'

export function OrganizationMembersPage() {
  const { activeOrganization, loading: orgLoading } = useOrganization()
  const [members, setMembers] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const orgId = activeOrganization?.organization_id

  useEffect(() => {
    let active = true

    async function loadMembers() {
      if (!orgId) {
        setMembers([])
        return
      }
      setLoading(true)
      setError('')
      try {
        const list = await fetchOrganizationMembers(orgId)
        if (active) setMembers(list)
      } catch (err) {
        if (active) {
          setError(err?.message || 'Unable to load organization members.')
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    loadMembers()
    return () => {
      active = false
    }
  }, [orgId])

  if (orgLoading) {
    return null
  }

  if (!activeOrganization) {
    return (
      <section className="mx-auto max-w-2xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center">
          <h1 className="text-xl font-semibold text-white">
            No Active Organization
          </h1>
          <p className="mt-2 text-sm text-slate-400">
            Select an organization first to view its members.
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
    <section className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="mb-6">
        <Link
          to="/organization"
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to {activeOrganization.name}</span>
        </Link>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 sm:p-8 shadow-xl shadow-slate-950/50">
        <div className="flex items-center justify-between gap-4 border-b border-slate-800 pb-5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-600/15 text-blue-400">
              <Users className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-semibold text-white">
                Organization Members
              </h1>
              <p className="text-sm text-slate-400">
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
          <span className="rounded-md border border-slate-700 bg-slate-800/70 px-2.5 py-1 text-xs text-slate-300">
            {members.length} {members.length === 1 ? 'member' : 'members'}
          </span>
        </div>

        {error && (
          <div className="mt-5 flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <div className="mt-6 space-y-3 animate-pulse">
            <div className="h-14 rounded-xl bg-slate-800/60" />
            <div className="h-14 rounded-xl bg-slate-800/60" />
          </div>
        ) : (
          <div className="mt-6 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-800 text-xs uppercase tracking-wider text-slate-500">
                  <th className="pb-3 pr-4 font-medium">Member</th>
                  <th className="pb-3 pr-4 font-medium">User ID</th>
                  <th className="pb-3 pr-4 font-medium">Role</th>
                  <th className="pb-3 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {members.map((member) => (
                  <tr key={member.user_id} className="text-slate-200">
                    <td className="py-3.5 pr-4">
                      <div className="font-medium text-white">
                        {member.full_name}
                      </div>
                      <div className="text-xs text-slate-400">
                        {member.email}
                      </div>
                    </td>
                    <td className="py-3.5 pr-4 font-mono text-xs text-blue-300">
                      {member.user_id}
                    </td>
                    <td className="py-3.5 pr-4">
                      <span className="inline-flex items-center gap-1 rounded-md border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-xs font-medium capitalize text-blue-300">
                        <Shield className="h-3 w-3" />
                        {member.role}
                      </span>
                    </td>
                    <td className="py-3.5 capitalize text-xs text-emerald-400">
                      {member.status}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  )
}
