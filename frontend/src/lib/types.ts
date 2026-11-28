export type Units = 'km' | 'mi'
export type GoalDistance = '5k' | '10k' | 'half' | 'marathon'
export type Phase = 'base' | 'build' | 'peak' | 'taper'
export type WorkoutType = 'easy' | 'long' | 'tempo' | 'intervals' | 'race'
export type WorkoutStatus = 'planned' | 'completed' | 'missed'

export interface Me {
  id: number
  first_name: string
  last_name: string
  units: Units
  last_synced_at: number | null
  activity_count: number
  garmin_connected: boolean
}

export interface Activity {
  strava_id: number | null
  source: 'strava' | 'manual'
  date: string
  name: string
  distance_m: number
  moving_time_s: number
  is_race: boolean
}

export interface FitnessSnapshot {
  baseline_weekly_km: number
  longest_run_km: number
  vdot: number
  vdot_source: string
  warnings: string[]
}

export interface PlanUpdate {
  matched: number
  missed: number
  regenerated: boolean
  reasons: string[]
  completion_rate: number | null
}

export interface SyncResult {
  imported: number
  updated: number
  total: number
  plan_update: PlanUpdate | null
}

export interface RaceResult {
  distance_m: number
  time_s: number
}

export interface PlanCreateRequest {
  goal: GoalDistance
  race_date: string
  run_days: number[]
  goal_time_s?: number | null
  long_run_target_m?: number | null
  recent_race?: RaceResult | null
}

export interface StepDisplay {
  kind: 'warmup' | 'run' | 'recovery' | 'cooldown'
  pace_fast: number
  pace_slow: number
  distance_m: number | null
  duration_s: number | null
  label: string
  pace: string
  distance?: string
  duration?: string
}

export interface RepeatBlockDisplay {
  kind: 'repeat'
  count: number
  steps: StepDisplay[]
}

export interface WorkoutDisplay {
  id: number
  date: string
  week_index: number
  phase: Phase
  type: WorkoutType
  title: string
  description: string
  distance_m: number
  distance: string
  duration_s: number
  duration: string
  status: WorkoutStatus
  matched_activity_id: number | null
  steps: Array<StepDisplay | RepeatBlockDisplay>
}

export interface WeekDisplay {
  index: number
  phase: Phase
  workouts: WorkoutDisplay[]
}

export interface PaceZonesDisplay {
  easy: string
  marathon: string
  threshold: string
  interval: string
  repetition: string
}

export interface GarminConnectResult {
  status: 'connected' | 'mfa_required'
  state_token: string | null
}

export interface GarminPushResult {
  pushed: number
  failed: number
  errors: string[]
}

export interface CalendarFeed {
  feed_url: string
}

export interface PlanDisplay {
  id: number
  goal: GoalDistance
  race_date: string
  start_date: string
  run_days: number[]
  long_run_target_m: number | null
  goal_time_s: number | null
  goal_time: string | null
  recent_race: RaceResult | null
  vdot: number
  vdot_source: string
  units: Units
  paces: PaceZonesDisplay
  predicted_race_time_s: number
  predicted_race_time: string
  warnings: string[]
  status: 'active' | 'archived'
  created_at: string
  weeks: WeekDisplay[]
  garmin_push?: GarminPushResult
}
