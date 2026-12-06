import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { test, expect } from '@playwright/test'

const fixtures = new URL('../../Analytics/experiments/', import.meta.url)
const scoredShots = fileURLToPath(new URL('historical_shots_scored.csv', fixtures))
const { matches } = JSON.parse(readFileSync(new URL('historical_match_acceptance.json', fixtures), 'utf8'))

async function importHistoricalShots(page) {
  await page.goto('http://localhost:5173/')
  await page.getByRole('button', { name: /Explore the demo workspace/ }).click()
  await page.getByRole('button', { name: /Upload CSV/ }).click()
  await page.locator('input[type=file]').setInputFiles(scoredShots)
  await page.getByRole('button', { name: /Import into workspace/ }).click()
}

test('all 14 finals show the expected score, team xG, xGD and player totals', async ({ page }) => {
  await page.route('**/api/ai/match-summary/', route => route.fulfill({ status: 503, json: {} }))
  await importHistoricalShots(page)
  await page.getByRole('button', { name: 'Match Summary' }).click()
  const matchSelector = page.getByRole('combobox', { name: 'Match', exact: true })
  await expect(matchSelector.locator('option')).toHaveCount(14)

  const score = page.getByLabel('Final score')
  const totals = page.locator('article').filter({ has: page.getByRole('heading', { name: /Expected goals/ }) })
  const playerRows = page.locator('tbody tr')
  for (const match of matches) {
    await test.step(match.match_id, async () => {
      await matchSelector.selectOption(match.match_id)
      await expect(page.getByText('Match ID: ' + match.match_id, { exact: true })).toBeVisible()
      const ordered = await score.locator('.team').allTextContents()
      const stats = new Map([match.home, match.away].map(team => [team.team, team]))
      expect([...ordered].sort()).toEqual([...stats.keys()].sort())
      const teams = ordered.map(name => stats.get(name))

      await expect(score.locator('.goals')).toHaveText(teams.map(t => String(t.official_goals)))
      await expect(totals.locator('strong')).toHaveText(teams.map(t => t.xg === null ? 'No xG' : t.xg.toFixed(2)))
      await expect(totals).toContainText('supported shots only')
      for (const [index, team] of teams.entries()) {
        const coverage = totals.locator('.viz-kpi-row > div').nth(index).locator('.viz-cover')
        if (team.unsupported) {
          await expect(coverage).toHaveText(
            `xG from ${team.calculated} of ${team.shots} shots (${team.unsupported} outside the model)`,
          )
        } else {
          await expect(coverage).toHaveCount(0)
        }
      }

      const xgd = ordered[0] === match.home.team ? match.home_xgd : match.away_xgd
      const signed = xgd === null ? 'xG pending' : (xgd > 0 ? '+' : xgd < 0 ? '−' : '') + Math.abs(xgd).toFixed(2)
      await expect(page.locator('.viz-xgd .value')).toHaveText(signed)

      const players = teams.flatMap(team => Object.entries(team.players).map(([name, player]) => [
        name, String(player.shots), player.xg === null ? '–' : player.xg.toFixed(2), String(player.goals),
      ]))
      await expect(playerRows).toHaveCount(players.length)
      const actual = await playerRows.evaluateAll(rows => rows.map(row => [
        row.cells[0].textContent.trim(), row.cells[1].textContent,
        row.cells[2].textContent.trim().split(' ')[0], row.cells[3].textContent.split(' ')[0],
      ]))
      expect(actual.sort()).toEqual(players.sort())
    })
  }
})

test('Shot Map lists final years newest first and filters the selected match', async ({ page }) => {
  await importHistoricalShots(page)
  await page.getByRole('button', { name: 'Shot Map', exact: true }).click()

  const matchSelector = page.getByRole('combobox', { name: 'Match', exact: true })
  const yearLabels = matches.map(({ date }) => date.slice(0, 4)).sort().reverse()
  await expect(matchSelector.locator('option')).toHaveText(yearLabels)

  await matchSelector.selectOption({ label: '2014' })
  await expect(matchSelector).toHaveValue('18241')
  const half = page.getByRole('combobox', { name: 'Half', exact: true })
  await half.selectOption({ label: 'Extra time' })
  await expect(page.getByRole('heading', { name: 'Shots in view (11)' })).toBeVisible()

  await matchSelector.selectOption({ label: '2019' })
  await expect(matchSelector).toHaveValue('22912')
  await expect(half.getByRole('option', { name: 'Extra time' })).toHaveCount(0)
})
