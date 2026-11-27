import { useEffect, useState } from 'react'

const COLD_START_DELAY_MS = 4000

export function Loading({ label = 'Loading…' }: { label?: string }) {
  const [showColdStartHint, setShowColdStartHint] = useState(false)

  useEffect(() => {
    const timer = setTimeout(() => setShowColdStartHint(true), COLD_START_DELAY_MS)
    return () => clearTimeout(timer)
  }, [])

  return (
    <div className="loading">
      <div className="spinner" aria-hidden="true" />
      <p>{label}</p>
      {showColdStartHint && (
        <p className="fine-print">
          The free server can take up to a minute to wake up after sitting idle. Hang tight…
        </p>
      )}
    </div>
  )
}
