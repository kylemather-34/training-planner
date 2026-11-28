import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ExportButtons } from '../components/ExportButtons'
import { Loading } from '../components/Loading'
import { StepList } from '../components/StepList'
import { ApiError, getActivePlan, updateWorkoutStatus } from '../lib/api'
import type { WorkoutDisplay, WorkoutStatus } from '../lib/types'

const STATUS_LABEL: Record<WorkoutStatus, string> = {
  planned: 'Planned',
  completed: 'Completed',
  missed: 'Missed',
}

export function WorkoutDetailPage() {
  const { id } = useParams<{ id: string }>()
  const [workout, setWorkout] = useState<WorkoutDisplay | null | undefined>(undefined)
  const [error, setError] = useState<string | null>(null)
  const [updating, setUpdating] = useState(false)
  const [statusError, setStatusError] = useState<string | null>(null)

  useEffect(() => {
    getActivePlan()
      .then((plan) => {
        const found = plan?.weeks
          .flatMap((w) => w.workouts)
          .find((w) => w.id === Number(id))
        setWorkout(found ?? null)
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

      <ExportButtons workoutId={workout.id} />
    </div>
  )
}
