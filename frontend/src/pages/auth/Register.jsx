import { GoogleIcon } from '../../components/auth/GoogleIcon'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertCircle, CheckCircle2, Loader2, UserPlus } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useAuth } from '../../hooks/useAuth'
import {
  logout,
  mapFirebaseAuthError,
  registerWithEmail,
  signInWithGoogle,
} from '../../services/firebase/firebase'

export function Register() {
  const { isAuthenticated, syncing } = useAuth()
  const navigate = useNavigate()

  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [googleLoading, setGoogleLoading] = useState(false)
  const [error, setError] = useState('')
  const [verificationSentTo, setVerificationSentTo] = useState('')

  useEffect(() => {
    if (isAuthenticated) {
      navigate('/personal', { replace: true })
    }
  }, [isAuthenticated, navigate])

  async function handleEmailRegister(event) {
    event.preventDefault()
    setError('')

    if (!fullName.trim()) {
      setError('Please enter your full name.')
      return
    }
    if (!email.trim()) {
      setError('Please enter your email address.')
      return
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters long.')
      return
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setSubmitting(true)
    try {
      await registerWithEmail({ fullName, email, password })
      // Do not create an active application session until the email is verified.
      await logout()
      setVerificationSentTo(email.trim())
    } catch (err) {
      setError(mapFirebaseAuthError(err))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleGoogleRegister() {
    setError('')
    setGoogleLoading(true)
    try {
      await signInWithGoogle()
    } catch (err) {
      setError(mapFirebaseAuthError(err))
    } finally {
      setGoogleLoading(false)
    }
  }

  if (verificationSentTo) {
    return (
      <section className="mx-auto max-w-md px-4 py-10 sm:px-6">
        <div className="rounded-md border border-line bg-surface p-5 text-center  ">
          <div className="mx-auto mb-4 inline-flex h-12 w-12 items-center justify-center rounded-md border border-teal-500/30 bg-teal-500/10 text-brand">
            <CheckCircle2 className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-semibold text-ink">Verify your email</h1>
          <p className="mt-3 text-sm leading-relaxed text-muted">
            We sent a verification link to{' '}
            <span className="font-medium text-ink">{verificationSentTo}</span>.
            Please verify your email address before signing in.
          </p>
          <div className="mt-6">
            <Button to="/login" variant="primary" className="w-full">
              Go to Login
            </Button>
          </div>
        </div>
      </section>
    )
  }

  const busy = submitting || googleLoading || syncing

  return (
    <section className="mx-auto max-w-md px-4 py-10 sm:px-6">
      <div className="rounded-md border border-line bg-surface p-5  ">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Create your TrustDesk account
          </h1>
          <p className="mt-1.5 text-sm text-muted">
            Get started with Google or your work email.
          </p>
        </div>

        {error && (
          <div className="mb-4 flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <Button
          type="button"
          variant="secondary"
          className="w-full"
          onClick={handleGoogleRegister}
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

        <form onSubmit={handleEmailRegister} className="space-y-4" noValidate>
          <div>
            <label
              htmlFor="register-name"
              className="mb-1.5 block text-sm font-medium text-muted"
            >
              Full name
            </label>
            <input
              id="register-name"
              type="text"
              autoComplete="name"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Jane Doe"
              className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
            />
          </div>

          <div>
            <label
              htmlFor="register-email"
              className="mb-1.5 block text-sm font-medium text-muted"
            >
              Email address
            </label>
            <input
              id="register-email"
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
            <label
              htmlFor="register-password"
              className="mb-1.5 block text-sm font-medium text-muted"
            >
              Password
            </label>
            <input
              id="register-password"
              type="password"
              autoComplete="new-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 6 characters"
              className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
            />
          </div>

          <div>
            <label
              htmlFor="register-confirm-password"
              className="mb-1.5 block text-sm font-medium text-muted"
            >
              Confirm password
            </label>
            <input
              id="register-confirm-password"
              type="password"
              autoComplete="new-password"
              required
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Re-enter your password"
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
              <UserPlus className="h-4 w-4" />
            )}
            <span>Create Account</span>
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-muted">
          Already have an account?{' '}
          <Link
            to="/login"
            className="font-medium text-brand hover:text-brand transition-colors"
          >
            Sign in
          </Link>
        </p>
      </div>
    </section>
  )
}
