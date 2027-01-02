// The first start without an AI: choose, download, stop, lose the internet, go on. The download is a pretend one: this script plays Ollama.
// Start Murph in an empty folder with OLLAMA_BASE_URL=http://127.0.0.1:8602, then: node tests/browser/first_start.cjs http://127.0.0.1:8601 8602 [folder for pictures]
const { chromium } = require('playwright')
const http = require('http')
const [base = 'http://127.0.0.1:8601', port = '8602', pictures] = process.argv.slice(2)
const check = (ok, text) => { if (!ok) throw new Error(text); console.log('ok:', text) }

const MB = 1e6, TOTAL = 3400 * MB
let models = ['old:1b'], done = 0, offline = false
const ollama = http.createServer(async (req, res) => {
  let body = ''
  for await (const part of req) body += part
  if (req.url === '/api/tags') return res.end(JSON.stringify({ models: models.map((name) => ({ name, size: TOTAL, digest: 'd1' })) }))
  if (req.url !== '/api/pull') return res.end('{}') // it answers the six tests with nothing, so they fail, and Murph says so
  const { model } = JSON.parse(body)
  const timer = setInterval(() => {
    if (offline) { clearInterval(timer); return res.end(JSON.stringify({ error: 'dial tcp: lookup registry.ollama.ai: no such host' }) + '\n') }
    done = Math.min(TOTAL, done + 40 * MB)
    res.write(JSON.stringify({ status: 'pulling', digest: 'a', total: TOTAL, completed: done }) + '\n')
    if (done < TOTAL) return
    clearInterval(timer)
    models.push(model)
    res.end('{"status":"success"}\n')
  }, 200)
  res.on('close', () => clearInterval(timer))
})

;(async () => {
  await new Promise((r) => ollama.listen(Number(port), '127.0.0.1', r))
  const browser = await chromium.launch(), errors = []
  const start = async () => { // Murph's window is opened again
    const page = await (await browser.newContext({ viewport: { width: 1200, height: 820 }, deviceScaleFactor: pictures ? 2 : 1 })).newPage()
    page.setDefaultTimeout(15000)
    page.on('pageerror', (e) => errors.push(e.message))
    await page.goto(base)
    return page
  }
  const shot = (page, name) => pictures && page.screenshot({ path: `${pictures}/${name}.png` })
  let page = await start()
  try {
    const list = () => page.getByRole('dialog', { name: 'Choose an AI' })
    const bar = () => page.getByRole('progressbar')
    await list().waitFor()
    check(await page.evaluate(() => document.querySelector('.stage').inert), 'the app stays closed behind the window')
    const all = await list().getByRole('button', { name: /^Download / }).count()
    check(all >= 16 && await list().locator('h3').first().innerText() === 'Already on this computer', 'every model is listed, those on this computer first')
    await page.keyboard.press('Escape'); await page.keyboard.press('Escape')
    check(await list().isVisible(), 'Escape does not close it by mistake')
    await shot(page, '1-choose')

    await page.keyboard.type('google')
    const google = await list().getByRole('button', { name: /^Download / }).count()
    check(google > 0 && google < all && !(await list().getByText('qwen3.5:4b').count()), 'typing makes the list shorter')
    await shot(page, '2-search')
    await page.getByRole('searchbox').fill('mistral:7b')
    check(await list().getByRole('button', { name: 'Download mistral:7b' }).isEnabled(), 'a name that is not in the list can be typed')

    // The smallest one, because the others cannot be chosen on a computer with less than 16 GB of memory
    await page.getByRole('searchbox').fill('qwen3.5:4b')
    await list().getByRole('button', { name: 'Download qwen3.5:4b' }).click()
    await bar().waitFor()
    check(!(await list().count()), 'the download is on the start screen')
    await page.waitForFunction(() => Number(document.querySelector('.steps progress')?.value) > 0)
    await page.getByText(/ left/).waitFor()
    await shot(page, '3-download')

    await page.getByRole('button', { name: 'Stop and choose another AI' }).click()
    await list().getByRole('button', { name: 'Continue', exact: true }).waitFor()
    check(true, 'after a stop another AI can be chosen, or the download goes on')
    await page.context().close()
    page = await start()
    await shot(page, '4-again')
    await list().getByRole('button', { name: 'Continue', exact: true }).click()
    await bar().waitFor()
    check(true, 'and also after Murph was closed')

    offline = true
    await page.getByRole('button', { name: 'Try again' }).waitFor()
    check(await page.locator('.steps .error').innerText() !== '', 'without internet it says what is wrong')
    await shot(page, '5-offline')
    await page.getByRole('button', { name: 'Choose another AI' }).click()
    await list().waitFor()
    offline = false
    done = TOTAL - 200 * MB
    await list().getByRole('button', { name: 'Continue', exact: true }).click()
    await page.getByText('Testing the AI').waitFor()
    check(await page.getByText('Loading the AI').count() === 1 && !(await bar().count()), 'then the usual start goes on by itself')
    await page.getByText(/failed . of 6 tests/).waitFor()
    await shot(page, '6-ready')
    await page.getByRole('button', { name: 'Open Murph' }).click()
    await page.locator('main textarea').click()
    check(true, 'and Murph opens')

    models = ['old:1b']
    await page.request.post(`${base}/api/ready`, { data: { action: 'begin' }, headers: { Origin: base } })
    await page.context().close()
    page = await start()
    await list().getByText('qwen3.5:4b is not on this computer any more').waitFor()
    check(true, 'an AI that was deleted is asked for again')
    await list().getByRole('button', { name: 'Continue without AI for now' }).click()
    await page.locator('main textarea').click()
    check(!errors.length, `no errors in the browser ${errors.join(' | ')}`)
  } catch (e) {
    await page.screenshot({ path: 'smoke-failed.png' })
    throw e
  } finally {
    await browser.close()
    ollama.close(); ollama.closeAllConnections()
  }
})().catch((e) => { console.error(e); process.exit(1) })
