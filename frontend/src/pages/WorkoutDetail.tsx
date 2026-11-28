import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ExportButtons } from '../components/ExportButtons'
import { Loading } from '../components/Loading'
import { StepList } from '../components/StepList'
import { ApiError, getActivePlan, rescheduleWorkout, updateWorkoutStatus } from '../lib/api'
import type { WorkoutDisplay, WorkoutStatus } from '../lib/types'

const STATUS_LABEL: Record<WorkoutStatus, string> = {
  planned: 'Planned',
  completed: 'Completed',
  missed: 'Missed',
}

const todayIso = () => new Date().toISOString().slice(0, 10)

function weekBounds(dateIso: string): { min: string; max: string } {
  const [y, m, d] = dateIso.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  const mondayOffset = (date.getUTCDay() + 6) % 7
  const start = new Date(date)
  start.setUTCDate(date.getUTCDate() - mondayOffset)
  const end = new Date(start)
  end.setUTCDate(start.getUTCDate() + 6)
  const iso = (value: Date) => value.toISOString().slice(0, 10)
  return { min: iso(start) > todayIso() ? iso(start) : todayIso(), max: iso(end) }
}

export function WorkoutDetailPage() {
  const { id } = useParams<{ id: string }>()
  const [workout, setWorkout] = useState<WorkoutDisplay | null | undefined>(undefined)
  const [error, setError] = useState<string | null>(null)
  const [updating, setUpdating] = useState(false)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [moveDate, setMoveDate] = useState('')
  const [moving, setMoving] = useState(false)
  const [moveError, setMoveError] = useState<string | null>(null)

  useEffect(() => {
    getActivePlan()
      .then((plan) => {
        const found = plan?.weeks
          .flatMap((w) => w.workouts)
          .find((w) => w.id === Number(id))
        setWorkout(found ?? null)
        if (found) setMoveDate(found.date)
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load workout.'))
  }, [id])

  async function handleSetStatus(status: WorkoutStatus) {
    if (!workout) return
    setUpdating(true)
    setStatusError(null)
    try {
      setWorkout(await updateWorkoutStatus(workout.id, status))
    } catch (err) {
      setStatusError(err instanceof ApiError ? err.message : 'Could not update this workout.')
    } finally {
      setUpdating(false)
    }
  }

  async function handleMove() {
    if (!workout || moveDate === workout.date) return
    setMoving(true)
    setMoveError(null)
    try {
      setWorkout(await rescheduleWorkout(workout.id, moveDate))
    } catch (err) {
      setMoveError(err instanceof ApiError ? err.message : 'Could not move this run.')
    } finally {
      setMoving(false)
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

  if (workout === undefined) return <Loading />
  if (workout === null) {
    return (
      <div className="screen screen-centered">
        <p>Workout not found.</p>
        <Link to="/" className="btn btn-secondary">
          Back to plan
        </Link>
      </div>
    )
  }

  return (
    <div className="screen">
      <Link to="/" className="back-link">
        ← Back to plan
      </Link>
      <h1>{workout.title}</h1>
      <p className="subtitle">
        {workout.date} · {workout.distance} · {workout.duration}
      </p>
      {workout.description && <p className="workout-description">{workout.description}</p>}
      <StepList steps={workout.steps} />

      <section className="export-section">
        <p className="field-group-label">Status: {STATUS_LABEL[workout.status]}</p>
        <div className="field-row">
          {workout.status !== 'completed' && (
            <button
              className="btn btn-secondary"
              disabled={updating}
              onClick={() => handleSetStatus('completed')}
            >
              Mark as completed
            </button>
          )}
          {workout.status !== 'planned' && (
            <button
              className="btn btn-secondary"
              disabled={updating}
              onClick={() => handleSetStatus('planned')}
            >
              Undo
            </button>
          )}
        </div>
        {statusError && (
          <p className="error-message" role="alert">
            {statusError}
          </p>
        )}
      </section>

      {workout.status === 'planned' && (
        <section className="export-section">
          <p className="field-group-label">Move to a different day</p>
          <div className="field-row">
            <input
              type="date"
              value={moveDate}
              min={weekBounds(workout.date).min}
              max={weekBounds(workout.date).max}
              onChange={(e) => setMoveDate(e.target.value)}
            />
            <button
              className="btn btn-secondary"
              disabled={moving || moveDate === workout.date}
              onClick={handleMove}
            >
              {moving ? 'Moving…' : 'Move'}
            </button>
          </div>
          <p className="subtitle">Only within this week - a run already there will swap days with it.</p>
          {moveError && (
            <p className="error-message" role="alert">
              {moveError}
            </p>
          )}
        </section>
      )}

      <ExportButtons workoutId={workout.id} />
    </div>
  )
}
