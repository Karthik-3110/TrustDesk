import { useEffect, useState } from 'react'
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  KeyRound,
  Loader2,
  LogOut,
  Mail,
  Pencil,
  Save,
  ShieldCheck,
  User as UserIcon,
  X,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { PendingInvitationsSection } from '../../components/common/PendingInvitationsSection'
import { Button } from '../../components/ui/Button'
import { AuthenticatorSetup } from '../../components/auth/AuthenticatorSetup'
import { useAuth } from '../../hooks/useAuth'

function formatProvider(provider) {
  if (!provider) return 'Email / Password'
  if (provider === 'google.com') return 'Google'
  if (provider === 'password') return 'Email / Password'
  return provider
}

function formatDate(isoString) {
  if (!isoString) return '—'
  try {
    return new Intl.DateTimeFormat('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    }).format(new Date(isoString))
  } catch {
    return isoString
  }
}

function getInitials(name, email) {
  const source = (name || email || 'U').trim()
  const parts = source.split(/\s+/).filter(Boolean)
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase()
  }
  return source.slice(0, 2).toUpperCase()
}

export function ProfilePage() {
  const { user, firebaseUser, updateProfile, logout } = useAuth()
  const navigate = useNavigate()

  const [editing, setEditing] = useState(false)
  const [fullName, setFullName] = useState(user?.full_name || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    if (user?.full_name) {
      setFullName(user.full_name)
    }
  }, [user?.full_name])

  const avatarUrl = user?.profile_picture || firebaseUser?.photoURL || null
  const providerLabel = formatProvider(
    user?.auth_provider || firebaseUser?.providerData?.[0]?.providerId,
  )

  async function handleSave(event) {
    event.preventDefault()
    setError('')
    setSuccess('')

    const trimmed = fullName.trim()
    if (!trimmed) {
      setError('Full name cannot be empty.')
      return
    }
    if (trimmed.length > 150) {
      setError('Full name must be 150 characters or fewer.')
      return
    }

    setSaving(true)
    try {
      await updateProfile({ full_name: trimmed })
      setEditing(false)
      setSuccess('Profile updated.')
    } catch (err) {
      setError(err?.message || 'Unable to update profile. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  function handleCancelEdit() {
    setFullName(user?.full_name || '')
    setError('')
    setEditing(false)
  }

  async function handleLogout() {
    await logout()
    navigate('/login', { replace: true })
  }

  if (!user) {
    return null
  }

  return (
    <section className="mx-auto max-w-3xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="rounded-md border border-line bg-surface p-6 sm:p-6  ">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between border-b border-line pb-6">
          <div className="flex items-center gap-4">
            {avatarUrl ? (
              <img
                src={avatarUrl}
                alt={user.full_name}
                referrerPolicy="no-referrer"
                className="h-16 w-16 rounded-full border border-teal-500/30 object-cover"
              />
            ) : (
              <div className="flex h-16 w-16 items-center justify-center rounded-full border border-teal-500/30 bg-teal-600/15 text-lg font-semibold text-brand">
                {getInitials(user.full_name, user.email)}
              </div>
            )}
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="text-xl font-semibold tracking-tight text-ink">
                  {user.full_name}
                </h1>
                <span className="rounded-md border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 font-mono text-xs font-semibold text-brand">
                  {user.id}
                </span>
              </div>
              <p className="mt-1 text-sm text-muted">{user.email}</p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {!editing && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => {
                  setSuccess('')
                  setError('')
                  setEditing(true)
                }}
              >
                <Pencil className="h-3.5 w-3.5" />
                <span>Edit Name</span>
              </Button>
            )}
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={handleLogout}
            >
              <LogOut className="h-4 w-4" />
              <span>Logout</span>
            </Button>
          </div>
        </div>

        {error && (
          <div className="mt-5 flex items-start gap-2.5 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-sm text-danger">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {success && (
          <div className="mt-5 flex items-center gap-2.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-success">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{success}</span>
          </div>
        )}

        {editing && (
          <form
            onSubmit={handleSave}
            className="mt-6 rounded-md border border-line bg-canvas p-5"
            noValidate
          >
            <label
              htmlFor="profile-full-name"
              className="mb-1.5 block text-sm font-medium text-muted"
            >
              Full Name
            </label>
            <div className="flex flex-col gap-3 sm:flex-row">
              <input
                id="profile-full-name"
                type="text"
                maxLength={150}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="flex-1 rounded-md border border-line bg-canvas px-3.5 py-2 text-sm text-ink placeholder-muted focus:border-teal-500 focus-visible:outline-brand focus:ring-1 focus:ring-teal-500"
              />
              <div className="flex gap-2">
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={saving}
                >
                  {saving ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Save className="h-4 w-4" />
                  )}
                  <span>{saving ? 'Saving...' : 'Save'}</span>
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={handleCancelEdit}
                  disabled={saving}
                >
                  <X className="h-4 w-4" />
                  <span>Cancel</span>
                </Button>
              </div>
            </div>
            <p className="mt-2 text-xs text-muted">
              Your TrustDesk ID, email address, and authentication provider are
              managed by your identity provider and cannot be modified here.
            </p>
          </form>
        )}

        <dl className="mt-6 grid gap-4 sm:grid-cols-2">
          <div className="rounded-md border border-line bg-canvas p-4">
            <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-muted">
              <KeyRound className="h-3.5 w-3.5" />
              <span>TrustDesk User ID</span>
            </dt>
            <dd className="mt-1.5 font-mono text-sm font-semibold text-brand">
              {user.id}
            </dd>
          </div>

          <div className="rounded-md border border-line bg-canvas p-4">
            <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-muted">
              <UserIcon className="h-3.5 w-3.5" />
              <span>Full Name</span>
            </dt>
            <dd className="mt-1.5 text-sm font-medium text-ink">
              {user.full_name}
            </dd>
          </div>

          <div className="rounded-md border border-line bg-canvas p-4">
            <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-muted">
              <Mail className="h-3.5 w-3.5" />
              <span>Email Address</span>
            </dt>
            <dd className="mt-1.5 flex items-center gap-2 text-sm text-ink">
              <span className="truncate">{user.email}</span>
              {user.email_verified && (
                <span className="shrink-0 rounded bg-emerald-500/10 px-1.5 py-0.5 text-xs font-medium text-success border border-emerald-500/20">
                  Verified
                </span>
              )}
            </dd>
          </div>

          <div className="rounded-md border border-line bg-canvas p-4">
            <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-muted">
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>Authentication Provider</span>
            </dt>
            <dd className="mt-1.5 text-sm text-ink">{providerLabel}</dd>
          </div>

          <div className="rounded-md border border-line bg-canvas p-4">
            <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-muted">
              <Calendar className="h-3.5 w-3.5" />
              <span>Account Created</span>
            </dt>
            <dd className="mt-1.5 text-sm text-ink">
              {formatDate(user.created_at)}
            </dd>
          </div>

          <div className="rounded-md border border-line bg-canvas p-4">
            <dt className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-muted">
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Account Status</span>
            </dt>
            <dd className="mt-1.5 inline-flex items-center gap-1.5 text-sm font-medium text-success">
              <span
                className={`h-2 w-2 rounded-full ${
                  user.is_active ? 'bg-emerald-400' : 'bg-red-400'
                }`}
              />
              <span>{user.is_active ? 'Active' : 'Inactive'}</span>
            </dd>
          </div>
        </dl>
      </div>

      {user.is_platform_admin && <AuthenticatorSetup user={firebaseUser} />}
      <PendingInvitationsSection />
    </section>
  )
}
