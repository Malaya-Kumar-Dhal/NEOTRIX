import { test, expect } from '@playwright/test'

const sections = [
  ['Intelligence overview', 'See what is emerging.'],
  ['Data sources', 'Data sources'],
  ['Temporal memory', 'Temporal memory'],
  ['Signal radar', 'Signal radar'],
  ['Trend observatory', 'Trend observatory'],
  ['Knowledge graph', 'Knowledge graph'],
  ['Forecast laboratory', 'Forecast laboratory'],
  ['Opportunity explorer', 'Opportunities'],
  ['AI council', 'AI council'],
  ['FORGE studio', 'FORGE studio'],
  ['Solution library', 'Solution library'],
  ['Historical replay', 'Historical replay laboratory'],
  ['Evaluation center', 'Evaluation center'],
  ['Engineering control', 'Engineering control center'],
  ['Settings', 'Settings'],
]

test('all fifteen workstation sections render', async ({ page }) => {
  await page.goto('http://127.0.0.1:5173/')
  for (const [navigation, heading] of sections) {
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: navigation }).click()
    await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible()
  }
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'FORGE studio' }).click()
  await page.screenshot({ path: 'screenshots/forge-studio.png', fullPage: true })
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Intelligence overview' }).click()
  await page.screenshot({ path: 'screenshots/intelligence-overview.png', fullPage: true })
})

test('FORGE proposal approval executes a computed application', async ({ page }) => {
  await page.goto('http://127.0.0.1:5173/')
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'FORGE studio' }).click()
  await page.getByRole('button', { name: 'Save proposal' }).click()
  await expect(page.getByText('Efficiency analysis', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Approve and execute' }).first().click()
  await expect(page.getByText(/mean_efficiency/)).toBeVisible()
  await page.screenshot({ path: 'screenshots/forge-executed.png', fullPage: true })
})
