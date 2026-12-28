import { useState } from 'react'
import { multiFactor, TotpMultiFactorGenerator } from 'firebase/auth'
import { useAuth } from '../../hooks/useAuth'

export function AuthenticatorSetup({ user }) {
  const [secret, setSecret] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const { logout } = useAuth()
  async function begin() {
    setBusy(true)
    setError('')
    try {
      setSecret(
        await TotpMultiFactorGenerator.generateSecret(
          await multiFactor(user).getSession(),
        ),
      )
    } catch {
      setError(
        'Sign in again and check that your Firebase project supports authenticator apps.',
      )
    } finally {
      setBusy(false)
    }
  }
  async function verify(e) {
    e.preventDefault()
    setBusy(true)
    try {
      const assertion = TotpMultiFactorGenerator.assertionForEnrollment(
        secret,
        e.target.code.value.trim(),
      )
      await multiFactor(user).enroll(assertion, 'TrustDesk')
      setSecret(null)
      await logout()
    } catch {
      setError(
        'Could not verify the code. Try the latest code or restart setup.',
      )
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="panel stack">
      <h2>Two-step verification</h2>
      {multiFactor(user).enrolledFactors.some((f) => f.factorId === 'totp') ? (
        <p>Authenticator enrolled.</p>
      ) : secret ? (
        <form className="stack" onSubmit={verify}>
          <p>
            Enter this private setup key in your authenticator app. After
            verification, sign in again.
          </p>
          <code>{secret.secretKey}</code>
          <label className="field">
            Authenticator code
            <input
              autoComplete="one-time-code"
              required
              name="code"
              pattern="[0-9]{6}"
            />
          </label>
          <div className="actions">
            <button className="btn primary" disabled={busy}>
              Verify and sign out
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => setSecret(null)}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <button className="btn" onClick={begin} disabled={busy}>
          Set up authenticator
        </button>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  )
}
