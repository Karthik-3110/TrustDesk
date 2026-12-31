import { useState } from 'react'
import {
  Activity,
  Building2,
  ClipboardCheck,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings2,
  ShieldCheck,
  Users,
  X,
} from 'lucide-react'

const NAV_ITEMS = [
  { key: 'overview', label: 'Overview', Icon: LayoutDashboard },
  {
    key: 'approvals',
    label: 'Applications & verification',
    Icon: ClipboardCheck,
  },
  { key: 'reports', label: 'Reported organizations', Icon: ShieldCheck },
  { key: 'organizations', label: 'Organizations', Icon: Building2 },
  { key: 'users', label: 'Platform users', Icon: Users },
  { key: 'screening', label: 'Document screening', Icon: ShieldCheck },
  { key: 'ai', label: 'AI monitoring', Icon: Activity },
  { key: 'audit', label: 'Audit logs', Icon: Activity },
  { key: 'settings', label: 'Platform settings', Icon: Settings2 },
]

export function SuperAdminLayout({
  activeTab,
  onSelectTab,
  onLogout,
  children,
}) {
  const [open, setOpen] = useState(false)

  return (
    <div className="min-h-screen bg-canvas md:flex">
      {/* Dedicated Super Admin Sidebar — zero regular workspace links */}
      <aside className="border-b border-line bg-surface md:w-64 md:shrink-0 md:border-b-0 md:border-r">
        <div className="flex h-16 items-center justify-between px-4 border-b border-line">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md border border-teal-500/30 bg-teal-500/10 text-brand">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-semibold text-ink leading-tight">
                TrustDesk
              </p>
              <p className="text-[11px] text-muted leading-tight">
                Super Admin
              </p>
            </div>
          </div>
          <button
            type="button"
            className="md:hidden text-muted hover:text-ink"
            aria-label="Toggle navigation"
            onClick={() => setOpen((v) => !v)}
          >
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>

        <nav
          className={`${open ? 'flex' : 'hidden'} md:flex flex-col gap-1 p-3`}
          aria-label="Super Admin navigation"
        >
          {NAV_ITEMS.map(({ key, label, Icon }) => {
            const active = activeTab === key
            return (
              <button
                key={key}
                type="button"
                onClick={() => {
                  onSelectTab(key)
                  setOpen(false)
                }}
                className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium text-left transition-colors cursor-pointer ${
                  active
                    ? 'bg-teal-500/15 text-brand border border-teal-500/30'
                    : 'text-muted hover:text-ink hover:bg-soft border border-transparent'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </button>
            )
          })}

          <div className="my-2 h-px bg-line" />

          <button
            type="button"
            onClick={onLogout}
            className="flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium text-danger hover:bg-red-500/10 text-left transition-colors cursor-pointer"
          >
            <LogOut className="h-4 w-4 shrink-0" />
            <span>Super Admin logout</span>
          </button>
        </nav>
      </aside>

      <main className="flex-1 min-w-0 p-4 sm:p-6 lg:p-8">{children}</main>
    </div>
  )
}
