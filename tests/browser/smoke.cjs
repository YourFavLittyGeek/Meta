// Opens the built app in a real browser and does what a new user does first. Any error on a page fails it.
// Start DALIL with an empty database and no AI, then: node tests/browser/smoke.cjs http://127.0.0.1:8600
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
    await page.waitForSelector('main textarea')
    check(!(await page.$('.preparing')), 'without an AI no start screen is in the way')

    for (const area of ['today', 'papers', 'chats', 'library', 'lessons', 'plugins', 'settings']) {
      await page.goto(`${base}/#/${area}`)
      await page.waitForSelector('main h1, main h2')
    }
    check(!errors.length, `every page opens ${errors.join(' | ')}`)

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

    // The eye in the corner: a warning opens by itself, and the way on leads to the chat, without an AI too
    await page.evaluate(() => fetch('/api/example', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"on":true}' }))
    const tremor = await page.evaluate(async () => (await (await fetch('/api/projects')).json()).find((p) => p.title.includes('tremor')).id)
    await page.goto(`${base}/#/p/${tremor}/screen`)
    await page.waitForSelector('.bubble .tip')
    const place = await page.locator('.bubble').boundingBox()
    check(place.y >= 0 && place.y + place.height <= page.viewportSize().height, 'a warning opens in sight')
    await page.click('.bubble button:has-text("Tell me more")')
    await page.waitForSelector('.assistant .tip')
    check(await page.locator('.assistant textarea').isVisible(), 'the eye leads to the chat')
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
