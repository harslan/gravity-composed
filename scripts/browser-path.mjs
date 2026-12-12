import { existsSync, readdirSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'

// Prefer a caller-provided browser or Playwright's own revision. On macOS an
// existing compatible installation may live alongside the requested version.
export function browserPath(browser) {
  const name = browser.name()
  const override = process.env[name.toUpperCase() + '_PATH']
  if (override) return override
  const installed = browser.executablePath()
  if (existsSync(installed) || process.platform !== 'darwin') return undefined
  let revision = dirname(installed)
  while (!basename(revision).startsWith(name + '-')) {
    if (dirname(revision) === revision) return undefined
    revision = dirname(revision)
  }
  const cache = dirname(revision)
  if (!existsSync(cache)) return undefined
  const chromium = name === 'chromium'
  const prefix = chromium ? 'chromium_headless_shell-' : name + '-'
  const binary = chromium
    ? join('chrome-headless-shell-mac-' + process.arch, 'chrome-headless-shell')
    : basename(installed)
  return readdirSync(cache)
    .filter(folder => folder.startsWith(prefix))
    .sort((a, b) => b.localeCompare(a, 'en', { numeric: true }))
    .map(folder => join(cache, folder, binary))
    .find(existsSync)
}
