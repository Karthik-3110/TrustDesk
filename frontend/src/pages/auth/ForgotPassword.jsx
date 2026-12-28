import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Loader2,
  Mail,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import {
  mapFirebaseAuthError,
  resetPassword,
} from '../../services/firebase/firebase'

export function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [sent, setSent] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')

    if (!email.trim()) {
      setError('Please enter your email address.')
      return
    }

    setSubmitting(true)
    try {
      await resetPassword(email)
      setSent(true)
    } catch (err) {
      setError(mapFirebaseAuthError(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="mx-auto max-w-md px-4 py-10 sm:px-6">
      <div className="rounded-md border border-line bg-surface p-5  ">
        {sent ? (
          <div className="text-center">
            <div className="mx-auto mb-4 inline-flex h-12 w-12 items-center justify-center rounded-md border border-teal-500/30 bg-teal-500/10 text-brand">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <h1 className="text-2xl font-semibold text-ink">
              Check your inbox
            </h1>
            <p className="mt-2 text-sm text-muted">
              If an account exists for{' '}
              <span className="font-medium text-ink">{email.trim()}</span>, a
              password reset link has been sent.
            </p>
            <div className="mt-6">
              <Button to="/login" variant="primary" className="w-full">
                Back to Login
              </Button>
            </div>
          </div>
        ) : (
          <>
            <div className="mb-6">
              <h1 className="text-2xl font-semibold tracking-tight text-ink">
                Reset your password
              </h1>
              <p className="mt-1.5 text-sm text-muted">
                Enter your email address and we&apos;ll send you a reset link.
              </p>
            </div>

            {error && (
              <div className="mb-4 flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4" noValidate>
              <div>
                <label
                  htmlFor="reset-email"
                  className="mb-1.5 block text-sm font-medium text-muted"
                >
                  Email address
                </label>
                <input
                  id="reset-email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@organization.com"
                  className="w-full rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
                />
              </div>

              <Button
                type="submit"
                variant="primary"
                className="w-full"
                disabled={submitting}
              >
                {submitting ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Mail className="h-4 w-4" />
                )}
                <span>Send Reset Link</span>
              </Button>
            </form>

            <div className="mt-6 text-center">
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink transition-colors"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                <span>Back to Login</span>
              </Link>
            </div>
          </>
        )}
      </div>
    </section>
  )
}
