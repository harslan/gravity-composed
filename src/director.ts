import Solver from './physics/solver.worker?worker&inline'
import { BASE, GRID, LEAD, COUNT, type Machine } from './physics/model'
import { type Edit, withBar } from './physics/repair'
import { type SolveMessage, type SolveRequest } from './physics/solver.worker'
import { type Gallery } from './gallery/gallery'
import { Guide } from './gallery/guide'
import { type Framing, ease } from './gallery/camera'
import { AudioEngine } from './audio'
import { Clock, LiveDrop } from './performance'
import {
  $,
  attemptIds,
  counter,
  finalAttempt,
  label,
  milestones,
  pressed,
  setUpStory,
  toast,
} from './interface'

type Mode =
  | 'idle'
  | 'direct'
  | 'learning'
  | 'demo'
  | 'choosing'
  | 'editing'
  | 'broken'
  | 'solving'
  | 'repair'
  | 'rest'
  | 'miss'
interface Pending {
  base: Machine
  broken: Machine
  edit: Edit
}
interface Transition {
  until: number
  run: () => void
}

// Editorial cuts are seconds into otherwise continuous, real-time simulations.
// They change what the viewer sees, never the marble's state or velocity.
const cutIn = [0, 0, 0, 3.16, 8.68, 12.2, 12.92, 0]
const nearIndex = milestones.findIndex((m) => m.attempt === 16)

export class Director {
  readonly audio = new AudioEngine()
  readonly clock = new Clock()
  readonly guide: Guide
  readonly view: Gallery
  mode: Mode = 'idle'
  overview = false
  good = BASE
  goodId = finalAttempt
  private sessionId = finalAttempt
  private live?: LiveDrop
  private currentAttempt = finalAttempt
  private change?: Transition
  private shown = 0
  private lastFollow: Framing = { kind: 'home' }
  private learned = 0
  private transitionId = 0
  private demoStart = 0
  private titleTravel = 0
  private cue = 0
  private edited?: Pending
  private worker?: Worker
  private solvingSince = 0
  private solved?: Machine
  private problem = ''
  private stopped = false
  private toastTime = 0
  private snap = false
  onClearEditor = () => {}
  onRestoreEditor = (_bad: Pending) => {}

  constructor(view: Gallery) {
    this.view = view
    this.guide = new Guide(view.scene)
    this.guide.measure(BASE)
    this.guide.show(true)
    this.setMode('idle')
    counter(finalAttempt, 0)
    $.overview.onclick = () => this.setOverview(!this.overview)
    $.learn.onclick = () => this.learn()
    $.demo.onclick = () => this.demo()
    $.break.onclick = () => this.choose()
    $.fix.onclick = () => this.fix()
    $.mute.onclick = () => this.mute()
    setUpStory(
      () => this.suspend(),
      () => this.resume()
    )
    window.addEventListener('visibilitychange', () => {
      if (document.hidden) this.suspend()
      else this.resume()
    })
    // A rendering stall should not pull the next impact off the audio clock.
    // This timer advances dynamics only. It cannot select a bar or a pitch.
    window.setInterval(() => {
      if (this.clock.paused) return
      const now = this.clock.now
      if (this.mode === 'demo') this.demoTimeline(now)
      this.live?.pump(now)
    }, 16)
  }

  get selecting() {
    return this.mode === 'choosing' || this.mode === 'editing'
  }
  get playing() {
    return !!this.live
  }
  private suspend() {
    this.clock.pause()
    this.audio.pause()
  }
  private resume() {
    if (document.hidden || $.journal.open) return
    this.clock.resume()
    this.audio.resume()
  }
  private setMode(mode: Mode) {
    this.mode = mode
    $.root.dataset.mode = mode
    $.root.classList.toggle('capture', mode === 'demo')
    $.root.classList.remove('ending')
    $.root.style.removeProperty('--title-y')
    $.root.style.removeProperty('--fade')
    $.fix.setAttribute('aria-disabled', String(!this.edited || mode === 'solving'))
    pressed($.break, this.selecting)
    pressed($.demo, mode === 'demo')
    pressed($.learn, mode === 'learning')
    $.tag.hidden = $.release.hidden = true
    $.canvas.style.cursor = ''
  }

  private reset(keepEdit = false) {
    this.audio.silence()
    this.live = undefined
    this.change = undefined
    this.view.ghosts.clear()
    this.worker?.terminate()
    this.worker = undefined
    this.onClearEditor()
    if (!keepEdit) this.edited = undefined
    this.guide.hide()
    this.view.selected = this.view.hover = 0
    this.view.ballVisible = true
    this.view.trailPoints = []
    this.stopped = false
    this.problem = ''
    this.toastTime = 0
    this.solved = undefined
    toast()
  }

  notice(text: string, duration = 1.9, problem = false) {
    toast(text, problem)
    this.toastTime = this.clock.now + duration
  }

  setOverview(on: boolean, reset = true) {
    if (this.mode === 'demo') return
    if (this.mode === 'editing' && on) {
      this.selectAll()
      return
    }
    this.overview = on
    if (reset) this.view.rig.reset()
    pressed($.overview, on)
    const text = on ? 'FOLLOW CAM' : 'OVERVIEW'
    label($.overview.querySelector('span')!, text)
    $.overview.setAttribute('aria-label', on ? 'Follow cam' : 'Overview')
    if (!this.playing) this.view.frame = on ? { kind: 'overview' } : this.lastFollow
  }

  mute() {
    const muted = this.audio.toggle()
    pressed($.mute, muted)
    $.mute.setAttribute('aria-label', muted ? 'Unmute' : 'Mute')
    if (this.audio.unavailable) this.notice('AUDIO UNAVAILABLE IN THIS BROWSER')
  }

  home(snap = false) {
    this.reset()
    this.setMode('idle')
    this.view.setMachine(this.good)
    this.guide.measure(this.good)
    this.guide.show(true)
    this.lastFollow = { kind: 'home' }
    this.setOverview(false)
    this.snap = snap
    counter(this.goodId, 0)
  }

  private begin(m: Machine, id: number, start: number, offset = 0, snap = false) {
    this.view.setMachine(m)
    this.guide.hide()
    this.currentAttempt = id
    this.live = new LiveDrop(m, this.audio, start, offset)
    this.stopped = false
    this.snap = snap
    this.shown = 0
    toast()
    this.present(this.clock.now)
    counter(id, this.shown)
  }

  drop() {
    if (this.mode === 'demo') {
      this.home()
      return
    }
    this.audio.unlock()
    const pending = this.edited
    const machine = pending?.broken ?? this.good
    this.reset(!!pending)
    this.setMode(pending ? 'broken' : 'direct')
    this.view.rig.reset()
    this.begin(machine, pending ? ++this.sessionId : this.goodId, this.clock.now, 0, true)
  }

  learn() {
    this.audio.unlock()
    const wasLearning = this.mode === 'learning'
    this.reset()
    this.good = BASE
    this.goodId = finalAttempt
    this.setMode('learning')
    this.setOverview(false)
    this.learningShot(wasLearning ? milestones.length - 1 : 0)
  }

  private learningShot(index: number) {
    this.learned = index
    const current = milestones[index]
    this.begin(current.machine, current.attempt, this.clock.now, cutIn[index], true)
  }

  private finishLearning(now: number) {
    const last = this.learned === milestones.length - 1
    if (last) {
      this.rest()
      return
    }
    const index = this.learned + 1
    const next = milestones[index]
    const run = this.live!.run
    const pause = this.learned === nearIndex ? 1.18 : run.caught ? 0.91 : 0.37
    if (run.caught) {
      const delta = (run.hits.at(-1)!.t - LEAD - GRID[COUNT]) * 1000
      toast('CUP  ' + (delta > 0 ? '+' : '−') + Math.abs(delta).toFixed(2) + ' ms', Math.abs(delta) > 12)
    }
    this.live = undefined
    this.change = {
      until: now + pause,
      run: () => {
        this.audio.silence()
        toast()
        const duration = index === milestones.length - 1 ? 1.62 : 0.65
        this.transitionId = next.attempt
        this.view.setMachine(next.machine, duration, true)
        this.view.ballVisible = false
        this.view.frame = { kind: 'overview' }
        this.change = { until: this.clock.now + duration, run: () => this.learningShot(index) }
      },
    }
  }

  demo() {
    if (this.mode === 'demo') {
      this.home()
      return
    }
    this.audio.unlock()
    this.reset()
    this.good = BASE
    this.goodId = finalAttempt
    this.setMode('idle')
    this.setOverview(false)
    this.setMode('demo')
    this.demoStart = this.clock.now
    this.cue = 0
    const first = milestones[0]
    this.begin(first.machine, first.attempt, this.demoStart, 0, true)
  }

  private demoTimeline(now: number) {
    const elapsed = now - this.demoStart
    const near = milestones[nearIndex]
    if (this.cue === 0 && elapsed >= 2.14) {
      this.cue = 1
      this.live = undefined
      this.audio.silence()
      this.view.ballVisible = false
      this.view.setMachine(near.machine, 0.72, true)
      this.view.frame = { kind: 'overview' }
    }
    if (this.cue === 1 && elapsed >= 3) {
      this.cue = 2
      this.begin(near.machine, near.attempt, this.demoStart + 3, 11.04, true)
    }
    if (this.cue === 2 && elapsed >= 6) {
      this.cue = 3
      this.live = undefined
      this.audio.silence()
      this.view.ballVisible = false
      this.view.setMachine(BASE, 1.53, true)
      this.view.frame = { kind: 'overview' }
    }
    if (this.cue === 3) {
      this.climb(near.attempt, finalAttempt, (elapsed - 6) / 1.64)
      if (elapsed >= 7.03) this.view.frame = { kind: 'home' }
      // The first strike follows 320 ms of gravity, so start the release
      // before 8 s. The entire 25-bar run is then left uninterrupted.
      if (elapsed >= 8 - LEAD) {
        this.cue = 4
        this.begin(BASE, finalAttempt, this.demoStart + 8 - LEAD, 0, true)
      }
    }
    if (this.cue === 4 && this.live && now >= this.live.end && this.live.run.caught) {
      this.cue = 5
      this.audio.silence()
      const title = $.root.querySelector('h1')!.getBoundingClientRect()
      this.titleTravel = ($.root.clientHeight - title.height) / 2 - title.top
      $.root.classList.add('ending')
    }
    if (this.cue === 5 && this.live) {
      // The closing card shares the drop clock, including tab suspension.
      const age = now - this.live.end
      const strength = ease(age / 0.44)
      $.root.style.setProperty('--title-y', this.titleTravel * strength + 'px')
      $.root.style.setProperty('--fade', String(strength))
      if (age >= 1.46) this.rest()
    }
  }

  private climb(a: number, b: number, u: number) {
    const id = attemptIds[Math.round(a - 1 + ease(u) * (b - a))]
    counter(id, 0)
  }

  private present(now: number) {
    if (!this.live) return
    const hits = this.live.present(this.view, now, this.overview)
    if (!this.overview) this.lastFollow = this.view.frame
    if (hits !== this.shown) {
      this.shown = hits
      counter(this.currentAttempt, hits)
    }
  }
  private rest() {
    if (this.live) {
      this.present(this.live.end + 0.01)
      this.lastFollow = {
        kind: 'follow',
        focus: this.live.run.p,
        speed: 0,
        rise: 0,
        age: this.live.run.t,
        caught: true,
      }
      this.view.frame = this.overview ? { kind: 'overview' } : this.lastFollow
    }
    this.live = undefined
    this.view.trailPoints = []
    this.setMode('rest')
  }

  choose() {
    if (this.selecting) {
      this.home()
      return
    }
    this.audio.unlock()
    this.selectAll()
  }

  selectAll() {
    this.reset()
    this.setMode('choosing')
    this.view.setMachine(this.good)
    this.guide.measure(this.good)
    this.guide.show(true)
    this.lastFollow = { kind: 'home' }
    this.setOverview(true)
    counter(this.goodId, 0)
    toast('SELECT A BAR TO TWIST OR MOVE')
  }

  select(k: number) {
    this.reset()
    this.setMode('editing')
    this.view.setMachine(this.good)
    this.view.ballVisible = false
    this.view.selected = k
    this.setOverview(false)
    counter(this.goodId, 0)
    return this.guide.measure(this.good).hits[k - 1].point
  }

  breakWith(edit: Edit, bar: Machine['bars'][number]) {
    this.audio.unlock()
    this.reset()
    const broken = withBar(this.good, bar)
    this.edited = { base: this.good, broken, edit }
    this.setMode('broken')
    this.setOverview(false)
    this.begin(broken, ++this.sessionId, this.clock.now, 0, true)
  }

  fix() {
    if (this.mode === 'solving') return
    this.audio.unlock()
    if (!this.edited) {
      if (!this.selecting) this.selectAll()
      this.notice(this.mode === 'editing' ? 'DRAG THE BAR FIRST' : 'CHOOSE A BAR TO BREAK FIRST')
      return
    }
    const pending = this.edited
    this.reset(true)
    this.setMode('solving')
    this.setOverview(true)
    this.view.setMachine(pending.broken)
    this.view.selected = pending.edit.k
    this.view.ballVisible = false
    this.solvingSince = this.clock.now
    toast('RE-SOLVING...')
    const worker = new Solver()
    this.worker = worker
    worker.onmessage = ({ data }: MessageEvent<SolveMessage>) => {
      if (this.worker !== worker) return
      if (data.type === 'trace') {
        this.view.ghosts.add(data.points)
        return
      }
      if (data.type === 'solved') this.solved = data.machine
      else
        this.problem =
          data.type === 'infeasible'
            ? 'UNREACHABLE UNDER GRAVITY — NUDGE CLOSER'
            : 'SOLVER UNAVAILABLE — TRY AGAIN'
      worker.terminate()
      this.worker = undefined
    }
    worker.onerror = () => {
      if (this.worker !== worker) return
      this.problem = 'SOLVER UNAVAILABLE — TRY AGAIN'
      worker.terminate()
      this.worker = undefined
    }
    const request: SolveRequest = { machine: pending.base, broken: pending.broken, edit: pending.edit }
    worker.postMessage(request)
  }

  private solveStep(now: number) {
    const age = now - this.solvingSince
    this.view.ghosts.show(age)
    if (age < 0.82) return
    if (this.problem) {
      const error = this.problem
      const pending = this.edited!
      this.view.ghosts.clear()
      this.onRestoreEditor(pending)
      this.notice(error, 3.6, true)
      return
    }
    if (!this.solved || this.change) return
    const m = this.solved
    this.view.ghosts.clear()
    this.view.selected = 0
    this.good = m
    this.goodId = ++this.sessionId
    this.edited = undefined
    this.view.setMachine(m, 0.38)
    this.lastFollow = { kind: 'home' }
    this.setOverview(false)
    toast()
    this.change = {
      until: now + 0.44,
      run: () => {
        this.setMode('repair')
        this.begin(m, this.goodId, this.clock.now, 0, true)
      },
    }
  }

  update(dt: number) {
    const now = this.clock.now
    if (this.toastTime && now >= this.toastTime) {
      this.toastTime = 0
      toast(this.mode === 'choosing' ? 'SELECT A BAR TO TWIST OR MOVE' : '')
    }
    if (this.mode === 'demo') this.demoTimeline(now)
    if (this.mode === 'solving') this.solveStep(now)
    if (this.change) {
      const { until, run } = this.change
      if (this.mode === 'learning' && this.view.morphing && this.transitionId > this.currentAttempt) {
        const duration = this.transitionId === finalAttempt ? 1.62 : 0.65
        this.climb(this.currentAttempt, this.transitionId, 1 - (until - now) / duration)
        if (until - now < 0.45 && this.transitionId === finalAttempt && !this.overview)
          this.view.frame = { kind: 'home' }
      }
      if (now >= until) {
        this.change = undefined
        run()
      }
    }
    if (this.live) {
      this.present(now)
      if (now >= this.live.end && this.mode !== 'demo' && !this.stopped) {
        this.stopped = true
        if (this.mode === 'learning') this.finishLearning(now)
        else if (this.live.run.caught) this.rest()
        else {
          this.live = undefined
          this.setMode('miss')
          if (this.edited) this.notice('MISSED  ·  FIX IT TO RE-SOLVE', 2.2)
        }
      }
    }
    this.guide.update(dt, this.view.rig.frameHeight)
  }

  render(dt: number) {
    this.view.render(dt, this.snap)
    this.snap = false
  }
}
