import { test, expect } from '@playwright/test'

// Issues #12 and #52: the Shot Map player and half filters, tested in the browser.
async function openShotMap(page) {
  await page.goto('/')
  await page.getByRole('button', { name: /Explore the demo workspace/ }).click()
  await page.getByText('Shot Map', { exact: true }).first().click()
  return page.getByRole('heading', { name: /Shots in view/ })
}

const countOf = async heading => Number((await heading.textContent()).match(/\((\d+)\)/)[1])

test('Shot Map: player filter narrows the shots to one player and Reset restores them', async ({ page }) => {
  const heading = await openShotMap(page)
  const total = await countOf(heading)
  expect(total).toBeGreaterThan(0)

  const player = page.getByLabel('Player')
  const names = (await player.locator('option').allTextContents()).filter(n => n !== 'All players')
  expect(names.length).toBeGreaterThan(1)

  await player.selectOption({ label: names[0] })
  const filtered = await countOf(heading)
  expect(filtered).toBeGreaterThan(0)
  expect(filtered).toBeLessThan(total)

  // Every table row left in view belongs to the chosen player.
  const rows = page.locator('tbody tr')
  await expect(rows).toHaveCount(filtered)
  for (const cell of await rows.locator('td:nth-child(2)').allTextContents()) {
    expect(cell).toContain(names[0])
  }

  await page.getByRole('button', { name: 'Reset' }).click()
  await expect(player).toHaveValue('all')
  expect(await countOf(heading)).toBe(total)
})

test('Shot Map: half filter changes the shots in view and Reset restores them', async ({ page }) => {
  const heading = await openShotMap(page)
  const total = await countOf(heading)

  const half = page.getByLabel('Half')
  const options = await half.locator('option').allTextContents()
  expect(options.length).toBeGreaterThan(1)

  let narrowed = false
  for (let i = 1; i < options.length; i++) {
    await half.selectOption({ index: i })
    if ((await countOf(heading)) < total) narrowed = true
  }
  expect(narrowed).toBe(true)

  await page.getByRole('button', { name: 'Reset' }).click()
  await expect(half).toHaveValue('all')
  expect(await countOf(heading)).toBe(total)
})

test('Shot Map: markers are drawn for the shots in view with readable labels', async ({ page }) => {
  const heading = await openShotMap(page)
  const total = await countOf(heading)
  const markers = page.locator('svg [aria-label*="minute"]')
  expect(await markers.count()).toBe(total)
  await expect(markers.first()).toHaveAttribute('aria-label', /minute \d+/)
})
