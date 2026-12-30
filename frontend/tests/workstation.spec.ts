import { test, expect } from '@playwright/test'
import { readFile } from 'node:fs/promises'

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
  const clientErrors:string[]=[]
  page.on('response',response=>{if(response.url().includes('/api/')&&response.status()>=400)serverErrors.push(`${response.status()} ${response.url()}`)})
  page.on('pageerror',error=>clientErrors.push(error.message))
  page.on('requestfailed',request=>clientErrors.push(`${request.url()}: ${request.failure()?.errorText}`))
  await page.goto('http://127.0.0.1:5173/')
  for (const [navigation, heading] of sections) {
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: navigation }).click()
    await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible()
    const slug=navigation.toLowerCase().replaceAll(' ','-')
    await page.screenshot({ path: `../TEST_SCREENSHOTS/${slug}.png`, fullPage: true })
  }
  expect(serverErrors).toEqual([])
  expect(clientErrors).toEqual([])
})

test('FORGE generated application approval and rerun compute outputs', async ({ page }) => {
  await page.goto('http://127.0.0.1:5173/')
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'FORGE studio' }).click()
  const generatedResponse=page.waitForResponse(response=>response.url().includes('/api/forge/apps/generate')&&response.request().method()==='POST')
  await page.getByRole('button', { name: 'Generate workflow' }).click()
  const generated=await generatedResponse
  expect(generated.ok()).toBeTruthy()
  await generated.json()
  await expect(page.getByRole('heading', { name: /Generated workflow/ })).toBeVisible()
  await page.getByRole('button', { name: 'Approve and construct' }).click()
  await expect(page.getByRole('heading', { name: 'Application preview' })).toBeVisible({timeout:30000})
  await expect(page.getByRole('heading', { name: 'Version history' })).toBeVisible()
  await page.getByRole('button', { name: 'Run with new inputs' }).click()
  await expect(page.getByRole('heading', { name: 'Execution history' })).toBeVisible()
  await page.screenshot({ path: '../TEST_SCREENSHOTS/forge-executed.png', fullPage: true })
})

test('forecast laboratory compares models and simulates scenarios', async ({ page }) => {
  await page.goto('http://127.0.0.1:5173/')
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Forecast laboratory' }).click()
  await page.getByRole('button', { name: 'Compare models' }).click()
  await expect(page.getByRole('heading', { name: /Selected model:/ })).toBeVisible()
  await page.getByRole('button', { name: 'Simulate scenarios' }).click()
  await expect(page.getByRole('heading', { name: 'Adverse, baseline and favorable paths' })).toBeVisible()
})

test('generated temporal dataset completes analysis and populates all workstation sections', async ({ page }) => {
  test.setTimeout(600000)
  await page.goto('http://127.0.0.1:5173/')
  const source=await readFile('../TEST_DATA/neotrix_temporal_regime_shift.csv')
  const ingestionPromise=page.waitForResponse(response=>response.url().includes('/api/ingest')&&response.request().method()==='POST',{timeout:120000})
  await page.locator('input[type="file"]').setInputFiles({name:'neotrix_temporal_regime_shift_e2e.csv',mimeType:'text/csv',buffer:source})
  const ingestion=await ingestionPromise
  expect(ingestion.ok()).toBeTruthy()
  const imported=await ingestion.json() as {dataset:{id:string,record_count:number}}
  expect(imported.dataset.record_count).toBe(2993)

  const analysisPromise=page.waitForResponse(response=>response.url().includes('/api/analyze')&&response.request().method()==='POST',{timeout:480000})
  await page.getByRole('button',{name:'Run analysis'}).click()
  const completed=await analysisPromise
  expect(completed.ok()).toBeTruthy()
  const summary=await completed.json() as {signals:number,nodes:number,forecasts:number}
  expect(summary.signals).toBeGreaterThan(0)
  expect(summary.nodes).toBeGreaterThan(0)
  expect(summary.forecasts).toBeGreaterThan(0)

  const populated=await page.request.get('http://127.0.0.1:8000/api/signals')
  expect(populated.ok()).toBeTruthy()
  expect((await populated.json() as unknown[]).length).toBeGreaterThan(0)
  const graph=await page.request.get('http://127.0.0.1:8000/api/graph')
  expect(graph.ok()).toBeTruthy()
  const graphPayload=await graph.json() as {nodes:unknown[],edges:unknown[]}
  expect(graphPayload.nodes.length).toBeGreaterThan(0)
  expect(graphPayload.edges.length).toBeGreaterThan(0)
  for (const [navigation, heading] of sections) {
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: navigation }).click()
    await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible()
    const slug=navigation.toLowerCase().replaceAll(' ','-')
    await page.screenshot({ path: `../TEST_SCREENSHOTS/populated-${slug}.png`, fullPage: true })
  }
  const deleted=await page.request.delete(`http://127.0.0.1:8000/api/datasets/${imported.dataset.id}`)
  expect(deleted.ok()).toBeTruthy()
})

test('dataset manager lists an uploaded fixture and opens its schema preview', async ({ page }) => {
  test.setTimeout(180000)
  await page.goto('http://127.0.0.1:5173/')
  for (const count of [20,100,1000,8394]) {
    const name=`earthquakes_${count}.csv`
    const source=await readFile(`../TEST_DATA/${name}`)
    const ingestion=page.waitForResponse(response=>response.url().includes('/api/ingest')&&response.request().method()==='POST',{timeout:120000})
    await page.locator('input[type="file"]').setInputFiles({name,mimeType:'text/csv',buffer:Buffer.concat([source,Buffer.from('\n')])})
    const response=await ingestion
    expect(response.ok()).toBeTruthy()
    const result=await response.json() as {dataset:{record_count:number}}
    expect(result.dataset.record_count).toBe(count)
  }
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name: 'Data sources' }).click()
  await expect(page.getByRole('heading', { name: 'Uploaded datasets' })).toBeVisible()
  await expect(page.getByText('earthquakes_20.csv', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Preview / schema' }).first().click()
  await expect(page.getByRole('heading', { name: 'Dataset preview and schema' })).toBeVisible()
  const datasetRow=page.locator('.work-row').filter({hasText:'earthquakes_20.csv'}).first()
  await datasetRow.getByRole('button',{name:'Reset results'}).click()
  await page.once('dialog',dialog=>dialog.accept())
  await datasetRow.getByRole('button',{name:'Delete dataset'}).click()
  await expect(page.getByText('earthquakes_20.csv',{exact:true})).toHaveCount(0)
})

test('10,000 record temporal systems CSV uploads through the workstation', async ({ page }) => {
  test.setTimeout(180000)
  await page.goto('http://127.0.0.1:5173/')
  const source=await readFile('../reports/neotrix_groq_test_dataset.csv')
  const responsePromise=page.waitForResponse(response=>response.url().includes('/api/ingest')&&response.request().method()==='POST',{timeout:150000})
  const started=Date.now()
  await page.locator('input[type="file"]').setInputFiles({name:'neotrix_groq_test_dataset_ui.csv',mimeType:'text/csv',buffer:Buffer.concat([source,Buffer.from('\n')])})
  const response=await responsePromise
  expect(response.ok()).toBeTruthy()
  const payload=await response.json() as {dataset:{record_count:number}}
  expect(payload.dataset.record_count).toBe(10000)
  console.log(`NEOTRIX 10000-row UI upload response: ${Date.now()-started} ms`)
  await expect(page.getByRole('status')).toContainText('neotrix_groq_test_dataset_ui.csv ingested.',{timeout:30000})
  await page.getByRole('navigation',{name:'Main navigation'}).getByRole('button',{name:'Data sources'}).click()
  await expect(page.getByText('neotrix_groq_test_dataset_ui.csv',{exact:true})).toBeVisible()
  await page.screenshot({path:'../TEST_SCREENSHOTS/groq-10000-upload.png',fullPage:true})
})
