import type { Units } from './types'

const METERS_PER_MILE = 1609.344

export function distanceToMeters(value: number, units: Units): number {
  return units === 'km' ? value * 1000 : value * METERS_PER_MILE
}

/** Parses "hh:mm:ss" or "mm:ss" into seconds, or null if blank/invalid. */
export function parseDuration(input: string): number | null {
  const trimmed = input.trim()
  if (!trimmed) return null
  const parts = trimmed.split(':').map(Number)
  if (parts.some(Number.isNaN)) return null
  if (parts.length === 2) return parts[0] * 60 + parts[1]
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2]
  return null
}
