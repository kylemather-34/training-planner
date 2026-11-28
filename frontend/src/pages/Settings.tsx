import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { CalendarSync } from '../components/CalendarSync'
import { GarminConnect } from '../components/GarminConnect'
import { Loading } from '../components/Loading'
import { NavBar } from '../components/NavBar'
import { WarningBanner } from '../components/WarningBanner'
import { ApiError, deleteMe, getMe, syncStrava, updateMe } from '../lib/api'
import { clearToken } from '../lib/auth'
import type { Me, PlanUpdate, Units } from '../lib/types'

export function SettingsPage() {
  const navigate = useNavigate()
  const [me, setMe] = useState<Me | null>(null)
  const [syncing, setSyncing] = useState(false)
  const [syncMessage, setSyncMessage] = useState<string | null>(null)
  const [planUpdate, setPlanUpdate] = useState<PlanUpdate | null>(null)
  const [disconnecting, setDisconnecting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function load() {
    getMe()
      .then(setMe)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load settings.'))
  }

  useEffect(load, [])

  async function handleUnitsChange(units: Units) {
    setError(null)
    try {
      setMe(await updateMe(units))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update units.')
    }
  }

  async function handleSync() {
    setSyncing(true)
    setSyncMessage(null)
    setPlanUpdate(null)
    setError(null)
    try {
      const result = await syncStrava()
      setSyncMessage(`Synced ${result.total} runs (${result.imported} new).`)
      if (result.plan_update?.regenerated) setPlanUpdate(result.plan_update)
      load()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Sync failed. Please try again.')
    } finally {
      setSyncing(false)
    }
  }

  function handleLogout() {
    clearToken()
    navigate('/login')
  }

  async function handleDisconnect() {
    if (!confirm('Disconnect Strava and delete all your RunPlanner data? This cannot be undone.')) {
      return
    }
    setDisconnecting(true)
    try {
      await deleteMe()
      clearToken()
      navigate('/login')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not disconnect. Please try again.')
      setDisconnecting(false)
    }
  }

  if (!me) return <Loading />

  return (
    <div className="screen screen-with-nav">
      <h1>Settings</h1>

      <section className="settings-section">
        <h2>Profile</h2>
        <p>
          {me.first_name} {me.last_name}
        </p>
        <p className="subtitle">
          {me.activity_count} runs synced
          {me.last_synced_at
            ? ` · last synced ${new Date(me.last_synced_at * 1000).toLocaleString()}`
            : ''}
        </p>
        <button className="btn btn-secondary" onClick={handleLogout}>
          Log out
        </button>
      </section>

      <section className="settings-section">
        <h2>Units</h2>
        <fieldset className="units-choice">
          <label className="radio">
            <input
              type="radio"
              name="units"
              checked={me.units === 'km'}
              onChange={() => handleUnitsChange('km')}
            />
            Kilometres
          </label>
          <label className="radio">
            <input
              type="radio"
              name="units"
              checked={me.units === 'mi'}
              onChange={() => handleUnitsChange('mi')}
            />
            Miles
          </label>
        </fieldset>
      </section>

      <section className="settings-section">
        <h2>Strava</h2>
        <button className="btn btn-secondary" onClick={handleSync} disabled={syncing}>
          {syncing ? 'Syncing…' : 'Sync runs now'}
        </button>
        {syncMessage && <p className="success-message">{syncMessage}</p>}
        {planUpdate && (
          <div className="plan-update-note">
            <p className="field-group-label">Plan updated</p>
            <WarningBanner warnings={planUpdate.reasons} />
            <Link to="/" className="back-link">
              View your updated plan →
            </Link>
          </div>
        )}
      </section>

      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}

      <GarminConnect connected={me.garmin_connected} onChanged={load} />

      <CalendarSync />

      <section className="settings-section settings-danger">
        <h2>Disconnect</h2>
        <p className="subtitle">Revokes RunPlanner's access to Strava and deletes all your data.</p>
        <button className="btn btn-danger" onClick={handleDisconnect} disabled={disconnecting}>
          {disconnecting ? 'Disconnecting…' : 'Disconnect & delete my data'}
        </button>
      </section>

      <NavBar />
    </div>
  )
}
