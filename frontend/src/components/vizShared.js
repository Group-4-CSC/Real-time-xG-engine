// Shared helpers for the Shot Map and Match Summary screens.
// Shot format (agreed by the team): id, match_id, player, team, minute, period,
// x, y, outcome, body_part, assist_type, xg. x and y run 0-100, every shot attacks toward x = 100.
// xg may be null. The API also sends xg_status: 'calculated' | 'unsupported'.
// null + 'unsupported' = outside the xG model (shot not supported by the model): shown as "no xG", never as 0.
// null with no status = the model has not run yet: shown as "xG pending".

export const OUTCOMES = ['goal', 'saved', 'blocked', 'off_target', 'post']

export const OUTCOME_LABELS = {
  goal: 'Goal',
  saved: 'Saved',
  blocked: 'Blocked',
  off_target: 'Off target',
  post: 'Hit the post',
}

export const outcomeLabel = o => OUTCOME_LABELS[o] ?? o
export const prettify = text => String(text ?? '').replace(/_/g, ' ')

export const HALF_OPTIONS = [
  { value: 'all', label: 'Full time' },
  { value: '1', label: '1st half' },
  { value: '2', label: '2nd half' },
  { value: 'et', label: 'Extra time' },
]

// Only offer "Extra time" for a match that actually has shots in period 3 or later.
export const halfOptionsFor = shots =>
  shots.some(s => Number(s.period) >= 3) ? HALF_OPTIONS : HALF_OPTIONS.filter(o => o.value !== 'et')

// Halves the backend AI summary endpoint accepts. Extra time is shown from the
// verified statistics only, because the prompt and evaluation cover full match and halves.
export const AI_SUMMARY_HALVES = ['all', '1', '2']

export const periodMatches = (period, half) =>
  half === 'all' || (half === 'et' ? period >= 3 : String(period) === half)

const TEAM_PALETTE = ['#2a78d6', '#eb6834', '#1baf7a', '#8a8984']

export function teamColors(shots, homeTeam) {
  const names = [...new Set(shots.map(s => s.team))]
  names.sort((a, b) => (a === homeTeam ? -1 : b === homeTeam ? 1 : 0))

  return Object.fromEntries(
    names.map((n, i) => [
      n,
      TEAM_PALETTE[Math.min(i, TEAM_PALETTE.length - 1)],
    ])
  )
}

export const shotKey = s => `${s.match_id}-${s.id}`

// 'calculated' (has a number), 'unsupported' (outside the model) or 'pending' (model not run yet).
// 'outside_model' is accepted as an older name for 'unsupported'.
export function xgStatus(s) {
  if (typeof s.xg === 'number' && Number.isFinite(s.xg)) return 'calculated'
  if (s.xg_status === 'unsupported' || s.xg_status === 'outside_model') return 'unsupported'
  return 'pending'
}
export const hasXg = s => xgStatus(s) === 'calculated'
export function xgShotText(s) {
  const st = xgStatus(s)
  return st === 'calculated' ? `xG ${s.xg.toFixed(2)}` : st === 'unsupported' ? 'No xG (outside the model)' : 'xG pending'
}
export function xgCellText(s) {
  const st = xgStatus(s)
  return st === 'calculated' ? s.xg.toFixed(2) : st === 'unsupported' ? '–' : 'pending'
}

// xg is the sum over shots that have an xG value (null if none do). goalsCalc counts goals among
// those same shots, so "goals minus xG" compares like with like. calculated < shots means partial.
export function statsFor(shots) {
  const calc = shots.filter(hasXg)
  return {
    shots: shots.length,

    goals: shots.filter(s => s.outcome === 'goal').length,
    calculated: calc.length,
    unsupported: shots.filter(s => xgStatus(s) === 'unsupported').length,
    pending: shots.filter(s => xgStatus(s) === 'pending').length,
    goalsCalc: calc.filter(s => s.outcome === 'goal').length,
    xg: calc.length ? calc.reduce((total, s) => total + s.xg, 0) : null,
  }
}
export const formatXg = v => (v === null || v === undefined ? 'xG pending' : v.toFixed(2))
// Headline text for a group's xG: a number, or why there is none.
export const xgText = st => (st.xg !== null ? st.xg.toFixed(2) : st.pending > 0 ? 'xG pending' : st.unsupported > 0 ? 'No xG' : '–')
// Short note under a partial total, e.g. "xG from 12 of 20 shots".
export function coverageText(st) {
  if (st.shots === 0 || st.calculated === st.shots) return ''
  const parts = []
  if (st.unsupported > 0) parts.push(`${st.unsupported} outside the model`)
  if (st.pending > 0) parts.push(`${st.pending} pending`)
  return `xG from ${st.calculated} of ${st.shots} shots (${parts.join(', ')})`
}
// Label for a headline that mixes in partial totals. '' when every shot has an xG value.
export function xgScopeLabel(...groups) {
  if (groups.every(g => g.calculated === g.shots)) return ''
  return groups.some(g => g.unsupported > 0) ? 'supported shots only' : 'some shots pending'
}
export const formatSigned = v => (v === null ? 'xG pending' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(2)}`)

// Derived comparisons are unavailable when no shots have predictions; only pending shots are pending.
export function comparisonText(value, ...groups) {
  if (value !== null) return formatSigned(value)
  if (groups.some(g => g.shots === 0 || (g.xg === null && g.pending === 0))) return '–'
  return groups.some(g => g.xg === null && g.pending > 0) ? 'xG pending' : '–'
}

// Readable names for the Match selector: "Juventus vs Real Madrid (2017)".
// Uses the label from the matches API when present, otherwise the two teams in
// the match's shots. Duplicate names get the match ID so every option is unique.
// When every match has a year, the newest final is listed first.
export function matchOptions(shots) {
  const byMatch = new Map()
  for (const shot of shots) {
    const id = shot.match_id
    if (!byMatch.has(id)) byMatch.set(id, { label: shot.match_label, year: shot.match_year, teams: [] })
    const entry = byMatch.get(id)
    if (!entry.label && shot.match_label) entry.label = shot.match_label
    if (entry.year == null && shot.match_year != null) entry.year = shot.match_year
    if (shot.team && !entry.teams.includes(shot.team)) entry.teams.push(shot.team)
  }
  let options = [...byMatch].map(([value, { label, year, teams }]) => ({
    value,
    year,
    // Without API names, sort the teams so repeat pairings (e.g. two AC Milan vs
    // Liverpool finals) get the same name and are told apart by match ID below.
    label: label || (teams.length === 2 ? [...teams].sort((a, b) => a.localeCompare(b)).join(' vs ') : String(value)),
  }))
  if (options.length > 1 && options.every(o => Number.isFinite(o.year))) {
    options = [...options].sort((a, b) => b.year - a.year)
  }
  const counts = options.reduce((acc, o) => acc.set(o.label, (acc.get(o.label) || 0) + 1), new Map())
  return options.map(({ value, label }) => ({
    value,
    label: counts.get(label) > 1 && label !== String(value) ? `${label} · ${value}` : label,
  }))
}
