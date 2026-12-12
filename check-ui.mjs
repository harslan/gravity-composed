// End-to-end check of the unmodified production build. The instruments below
// live entirely in Playwright. The shipped page exposes no test or replay API.
import assert from 'node:assert/strict'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { createServer } from 'node:http'
import { browserPath } from './scripts/browser-path.mjs'
import { join, extname } from 'node:path'
import { chromium } from 'playwright'
import { tsImport } from 'tsx/esm/api'

const read = (file) => JSON.parse(readFileSync(file, 'utf8'))
const solution = read('solution.json')
const history = read('learning_log.json')
const { CameraRig, v3 } = await tsImport('./src/gallery/camera.ts', import.meta.url)
const { BASE } = await tsImport('./src/physics/model.ts', import.meta.url)
const { verify } = await tsImport('./src/physics/audit.ts', import.meta.url)
globalThis.matchMedia = () => ({ matches: false })
const subpath = '/gravity-composed/'
const mime = {
  '.js': 'text/javascript',
  '.html': 'text/html',
  '.css': 'text/css',
  '.woff2': 'font/woff2',
  '.svg': 'image/svg+xml',
}
assert.ok(existsSync('dist/index.html'), 'Run npm run build before testing the browser')
const assets = readdirSync('dist', { recursive: true }).map((file) => file.replaceAll('\\', '/'))
for (const asset of assets.filter((f) => f.endsWith('.js'))) {
  const js = readFileSync(join('dist', asset), 'utf8')
  assert.doesNotMatch(
    js,
    /marble_center|velocity_before|velocity_after|rolling_distance_m|contact_point/,
    'A recorded event leaked into production'
  )
}
const server = createServer((req, res) => {
  const file = req.url === subpath ? 'index.html' : req.url.slice(subpath.length)
  const type = mime[extname(file)]
  if (!req.url.startsWith(subpath) || !assets.includes(file) || !type) return res.writeHead(404).end()
  res.writeHead(200, { 'Content-Type': type }).end(readFileSync(join('dist', file)))
})
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
const url = 'http://127.0.0.1:' + server.address().port + subpath

function listen() {
  const record = (window.record = { tones: [], peaks: [], states: [], repairs: [], transients: 0 })
  const start = OscillatorNode.prototype.start
  OscillatorNode.prototype.start = function (when) {
    record.tones.push({ hz: this.frequency.value, at: when, lead: when - this.context.currentTime })
    return start.call(this, when)
  }
  const noise = AudioBufferSourceNode.prototype.start
  AudioBufferSourceNode.prototype.start = function (...args) {
    record.transients++
    return noise.apply(this, args)
  }
  const connect = AudioNode.prototype.connect
  AudioNode.prototype.connect = function (...args) {
    if (args[0] instanceof AudioDestinationNode) {
      const scope = this.context.createAnalyser()
      connect.call(this, scope)
      const samples = new Float32Array(scope.fftSize)
      setInterval(() => {
        scope.getFloatTimeDomainData(samples)
        let peak = 0
        for (const x of samples) peak = Math.max(peak, Math.abs(x))
        record.peaks.push(peak)
      }, 33)
    }
    return connect.apply(this, args)
  }
  const post = Worker.prototype.postMessage
  Worker.prototype.postMessage = function (data, ...args) {
    const r = { request: structuredClone(data), paths: 0 }
    record.repairs.push(r)
    this.addEventListener('message', ({ data }) => {
      if (data.type === 'trace') r.paths++
      else r.result = data
    })
    return post.call(this, data, ...args)
  }
  window.addEventListener('DOMContentLoaded', () => {
    const id = (s) => document.getElementById(s)
    const snapshot = () =>
      record.states.push({
        time: performance.now(),
        mode: id('gallery').dataset.mode,
        attempt: +id('attempt').textContent,
        hit: +id('played').textContent,
        message: id('toast').textContent,
        ending: id('gallery').classList.contains('ending'),
      })
    const observer = new MutationObserver(snapshot)
    observer.observe(id('gallery'), { attributes: true })
    for (const key of ['attempt', 'played', 'toast']) observer.observe(id(key), { childList: true })
    snapshot()
  })
}

const width = 1120,
  height = 780
// Use the same projection as the public camera to drive real pointer events.
function project(frame, point, m = BASE, w = width, h = height) {
  const rig = new CameraRig()
  rig.resize(w, h)
  rig.update(m, frame, 0, true)
  const p = v3(point).project(rig.camera)
  return [((1 + p.x) * w) / 2, ((1 - p.y) * h) / 2]
}
function checkTones(tones, events, description) {
  const heard = tones.filter((t) => t.hz < 1000)
  assert.equal(heard.length, events.length, description + ' fundamental count')
  assert.equal(tones.length, 5 * heard.length, description + ' partial count')
  let worst = 0
  for (const [i, t] of heard.entries()) {
    const note = solution.score.notes[events[i].bar_id - 1]
    assert.ok(Math.abs(t.hz - note.frequency_hz) < 0.001, description + ' pitch ' + (i + 1))
    assert.ok(t.lead > 0, description + ' reached Web Audio late at ' + (i + 1))
    const offset = Math.abs(t.at - heard[0].at - (events[i].time_s - events[0].time_s))
    worst = Math.max(worst, offset * 1000)
    assert.ok(offset < 0.012, description + ' timing ' + (i + 1))
  }
  return worst
}
const notes = solution.events.slice(0, 25)
const errors = [],
  requests = [],
  warnings = []
let browser
try {
  const angle = process.env.TEST_ANGLE ?? (process.platform === 'darwin' ? 'metal' : 'swiftshader')
  browser = await chromium.launch({
    executablePath: browserPath(chromium),
    args: ['--enable-unsafe-swiftshader', '--use-angle=' + angle],
  })
  const page = await browser.newPage({ viewport: { width, height } })
  page.setDefaultTimeout(25000)
  page.on('pageerror', (err) => errors.push(err.message))
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(msg.text())
    if (msg.type() === 'warning') warnings.push(msg.text())
  })
  page.on('request', (r) => {
    if (!r.url().startsWith('blob:')) requests.push(r.url())
  })
  page.on('response', (r) => {
    if (!r.ok()) errors.push(r.status() + ' ' + r.url())
  })
  await page.addInitScript(listen)
  await page.goto(url)
  const click = (id) => page.locator('#' + id).click()
  const key = (k) => page.keyboard.press(k)
  const text = (id) => page.locator('#' + id).textContent()
  const waitMode = (m, timeout = 25000) =>
    page.waitForFunction((mode) => document.getElementById('gallery').dataset.mode === mode, m, {
      timeout,
      polling: 80,
    })
  const stats = () => page.evaluate(() => window.record)
  const countTones = () => page.evaluate(() => record.tones.length)
  const drag = async (from, to) => {
    await page.mouse.move(...from)
    await page.mouse.down()
    await page.mouse.move(...to, { steps: 8 })
    await page.mouse.up()
  }
  await waitMode('idle')
  await page.evaluate(() => document.fonts.ready)
  assert.equal(await page.locator('nav button').count(), 3)
  assert.equal(await text('attempt'), String(history.total_attempts))
  assert.equal(await countTones(), 0)
  await click('story')
  assert.equal(await page.locator('article').count(), 21)
  for (const phrase of ['2.78e-11 ms', '150/150', '±0.1 mm / ±0.01°'])
    assert.ok((await text('journal')).includes(phrase))
  await key('Escape')
  await page.waitForSelector('#journal', { state: 'hidden' })
  await click('mute')
  assert.equal(await page.locator('#mute').getAttribute('aria-pressed'), 'true')
  await click('mute')
  await click('overview')
  await drag([190, 200], [287, 240])
  await click('overview')
  assert.equal(await page.locator('#overview').getAttribute('aria-pressed'), 'false')
  assert.deepEqual(errors, [])
  assert.ok(requests.every((r) => r.startsWith(url)))
  const initialRequests = requests.length
  console.log('PASS  Pages subpath, idle silence, 21 journal entries, mute, overview and orbit')
  await click('demo')
  await waitMode('demo')
  await waitMode('rest', 40000)
  const demo = await stats()
  const near = history.milestones.find((m) => m.notes_hit === 24)
  const ending = demo.states.find((s) => s.ending)
  assert.ok(ending && ending.hit === 25)
  assert.ok(demo.states.at(-1).time - ending.time >= 1000)
  assert.ok(demo.states.some((s) => s.attempt === near.attempt && s.hit === 24))
  assert.equal(demo.tones.length, 30 * 5)
  checkTones(demo.tones.slice(0, 5), history.milestones[0].events, 'Wipeout')
  checkTones(demo.tones.slice(5, 25), near.events.slice(20, 24), 'Near miss')
  const error = checkTones(demo.tones.slice(25), notes, 'Final')
  assert.equal(demo.transients, 30)
  assert.ok(Math.max(...demo.peaks) > 0.025)
  assert.ok(Math.max(...demo.peaks.slice(-5)) < 0.0005)
  const duration = (demo.states.at(-1).time - demo.states.find((s) => s.mode === 'demo').time) / 1000
  console.log(
    'PASS  Demo ' + duration.toFixed(2) + ' s, 30 strikes, 150 partials, audible output and silent ending'
  )
  console.log('      Max final phrase Web Audio start interval error ' + error.toPrecision(3) + ' ms')
  await click('learn')
  await waitMode('learning')
  await waitMode('rest', 85000)
  const learned = await stats()
  const sequence = learned.states.filter((s) => s.mode === 'learning')
  const counts = history.milestones.map((m) =>
    Math.max(...sequence.filter((s) => s.attempt === m.attempt).map((s) => s.hit))
  )
  assert.deepEqual(
    counts,
    history.milestones.map((m) => m.notes_hit)
  )
  assert.ok(sequence.some((s) => s.message.startsWith('CUP') && s.message.includes('14.06')))
  const before = sequence.find((s) => s.attempt === 16 && s.hit === 24)
  const after = sequence.find((s) => s.time > before.time && s.attempt > 16)
  assert.ok(after.time - before.time > 1000)
  checkTones(learned.tones.slice(-125), notes, 'Learning finale')
  console.log('PASS  Eight live learning milestones — ' + counts.join(', '))

  async function fix(kind, k) {
    await waitMode('broken')
    await waitMode('miss')
    const n = Number(await text('played'))
    assert.ok(n < 25)
    const first = await countTones()
    await click('fix')
    await waitMode('solving')
    await waitMode('repair')
    if (kind === 'twist') {
      await page.waitForFunction(() => Number(document.getElementById('played').textContent) >= 3)
      await click('story')
      const held = await text('played')
      await page.waitForTimeout(800)
      assert.equal(await text('played'), held, 'The journal should pause the performance')
      await click('close')
    }
    await waitMode('rest')
    const r = await stats()
    const { request, result, paths } = r.repairs.at(-1)
    assert.equal(request.edit.kind, kind)
    assert.equal(request.edit.k, k)
    assert.equal(result.type, 'solved')
    assert.ok(paths >= 2)
    const { machine } = result
    assert.deepEqual(machine.bars[k - 1], request.broken.bars[k - 1])
    const original = request.machine.bars.slice(0, k - 1)
    if (kind === 'move') assert.notDeepEqual(machine.bars.slice(0, k - 1), original)
    else assert.deepEqual(machine.bars.slice(0, k - 1), original)
    const { run } = verify(machine)
    checkTones(
      r.tones.slice(first),
      run.hits.slice(0, 25).map((h) => ({ bar_id: h.bar, time_s: h.t })),
      kind
    )
    assert.equal(await text('played'), '25')
    console.log(
      'PASS  ' +
        kind +
        ' on bar ' +
        k +
        ' broke at ' +
        n +
        ', locked repair, ' +
        paths +
        ' solver paths, 25/25 to rest'
    )
    return machine
  }
  const select = async (k, m = BASE) => {
    await click('break')
    await waitMode('choosing')
    await page.waitForTimeout(1600)
    const point = project({ kind: 'overview' }, m.bars[k - 1].center, m)
    await page.mouse.click(...point)
    await waitMode('editing')
    assert.ok((await text('bar-name')).startsWith(String(k).padStart(2, '0')))
    await page.waitForTimeout(1100)
  }
  await select(11)
  const bar = BASE.bars[10],
    pivot = notes[10].contact_point
  const handle = (a) =>
    project(
      { kind: 'edit', bar, mode: 'twist' },
      pivot.map((x, i) => x + 0.197 * (bar.along[i] * Math.cos(a) - bar.normal[i] * Math.sin(a)))
    )
  await drag(handle(0), handle(0.14))
  const fixed = await fix('twist', 11)
  await select(14, fixed)
  await click('move')
  await page.waitForTimeout(850)
  await drag([width / 2, height / 2 - 32], [width / 2 + 48, height / 2 - 74])
  await fix('move', 14)
  await click('break')
  await key('ArrowRight')
  await key(']')
  await key('m')
  for (let i = 0; i < 38; i++) await key('ArrowUp')
  await key('Enter')
  await waitMode('broken')
  await click('fix')
  await waitMode('editing')
  assert.equal(await text('toast'), 'UNREACHABLE UNDER GRAVITY — NUDGE CLOSER')
  assert.ok((await text('bar-name')).startsWith('02'))
  await key('Escape')
  await waitMode('idle')
  console.log('PASS  Unreachable MOVE retains its editor, Escape restores a playable layout')
  await page.setViewportSize({ width: 390, height: 844 })
  await click('learn')
  await key('Escape')
  await waitMode('idle')
  await click('break')
  await waitMode('choosing')
  await page.waitForTimeout(1800)
  for (const b of BASE.bars) {
    const [x, y] = project({ kind: 'overview' }, b.center, BASE, 390, 844)
    await page.mouse.move(x, y)
    // Wait for the actual pointer event, including on a busy headless renderer.
    const id = String(b.id).padStart(2, '0')
    await page.locator('#tag').filter({ hasText: new RegExp('^' + id + ' · ') })
      .waitFor({ state: 'visible', timeout: 2500 })
  }
  assert.deepEqual(requests.slice(initialRequests), [], 'Playback or repairs made network requests')
  assert.deepEqual(errors, [])
  console.log('PASS  25 mobile targets, zero runtime requests, zero console or page errors')
  if (warnings.length) console.log('Driver or browser warnings', [...new Set(warnings)])
} finally {
  await browser?.close()
  server.close()
}
