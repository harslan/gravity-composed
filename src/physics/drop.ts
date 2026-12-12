import { type Machine, type Solid, type Hit, type Catch, R, DT, radial } from './model'
import { type Bound, bounds, nearby, firstContact, closestBox, dense, heightRoots } from './ccd'
import { bounce, energy, landing, rk4, rollA, rollB } from './dynamics'
import { type Vec, O, Y, dot, mul, norm, shift, unit, Invalid } from './math'

export interface DropOptions {
  dt?: number
  stopAt?: number // inverse-design measurement on a fixed prefix only
  onStrike?: (hit: Hit) => void
  onLand?: (hit: Hit) => void
  onSample?: (t: number, p: Vec) => void
}

// No score, intended velocity, expected note ID or event data enters a drop.
// The interactive loop advances the same object by a few substeps per tick.
// An offline run and a frame-by-frame run agree independently of frame cadence.
export class Drop {
  readonly hits: Hit[] = []
  readonly dt: number
  readonly machine: Machine
  readonly options: DropOptions
  readonly all: Bound[]
  private bottom: number
  private seen = new Set<number>()
  private near: Solid[] = []
  private entry?: { t: number; p: Vec }
  private guard?: number
  private t0 = 0
  private j = 0
  t = 0
  p: Vec
  v: Vec = O
  steps = 0
  stop = ''
  caught?: Catch

  constructor(machine: Machine, options: DropOptions = {}) {
    this.machine = machine
    this.options = options
    this.dt = options.dt ?? DT
    if (!(this.dt > 0 && this.dt <= DT)) throw new Invalid('RK4 step exceeds 0.5 ms')
    this.all = bounds(machine, options.stopAt !== undefined)
    this.bottom = Math.min(...this.all.map((b) => b.center[1] - b.radius))
    this.p = machine.release
    options.onSample?.(0, this.p)
  }

  advanceTo(until: number) {
    while (!this.stop && this.t + this.dt <= until + 1e-12) {
      if (this.caught) {
        this.advanceRoll(until)
        break
      }
      if (this.t >= 17) {
        this.stop = 'replay time limit'
        break
      }
      this.step()
    }
    return this
  }

  finish() {
    return this.advanceTo(Infinity)
  }

  private step() {
    const {
      machine: { cup },
      dt,
      p,
      v,
    } = this
    if (this.j % 64 === 0) {
      if (p[1] < this.bottom && v[1] < 0) {
        this.stop = 'fell below all solids'
        return
      }
      this.near = nearby(this.all, p, v, 64 * dt)
    }
    let [q, w] = rk4(p, v, dt)
    this.steps++
    const { s, obj } = this.near.length ? firstContact(p, v, q, w, dt, this.near) : { s: 2, obj: undefined }
    const top = cup.floor[1] + cup.depth
    if (p[1] >= top && q[1] <= top + R && w[1] < 0) {
      for (const h of [top + R, top]) {
        if (p[1] >= h && h >= q[1]) {
          for (const f of heightRoots(dense(p, v, q, w, dt), h)) {
            if (f > s) continue
            const [pos, vel] = rk4(p, v, f * dt)
            if (vel[1] >= 0) continue
            if (h === top + R) this.guard = radial(pos, cup)
            else this.entry = { t: this.t + f * dt, p: pos }
          }
        }
      }
    }
    if (obj) [q, w] = rk4(p, v, s * dt)
    if (energy(q, w) > energy(p, v) + 1e-12) throw new Invalid('Non-passive free-flight substep')
    this.p = q
    this.v = w
    if (!obj) {
      this.t = this.t0 + ++this.j * dt
      this.options.onSample?.(this.t, q)
      return
    }
    this.t += s * dt
    this.t0 = this.t
    this.j = 0
    this.options.onSample?.(this.t, q)
    if ('id' in obj) {
      const { point, n, feature } = closestBox(q, obj)
      if (dot(n, w) >= -1e-9) {
        this.stop = 'grazing contact on bar ' + obj.id
        return
      }
      const out = bounce(w, n)
      const hit: Hit = { bar: obj.id, t: this.t, p: q, point, n, vin: w, vout: out, feature }
      this.hits.push(hit)
      this.options.onStrike?.(hit)
      this.v = out
      if (this.seen.has(obj.id)) {
        this.stop = 'repeat hit on bar ' + obj.id
        return
      }
      this.seen.add(obj.id)
      if (obj.id === this.options.stopAt) {
        this.stop = 'prefix measured'
        return
      }
      this.entry = undefined
      this.guard = undefined
      return
    }
    this.land()
  }

  private land() {
    const {
      p,
      v,
      machine: { cup },
      entry,
      guard,
    } = this
    if (
      Math.abs(p[1] - cup.floor[1] - R) > 2e-10 ||
      radial(p, cup) >= cup.radius - R ||
      !entry ||
      guard === undefined
    ) {
      this.stop = 'cup wall, underside or rim contact'
      return
    }
    try {
      const { roll, spin, seconds, distance } = landing(v)
      const hit: Hit = {
        bar: 0,
        t: this.t,
        p,
        point: shift(p, Y, -R),
        n: Y,
        vin: v,
        vout: roll,
        feature: 'pad',
      }
      this.hits.push(hit)
      this.options.onLand?.(hit)
      const rest = norm(roll) ? shift(p, roll, distance / norm(roll)) : p
      const clearance = cup.radius - R - Math.max(guard, radial(p, cup), radial(rest, cup))
      if (clearance <= 0) {
        this.stop = 'insufficient clearance for entry or roll'
        return
      }
      this.caught = {
        entryT: entry.t,
        entry: entry.p,
        clearance,
        spin,
        rollingDistance: distance,
        restT: this.t + seconds,
        rest,
      }
      this.v = roll
    } catch (e) {
      if (!(e instanceof Invalid)) throw e
      this.stop = e.message
    }
  }

  // The same closed form serves the integrator and the view. In particular
  // a presentation frame straddling the pad cannot cut through the floor.
  rollAt(t: number) {
    const pad = this.hits.at(-1)
    if (!this.caught || !pad || t < pad.t) throw new Invalid('No pad contact yet')
    const { restT, rest } = this.caught
    if (t >= restT) return { p: rest, v: O }
    if (t === pad.t) return { p: pad.p, v: pad.vout }
    const direction = unit(pad.vout)
    const theta = Math.sqrt(rollA * rollB) * (restT - t)
    return {
      p: shift(rest, direction, Math.log(Math.cos(theta)) / rollB),
      v: mul(direction, Math.tan(theta) * Math.sqrt(rollA / rollB)),
    }
  }

  private advanceRoll(until: number) {
    const end = this.caught!.restT
    this.t = Math.min(until, end)
    const { p, v } = this.rollAt(this.t)
    this.p = p
    this.v = v
    if (until >= end) this.stop = 'settled'
    this.options.onSample?.(this.t, this.p)
  }
}

export function simulate(m: Machine, options: DropOptions = {}) {
  return new Drop(m, options).finish()
}
