import { AudioEngine } from '../src/audio'
import { ease, v3 } from '../src/gallery/camera'
import { Gallery } from '../src/gallery/gallery'
import { $, finalAttempt, counter } from '../src/interface'
import { LiveDrop } from '../src/performance'
import { inspectRun } from '../src/physics/audit'
import { BASE, LEAD, COUNT } from '../src/physics/model'

// 30 fps master. The first G of the complete take was at Web Audio time
// 12.983933333327375, relative to recording start 4.981333333333334.
const release = 12.983933333327375 - 4.981333333333334 - LEAD
const fps = 30
const holdSeconds = 1
export const range = { start: 624, end: 704 + fps * holdSeconds }
const live = new LiveDrop(BASE, new AudioEngine(), 0)
const hud = $.root.querySelector<HTMLElement>('.counter')!
let view: Gallery
let travel: number
let previous = 0

export function setup() {
  $.root.dataset.mode = 'demo'
  $.root.classList.add('capture')
  counter(finalAttempt, 0)
  const title = $.root.querySelector('h1')!.getBoundingClientRect()
  travel = ($.root.clientHeight - title.height) / 2 - title.top
  view = new Gallery($.canvas)
  // Run from release. Update the rig at 60 Hz and warm the renderer once
  // the final bars come into view. Physics keeps its own integration step.
  for (let i = 0; i < range.start * 2; ++i) {
    const t = i / (fps * 2) - release
    if (t < 0) continue
    live.present(view, t, false)
    if (t < 12.4) view.rig.update(BASE, view.frame, t - previous, !previous)
    else view.render(t - previous)
    previous = t
  }
}

export function draw(n: number) {
  const t = n / fps - release
  const dt = t - previous
  if (dt > 0.02) {
    live.present(view, Math.min(t - dt / 2, live.end), false)
    view.render(dt / 2)
  }
  const count = live.present(view, Math.min(t, live.end), false)
  counter(finalAttempt, count)
  const last = live.run.hits[COUNT - 1]
  const opacity = last ? 1 - ease((t - last.t - 0.25) / 0.30) : 1
  hud.style.opacity = String(opacity)
  const rest = t >= live.end
  if (rest) view.trailPoints = []
  const title = ease((t - live.end - holdSeconds) / 0.44)
  if (title > 0) {
    $.root.classList.add('ending')
    $.root.style.setProperty('--title-y', travel * title + 'px')
    $.root.style.setProperty('--fade', String(title))
  }
  view.render(dt > 0.02 ? dt / 2 : dt)
  previous = t
  const p = v3(view.ballPosition).project(view.camera)
  return { n, t, count, opacity, title, rest, x: (1 + p.x) * 640, y: (1 - p.y) * 360 }
}

export function audit() {
  return { release, fps, stats: inspectRun(BASE, live.run), hits: live.run.hits, cup: live.run.caught }
}
