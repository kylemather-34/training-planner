import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Loading } from '../components/Loading'
import { OnboardingTutorial } from '../components/OnboardingTutorial'
import { WarningBanner } from '../components/WarningBanner'
import {
  ApiError,
  createPlan,
  getFitness,
  getMe,
  syncStrava,
  updateMe,
} from '../lib/api'
import { distanceToMeters, parseDuration } from '../lib/units'
import type { FitnessSnapshot, GoalDistance, PlanDisplay, Units } from '../lib/types'

const GOALS: Array<{ value: GoalDistance; label: string }> = [
  { value: '5k', label: '5K' },
  { value: '10k', label: '10K' },
  { value: 'half', label: 'Half marathon' },
  { value: 'marathon', label: 'Marathon' },
]

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const DEFAULT_RUN_DAYS = [0, 2, 4, 6]

export function OnboardingPage() {
  const navigate = useNavigate()
  const [loadingMe, setLoadingMe] = useState(true)
  const [showTutorial, setShowTutorial] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<PlanDisplay | null>(null)
  const [fitness, setFitness] = useState<FitnessSnapshot | null>(null)

  const [goal, setGoal] = useState<GoalDistance>('10k')
  const [raceDate, setRaceDate] = useState('')
  const [runDays, setRunDays] = useState<number[]>(DEFAULT_RUN_DAYS)
  const [units, setUnits] = useState<Units>('km')
  const [goalTime, setGoalTime] = useState('')
  const [longestLongRun, setLongestLongRun] = useState('')
  const [recentRaceDistance, setRecentRaceDistance] = useState('')
  const [recentRaceTime, setRecentRaceTime] = useState('')

  useEffect(() => {
    getMe()
      .then((me) => setUnits(me.units))
      .catch(() => undefined)
      .finally(() => setLoadingMe(false))
  }, [])

  useEffect(() => {
    if (showTutorial || loadingMe) return
    // Best-effort refresh so "your current training" reflects real recent data.
    syncStrava()
      .catch(() => undefined)
      .then(() => getFitness())
      .then(setFitness)
      .catch(() => undefined)
  }, [showTutorial, loadingMe])

  if (loadingMe) return <Loading />

  if (showTutorial) {
    return <OnboardingTutorial onContinue={() => setShowTutorial(false)} />
  }

  function toggleRunDay(day: number) {
    setRunDays((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day].sort(),
    )
  }

  const runDaysValid = runDays.length >= 3 && runDays.length <= 6

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    if (!runDaysValid) {
      setError('Pick between 3 and 6 running days.')
      return
    }
    setSubmitting(true)
    try {
      await updateMe(units)
      await syncStrava().catch(() => undefined)

      const goalTimeS = parseDuration(goalTime)
      const longRunTargetM = longestLongRun
        ? distanceToMeters(Number(longestLongRun), units)
        : null
      const recentRace =
        recentRaceDistance && recentRaceTime
          ? {
              distance_m: distanceToMeters(Number(recentRaceDistance), units),
              time_s: parseDuration(recentRaceTime) ?? 0,
            }
          : null

      const plan = await createPlan({
        goal,
        race_date: raceDate,
        run_days: runDays,
        goal_time_s: goalTimeS,
        long_run_target_m: longRunTargetM,
        recent_race: recentRace,
      })
      setResult(plan)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  if (result) {
    return (
      <div className="screen">
        <h1>Your plan is ready</h1>
        <p className="subtitle">
          {result.weeks.length} weeks to your {GOALS.find((g) => g.value === result.goal)?.label}.
        </p>
        <WarningBanner warnings={result.warnings} />
        {result.garmin_push && (
          <p className="subtitle">
            {result.garmin_push.failed > 0
              ? `Pushed ${result.garmin_push.pushed} workouts to Garmin (${result.garmin_push.failed} failed).`
              : `Pushed ${result.garmin_push.pushed} workouts to Garmin - check your watch.`}
          </p>
        )}
        <button className="btn btn-primary" onClick={() => navigate('/')}>
          View your plan
        </button>
      </div>
    )
  }

  return (
    <div className="screen">
      <h1>Set up your plan</h1>

      {fitness && (fitness.baseline_weekly_km > 0 || fitness.longest_run_km > 0) && (
        <div className="warning-banner fitness-summary">
          <p className="field-group-label">Your current training</p>
          <p>
            ~{fitness.baseline_weekly_km} {units}/week · longest recent run{' '}
            {fitness.longest_run_km} {units}
          </p>
        </div>
      )}

      <form className="form" onSubmit={handleSubmit}>
        <label>
          Goal distance
          <select value={goal} onChange={(e) => setGoal(e.target.value as GoalDistance)}>
            {GOALS.map((g) => (
              <option key={g.value} value={g.value}>
                {g.label}
              </option>
            ))}
          </select>
        </label>

        <label>
          Race date
          <input
            type="date"
            required
            value={raceDate}
            onChange={(e) => setRaceDate(e.target.value)}
          />
        </label>

        <fieldset>
          <legend>
            Which days do you run? <span className="optional">(pick 3 to 6)</span>
          </legend>
          <div className="day-picker">
            {WEEKDAYS.map((day, i) => (
              <label key={day} className={`day-toggle ${runDays.includes(i) ? 'selected' : ''}`}>
                <input
                  type="checkbox"
                  checked={runDays.includes(i)}
                  onChange={() => toggleRunDay(i)}
                />
                {day.slice(0, 3)}
              </label>
            ))}
          </div>
          <p className="fine-print">Your long run lands on the latest day you pick.</p>
        </fieldset>

        <fieldset className="units-choice">
          <legend>Units</legend>
          <label className="radio">
            <input
              type="radio"
              name="units"
              checked={units === 'km'}
              onChange={() => setUnits('km')}
            />
            Kilometres
          </label>
          <label className="radio">
            <input
              type="radio"
              name="units"
              checked={units === 'mi'}
              onChange={() => setUnits('mi')}
            />
            Miles
          </label>
        </fieldset>

        <label>
          Goal time <span className="optional">(optional, hh:mm:ss)</span>
          <input
            type="text"
            placeholder="e.g. 50:00"
            value={goalTime}
            onChange={(e) => setGoalTime(e.target.value)}
          />
        </label>

        <label>
          Longest long run <span className="optional">(optional, {units})</span>
          <input
            type="number"
            min="0"
            step="0.1"
            placeholder={units === 'km' ? 'e.g. 19 for ~12 miles' : 'e.g. 12'}
            value={longestLongRun}
            onChange={(e) => setLongestLongRun(e.target.value)}
          />
        </label>

        <div className="recent-race">
          <p className="field-group-label">Recent race or time trial (optional)</p>
          <div className="field-row">
            <input
              type="number"
              min="0"
              step="0.01"
              placeholder={units === 'km' ? 'Distance (km)' : 'Distance (mi)'}
              value={recentRaceDistance}
              onChange={(e) => setRecentRaceDistance(e.target.value)}
            />
            <input
              type="text"
              placeholder="Time (hh:mm:ss)"
              value={recentRaceTime}
              onChange={(e) => setRecentRaceTime(e.target.value)}
            />
          </div>
        </div>

        {error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}

        <button className="btn btn-primary" type="submit" disabled={submitting || !runDaysValid}>
          {submitting ? 'Building your plan…' : 'Build my plan'}
        </button>
      </form>
    </div>
  )
}
