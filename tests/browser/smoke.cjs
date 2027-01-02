// Opens the built app in a real browser and does what a new user does first. Any error on a page fails it.
// Start Murph with an empty database and no AI, then: node tests/browser/smoke.cjs http://127.0.0.1:8600
const { chromium } = require('playwright')
const base = process.argv[2] ?? 'http://127.0.0.1:8600'

const check = (ok, text) => {
  if (!ok) throw new Error(text)
  console.log('ok:', text)
}

;(async () => {
  const browser = await chromium.launch()
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } })
  page.setDefaultTimeout(15000)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  try {
    await page.goto(base)
    await page.getByRole('button', { name: 'Continue without AI for now' }).click()
    await page.waitForSelector('.preparing', { state: 'detached' })
    await page.waitForSelector('main textarea')
    check(true, 'without an AI the start screen asks for one, and Murph opens without it too')

    for (const area of ['today', 'papers', 'chats', 'library', 'galaxy', 'plugins', 'settings']) {
      await page.goto(`${base}/#/${area}`)
      await page.waitForSelector('main h1, main h2')
    }
    check(!errors.length, `every page opens ${errors.join(' | ')}`)

    await page.goto(`${base}/#/galaxy/earth/1`)
    await page.waitForSelector('.g-talk .msg')
    const steps = await page.locator('.g-talk .msg').count()
    await page.click('.g-talk .do button >> nth=0')
    await page.waitForFunction((n) => document.querySelectorAll('.g-talk .msg').length > n, steps)
    check(await page.$('.board'), 'a lesson in Learn talks, step by step, next to its board')

    // Two statements that cannot both be true are asked about before anything else.
    // The settings come late here: Enter must not be lost while the page still loads them
    await page.route('**/api/settings', async (route) => { await new Promise((r) => setTimeout(r, 1500)); await route.continue() })
    await page.goto(`${base}/#/`)
    await page.fill('main textarea', 'Effect of metformin on HbA1c in adults with type 2 diabetes. Include only children under 12.')
    await page.keyboard.press('Enter')
    await page.waitForSelector('.question')
    await page.unroute('**/api/settings')
    check(!(await page.$('.question .link:has-text("Skip")')) && !(await page.$('.plan')), 'a contradiction has to be settled')
    await page.click('.answers button:has-text("Children under 12")')
    for (let i = 0; i < 12 && !(await page.$('.plan')); i++) {
      const skip = await page.$('.question .link:has-text("Skip")')
      await (skip ?? (await page.waitForSelector('.answers button'))).click()
      await page.waitForTimeout(700)
    }
    check(await page.$('.plan'), 'plain rules write a plan')

    const pid = page.url().match(/\/p\/([^/]+)/)[1]
    await page.reload()
    await page.waitForSelector('.plan')
    check(page.url().includes(pid), 'the plan is still there after a reload')

    // The outside services are not asked here: their answers are made up
    const real = { state: 'ok', notes: [], differs: [], failed: [], paper: { title: 'Paper one', authors: ['Haddad R'], year: 2019, journal: 'Heart', doi: '10.1000/one', pmid: null, retracted: true } }
    await page.route('**/api/reference-check', (route) => route.fulfill({ json: { results: [real, { state: 'none', notes: ['This DOI does not exist.'], differs: [], failed: [], paper: null }] } }))
    await page.goto(`${base}/#/references`)
    await page.fill('.check-refs textarea', '1. Haddad R. Paper one. Heart 2019.\n2. Nobody N. Paper two. Nowhere 2020. doi:10.1000/two')
    await page.click('button:has-text("Check them")')
    await page.waitForSelector('.checked li >> nth=1')
    check((await page.innerText('.checked li >> nth=0')).includes('Real, but retracted'), 'a retracted reference is marked')
    await page.click('.outcome button:has-text("Not found")')
    check((await page.locator('.checked li').count()) === 1, 'the references can be filtered by their result')
    await page.reload()
    check(await page.waitForSelector('.checked li >> nth=1'), 'the last check is still there after a reload')
    check(!errors.length, `no errors in the browser ${errors.join(' | ')}`)
  } catch (e) {
    await page.screenshot({ path: 'smoke-failed.png' }).catch(() => {})
    throw e
  } finally {
    await browser.close()
  }
})().catch((e) => {
  console.error(e.message)
  process.exit(1)
})
