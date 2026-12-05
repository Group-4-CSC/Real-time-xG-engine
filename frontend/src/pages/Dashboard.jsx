
import { useMemo } from 'react'
import { coverageText, xgText } from '../components/vizShared.js'
import { dashboardMetrics } from '../utils/dashboardMetrics.js'

export default function Dashboard({ shots, team, teams, onTeamChange, notice, onUpload, dataSource = 'demo' }) {
  const { matches, homeStats, awayStats, playerStats, recentMatch } = useMemo(
    () => dashboardMetrics(shots, team), [shots, team]
  )

  return (
    <main>
      <div className="page-title">
        <div>
          <span className="eyebrow">TEAM OVERVIEW</span>
          <h1>Coach Dashboard</h1>
          <p>{team} • {dataSource === 'api' ? 'Backend match analytics' : dataSource === 'csv' ? 'Uploaded CSV analytics' : 'Local demo analytics'}</p>
        </div>
        <div>
          <label>
            Team{' '}
            <select
              aria-label="Choose team"
              value={team}
              onChange={e => onTeamChange(e.target.value)}
            >
              {teams.map(name => (
                <option key={name} value={name}>{name}</option>
              ))}
            </select>
          </label>{' '}
          <button className="primary" onClick={onUpload}>
            ↑ Upload match data
          </button>
        </div>
      </div>

      {notice && <div className="success">{notice}</div>}

      <div className="stats">
        <article>
          <span>Matches</span>
          <strong>{matches}</strong>
        </article>
        <article>
          <span>Goals</span>
          <strong>{homeStats.goals}</strong>
        </article>
        <article>
          <span>Shots</span>
          <strong>{homeStats.shots}</strong>
        </article>
        <article>
          <span>xG (box shots)</span>
          <strong>{xgText(homeStats)}</strong>
          {coverageText(homeStats) && <small>{coverageText(homeStats)}</small>}
        </article>
      </div>

      <div className="two-col">
        <section className="card">
          <h2>Match comparison</h2>
          <p>{team} vs. opponents ({dataSource === 'api' ? 'API data' : dataSource === 'csv' ? 'uploaded CSV' : 'demo data'})</p>

          <div className="comparison">
            <div>
              <span>{team}</span>
              <strong>{homeStats.goals} {homeStats.goals === 1 ? 'goal' : 'goals'}</strong>
              <b>{xgText(homeStats)}{homeStats.xg !== null ? ' xG (box shots)' : ''}</b>
            </div>
            <div>
              <span>Opponent teams</span>
              <strong>{awayStats.goals} {awayStats.goals === 1 ? 'goal' : 'goals'}</strong>
              <b>{xgText(awayStats)}{awayStats.xg !== null ? ' xG (box shots)' : ''}</b>
            </div>
          </div>

          <p className="hint">
            Use Match Summary and Shot Map for detailed shot analysis.
          </p>
        </section>

        <section className="card">
          <h2>Match snapshot</h2>
          {recentMatch ? <>
            <p>Match ID: {recentMatch.id}</p>
            <div className="score">{recentMatch.ownGoals} – {recentMatch.opponentGoals}</div>
            <p>{team} vs. {recentMatch.opponents.join(', ') || 'opponent not in shot data'}</p>
          </> : <p>No match data for this team.</p>}
          <button className="secondary" onClick={onUpload}>
            Upload another CSV
          </button>
        </section>
      </div>

      <section className="card">
        <h2>Player performance</h2>
        <p>Ranked by calculated xG from available shot records</p>

        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Player</th>
                <th>Shots</th>
                <th>Goals</th>
                <th>xG (box shots)</th>
              </tr>
            </thead>
            <tbody>
              {playerStats.map(p => (
                <tr key={p.name}>
                  <td>{p.name}</td>
                  <td>{p.shots}</td>
                  <td>{p.goals}</td>
                  <td>{xgText(p)}{coverageText(p) && <div className="hint">{coverageText(p)}</div>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  )
}
