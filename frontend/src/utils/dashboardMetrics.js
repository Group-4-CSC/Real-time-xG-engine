import { statsFor } from '../components/vizShared.js'

// Shared calculation used by the Coach Dashboard and its acceptance tests.
export function dashboardMetrics(shots, team) {
  const own = shots.filter(s => s.team === team)
  const matchIds = new Set(own.map(s => s.match_id))
  const opponent = shots.filter(s => matchIds.has(s.match_id) && s.team !== team)
  // No match dates in the API contract: use the first available match, not a guessed chronology.
  const matchId = own[0]?.match_id
  const matchShots = matchId == null ? [] : shots.filter(s => s.match_id === matchId)
  const recentMatch = matchId == null ? null : {
    id: matchId,
    opponents: [...new Set(matchShots.filter(s => s.team !== team).map(s => s.team))],
    ownGoals: statsFor(matchShots.filter(s => s.team === team)).goals,
    opponentGoals: statsFor(matchShots.filter(s => s.team !== team)).goals,
  }
  return {
    matches: matchIds.size,
    recentMatch,
    homeStats: statsFor(own),
    awayStats: statsFor(opponent),
    playerStats: [...new Set(own.map(s => s.player))].map(name => ({
      name,
      ...statsFor(own.filter(s => s.player === name)),
    })).sort((a, b) => (b.xg ?? -1) - (a.xg ?? -1) || b.goals - a.goals || b.shots - a.shots || a.name.localeCompare(b.name)),
  }
}
