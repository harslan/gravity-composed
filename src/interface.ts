import journal from '../engineering_journal.json'
import log from '../learning_log.json'
import { BASE, geometry } from './physics/model'

export const milestones = log.milestones.map((row) => ({ attempt: row.attempt, machine: geometry(row) }))
export const attemptIds = log.attempts.map((a) => a.attempt)
export const finalAttempt = log.total_attempts
// The closing performance always takes the authoritative solution geometry.
milestones[milestones.length - 1] = { attempt: finalAttempt, machine: BASE }

export const byId = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T
const journalPane = byId<HTMLDialogElement>('journal')
export const $ = {
  root: byId('gallery'),
  canvas: byId<HTMLCanvasElement>('sculpture'),
  learn: byId('learn'),
  break: byId('break'),
  fix: byId('fix'),
  overview: byId('overview'),
  mute: byId('mute'),
  demo: byId('demo'),
  story: byId('story'),
  close: byId('close'),
  journal: journalPane,
  counter: byId('attempt'),
  played: byId('played'),
  toast: byId('toast'),
  tag: byId('tag'),
  release: byId('release-hint'),
  tools: byId('edit-tools'),
  bar: byId('bar-name'),
  hint: byId('edit-hint'),
  twist: byId('twist'),
  move: byId('move'),
  prev: byId('prev'),
  next: byId('next'),
  deselect: byId('deselect'),
}
export function pressed(node: HTMLElement, value: boolean) {
  node.setAttribute('aria-pressed', String(value))
}
export function label(node: HTMLElement, text: string) {
  if (node.textContent !== text) node.textContent = text
}
export function counter(attempt: number, hits: number) {
  label($.counter, String(attempt))
  label($.played, String(hits))
}
export function toast(text = '', problem = false) {
  label($.toast, text)
  $.toast.classList.toggle('problem', problem)
  $.toast.hidden = !text
}

function element<K extends keyof HTMLElementTagNameMap>(tag: K, text: string, style = '') {
  const e = document.createElement(tag)
  e.textContent = text
  if (style) e.className = style
  return e
}

export function setUpStory(open: () => void, close: () => void) {
  const body = byId('journal-body')
  const { nominal, stress_tests, unrepaired_tolerances } = journal.final_measurements
  const [small, large] = unrepaired_tolerances
  const { ALL: edits } = stress_tests
  const text = element(
    'p',
    'One steel marble falls from rest. Every note starts at a collision with a brass bar.',
    'intro'
  )
  const stats = element('dl', '', 'evidence')
  for (const [title, value] of [
    ['Impact timing RMSE', nominal.timing_rmse_ms.toExponential(2) + ' ms'],
    ['Verified repairs', edits.passed + '/' + edits.audited],
    ['Vertical drop', nominal.drop_height_m.toFixed(3) + ' m'],
  ])
    stats.append(element('dt', title), element('dd', value))
  const allowance = (v: typeof small) =>
    '±' + v.max_position_error_per_axis_mm + ' mm / ±' + v.max_tilt_per_axis_deg + '°'
  const note = element(
    'p',
    'These are simulation results. With mounting errors of ' +
      allowance(small) +
      ', ' +
      small.passed +
      '/' +
      small.total +
      ' trials succeeded without repairs. At ' +
      allowance(large) +
      ', only ' +
      large.passed +
      '/' +
      large.total +
      ' succeeded.',
    'tolerance'
  )
  const heading = element('h3', 'Engineering journal', 'journal-index')
  heading.append(element('span', journal.entries.length + ' entries'))
  body.append(text, stats, note, heading)
  for (const [i, entry] of journal.entries.entries()) {
    const item = element('article', '')
    const when = element('time', entry.timestamp.slice(11, 19) + ' UTC')
    when.dateTime = entry.timestamp
    const line = element('div', String(i + 1).padStart(2, '0'), 'entry-line')
    line.append(when)
    item.append(line, element('h3', entry.stage), element('p', entry.entry))
    body.append(item)
  }
  $.story.onclick = () => {
    open()
    journalPane.showModal()
    journalPane.scrollTop = 0
    requestAnimationFrame(() => journalPane.classList.add('visible'))
  }
  const dismiss = () => {
    if (!journalPane.classList.contains('visible')) return
    journalPane.classList.remove('visible')
    setTimeout(() => journalPane.close(), 220)
  }
  $.close.onclick = dismiss
  journalPane.addEventListener('cancel', (e) => {
    e.preventDefault()
    dismiss()
  })
  journalPane.addEventListener('click', (e) => {
    if (e.target === journalPane && e.clientX < journalPane.getBoundingClientRect().left) dismiss()
  })
  journalPane.addEventListener('close', close)
}
