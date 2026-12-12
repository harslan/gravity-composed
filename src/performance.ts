import { type AudioEngine } from './audio'
import { type Vec, add, mul, sub, norm, clamp, Invalid } from './physics/math'
import { type Machine, DUR } from './physics/model'
import { Drop } from './physics/drop'
import { prefixCount } from './physics/audit'
import { type Gallery } from './gallery/gallery'
import { type Sample } from './gallery/light'

// A bounded render queue compensates for irregular animation frames. Physics
// runs at most 400 ms ahead of presentation. A frame never dictates a step size.
const ahead = 0.4
export class LiveDrop {
  readonly run: Drop
  private samples: Sample[] = []
  private shown = 0
  private audioOrigin = 0
  private armed = false
  private anchored?: Vec
  private soundReady = false
  readonly start: number
  readonly offset: number
  readonly instrument: AudioEngine
  readonly machine: Machine

  constructor(m: Machine, instrument: AudioEngine, start: number, offset = 0) {
    this.machine = m
    this.instrument = instrument
    this.start = start
    this.offset = offset
    let sampleIndex = 0
    this.run = new Drop(m, {
      onSample: (t, p) => {
        if (t >= offset - 0.38 && sampleIndex++ % 4 === 0) this.push(t, p)
      },
      onLand: (h) => this.push(h.t, h.p),
      onStrike: (h) => {
        if (h.t >= offset - 0.38) this.push(h.t, h.p)
        if (this.armed && h.t >= offset) {
          instrument.impact(h, m.bars[h.bar - 1], this.audioOrigin + h.t - offset)
        }
      },
    })
    // A cut into a late passage still starts with a real release at rest.
    // The unseen prefix is integrated here with no sound and no saved events.
    if (offset > 0) this.advance(offset)
    this.shown = this.run.hits.length
    instrument.begin()
    this.armed = true
  }
  private push(t: number, p: Vec) {
    if (this.samples.at(-1)?.t !== t) this.samples.push({ t, p })
  }
  private advance(t: number) {
    try {
      this.run.advanceTo(t)
    } catch (e) {
      if (!(e instanceof Invalid)) throw e
      // A malformed edit (e.g. covering the release) stops the attempt.
      this.run.stop = e.message
    }
  }

  pump(now: number) {
    if (!this.soundReady) {
      this.audioOrigin = this.instrument.time + this.start - now
      // Freeze this mapping even if the first gesture is resuming the
      // context. Changing origins after a strike would retime note two.
      this.soundReady = true
    }
    const clock = this.positionTime(now)
    if (this.run.stop || clock < this.offset - ahead) return
    this.advance(clock + ahead)
    this.push(this.run.t, this.run.p)
    const obsolete = this.samples.findIndex((s) => s.t > clock - 0.39)
    if (obsolete > 0) this.samples.splice(0, obsolete)
  }

  positionTime(now: number) {
    return this.offset + now - this.start
  }
  get end() {
    return this.run.stop ? this.start + this.run.t - this.offset : Infinity
  }
  at(t: number): Vec {
    if (this.run.caught && t >= this.run.hits.at(-1)!.t) return this.run.rollAt(t).p
    const s = this.samples
    if (s.length === 0 || t <= s[0].t) return s[0]?.p ?? this.machine.release
    if (t >= s[s.length - 1].t) return s[s.length - 1].p
    let lo = 0,
      hi = s.length - 1
    while (hi > lo + 1) {
      const j = (lo + hi) >> 1
      if (s[j].t < t) lo = j
      else hi = j
    }
    return add(s[lo].p, mul(sub(s[hi].p, s[lo].p), (t - s[lo].t) / (s[hi].t - s[lo].t)))
  }

  present(view: Gallery, now: number, overview: boolean) {
    this.pump(now)
    const t = Math.max(this.offset, this.positionTime(now)),
      run = this.run
    while (this.shown < run.hits.length && run.hits[this.shown].t <= t) {
      const h = run.hits[this.shown++]
      view.hit(h, t - h.t)
    }
    const p = this.at(t)
    const caught = !!run.caught && t >= run.hits[run.hits.length - 1].t
    const failed = !!run.stop && run.stop !== 'settled' && t >= run.t
    view.ballPosition = p
    view.ballVisible = !failed
    view.clock = t
    view.trailPoints = this.samples.filter((s) => s.t < t && s.t > t - 0.34)
    if (!failed) view.trailPoints.push({ t, p })
    // When a marble actually misses, let it fall through the frame. Keep
    // the camera at the failed passage instead of following it into the void.
    const last = run.hits[this.shown - 1]
    const followLimit = !last
      ? 1.02
      : last.feature !== 'playing_face' && !caught
        ? last.t + 0.15
        : last.t + (DUR[last.bar - 1] ?? 2) + 0.16
    if (t < followLimit) this.anchored = undefined
    else this.anchored ??= this.at(followLimit)
    const focus = this.anchored ?? this.at(t + 0.095)
    const velocity = mul(sub(focus, this.at(t - 0.025)), 1 / 0.12)
    const speed = this.anchored ? 0 : norm(velocity)
    view.frame = overview
      ? { kind: 'overview' }
      : {
          kind: 'follow',
          focus,
          age: t,
          speed: clamp(speed, 0, 10),
          rise: this.anchored ? 0 : velocity[1],
          caught,
        }
    return prefixCount(run.hits, t)
  }
}

// A monotonic local clock with an explicit suspension boundary for hidden tabs.
export class Clock {
  private parked?: number
  private elapsedPause = 0
  get now() {
    return ((this.parked ?? performance.now()) - this.elapsedPause) / 1000
  }
  get paused() {
    return this.parked !== undefined
  }
  pause() {
    this.parked ??= performance.now()
  }
  resume() {
    if (this.parked !== undefined) this.elapsedPause += performance.now() - this.parked
    this.parked = undefined
  }
}
