import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  ArrowLeft,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Lock,
  ShieldCheck,
} from 'lucide-react'
import {
  clearSuperAdminToken,
  getSuperAdminStatus,
  hasSuperAdminToken,
  loginSuperAdmin,
  setupSuperAdmin,
} from '../../services/api/superadmin'

export function SuperAdminEntryPage() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(true)
  const [initialized, setInitialized] = useState(false)
  const [setupAvailable, setSetupAvailable] = useState(false)
  const [loadError, setLoadError] = useState('')

  // Login form
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)

  // First-time setup form
  const [setupKey, setSetupKey] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showSetupPassword, setShowSetupPassword] = useState(false)

  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    const onPageShow = (event) => {
      if (event.persisted) {
        clearSuperAdminToken()
        setPassword('')
      }
    }
    window.addEventListener('pageshow', onPageShow)

    async function bootstrap() {
      // Only skip password modal if THIS live tab instance already holds a token
      if (hasSuperAdminToken()) {
        navigate('/superadmin/dashboard', { replace: true })
        return
      }
      setLoading(true)
      setLoadError('')
      try {
        const status = await getSuperAdminStatus()
        if (!active) return
        setInitialized(Boolean(status.initialized))
        setSetupAvailable(Boolean(status.setup_available))
      } catch (err) {
        if (active) {
          setLoadError(
            err?.message || 'Unable to check Super Admin initialization status.',
          )
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    bootstrap()
    return () => {
      active = false
      window.removeEventListener('pageshow', onPageShow)
    }
  }, [navigate])

  async function handleLogin(e) {
    e.preventDefault()
    setError('')
    if (!password) {
      setError('Enter the Super Admin password.')
      return
    }
    setSubmitting(true)
    try {
      await loginSuperAdmin(password)
      setPassword('')
      navigate('/superadmin/dashboard', { replace: true })
    } catch (err) {
      setError(err?.message || 'Invalid password.')
    } finally {
      setSubmitting(false)
    }
  }

  async function handleSetup(e) {
    e.preventDefault()
    setError('')
    if (!setupKey.trim()) {
      setError('Enter the one-time setup key.')
      return
    }
    if (newPassword.length < 16) {
      setError('Administrator password must be at least 16 characters long.')
      return
    }
    if (newPassword !== confirmPassword) {
      setError('Password and confirmation do not match.')
      return
    }
    setSubmitting(true)
    try {
      await setupSuperAdmin({
        setup_key: setupKey.trim(),
        password: newPassword,
        confirm_password: confirmPassword,
      })
      setSetupKey('')
      setNewPassword('')
      setConfirmPassword('')
      navigate('/superadmin/dashboard', { replace: true })
    } catch (err) {
      setError(err?.message || 'Unable to initialize Super Admin.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-canvas flex items-center justify-center px-4 py-12">
      <div className="w-full max-w-md rounded-xl border border-line bg-surface p-7 shadow-lg space-y-6">
        {loading ? (
          <div className="flex flex-col items-center justify-center py-10 gap-3 text-muted text-sm">
            <Loader2 className="h-6 w-6 animate-spin text-brand" />
            <span>Verifying platform security status…</span>
          </div>
        ) : loadError ? (
          <div className="space-y-4">
            <div className="flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{loadError}</span>
            </div>
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"
            >
              <ArrowLeft className="h-4 w-4" />
              Return to TrustDesk
            </Link>
          </div>
        ) : !initialized ? (
          <div className="space-y-5">
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-lg border border-teal-500/30 bg-teal-500/10 text-brand">
                <KeyRound className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-xl font-semibold text-ink">
                  Initialize Super Admin
                </h1>
                <p className="text-xs text-muted">
                  One-time independent platform setup
                </p>
              </div>
            </div>

            {!setupAvailable ? (
              <div className="rounded-md border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-warning space-y-1">
                <p className="font-medium">Initialization disabled</p>
                <p className="text-xs">
                  Configure <code>SUPERADMIN_SETUP_KEY</code> in the backend
                  environment before initializing the platform administrator.
                </p>
              </div>
            ) : (
              <form onSubmit={handleSetup} className="space-y-4" noValidate>
                {error && (
                  <div
                    role="alert"
                    className="flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger"
                  >
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{error}</span>
                  </div>
                )}

                <div>
                  <label
                    htmlFor="sa-setup-key"
                    className="mb-1.5 block text-xs font-medium text-muted"
                  >
                    One-time setup key
                  </label>
                  <input
                    id="sa-setup-key"
                    type="password"
                    autoComplete="off"
                    required
                    value={setupKey}
                    onChange={(e) => setSetupKey(e.target.value)}
                    placeholder="Enter server setup key"
                    className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink focus:border-teal-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label
                    htmlFor="sa-new-password"
                    className="mb-1.5 block text-xs font-medium text-muted"
                  >
                    New administrator password (min. 16 characters)
                  </label>
                  <div className="relative">
                    <input
                      id="sa-new-password"
                      type={showSetupPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      required
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      placeholder="Use a strong passphrase"
                      className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 pr-10 text-sm text-ink focus:border-teal-500 focus:outline-none"
                    />
                    <button
                      type="button"
                      aria-label={
                        showSetupPassword ? 'Hide password' : 'Show password'
                      }
                      onClick={() => setShowSetupPassword((v) => !v)}
                      className="absolute right-2.5 top-2.5 text-muted hover:text-ink cursor-pointer"
                    >
                      {showSetupPassword ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="sa-confirm-password"
                    className="mb-1.5 block text-xs font-medium text-muted"
                  >
                    Confirm administrator password
                  </label>
                  <input
                    id="sa-confirm-password"
                    type={showSetupPassword ? 'text' : 'password'}
                    autoComplete="new-password"
                    required
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter your passphrase"
                    className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink focus:border-teal-500 focus:outline-none"
                  />
                </div>

                <button
                  type="submit"
                  disabled={submitting}
                  className="btn primary w-full justify-center"
                >
                  {submitting ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <ShieldCheck className="h-4 w-4" />
                  )}
                  <span>
                    {submitting ? 'Initializing…' : 'Initialize Super Admin'}
                  </span>
                </button>
              </form>
            )}

            <div className="border-t border-line pt-4">
              <Link
                to="/"
                className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-ink"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Return to TrustDesk
              </Link>
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-lg border border-teal-500/30 bg-teal-500/10 text-brand">
                <Lock className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-xl font-semibold text-ink">
                  Super Admin Access
                </h1>
                <p className="text-xs text-muted">
                  Enter the platform administrator password
                </p>
              </div>
            </div>

            <form onSubmit={handleLogin} className="space-y-4" noValidate>
              {error && (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              <div>
                <label
                  htmlFor="sa-password"
                  className="mb-1.5 block text-xs font-medium text-muted"
                >
                  Administrator password
                </label>
                <div className="relative">
                  <input
                    id="sa-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter administrator password"
                    className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 pr-10 text-sm text-ink focus:border-teal-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute right-2.5 top-2.5 text-muted hover:text-ink cursor-pointer"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="btn primary w-full justify-center"
              >
                {submitting ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <ShieldCheck className="h-4 w-4" />
                )}
                <span>{submitting ? 'Unlocking…' : 'Unlock Dashboard'}</span>
              </button>
            </form>

            <div className="border-t border-line pt-4">
              <Link
                to="/"
                className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-ink"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Return to TrustDesk
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
