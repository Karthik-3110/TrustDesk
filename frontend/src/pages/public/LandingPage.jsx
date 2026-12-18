import { ArrowRight, Lock, ShieldCheck, Users } from 'lucide-react'
import { Button } from '../../components/ui/Button'

const pillars = [
  {
    icon: ShieldCheck,
    title: 'Verified Organizations',
    description:
      'Structured onboarding and approval workflows for tenant organizations.',
  },
  {
    icon: Users,
    title: 'Scoped Memberships',
    description:
      'Role-aware access, invitations, and clear separation between internal teams and external users.',
  },
  {
    icon: Lock,
    title: 'Auditable Operations',
    description:
      'Every sensitive action is backed by server-enforced policies and an immutable audit trail.',
  },
]

export function LandingPage() {
  return (
    <section className="relative overflow-hidden">
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28 lg:px-8">
        <div className="mx-auto max-w-3xl text-center">
          <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-blue-500/25 bg-blue-500/10 px-3.5 py-1 text-xs font-medium text-blue-300">
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>TrustDesk Platform</span>
          </div>

          <h1 className="text-4xl font-semibold tracking-tight text-white sm:text-5xl lg:text-6xl">
            Trusted Access and Operations for Modern Organizations
          </h1>

          <p className="mt-6 text-base leading-relaxed text-slate-300 sm:text-lg">
            TrustDesk provides a secure, multi-tenant workspace for managing
            organization verification, team memberships, and auditable
            administrative workflows.
          </p>

          <div className="mt-10 flex flex-col items-center justify-center gap-3 sm:flex-row sm:gap-4">
            <Button
              to="/register"
              variant="primary"
              size="lg"
              className="w-full sm:w-auto group"
            >
              <span>Get Started</span>
              <ArrowRight className="h-4 w-4 transition-transform duration-150 group-hover:translate-x-0.5" />
            </Button>
            <Button
              to="/login"
              variant="secondary"
              size="lg"
              className="w-full sm:w-auto"
            >
              Login
            </Button>
          </div>
        </div>

        <div className="mt-20 grid gap-6 sm:grid-cols-3">
          {pillars.map(({ icon: Icon, title, description }) => (
            <div
              key={title}
              className="rounded-xl border border-slate-800/80 bg-slate-900/50 p-6 transition-colors duration-150 hover:border-blue-500/40 hover:bg-slate-900/80"
            >
              <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-lg border border-blue-500/25 bg-blue-500/10 text-blue-400">
                <Icon className="h-5 w-5" />
              </div>
              <h2 className="text-base font-semibold text-white">{title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-slate-400">
                {description}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
