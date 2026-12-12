// Resolve the built page like a browser at a project URL, without a server
// fallback for missing files. Check casing even on case-insensitive disks.
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'

const root = new URL('../dist/', import.meta.url)
const page = new URL('https://pages.invalid/gravity-composed/')
const files = new Set(readdirSync(root, { recursive: true }).map(f => f.replaceAll('\\', '/')))
const seen = new Set()
const read = file => readFileSync(new URL(file, root), 'utf8')

function asset(ref, from) {
  if (ref.startsWith('data:') || ref.startsWith('#')) return
  const url = new URL(ref, from)
  assert.ok(url.href.startsWith(page.href), 'Asset outside the Pages base: ' + ref)
  const file = decodeURIComponent(url.pathname.slice(page.pathname.length))
  assert.ok(files.has(file), 'Missing Pages asset: ' + file)
  if (seen.has(file)) return
  seen.add(file)
  if (file.endsWith('.css')) {
    for (const [, child] of read(file).matchAll(/url\(\s*["']?([^"')\s]+)["']?\s*\)/g)) {
      asset(child, url)
    }
  }
}

for (const [, ref] of read('index.html').matchAll(/\b(?:src|href)=["']([^"']+)["']/g)) {
  asset(ref, page)
}
for (const suffix of ['.js', '.css', '.woff2', '.svg']) {
  assert.ok([...seen].some(name => name.endsWith(suffix)), 'Missing reference to ' + suffix)
}
console.log('Validated ' + seen.size + ' assets under ' + page.pathname)
