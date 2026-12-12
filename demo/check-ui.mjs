// Offline film pickup. Use the app's actual machine, integrator, camera, WebGL
// scene and CSS. The interactive experience and the original master stay intact.
import assert from 'node:assert/strict'
import { readFileSync, readdirSync, mkdirSync, writeFileSync } from 'node:fs'
import { browserPath } from '../scripts/browser-path.mjs'
import { basename, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build } from 'esbuild'
import { chromium } from 'playwright'

const root = fileURLToPath(new URL('../', import.meta.url))
const scratch = resolve(process.argv[2] || 'work')
const assets = join(root, 'dist/assets')
const tail = join(scratch, 'tail')
mkdirSync(tail, { recursive: true })
const html = readFileSync(join(root, 'dist/index.html'), 'utf8')
  .replace(/<script [^>]*><\/script>|<link [^>]*>/g, '')
const css = readFileSync(join(assets, readdirSync(assets).find(f => f.endsWith('.css'))), 'utf8')
  .replace(/url\(["']?(?:\.\/)?([^"')]+\.woff2)["']?\)/g,
    (_, file) => 'url(data:font/woff2;base64,' + readFileSync(join(assets, basename(file))).toString('base64') + ')')
const bundle = await build({
  entryPoints: [join(root, 'demo/shot.ts')], bundle: true, write: false,
  target: 'es2022', format: 'iife', globalName: 'shot',
})
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM || browserPath(chromium),
  args: ['--ignore-gpu-blocklist', '--force-color-profile=srgb', '--enable-unsafe-swiftshader',
    ...(process.platform === 'darwin' ? ['--use-angle=metal'] : [])],
})
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 })
  const errors = []
  page.on('pageerror', err => errors.push(String(err)))
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()) })
  await page.route('**/*', route => route.abort())
  await page.setContent(html)
  await page.addStyleTag({ content: css })
  await page.addScriptTag({ content: bundle.outputFiles[0].text })
  await page.evaluate(() => document.fonts.ready.then(() => window.shot.setup()))
  const frames = []
  const { start, end } = await page.evaluate(() => window.shot.range)
  for (let n = start; n < end; n++) {
    const frame = await page.evaluate(n => window.shot.draw(n), n)
    frames.push(frame)
    await page.screenshot({ path: join(tail, n + '.png') })
  }
  const measured = await page.evaluate(() => window.shot.audit())
  assert.deepEqual(errors, [])
  const truth = JSON.parse(readFileSync(join(root, 'solution.json'), 'utf8')).events
  assert.equal(measured.hits.length, truth.length)
  for (const [i, hit] of measured.hits.entries()) {
    const event = truth[i]
    assert.equal(hit.bar, event.bar_id ?? 0)
    assert.equal(hit.feature, event.feature)
    assert.ok(Math.abs(hit.t - event.time_s) < 1e-9)
    assert.ok(hit.p.every((x, j) => Math.abs(x - event.marble_center[j]) < 1e-9))
  }
  const hold = frames.filter(f => f.rest && !f.title)
  assert.equal(hold.length, 30)
  assert.ok(hold.every(f => !f.opacity && f.count === 25))
  assert.ok(frames.at(-1).title === 1)
  writeFileSync(join(scratch, 'shot.json'), JSON.stringify({ ...measured, frames }, null, 2))
  console.log({ ...measured.stats, contacts: measured.hits.length, hold: hold.length, errors })
} finally {
  await browser.close()
}
