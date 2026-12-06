import { useEffect, useState } from 'react'
import { getAiMatchSummary } from '../api.js'
import { fallbackText, loadAiSummary } from '../utils/aiSummary.js'
import { AI_SUMMARY_HALVES } from './vizShared.js'

export default function AIMatchSummary({ matchId, half, teams, token }) {
  const teamsKey = JSON.stringify(teams)
  const requestKey = JSON.stringify([matchId, half, teamsKey])
  const valid = Boolean(matchId && Array.isArray(teams) && teams.length === 2
    && teams.every(team => Boolean(team.name)))

  const aiSupported = AI_SUMMARY_HALVES.includes(half)
  const [result, setResult] = useState(null)
  const [retryCount, setRetryCount] = useState(0)

  useEffect(() => {
    if (!valid || !aiSupported) return
    const controller = new AbortController()
    const payload = {
      match_id: matchId,
      half,
      teams: JSON.parse(teamsKey),
    }

    loadAiSummary(
      payload,
      (stats, options) => getAiMatchSummary(stats, { ...options, token }),
      controller.signal,
    )
      .then(next => {
        if (!controller.signal.aborted) setResult({ ...next, key: requestKey, retryCount })
      })
      .catch(error => {
        // Expected when switching matches/halves or leaving the page.
        if (!controller.signal.aborted && error.name !== 'AbortError') {
          setResult({
            key: requestKey,
            retryCount,
            text: 'The match summary is unavailable.',
            mode: 'fallback',
            message: 'Unable to display match statistics.',
          })
        }
      })

    return () => controller.abort()
  }, [matchId, half, teamsKey, requestKey, valid, aiSupported, retryCount, token])

  const statsOnly = valid && !aiSupported
  const current = result?.key === requestKey && result?.retryCount === retryCount
  const loading = valid && aiSupported && !current
  const shown = statsOnly
    ? {
        text: fallbackText({ match_id: matchId, half, teams }),
        mode: 'stats',
        message: 'AI summaries cover the full match and each half. Extra-time figures come from the verified match statistics.',
      }
    : result
  const mode = statsOnly ? 'stats' : current ? result.mode : null

  return (
    <section className="card" aria-label="AI Match Summary">
      <div className="ai-summary-heading">
        <h2>AI Match Summary</h2>
        <span className={`ai-summary-label ${mode === 'fallback' ? 'ai-summary-fallback' : ''}`}>
          {loading ? 'Loading' : mode === 'ai' ? 'AI-generated' : mode === 'fallback' ? 'Fallback — match stats only' : mode === 'stats' ? 'Match stats only' : 'Unavailable'}
        </span>
      </div>
      {!valid ? (
        <p role="status">Choose a match with two teams to view the summary.</p>
      ) : loading ? (
        <p role="status" aria-live="polite">Generating the match summary...</p>
      ) : (
        <>
          <p role="status" aria-live="polite">{shown.text}</p>
          {shown.message && <p className="viz-note" role="alert">{shown.message}</p>}
        </>
      )}
      {mode === 'ai' && <p className="viz-note">
        AI-generated analysis of the selected match statistics. Check the figures above for accuracy.
      </p>}
      {valid && aiSupported && <button className="secondary" type="button" disabled={loading}
        onClick={() => setRetryCount(count => count + 1)}>
        {loading ? 'Generating...' : 'Retry summary'}
      </button>}
    </section>
  )
}
