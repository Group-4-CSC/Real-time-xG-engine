import { fileURLToPath } from 'node:url'
import { test, expect } from '@playwright/test'

// The 2017 final (18244) ended in 90 minutes; the 2016 final (18237) went to extra time.
const scoredShots = fileURLToPath(new URL('../../Analytics/experiments/historical_shots_scored.csv', import.meta.url))

async function openMatchSummary(page) {
  await page.goto('/')
  await page.getByRole('button', { name: /Explore the demo workspace/ }).click()
  await page.getByRole('button', { name: /Upload CSV/ }).click()
  await page.locator('input[type=file]').setInputFiles(scoredShots)
  await page.getByRole('button', { name: /Import into (demo|workspace)/ }).click()
  await page.getByRole('button', { name: 'Match Summary' }).click()
}

test('Extra time is not offered for a match that ended in 90 minutes', async ({ page }) => {
  await page.route('**/api/ai/match-summary/', route => route.fulfill({ status: 503, json: {} }))
  await openMatchSummary(page)
  const matchSelector = page.getByRole('combobox', { name: 'Match', exact: true })
  await expect(matchSelector.locator('option[value="18244"]')).toHaveText(/Juventus.*Real Madrid|Real Madrid.*Juventus/)
  await matchSelector.selectOption('18244')
  const half = page.getByRole('combobox', { name: 'Half' })
  await expect(half.locator('option')).toHaveText(['Full time', '1st half', '2nd half'])
})

test('Extra time shows verified statistics without calling the AI endpoint', async ({ page }) => {
  const aiRequests = []
  await page.route('**/api/ai/match-summary/', route => {
    aiRequests.push(route.request().postDataJSON())
    return route.fulfill({ status: 503, json: {} })
  })
  await openMatchSummary(page)
  await page.getByRole('combobox', { name: 'Match', exact: true }).selectOption('18237')
  const half = page.getByRole('combobox', { name: 'Half' })
  await expect(half.locator('option')).toHaveText(['Full time', '1st half', '2nd half', 'Extra time'])

  await half.selectOption('et')
  const card = page.getByRole('region', { name: 'AI Match Summary' })
  await expect(card.getByText('Match stats only', { exact: true })).toBeVisible()
  await expect(card).not.toContainText('Fallback')
  await expect(card).toContainText('Extra-time figures come from the verified match statistics')
  await expect(card).not.toContainText('0 shots')
  await expect(card.getByRole('button', { name: 'Retry summary' })).toHaveCount(0)
  expect(aiRequests.some(body => body.half === 'et')).toBe(false)
})
