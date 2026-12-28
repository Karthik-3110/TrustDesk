import { getMultiFactorResolver, TotpMultiFactorGenerator } from 'firebase/auth'
import { auth } from '../../services/firebase/firebase'
import { GoogleIcon } from '../../components/auth/GoogleIcon'
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AlertCircle, Loader2, LogIn, MailCheck, RefreshCw } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useAuth } from '../../hooks/useAuth'
import {
  loginWithEmail,
  mapFirebaseAuthError,
  sendVerificationEmail,
  signInWithGoogle,
} from '../../services/firebase/firebase'

export function Login({ admin = false }) {
  const {
    firebaseUser,
    isAuthenticated,
    syncing,
    syncError,
    retrySync,
    logout,
  } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const redirectTo = admin
    ? '/super-admin/dashboard'
    : location.state?.from?.pathname || '/organization'
  const [resolver, setResolver] = useState(null)
  const [code, setCode] = useState('')
  function handleAuthError(err) {
    if (err.code === 'auth/multi-factor-auth-required') {
      setResolver(getMultiFactorResolver(auth, err))
    } else setError(mapFirebaseAuthError(err))
  }
  async function verify(e) {
    e.preventDefault()
    setSubmitting(true)
    const hint = resolver.hints.find((h) => h.factorId === 'totp')
    try {
      if (!hint) {
        setError(
          'This account needs a supported authenticator. Contact your administrator.',
        )
        return
      }
      await resolver.resolveSignIn(
        TotpMultiFactorGenerator.assertionForSignIn(hint.uid, code),
      )
    } catch {
      setError('Verification failed. Check the current code or sign in again.')
    } finally {
      setSubmitting(false)
    }
  }

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [googleLoading, setGoogleLoading] = useState(false)
  const [resending, setResending] = useState(false)
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')

  useEffect(() => {
    if (isAuthenticated) {
      navigate(redirectTo, { replace: true })
    }
  }, [isAuthenticated, navigate, redirectTo])

  const unverifiedUser = firebaseUser && !firebaseUser.emailVerified

  async function handleEmailLogin(event) {
    event.preventDefault()
    setError('')
    setInfo('')

    if (!email.trim() || !password) {
      setError('Please enter both your email address and password.')
      return
    }

    setSubmitting(true)
    try {
      const credential = await loginWithEmail(email, password)
      if (!credential.user.emailVerified) {
        setError(
          'Your email address is not verified yet. Please verify your email before signing in.',
        )
      }
    } catch (err) {
      handleAuthError(err)
    } finally {
      setSubmitting(false)
    }
  }

  async function handleGoogleLogin() {
    setError('')
    setInfo('')
    setGoogleLoading(true)
    try {
      await signInWithGoogle()
    } catch (err) {
      handleAuthError(err)
    } finally {
      setGoogleLoading(false)
    }
  }

  async function handleResendVerification() {
    if (!firebaseUser) return
    setResending(true)
    setError('')
    setInfo('')
    try {
      await sendVerificationEmail(firebaseUser)
      setInfo(
        'Verification email sent. Check your inbox and then sign in again.',
      )
    } catch (err) {
      handleAuthError(err)
    } finally {
      setResending(false)
    }
  }

  const busy = submitting || googleLoading || syncing

  return (
    <section className="mx-auto max-w-md px-4 py-10 sm:px-6">
      <div className="rounded-md border border-line bg-surface p-5  ">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            {admin ? 'Super Admin sign in' : 'Sign in to TrustDesk'}
          </h1>
          <p className="mt-1.5 text-sm text-muted">
            {admin
              ? 'Use your administrator email and password.'
              : 'Access your documents and invitations.'}
          </p>
        </div>

        {error && (
          <div className="mb-4 flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {syncError && firebaseUser?.emailVerified && (
          <div className="mb-4 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
            <p className="font-medium">Couldn’t load your profile</p>
            <p className="mt-1 text-xs text-danger">{syncError}</p>
            <div className="mt-3 flex gap-2">
              <Button
                type="button"
                size="sm"
                variant="primary"
                onClick={retrySync}
                disabled={syncing}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                <span>Retry</span>
              </Button>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={logout}
              >
                Sign Out
              </Button>
            </div>
          </div>
        )}

        {unverifiedUser && (
          <div className="mb-4 rounded-md border border-amber-500/30 bg-amber-500/10 p-3 text-sm text-warning">
            <div className="flex items-start gap-2.5">
              <MailCheck className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
              <div>
                <p className="font-medium">Email verification required</p>
                <p className="mt-1 text-xs text-warning">
                  Signed in as {firebaseUser.email}, which is not verified yet.
                </p>
              </div>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={handleResendVerification}
                disabled={resending}
              >
                {resending ? 'Sending...' : 'Resend Verification'}
              </Button>
              <Button type="button" size="sm" variant="ghost" onClick={logout}>
                Use Another Account
              </Button>
            </div>
          </div>
        )}

        {info && (
          <div className="mb-4 rounded-md border border-teal-500/30 bg-teal-500/10 p-3 text-sm text-brand">
            {info}
          </div>
        )}

        {resolver ? (
          <form className="stack" onSubmit={verify}>
            <label className="field">
              Authenticator code
              <input
                required
                pattern="[0-9]{6}"
                autoComplete="one-time-code"
                inputMode="numeric"
                value={code}
                onChange={(e) => setCode(e.target.value)}
              />
            </label>
            <button className="btn primary" disabled={busy}>
              Verify
            </button>
            <button type="button" onClick={() => setResolver(null)}>
              Back
            </button>
          </form>
        ) : (
          <>
            {!admin && (
              <>
                <Button
                  type="button"
                  variant="secondary"
                  className="w-full"
                  onClick={handleGoogleLogin}
                  disabled={busy}
                >
                  {googleLoading ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <GoogleIcon />
                  )}
                  <span>Continue with Google</span>
                </Button>

                <div className="my-6 flex items-center gap-3">
                  <div className="h-px flex-1 bg-soft" />
                  <span className="text-xs uppercase tracking-wider text-muted">
                    or
                  </span>
                  <div className="h-px flex-1 bg-soft" />
                </div>
              </>
            )}
            <form onSubmit={handleEmailLogin} className="space-y-4" noValidate>
              <div>
                <label
                  htmlFor="login-email"
                  className="mb-1.5 block text-sm font-medium text-muted"
                >
                  Email address
                </label>
                <input
                  id="login-email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@organization.com"
                  className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
                />
              </div>

              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <label
                    htmlFor="login-password"
                    className="block text-sm font-medium text-muted"
                  >
                    Password
                  </label>
                  <Link
                    to="/forgot-password"
                    className="text-xs text-brand hover:text-brand transition-colors"
                  >
                    Forgot password?
                  </Link>
                </div>
                <input
                  id="login-password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
                />
              </div>

              <Button
                type="submit"
                variant="primary"
                className="w-full"
                disabled={busy}
              >
                {submitting || syncing ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <LogIn className="h-4 w-4" />
                )}
                <span>{syncing ? 'Signing in…' : 'Sign In'}</span>
              </Button>
            </form>

            {!admin && (
              <p className="mt-6 text-center text-sm text-muted">
                Don&apos;t have an account?{' '}
                <Link
                  to="/register"
                  className="font-medium text-brand hover:text-brand transition-colors"
                >
                  Create one
                </Link>
              </p>
            )}
          </>
        )}
      </div>
    </section>
  )
}
