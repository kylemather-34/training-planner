import { useEffect, useState } from 'react'
import { ApiError, getCalendarToken, issueCalendarToken } from '../lib/api'

export function CalendarSync() {
  const [feedUrl, setFeedUrl] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getCalendarToken()
      .then((feed) => setFeedUrl(feed?.feed_url ?? null))
      .catch(() => undefined)
      .finally(() => setLoading(false))
  }, [])

  async function handleIssue() {
    setBusy(true)
    setError(null)
    try {
      const feed = await issueCalendarToken()
      setFeedUrl(feed.feed_url)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not create a calendar link.')
    } finally {
      setBusy(false)
    }
  }

  async function handleCopy() {
    if (!feedUrl) return
    try {
      await navigator.clipboard.writeText(feedUrl)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // clipboard access denied - the link is still selectable/visible in the input
    }
  }

  if (loading) return null

  return (
    <section className="settings-section">
      <h2>Calendar sync</h2>
      <p className="subtitle">
        Subscribe to this link in Apple Calendar or Google Calendar ("Add by URL" /
        "From URL") to see your workouts alongside everything else. It updates
        automatically, though calendar apps typically only refresh every few hours.
      </p>
      {feedUrl ? (
        <>
          <div className="field-row">
            <input type="text" readOnly value={feedUrl} onFocus={(e) => e.target.select()} />
            <button className="btn btn-secondary" onClick={handleCopy}>
              {copied ? 'Copied!' : 'Copy'}
            </button>
          </div>
          <button className="btn btn-secondary" onClick={handleIssue} disabled={busy}>
            {busy ? 'Generating…' : 'Generate new link'}
          </button>
          <p className="fine-print">Generating a new link disables the old one.</p>
        </>
      ) : (
        <button className="btn btn-secondary" onClick={handleIssue} disabled={busy}>
          {busy ? 'Creating…' : 'Get calendar link'}
        </button>
      )}
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
