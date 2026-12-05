// All frontend-to-Django requests belong here.
// Optional: set VITE_API_BASE_URL=http://localhost:8000 in frontend/.env.local
import { sampleShots } from './data/mockShots.js'

const API_BASE = (import.meta.env?.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  if (options.token) headers.Authorization = `Bearer ${options.token}`
  const requestOptions = { ...options }
  delete requestOptions.token
  requestOptions.headers = headers
  const response = await fetch(`${API_BASE}${path}`, requestOptions)
  if (!response.ok) {
    let detail = ''
    try {
      const body = await response.json()
      detail = body?.detail || Object.values(body || {}).flat().find(Boolean) || ''
    } catch { /* Keep the status-based error if the response is not JSON. */ }
    const error = new Error(detail || `API request failed (${response.status}): ${path}`)
    error.status = response.status
    throw error
  }
  return response.json()
}

export function signIn(email, password) {
  return request('/api/auth/login/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
}

// Proposed registration contract; enable only after the backend is ready.
export function registerAccount({ fullName, email, password }) {
  return request('/api/auth/register/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ full_name: fullName.trim(), email: email.trim(), password }),
  })
}

// Send only aggregate match statistics, not player names or API keys.
export function getAiMatchSummary(stats, { signal, token } = {}) {
  return request('/api/ai/match-summary/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(stats),
    signal,
    token,
  })
}

export function getHealth() { return request('/api/health/') }
export function calculateXg(shot) {
  return request('/api/xg/calculate/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(shot),
  })
}

// Planned endpoint; there is no single-match route yet.
export function getMatch(matchId) {
  return request(`/api/matches/${encodeURIComponent(matchId)}/`)
}

// CSV upload endpoint is intentionally not invented here; Joseph has not finalized it.

// Use grouped demo shots by default; live mode requires a bearer token.
export async function getMatches({ useMock = true, token } = {}) {
  if (!useMock) return request('/api/matches/', { token })

  const matches = new Map()
  for (const shot of sampleShots) {
    if (!matches.has(shot.match_id)) {
      matches.set(shot.match_id, { match_id: shot.match_id, teams: [], shots: [] })
    }
    const match = matches.get(shot.match_id)
    match.shots.push({ ...shot })
    if (shot.team && !match.teams.includes(shot.team)) match.teams.push(shot.team)
  }
  return [...matches.values()]
}
