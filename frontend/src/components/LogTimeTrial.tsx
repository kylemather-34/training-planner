import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, logTimeTrial } from '../lib/api'
import { distanceToMeters, parseDuration } from '../lib/units'
import type { Units } from '../lib/types'

export function LogTimeTrial({
  units,
  onLogged,
}: {
  units: Units
  onLogged: (reasons: string[]) => void
}) {
  const [open, setOpen] = useState(false)
  const [distance, setDistance] = useState('')
  const [time, setTime] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    const distanceM = distanceToMeters(Number(distance), units)
    const timeS = parseDuration(time)
    if (!distanceM || !timeS) {
      setError('Enter a valid distance and time.')
      return
    }
    setBusy(true)
    try {
      const result = await logTimeTrial(distanceM, timeS)
      onLogged(result.reasons)
      setOpen(false)
      setDistance('')
      setTime('')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not log that time trial.')
    } finally {
      setBusy(false)
    }
  }

  if (!open) {
    return (
      <button className="btn btn-secondary" onClick={() => setOpen(true)}>
        Log a time trial
      </button>
    )
  }

  return (
    <form className="form" onSubmit={handleSubmit}>
      <div className="field-row">
        <input
          type="number"
          min="0"
          step="0.01"
          placeholder={`Distance (${units})`}
          value={distance}
          onChange={(e) => setDistance(e.target.value)}
        />
        <input
          type="text"
          placeholder="Time (hh:mm:ss)"
          value={time}
          onChange={(e) => setTime(e.target.value)}
        />
      </div>
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
      <div className="field-row">
        <button className="btn btn-secondary" type="submit" disabled={busy}>
          {busy ? 'Logging…' : 'Log it'}
        </button>
        <button className="btn btn-secondary" type="button" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
    </form>
  )
}
