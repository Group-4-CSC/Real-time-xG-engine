import test from 'node:test'
import assert from 'node:assert/strict'
import { AI_SUMMARY_HALVES, comparisonText, halfOptionsFor, matchOptions, coverageText, formatSigned, outcomeLabel, periodMatches, shotKey, statsFor, teamColors, xgCellText, xgScopeLabel, xgStatus } from './vizShared.js'

test('US-2.2: supported team xG totals disclose unsupported shots', () => {
  const stats = statsFor([
    { outcome: 'goal', xg: 0.3 },
    { outcome: 'saved', xg: 0.2 },
    { outcome: 'goal', xg: null, xg_status: 'unsupported' },
  ])
  assert.equal(stats.xg, 0.5)
  assert.equal(stats.goals, 2)
  assert.equal(stats.goalsCalc, 1)
  assert.equal(xgScopeLabel(stats), 'supported shots only')
  assert.equal(coverageText(stats), 'xG from 2 of 3 shots (1 outside the model)')
})

test('XG-1 display: unsupported and pending are distinct from a numeric zero', () => {
  assert.equal(xgCellText({ xg: null, xg_status: 'unsupported' }), '–')
  assert.equal(xgCellText({ xg: null }), 'pending')
  assert.equal(xgCellText({ xg: 0, xg_status: 'computed' }), '0.00')
  assert.equal(xgStatus({ xg: 0.3, xg_status: 'computed' }), 'calculated')
  assert.equal(statsFor([{ xg: null, xg_status: 'unsupported' }]).xg, null)
})

test('US-6.2 helper: half selection includes requested periods only', () => {
  const shots = [{ period: 1 }, { period: 2 }, { period: 3 }, { period: 4 }]
  assert.deepEqual(shots.filter(s => periodMatches(s.period, '1')), [{ period: 1 }])
  assert.deepEqual(shots.filter(s => periodMatches(s.period, 'et')), [{ period: 3 }, { period: 4 }])
  assert.equal(shots.filter(s => periodMatches(s.period, 'all')).length, 4)
})

test('US-6.1 helper: home-team color is stable across shot ordering', () => {
  const first = teamColors([{ team: 'Away' }, { team: 'Home' }], 'Home')
  const reversed = teamColors([{ team: 'Home' }, { team: 'Away' }], 'Home')
  assert.deepEqual(first, reversed)
  assert.notEqual(first.Home, first.Away)
})

test('US-4.3: match summary compares goals and xG by team', () => {
  const home = statsFor([{ outcome: 'goal', xg: 0.4 }, { outcome: 'saved', xg: 0.1 }])
  const away = statsFor([{ outcome: 'goal', xg: 0.2 }, { outcome: 'goal', xg: 0.1 }])
  assert.equal(home.goals, 1)
  assert.equal(away.goals, 2)
  assert.equal(formatSigned(home.xg - away.xg), '+0.20')
  assert.equal(formatSigned(null), 'xG pending')
})
test('US-4.3: match summary excludes unsupported shots from xG but still counts goals', () => {
  const home = statsFor([
    { outcome: 'goal', xg: 0.4 },
    { outcome: 'saved', xg: 0.1 },
    { outcome: 'goal', xg: null, xg_status: 'unsupported' },
  ])
  const away = statsFor([
    { outcome: 'goal', xg: 0.2 },
    { outcome: 'goal', xg: 0.1 },
  ])
  assert.equal(home.xg, 0.5)
  assert.ok(Math.abs(away.xg - 0.3) < 1e-9)
  assert.equal(home.goals, 2)
  assert.equal(home.goalsCalc, 1)
  assert.equal(coverageText(home), 'xG from 2 of 3 shots (1 outside the model)')
  assert.equal(xgScopeLabel(home, away), 'supported shots only')
})

test('US-6.1: shot map labels every outcome type', () => {
  assert.equal(outcomeLabel('goal'), 'Goal')
  assert.equal(outcomeLabel('off_target'), 'Off target')
  assert.equal(outcomeLabel('post'), 'Hit the post')
  assert.equal(outcomeLabel('unknown_outcome'), 'unknown_outcome')
})

test('US-6.1: shot map gives each shot a unique key within its match', () => {
  assert.equal(shotKey({ match_id: 18245, id: 7 }), '18245-7')
  assert.notEqual(shotKey({ match_id: 18245, id: 7 }), shotKey({ match_id: 18245, id: 8 }))
})

test('derived xG comparisons distinguish empty, unsupported and pending shots', () => {
  const empty = statsFor([])
  const unsupported = statsFor([{ xg: null, xg_status: 'unsupported' }])
  const pending = statsFor([{ xg: null }])
  const calculated = statsFor([{ xg: 0.4 }])
  assert.equal(comparisonText(null, empty), '–')
  assert.equal(comparisonText(null, unsupported), '–')
  assert.equal(comparisonText(null, pending), 'xG pending')
  assert.equal(comparisonText(null, calculated, empty), '–')
  assert.equal(comparisonText(null, calculated, pending), 'xG pending')
  assert.equal(comparisonText(0, calculated), '0.00')
})

test('halfOptionsFor offers extra time only when the match has period 3+ shots', () => {
  const regular = [{ period: 1 }, { period: 2 }]
  const extra = [{ period: 1 }, { period: 2 }, { period: 3 }]
  assert.deepEqual(halfOptionsFor(regular).map(o => o.value), ['all', '1', '2'])
  assert.deepEqual(halfOptionsFor(extra).map(o => o.value), ['all', '1', '2', 'et'])
})

test('AI summaries are requested only for halves the backend accepts', () => {
  assert.deepEqual(AI_SUMMARY_HALVES, ['all', '1', '2'])
  assert.equal(AI_SUMMARY_HALVES.includes('et'), false)
})

test('the "all" half option is labeled Full time because it includes extra time', () => {
  assert.equal(halfOptionsFor([{ period: 1 }]).find(o => o.value === 'all').label, 'Full time')
  assert.equal(periodMatches(3, 'all'), true)
})

test('matchOptions shows readable match names and keeps every option unique', () => {
  const shots = [
    { match_id: '18244', team: 'Juventus', match_label: 'Juventus vs Real Madrid (2017)' },
    { match_id: '18244', team: 'Real Madrid', match_label: 'Juventus vs Real Madrid (2017)' },
    { match_id: 'A', team: 'Real Madrid' }, { match_id: 'A', team: 'Atlético Madrid' },
    { match_id: 'B', team: 'Atlético Madrid' }, { match_id: 'B', team: 'Real Madrid' },
    { match_id: 'C', team: 'Solo FC' },
  ]
  assert.deepEqual(matchOptions(shots), [
    { value: '18244', label: 'Juventus vs Real Madrid (2017)' },
    { value: 'A', label: 'Atlético Madrid vs Real Madrid · A' },
    { value: 'B', label: 'Atlético Madrid vs Real Madrid · B' },
    { value: 'C', label: 'C' },
  ])
})

test('matchOptions lists the newest final first when every match has a year', () => {
  const shots = [
    { match_id: '2302764', team: 'AC Milan', match_label: 'AC Milan vs Liverpool (2005)', match_year: 2005 },
    { match_id: '22912', team: 'Liverpool', match_label: 'Tottenham Hotspur vs Liverpool (2019)', match_year: 2019 },
    { match_id: '18244', team: 'Juventus', match_label: 'Juventus vs Real Madrid (2017)', match_year: 2017 },
  ]
  assert.deepEqual(matchOptions(shots).map(o => o.value), ['22912', '18244', '2302764'])
})
