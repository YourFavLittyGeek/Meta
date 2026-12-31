// Uses Stats Galaxy as four learners would: a beginner, a doctor, a reviewer and a data scientist. Then without a mouse, and on a phone.
// It shows that each task can be done, and how long a script needs. It does not show that people find it easy: see docs/STATSGALAXY_USABILITY.md.
// Start Murph as for smoke.cjs, then: node tests/browser/learners.cjs http://127.0.0.1:8600
const { chromium } = require('playwright')
const base = process.argv[2] ?? 'http://127.0.0.1:8600'
const check = (ok, text) => { if (!ok) throw new Error(text); console.log('  ok:', text) }

;(async () => {
  const browser = await chromium.launch(), errors = []
  let page
  const learner = async (viewport = { width: 1280, height: 900 }, more = {}) => {
    const context = await browser.newContext({ viewport, ...more })
    await context.addInitScript(() => { if (location.protocol !== 'about:') sessionStorage.setItem('start-screen-seen', '1') }) // the choice of an AI is tested in first_start.cjs
    page = await context.newPage()
    page.setDefaultTimeout(12000)
    page.on('pageerror', (e) => errors.push(e.message))
    page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
    return context
  }
  // A fresh page each time: otherwise the old one may still be there when we read it
  const go = async (hash, wait = 'h1') => { await page.goto('about:blank'); await page.goto(`${base}/#/galaxy${hash}`); await page.waitForSelector(wait) }
  const landed = () => page.waitForFunction(() => !document.querySelector('.g-ghost')) // the old page has left the screen
  const says = () => page.locator('.lab-says').first().innerText()
  const slide = (name, v) => page.getByRole('slider', { name }).first().fill(String(v))
  const tile = (name) => page.locator('.lab-tiles > div', { has: page.locator('dt', { hasText: new RegExp(`^${name}$`) }) }).locator('dd').innerText()
  const pick = (name) => page.locator('.lab-pick label', { hasText: name }).first().click()
  const nums = (t) => (t.replace(/−/g, '-').match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number)
  const task = async (name, f) => { console.log(name); const t = Date.now(); await f(); console.log(`  done in ${((Date.now() - t) / 1000).toFixed(1)} s`) }

  try {
    await learner()
    await task('A beginner wants to understand the confidence interval', async () => {
      await go('', '.planet')
      await page.getByRole('link', { name: 'Search' }).click()
      await page.getByRole('searchbox').fill('confidence interval')
      await page.waitForFunction(() => /place/.test(document.querySelector('.g-sub[role=status]')?.textContent ?? ''))
      await page.locator('.g-hits a', { hasText: 'Lab: Chance machine' }).first().click()
      await page.waitForSelector('.lab-bench .lab-says')
      const wide = nums(await says()).at(-1)
      await slide('People in each study', 100)
      check(nums(await says()).at(-1) < wide * 0.6, 'with more people the interval gets narrow, and the text says so')
      const ask = page.locator('.lab-ask').first()
      await ask.getByRole('button', { name: /95% chance that the true mean/ }).click()
      check(/Not quite/.test(await ask.innerText()), 'a wrong answer is explained at once')
      await ask.getByRole('button', { name: /very often/ }).click()
      check(/Right\./.test(await ask.innerText()), 'and can be corrected')
      await go('/progress')
      check(/1 question is waiting/.test(await page.innerText('.g-in')), 'the question waits in the review')
      await page.reload()
      await go('/review')
      check(/What does the 95% mean/.test(await page.innerText('.g-in')), 'also after a reload')
      await page.getByRole('button', { name: /very often/ }).click()
      check(/Right\./.test(await page.innerText('.g-in')), 'and the second time the answer is right')
    })
    await task('A doctor reads a prediction interval that crosses zero', async () => {
      await go('/neptune')
      await page.locator('.list a', { hasText: 'Build a meta-analysis' }).click()
      await page.locator('.lab-steps a', { hasText: 'The next hospital' }).click()
      await page.waitForSelector('.lab-guide h2:has-text("The next hospital")')
      const [, , low, high] = nums(await says())
      check(low < 0 && high > 0, `average clearly below 0, next hospital from ${low} to ${high}`)
      await page.getByRole('button', { name: 'It works on average, but in some places it may not work' }).click()
      check(await page.locator('.lab-ask[data-right]').count() === 1, 'the careful reading is the right one')
      await slide(/Real difference between hospitals/, 0)
      check(!/may not help/.test(await says()), 'without differences between hospitals the warning goes away')
    })
    await task('A reviewer looks for the reason of heterogeneity', async () => {
      await go('/lab/neptune-meta/influence', '.lab-forest svg')
      const before = await page.locator('.lab-table').innerText()
      check(/82%/.test(before), 'I² is 82% with all trials')
      await page.locator('.lab-study', { hasText: 'Trial 6' }).first().click()
      check(/Trial 6/.test(await says()) && /0%/.test(await says()), 'without trial 6 it is 0%')
      await go('/lab/neptune-meta/build', '.lab-field')
      await page.locator('.lab-field').first().fill('999')
      const odd = await page.innerText('.lab-bench')
      check(/can’t be more events than people/.test(odd) && /The pooled risk ratio is/.test(odd) && !/NaN/.test(odd), 'more events than people: the lab says so, and goes on with the other trials')
      await go('/paths/review/1', '.path-page')
      for (let i = 1; i <= 7; i++) {
        await page.waitForSelector(`.path-page nav a[aria-current]:has-text("${i}. ")`)
        await landed()
        for (const ask of await page.locator('article .lab-ask').all()) for (let k = 0; k < 3 && !(await ask.getAttribute('data-right')); k++) await ask.locator('button:not([disabled])').first().click()
        if (i < 7) await page.getByRole('link', { name: /^Next step/ }).click()
      }
      await go('/progress')
      check(/Systematic review and meta-analysis\s+Pathway\s+7\/7/.test(await page.innerText('.g-in')), 'the whole pathway can be finished, and the progress says so')
    })
    await task('A data scientist compares sorting, calibration and use', async () => {
      await go('/lab/callisto-model/useful', '.lab-says')
      const good = nums(await tile('Net benefit of the model'))[0], auc = (await page.innerText('.lab-bench')).match(/AUC: (0\.\d+)/)[1]
      await pick('Risks too high')
      check(nums(await tile('Net benefit of the model'))[0] < good && (await page.innerText('.lab-bench')).includes(`AUC: ${auc}`), 'the same AUC, but less use')
      await go('/lab/callisto-model/calibration', '.lab-tiles')
      check(nums(await tile('AUC'))[0] > 0.7 && nums(await tile('Said on average'))[0] > 40, 'sorts well, and still says far too much')
    })
    await task('Somebody works without a mouse', async () => {
      await go('/lab/ganymede-network/league', '.lab-map')
      const line = page.getByRole('button', { name: /Drug B and Drug C/ })
      await line.focus(); await page.keyboard.press('Enter')
      const s = page.getByRole('slider').first(), was = await s.inputValue()
      await s.focus(); await page.keyboard.press('ArrowRight')
      check(+(await s.inputValue()) === +was + 1 && /Drug B against Drug C/.test(await page.locator('.lab-slider').first().innerText()), 'choose a line and add a trial with the keyboard')
      const names = await page.evaluate(() => [...document.querySelectorAll('.g-scroll :is(input, button, a, [role=button], [role=img])')].filter((e) => !(e.getAttribute('aria-label') || e.textContent.trim() || e.closest('label') || e.labels?.length)).map((e) => e.outerHTML.slice(0, 90)))
      check(!names.length, `everything has a name for a screen reader ${names.join(' ')}`)
      await page.locator('.lab-steps a').first().focus(); await page.keyboard.press('Tab')
      check(await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle !== 'none' || getComputedStyle(document.activeElement).boxShadow !== 'none'), 'you see where you are')
    })
    await task('The camera flies through the five parts', async () => {
      await go('', '.planet')
      const names = await page.$$eval('.parts button b', (b) => b.map((x) => x.textContent))
      check(names.join(' ') === 'Genesis Exodus Leviticus Numbers Deuteronomy', 'five parts with the names of the five books')
      for (const [name, planet] of [['Numbers', 'jupiter'], ['Exodus', 'titan'], ['Deuteronomy', 'io'], ['Genesis', 'earth']]) {
        await page.getByRole('button', { name: new RegExp(`^${name}`) }).click()
        await page.waitForFunction(([n, p]) => { const r = document.querySelector(`.planet[href$=${p}]`).getBoundingClientRect(); return document.querySelector('.g-sky header p').textContent.startsWith(n) && r.right > 0 && r.left < innerWidth }, [name, planet])
      }
      const shown = (n) => page.waitForFunction((n) => document.querySelector('.g-sky header p').textContent.startsWith(n), n)
      await page.getByRole('button', { name: 'On: Exodus' }).click(); await shown('Exodus')
      await page.keyboard.press('ArrowRight'); await shown('Leviticus')
      await page.keyboard.press('ArrowLeft'); await shown('Exodus')
      await page.getByRole('button', { name: 'Back: Genesis' }).click(); await shown('Genesis')
      check(true, 'the arrows on the screen and on the keyboard go one part back or on')
      await page.getByRole('button', { name: 'All', exact: true }).click()
      await page.waitForFunction(() => /16 planets/.test(document.querySelector('.g-sky header p').textContent))
      await page.locator('.planet[href$=mars]').click()
      await page.waitForSelector('.world h2:has-text("Describing data")')
      await page.goBack()
      await page.waitForSelector('.g-sky .planet')
      await landed()
      check(await page.evaluate(() => document.querySelectorAll('.g-sky').length === 1 && document.querySelector('.g-sky header p').textContent.startsWith('16 planets') && !document.querySelector('.g-now').getAnimations().length), 'after the flight only one page is left, at the place where you were')
      await page.goto(`${base}/#/lessons/forest`); await page.reload(); await page.waitForSelector('.g-sky .planet')
      check(await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Learn' }).count() === 1, 'an old link to a lesson leads to Learn')
      const still = await learner(undefined, { reducedMotion: 'reduce' })
      await go('', '.planet')
      await page.waitForTimeout(400)
      check(await page.locator('.globe[data-on]').count() === 0, 'nothing turns for people who asked their computer for less motion')
      await page.locator('.planet[href$=mars]').click()
      await page.waitForSelector('.world h2:has-text("Describing data")')
      await still.close()
    })
    await task('Progress from the last version is still there', async () => {
      await learner()
      await page.addInitScript(() => { if (location.protocol === 'about:') return; localStorage.setItem('galaxy-done', 'mars/1 mars/2'); localStorage.setItem('galaxy-last', 'mars/3') })
      await go('/progress')
      check(/Mars\s+Describing data\s+2\/8/.test(await page.innerText('.g-in')) && /Mars, lesson 3/.test(await page.innerText('.g-in')), 'two lessons are done, and the third one is next')
    })
    await task('On a phone, every page and all experiments', async () => {
      await learner({ width: 390, height: 844 }, { hasTouch: true, isMobile: true })
      await go('/labs', '.g-tiles')
      const labs = await page.$$eval('.g-tiles a', (a) => a.map((x) => x.getAttribute('href').split('/galaxy')[1]))
      const all = ['/labs', '/paths', '/progress', '/review', '/search', '/paths/ai/3']
      for (const l of labs) { await go(l, '.lab-says, .lab-abstract, .lab-made'); all.push(...await page.$$eval('.lab-steps a', (a) => a.map((x) => x.getAttribute('href').split('/galaxy')[1]))) }
      const bad = []
      for (const h of all) {
        if (/\/lab\//.test(h)) { await page.goto(`${base}/#/galaxy${h}`); await page.waitForSelector(`.lab-steps a[aria-current][href$="${h}"]`); await page.waitForSelector('.lab-made') } else await go(h, '.g-in')
        await page.waitForTimeout(60)
        const w = await page.evaluate(() => { const s = document.querySelector('.g-scroll'); return s.scrollWidth - s.clientWidth })
        if (w > 1 || /NaN|undefined|Infinity/.test(await page.innerText('.g-in'))) bad.push(`${h} ${w}`)
      }
      check(!bad.length && all.length === 56, `${all.length} pages fit on the screen ${bad.join(', ')}`)
    })
    check(!errors.length, `no errors in the browser ${errors.join(' | ')}`)
  } catch (e) {
    await page?.screenshot({ path: 'smoke-failed.png' }).catch(() => {})
    console.error(errors.join('\n'))
    throw e
  } finally {
    await browser.close()
  }
})().catch((e) => { console.error(e); process.exit(1) })
