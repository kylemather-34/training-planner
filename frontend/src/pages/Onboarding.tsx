import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Loading } from '../components/Loading'
import { OnboardingTutorial } from '../components/OnboardingTutorial'
import { WarningBanner } from '../components/WarningBanner'
import { ApiError, createPlan, getMe, syncStrava, updateMe } from '../lib/api'
import { distanceToMeters, parseDuration } from '../lib/units'
import type { GoalDistance, PlanDisplay, Units } from '../lib/types'

const GOALS: Array<{ value: GoalDistance; label: string }> = [
  { value: '5k', label: '5K' },
  { value: '10k', label: '10K' },
  { value: 'half', label: 'Half marathon' },
  { value: 'marathon', label: 'Marathon' },
]

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export function OnboardingPage() {
  const navigate = useNavigate()
  const [loadingMe, setLoadingMe] = useState(true)
  const [showTutorial, setShowTutorial] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<PlanDisplay | null>(null)

  const [goal, setGoal] = useState<GoalDistance>('10k')
  const [raceDate, setRaceDate] = useState('')
  const [daysPerWeek, setDaysPerWeek] = useState(4)
  const [longRunDay, setLongRunDay] = useState(6)
  const [units, setUnits] = useState<Units>('km')
  const [goalTime, setGoalTime] = useState('')
  const [recentRaceDistance, setRecentRaceDistance] = useState('')
  const [recentRaceTime, setRecentRaceTime] = useState('')

  useEffect(() => {
    getMe()
      .then((me) => setUnits(me.units))
      .catch(() => undefined)
      .finally(() => setLoadingMe(false))
  }, [])

  if (loadingMe) return <Loading />

  if (showTutorial) {
    return <OnboardingTutorial onContinue={() => setShowTutorial(false)} />
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await updateMe(units)
      await syncStrava().catch(() => undefined)

      const goalTimeS = parseDuration(goalTime)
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
        days_per_week: daysPerWeek,
        long_run_day: longRunDay,
        goal_time_s: goalTimeS,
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

        <label>
          Days per week
          <select
            value={daysPerWeek}
            onChange={(e) => setDaysPerWeek(Number(e.target.value))}
          >
            {[3, 4, 5, 6].map((n) => (
              <option key={n} value={n}>
                {n} days
              </option>
            ))}
          </select>
        </label>

        <label>
          Long run day
          <select value={longRunDay} onChange={(e) => setLongRunDay(Number(e.target.value))}>
            {WEEKDAYS.map((day, i) => (
              <option key={day} value={i}>
                {day}
              </option>
            ))}
          </select>
        </label>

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

        <button className="btn btn-primary" type="submit" disabled={submitting}>
          {submitting ? 'Building your plan…' : 'Build my plan'}
        </button>
      </form>
    </div>
  )
}
