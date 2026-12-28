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
  const serverErrors:string[]=[]
  page.on('response',response=>{if(response.url().includes('/api/')&&response.status()>=500)serverErrors.push(`${response.status()} ${response.url()}`)})
  await page.goto('http://127.0.0.1:5173/')
  for (const [navigation, heading] of sections) {
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: navigation }).click()
    await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible()
  }
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'FORGE studio' }).click()
  await page.screenshot({ path: 'screenshots/forge-studio.png', fullPage: true })
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Intelligence overview' }).click()
  await page.screenshot({ path: 'screenshots/intelligence-overview.png', fullPage: true })
  expect(serverErrors).toEqual([])
})

test('FORGE generated application approval and rerun compute outputs', async ({ page }) => {
  await page.goto('http://127.0.0.1:5173/')
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'FORGE studio' }).click()
  await page.getByRole('button', { name: 'Generate workflow' }).click()
  await expect(page.getByRole('heading', { name: /Generated workflow/ })).toBeVisible()
  await page.getByRole('button', { name: 'Approve and construct' }).click()
  await expect(page.getByRole('heading', { name: 'Application preview' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Version history' })).toBeVisible()
  await page.getByRole('button', { name: 'Run with new inputs' }).click()
  await expect(page.getByRole('heading', { name: 'Execution history' })).toBeVisible()
  await page.screenshot({ path: 'screenshots/forge-executed.png', fullPage: true })
})

test('forecast laboratory compares models and simulates scenarios', async ({ page }) => {
  await page.goto('http://127.0.0.1:5173/')
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Forecast laboratory' }).click()
  await page.getByRole('button', { name: 'Compare models' }).click()
  await expect(page.getByRole('heading', { name: /Selected model:/ })).toBeVisible()
  await page.getByRole('button', { name: 'Simulate scenarios' }).click()
  await expect(page.getByRole('heading', { name: 'Adverse, baseline and favorable paths' })).toBeVisible()
})
