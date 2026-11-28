import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { LogTimeTrial } from '../components/LogTimeTrial'
import { Loading } from '../components/Loading'
import { NavBar } from '../components/NavBar'
import { WarningBanner } from '../components/WarningBanner'
import { ApiError, deletePlan, downloadPlanZip, getActivePlan, regeneratePlan } from '../lib/api'
import type { PlanDisplay, WorkoutStatus } from '../lib/types'

const GOAL_LABEL: Record<string, string> = {
  '5k': '5K',
  '10k': '10K',
  half: 'Half marathon',
  marathon: 'Marathon',
}

const STATUS_LABEL: Record<WorkoutStatus, string> = {
  planned: '',
  completed: '✓ done',
  missed: 'missed',
}

const todayIso = () => new Date().toISOString().slice(0, 10)

export function PlanCalendarPage() {
  const navigate = useNavigate()
  const [plan, setPlan] = useState<PlanDisplay | null | undefined>(undefined)
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const [cancelling, setCancelling] = useState(false)
  const [regenerating, setRegenerating] = useState(false)
  const [regenerateError, setRegenerateError] = useState<string | null>(null)
  const [updateReasons, setUpdateReasons] = useState<string[]>([])

  function load() {
    getActivePlan()
      .then(setPlan)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load your plan.'))
  }

  useEffect(load, [])

  async function handleExportZip(planId: number) {
    setExporting(true)
    setExportError(null)
    try {
      await downloadPlanZip(planId)
    } catch (err) {
      setExportError(err instanceof ApiError ? err.message : 'Could not export your plan.')
    } finally {
      setExporting(false)
    }
  }

  async function handleRegenerate() {
    setRegenerating(true)
    setRegenerateError(null)
    try {
      const update = await regeneratePlan()
      setUpdateReasons(update.reasons)
      load()
    } catch (err) {
      setRegenerateError(err instanceof ApiError ? err.message : 'Could not rebuild your plan.')
    } finally {
      setRegenerating(false)
    }
  }

  async function handleCancelPlan(planId: number) {
    if (!confirm('Cancel this plan? You can always start a new one.')) return
    setCancelling(true)
    setError(null)
    try {
      await deletePlan(planId)
      navigate('/onboarding')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not cancel your plan.')
      setCancelling(false)
    }
  }

  if (error) {
    return (
      <div className="screen screen-centered">
        <p className="error-message" role="alert">
          {error}
        </p>
      </div>
    )
  }

  if (plan === undefined) return <Loading label="Loading your plan…" />
  if (plan === null) return <Navigate to="/onboarding" replace />

  const today = todayIso()

  return (
    <div className="screen screen-with-nav">
      <header className="plan-header">
        <h1>{GOAL_LABEL[plan.goal] ?? plan.goal}</h1>
        <p className="subtitle">
          Race day {plan.race_date} · goal {plan.goal_time ?? plan.predicted_race_time}
        </p>
        <div className="field-row">
          <button
            className="btn btn-secondary"
            disabled={exporting}
            onClick={() => handleExportZip(plan.id)}
          >
            {exporting ? 'Preparing…' : 'Export whole plan (.zip)'}
          </button>
          <LogTimeTrial
            units={plan.units}
            onLogged={(reasons) => {
              setUpdateReasons(reasons)
              load()
            }}
          />
          <button className="btn btn-secondary" disabled={regenerating} onClick={handleRegenerate}>
            {regenerating ? 'Rebuilding…' : 'Rebuild with latest updates'}
          </button>
        </div>
        {exportError && (
          <p className="error-message" role="alert">
            {exportError}
          </p>
        )}
        {regenerateError && (
          <p className="error-message" role="alert">
            {regenerateError}
          </p>
        )}
        {updateReasons.length > 0 && (
          <div className="plan-update-note">
            <p className="field-group-label">Plan updated</p>
            <WarningBanner warnings={updateReasons} />
          </div>
        )}
      </header>

      <WarningBanner warnings={plan.warnings} />

      {plan.weeks.map((week) => (
        <section key={week.index} className="week">
          <h2 className="week-title">
            Week {week.index} <span className={`phase phase-${week.phase}`}>{week.phase}</span>
          </h2>
          <ul className="workout-list">
            {week.workouts.map((w) => (
              <li
                key={w.id}
                className={`workout-row ${w.date === today ? 'is-today' : ''} status-${w.status}`}
              >
                <Link to={`/workouts/${w.id}`}>
                  <span className="workout-date">{w.date}</span>
                  <span className="workout-title">{w.title}</span>
                  <span className="workout-meta">
                    {w.distance} · {STATUS_LABEL[w.status]}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}

      <button
        className="btn btn-danger"
        disabled={cancelling}
        onClick={() => handleCancelPlan(plan.id)}
      >
        {cancelling ? 'Cancelling…' : 'Cancel this plan'}
      </button>

      <NavBar />
    </div>
  )
}
