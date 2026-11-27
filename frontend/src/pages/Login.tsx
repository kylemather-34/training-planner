import { useSearchParams } from 'react-router-dom'
import { stravaLoginUrl } from '../lib/api'

const ERROR_MESSAGES: Record<string, string> = {
  access_denied: 'You declined to connect Strava. You can try again whenever you’re ready.',
  invalid_state: 'Your sign-in link expired. Please try signing in again.',
  missing_scope: 'RunPlanner needs permission to view your activities to build a plan.',
  strava_unavailable: 'Strava is not responding right now. Please try again shortly.',
}

export function LoginPage() {
  const [params] = useSearchParams()
  const error = params.get('error')

  return (
    <div className="screen screen-centered">
      <div className="brand">
        <img src="/icons/icon-192.png" alt="" width={72} height={72} />
        <h1>RunPlanner</h1>
        <p className="subtitle">Free, adaptive training plans built from your Strava history.</p>
      </div>

      {error && (
        <p className="error-message" role="alert">
          {ERROR_MESSAGES[error] ?? 'Something went wrong signing in. Please try again.'}
        </p>
      )}

      <a className="btn btn-primary btn-strava" href={stravaLoginUrl()}>
        Sign in with Strava
      </a>
      <p className="fine-print">
        We only read your runs to plan your training. You can disconnect at any time.
      </p>
    </div>
  )
}
