import { Building2, ClipboardList, Globe, LogOut, ShieldCheck, UserCheck } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'
import { BrandLogo } from '../common/BrandLogo'
import { Button } from '../ui/Button'

export function Navbar() {
  const { user, firebaseUser, isAuthenticated, logout } = useAuth()
  const { activeOrganization, pendingInvitations } = useOrganization()
  const navigate = useNavigate()

  async function handleLogout() {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/85 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <BrandLogo />
        <nav className="flex items-center gap-3">
          <Link
            to="/explore"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-1.5 text-xs text-slate-300 hover:border-blue-500/40 hover:text-white transition-colors"
          >
            <Globe className="h-3.5 w-3.5 text-blue-400" />
            <span>Explore</span>
          </Link>
          {isAuthenticated ? (
            <>
              <Link
                to="/requests"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-1.5 text-xs text-slate-300 hover:border-blue-500/40 hover:text-white transition-colors"
              >
                <ClipboardList className="h-3.5 w-3.5 text-blue-400" />
                <span className="hidden md:inline">Requests</span>
              </Link>
              {user?.is_platform_admin && (
                <Link
                  to="/admin"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/30 bg-blue-500/10 px-3 py-1.5 text-xs text-blue-300 hover:bg-blue-500/20 transition-colors"
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  <span>Admin</span>
                </Link>
              )}
              <Link
                to="/organization"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-1.5 text-xs text-slate-300 hover:border-blue-500/40 hover:text-white transition-colors"
              >
                <Building2 className="h-3.5 w-3.5 text-blue-400" />
                <span className="max-w-[140px] truncate">
                  {activeOrganization
                    ? activeOrganization.name
                    : 'Organizations'}
                </span>
                {pendingInvitations.length > 0 && (
                  <span className="inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-blue-600 px-1 text-[10px] font-semibold text-white">
                    {pendingInvitations.length}
                  </span>
                )}
              </Link>
              <Link
                to="/profile"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-1.5 text-xs text-slate-300 hover:border-blue-500/40 hover:text-white transition-colors"
              >
                <UserCheck className="h-3.5 w-3.5 text-blue-400" />
                <span className="hidden sm:inline">
                  {user?.full_name || user?.email}
                </span>
                <span className="sm:hidden">Profile</span>
              </Link>
              <Button
                type="button"
                onClick={handleLogout}
                variant="secondary"
                size="sm"
              >
                <LogOut className="h-4 w-4" />
                <span>Logout</span>
              </Button>
            </>
          ) : firebaseUser ? (
            <Button
              type="button"
              onClick={handleLogout}
              variant="secondary"
              size="sm"
            >
              <LogOut className="h-4 w-4" />
              <span>Sign Out</span>
            </Button>
          ) : (
            <>
              <Button to="/login" variant="ghost" size="sm">
                Login
              </Button>
              <Button to="/register" variant="primary" size="sm">
                Get Started
              </Button>
            </>
          )}
        </nav>
      </div>
    </header>
  )
}
