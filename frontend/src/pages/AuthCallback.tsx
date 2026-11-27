import { useEffect, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { Loading } from '../components/Loading'
import { setToken } from '../lib/auth'

export function AuthCallbackPage() {
  const [status, setStatus] = useState<'working' | 'done' | 'failed'>('working')

  useEffect(() => {
    const match = window.location.hash.match(/token=([^&]+)/)
    if (match) {
      setToken(decodeURIComponent(match[1]))
      history.replaceState(null, '', window.location.pathname)
      setStatus('done')
    } else {
      setStatus('failed')
    }
  }, [])

  if (status === 'working') return <Loading label="Signing you in…" />
  if (status === 'failed') return <Navigate to="/login?error=invalid_state" replace />
  return <Navigate to="/" replace />
}
