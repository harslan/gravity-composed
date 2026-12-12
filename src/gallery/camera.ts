import * as T from 'three'
import { type Machine, type Bar } from '../physics/model'
import { type Vec, clamp, dot, mul, add, sub } from '../physics/math'

export const v3 = (a: Vec) => new T.Vector3(...a)
export const tuple = (a: T.Vector3): Vec => [a.x, a.y, a.z]
export const ease = (x: number) => {
  const s = clamp(x, 0, 1)
  return s * s * (3 - 2 * s)
}
export const mix = (a: number, b: number, k: number) => a + k * (b - a)
const tau = 2 * Math.PI
const angleTo = (a: number, b: number) => a + Math.atan2(Math.sin(b - a), Math.cos(b - a))

export type Framing =
  | { kind: 'home' }
  | { kind: 'overview' }
  | { kind: 'follow'; focus: Vec; speed: number; age: number; rise: number; caught: boolean }
  | { kind: 'edit'; bar: Bar; mode: 'move' | 'twist' }

class Spring {
  rate = 0
  value: number
  constructor(x = 0) {
    this.value = x
  }
  // Exact critically damped response for constant target over a frame.
  update(target: number, omega: number, dt: number, snap: boolean) {
    if (snap) {
      this.value = target
      this.rate = 0
      return target
    }
    const error = this.value - target,
      slope = this.rate + omega * error,
      k = Math.exp(-omega * dt)
    this.value = target + (error + slope * dt) * k
    this.rate = (this.rate - omega * slope * dt) * k
    return this.value
  }
}

export class CameraRig {
  readonly camera = new T.PerspectiveCamera(46, 1, 0.012, 110)
  readonly focus = new T.Vector3()
  private springs = Array.from({ length: 6 }, () => new Spring())
  private aspect = 1
  private height = 1
  private angle = -1.14
  private tilt = 0.645
  private orbitX = 0
  private orbitY = 0
  private magnify = 1
  private time = 0
  private initialized = false
  private portrait = false
  private framingOffset = new Spring()
  private lens = new Spring(46)
  private w = 0
  private reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
  private baseAngle = 0
  private baseTilt = 0
  frameHeight = 1
  moving = false

  resize(width: number, height: number) {
    this.height = height
    this.w = width
    this.aspect = width / height
    this.portrait = this.aspect < 1.03
    this.camera.clearViewOffset()
    this.camera.fov = this.portrait ? 29 : 46
    this.camera.aspect = this.aspect
    this.camera.updateProjectionMatrix()
    this.initialized = false
  }
  orbit(dx: number, dy: number) {
    this.orbitX = (this.orbitX - dx * 0.0065) % tau
    this.orbitY = clamp(this.orbitY + dy * 0.0055, 0.055 - this.baseTilt, 1.46 - this.baseTilt)
  }
  zoom(dy: number) {
    this.magnify = clamp(this.magnify * Math.exp(dy * 0.0012), 0.52, 2.4)
  }
  reset() {
    this.orbitX = 0
    this.orbitY = 0
    this.magnify = 1
  }

  private home(m: Machine): { center: Vec; size: number } {
    const pivot = m.bars[0].center
    if (this.portrait) {
      const yaw = mix(0.64, 0.38, ease((this.aspect - 0.46) / 0.55))
      this.angle = yaw
      this.tilt = 0.66
      return {
        center: add(pivot, [0.747, -0.14, 0.39]),
        size: Math.max(3.18, 1.385 / this.aspect) * (this.height < 660 ? 1.085 : 1),
      }
    }
    this.angle = -1.14
    this.tilt = 0.645
    const mobile = ease((1.25 - this.aspect) / 0.56)
    const span = sub(m.bars[4].center, pivot)
    const center = add(pivot, [span[0] * mix(0.51, 0.38, mobile), -0.11, span[2] * mix(0.48, 0.32, mobile)])
    return { center, size: Math.max(1.87, 2.76 / this.aspect) }
  }

  private margins() {
    const h = this.height,
      w = this.w
    if (h <= 550 && w >= h) return [65, 85]
    const top = w < 556 ? 120 : w < 760 ? 99 : Math.max(110, h * 0.056 + w * 0.012 + 57)
    const bottom = h < 691 ? 143 : w <= 990 ? 169 : Math.max(150, h * 0.06 + 102)
    return [top, bottom]
  }

  // Solve for the smallest perspective frustum that contains every solid.
  // A sphere of radius r compresses the usable half-span at depth z by
  // r + tan(halfFov) * (z + r) * span. Intersect its constraints in X/Y.
  private overview(m: Machine, yaw: number, pitch: number) {
    const { cup } = m
    const right: Vec = [Math.cos(yaw), 0, -Math.sin(yaw)]
    const up: Vec = [-Math.sin(pitch) * Math.sin(yaw), Math.cos(pitch), -Math.sin(pitch) * Math.cos(yaw)]
    const eye: Vec = [Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)]
    const points = [m.release, ...m.bars.map((b) => b.center), cup.floor]
    const depths = points.map((p) => dot(eye, p))
    const mid = (Math.min(...depths) + Math.max(...depths)) * 0.5
    const halfTan = Math.tan((this.camera.fov * Math.PI) / 360)
    const fit = (axis: Vec, span: number) => {
      let left = Infinity,
        right = -Infinity
      for (let i = 0; i < points.length; i++) {
        const r = i === 0 ? 0.035 : i === points.length - 1 ? cup.radius + cup.wall : 0.15
        const margin = r + span * halfTan * (depths[i] - mid + r)
        const p = dot(points[i], axis)
        left = Math.min(left, p - margin)
        right = Math.max(right, p + margin)
      }
      return { center: mul(axis, (left + right) / 2), size: (right - left) / span }
    }
    const [top, bottom] = this.margins()
    const x = fit(right, 0.87 * this.aspect),
      y = fit(up, clamp(1 - (top + bottom) / this.height, 0.34, 0.72))
    return { center: add(add(x.center, y.center), mul(eye, mid)), size: Math.max(x.size, y.size) }
  }

  update(m: Machine, frame: Framing, dt: number, snap = false) {
    this.time += dt
    const auto =
      this.reduced || (frame.kind === 'follow' && frame.caught) ? 0 : Math.sin(this.time * 0.19) * 0.042
    const home = this.home(m)
    let { center, size } = home
    let yaw = this.angle + auto,
      pitch = this.tilt
    let k = 10,
      offset = 0,
      fov = this.portrait ? 29 : 46
    if (frame.kind === 'follow') {
      const start = ease((frame.age - 0.21) / 0.76)
      const move = frame.caught ? 0.9 : 1
      const scale = 1.32 + clamp(frame.speed - 1, 0, 6) * 0.18
      size = mix(size, Math.max(scale * move, (this.portrait ? 0.93 : 1.35) / this.aspect), start)
      center = add(center, mul(sub(frame.focus, center), start))
      const sweep = this.portrait
        ? 0.688 + 0.15 * Math.sin(0.511 * frame.age + 1.119)
        : -1.166 + 0.431 * Math.sin(0.448 * frame.age + 1.361)
      yaw = mix(yaw, sweep, start)
      pitch = mix(
        pitch,
        (this.portrait ? 0.264 : 0.343) + (this.portrait ? -0.049 : 0.053) * Math.cos(frame.age * 0.58),
        start
      )
      // A fast climb can approach the underside of a bar. Lower the
      // sightline on that ascent so the brass does not hide the contact.
      pitch -= (this.portrait ? 0.335 : 0.371) * ease((frame.rise - 1.65) / 1.65) * start
      fov = mix(fov, this.portrait ? 29 : 31, start)
      if (frame.caught) {
        pitch = 0.8 + 0.32 * ease((m.cup.radius - 0.14) / 0.18)
        size = Math.max(0.74, 0.665 / this.aspect, (3.8 * m.cup.radius) / Math.min(this.aspect, 1))
        center = add(frame.focus, mul(sub(m.cup.floor, frame.focus), 0.5))
      }
      k = frame.caught ? 10 : 18
    } else if (frame.kind === 'overview') {
      yaw = this.portrait ? 2.16 : -1.18
      pitch = this.portrait ? 0.39 : 0.855
      fov = 14
      const [top, bottom] = this.margins()
      offset = (bottom - top) / 2
    } else if (frame.kind === 'edit') {
      const b = frame.bar
      center = b.center
      size = Math.max(0.77, 0.6 / this.aspect, this.height < 620 ? 1.4 : 1.01)
      offset = this.height < 620 ? 18 : 32
      // Keep the ring visible in projection and the brass face easy to grab.
      const sign = dot(b.across, [Math.sin(this.angle), 0, Math.cos(this.angle)]) < 0 ? -1 : 1
      const direction = add(
        mul(b.across, sign * (frame.mode === 'twist' ? 1 : 0.85)),
        mul(b.normal, b.normal[1] < 0 ? -0.7 : 0.7)
      )
      yaw = Math.atan2(direction[0], direction[2])
      pitch = clamp(Math.atan2(direction[1], Math.hypot(direction[0], direction[2])), 0.23, 1.15)
      k = 13
    }
    this.baseAngle = yaw
    this.baseTilt = pitch
    yaw = this.baseAngle + this.orbitX
    pitch = clamp(pitch + this.orbitY, frame.kind === 'follow' ? -0.28 : 0.055, 1.46)
    const fast = !!snap || !this.initialized
    this.initialized = true
    const lens = this.lens.update(fov, 12, dt, fast)
    if (Math.abs(this.camera.fov - lens) > 0.001) {
      this.camera.fov = lens
      this.camera.updateProjectionMatrix()
    }
    const projectionOffset = this.framingOffset.update(offset, 11, dt, fast)
    if (Math.abs((this.camera.view?.offsetY ?? 0) - projectionOffset) > 0.015) {
      this.camera.setViewOffset(this.w, this.height, 0, projectionOffset, this.w, this.height)
    }
    const az = this.springs[3].update(angleTo(this.springs[3].value, yaw), 12, dt, fast)
    const el = this.springs[4].update(pitch, 12, dt, fast)
    if (frame.kind === 'overview') ({ center, size } = this.overview(m, az, el))
    size *= this.magnify
    const height = this.springs[5].update(size, frame.kind === 'follow' ? 9 : 11, dt, fast)
    this.frameHeight = height
    const dist = height / (2 * Math.tan((this.camera.fov * Math.PI) / 360))
    this.focus.set(...(center.map((v, i) => this.springs[i].update(v, k, dt, fast)) as Vec))
    this.camera.position
      .set(Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el))
      .multiplyScalar(dist)
      .add(this.focus)
    this.camera.lookAt(this.focus)
    this.camera.updateMatrixWorld()
    this.moving = this.springs.some((s) => Math.abs(s.rate) > 0.001)
  }
}
