import { clearToken, getToken } from './auth'
import type {
  Activity,
  CalendarFeed,
  FitnessSnapshot,
  GarminConnectResult,
  GarminPushResult,
  Me,
  PlanCreateRequest,
  PlanDisplay,
  PlanUpdate,
  SyncResult,
  Units,
  WorkoutDisplay,
  WorkoutStatus,
} from './types'

export const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export function stravaLoginUrl(): string {
  return `${API_URL}/api/auth/strava/login`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = { ...(init?.headers as Record<string, string>) }
  if (token) headers.Authorization = `Bearer ${token}`
  if (init?.body) headers['Content-Type'] = 'application/json'

  const res = await fetch(`${API_URL}${path}`, { ...init, headers })

  if (res.status === 401) {
    clearToken()
    if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
      window.location.assign('/login')
    }
    throw new ApiError(401, 'Not signed in')
  }

  if (!res.ok) {
    const detail = await res
      .json()
      .then((body) => body.detail)
      .catch(() => null)
    throw new ApiError(res.status, detail || `Request failed: ${res.status}`)
  }

  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export function getMe(): Promise<Me> {
  return request('/api/me')
}

export function updateMe(units: Units): Promise<Me> {
  return request('/api/me', { method: 'PATCH', body: JSON.stringify({ units }) })
}

export function deleteMe(): Promise<void> {
  return request('/api/me', { method: 'DELETE' })
}

export function syncStrava(): Promise<SyncResult> {
  return request('/api/strava/sync', { method: 'POST' })
}

export function getActivities(days = 84): Promise<Activity[]> {
  return request(`/api/activities?days=${days}`)
}

export function getFitness(): Promise<FitnessSnapshot> {
  return request('/api/me/fitness')
}

export function createPlan(body: PlanCreateRequest): Promise<PlanDisplay> {
  return request('/api/plans', { method: 'POST', body: JSON.stringify(body) })
}

export async function getActivePlan(): Promise<PlanDisplay | null> {
  try {
    return await request<PlanDisplay>('/api/plans/active')
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null
    throw err
  }
}

export function getPlan(id: number): Promise<PlanDisplay> {
  return request(`/api/plans/${id}`)
}

export function deletePlan(id: number): Promise<void> {
  return request(`/api/plans/${id}`, { method: 'DELETE' })
}

export function regeneratePlan(): Promise<PlanUpdate> {
  return request('/api/plans/regenerate', { method: 'POST' })
}

export function logTimeTrial(
  distanceM: number,
  timeS: number,
  date?: string,
): Promise<PlanUpdate> {
  return request('/api/plans/time-trial', {
    method: 'POST',
    body: JSON.stringify({ distance_m: distanceM, time_s: timeS, date }),
  })
}

export function updateWorkoutStatus(
  workoutId: number,
  status: WorkoutStatus,
): Promise<WorkoutDisplay> {
  return request(`/api/workouts/${workoutId}`, {
    method: 'PATCH',
    body: JSON.stringify({ status }),
  })
}

export function rescheduleWorkout(workoutId: number, date: string): Promise<WorkoutDisplay> {
  return request(`/api/workouts/${workoutId}/date`, {
    method: 'PATCH',
    body: JSON.stringify({ date }),
  })
}

export function getCalendarToken(): Promise<CalendarFeed | null> {
  return request('/api/me/calendar-token')
}

export function issueCalendarToken(): Promise<CalendarFeed> {
  return request('/api/me/calendar-token', { method: 'POST' })
}

async function downloadFile(path: string): Promise<void> {
  const token = getToken()
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = `Bearer ${token}`

  const res = await fetch(`${API_URL}${path}`, { headers })

  if (res.status === 401) {
    clearToken()
    window.location.assign('/login')
    throw new ApiError(401, 'Not signed in')
  }
  if (!res.ok) throw new ApiError(res.status, `Download failed: ${res.status}`)

  const match = (res.headers.get('content-disposition') ?? '').match(/filename="([^"]+)"/)
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = match ? match[1] : 'download'
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

export function downloadWorkoutFit(id: number): Promise<void> {
  return downloadFile(`/api/workouts/${id}/export.fit`)
}

export function downloadWorkoutTcx(id: number): Promise<void> {
  return downloadFile(`/api/workouts/${id}/export.tcx`)
}

export function downloadPlanZip(planId: number): Promise<void> {
  return downloadFile(`/api/plans/${planId}/export.zip`)
}

export function connectGarmin(email: string, password: string): Promise<GarminConnectResult> {
  return request('/api/garmin/connect', { method: 'POST', body: JSON.stringify({ email, password }) })
}

export function completeGarminMfa(
  stateToken: string,
  mfaCode: string,
): Promise<GarminConnectResult> {
  return request('/api/garmin/connect/mfa', {
    method: 'POST',
    body: JSON.stringify({ state_token: stateToken, mfa_code: mfaCode }),
  })
}

export function disconnectGarmin(): Promise<void> {
  return request('/api/garmin', { method: 'DELETE' })
}

export function syncGarminPlan(): Promise<GarminPushResult> {
  return request('/api/garmin/sync-plan', { method: 'POST' })
}
