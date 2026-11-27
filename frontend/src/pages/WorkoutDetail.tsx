import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ExportButtons } from '../components/ExportButtons'
import { Loading } from '../components/Loading'
import { StepList } from '../components/StepList'
import { ApiError, getActivePlan } from '../lib/api'
import type { WorkoutDisplay } from '../lib/types'

export function WorkoutDetailPage() {
  const { id } = useParams<{ id: string }>()
  const [workout, setWorkout] = useState<WorkoutDisplay | null | undefined>(undefined)
  const [error, setError] = useState<string | null>(null)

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
      <ExportButtons workoutId={workout.id} />
    </div>
  )
}
