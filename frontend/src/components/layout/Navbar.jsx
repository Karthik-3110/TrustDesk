import { LogOut, UserCheck } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { BrandLogo } from '../common/BrandLogo'
import { Button } from '../ui/Button'

export function Navbar() {
  const { user, firebaseUser, isAuthenticated, logout } = useAuth()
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
          {isAuthenticated ? (
            <>
              <span className="hidden sm:inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-1.5 text-xs text-slate-300">
                <UserCheck className="h-3.5 w-3.5 text-blue-400" />
                <span>{user?.full_name || user?.email}</span>
              </span>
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
