import { useState } from 'react'
import type { FormEvent } from 'react'
import {
  ApiError,
  completeGarminMfa,
  connectGarmin,
  disconnectGarmin,
  syncGarminPlan,
} from '../lib/api'

export function GarminConnect({
  connected,
  onChanged,
}: {
  connected: boolean
  onChanged: () => void
}) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [mfaCode, setMfaCode] = useState('')
  const [stateToken, setStateToken] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [pushMessage, setPushMessage] = useState<string | null>(null)

  async function handleConnect(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const result = await connectGarmin(email, password)
      if (result.status === 'mfa_required' && result.state_token) {
        setStateToken(result.state_token)
      } else {
        setPassword('')
        onChanged()
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not connect to Garmin.')
    } finally {
      setBusy(false)
    }
  }

  async function handleVerifyMfa(e: FormEvent) {
    e.preventDefault()
    if (!stateToken) return
    setBusy(true)
    setError(null)
    try {
      await completeGarminMfa(stateToken, mfaCode)
      setPassword('')
      setStateToken(null)
      setMfaCode('')
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'That code did not work.')
    } finally {
      setBusy(false)
    }
  }

  async function handleDisconnect() {
    setBusy(true)
    setError(null)
    try {
      await disconnectGarmin()
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not disconnect Garmin.')
    } finally {
      setBusy(false)
    }
  }

  async function handlePushNow() {
    setBusy(true)
    setError(null)
    setPushMessage(null)
    try {
      const result = await syncGarminPlan()
      setPushMessage(
        result.failed > 0
          ? `Pushed ${result.pushed}, ${result.failed} failed.`
          : `Pushed ${result.pushed} workouts to Garmin.`,
      )
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not push to Garmin.')
    } finally {
      setBusy(false)
    }
  }

  if (connected) {
    return (
      <section className="settings-section">
        <h2>Garmin</h2>
        <p className="success-message">Connected - upcoming workouts sync automatically.</p>
        <button className="btn btn-secondary" onClick={handlePushNow} disabled={busy}>
          {busy ? 'Pushing…' : 'Push to Garmin now'}
        </button>
        {pushMessage && <p className="subtitle">{pushMessage}</p>}
        <button className="btn btn-secondary" onClick={handleDisconnect} disabled={busy}>
          Disconnect Garmin
        </button>
        {error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}
      </section>
    )
  }

  return (
    <section className="settings-section">
      <h2>Garmin</h2>
      <p className="subtitle">
        Connect your Garmin account to push upcoming workouts straight to your watch - no
        file transfer needed. This uses an unofficial connection (your Garmin password isn't
        stored, only an encrypted session) since Garmin has no public sign-in for apps like
        this one.
      </p>
      {!stateToken ? (
        <form className="form" onSubmit={handleConnect}>
          <label>
            Garmin email
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label>
            Garmin password
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <button className="btn btn-secondary" type="submit" disabled={busy}>
            {busy ? 'Connecting…' : 'Connect Garmin'}
          </button>
        </form>
      ) : (
        <form className="form" onSubmit={handleVerifyMfa}>
          <label>
            Garmin sent a verification code - enter it here
            <input
              type="text"
              required
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
            />
          </label>
          <button className="btn btn-secondary" type="submit" disabled={busy}>
            {busy ? 'Verifying…' : 'Verify'}
          </button>
        </form>
      )}
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
