import * as T from 'three'
import { type Bar, type Hit, type Machine, BASE, R, incident } from '../physics/model'
import { type Vec, clamp } from '../physics/math'
import { CameraRig, ease, mix, v3, type Framing } from './camera'
import { Foundry, glow } from './studio'
import { atmosphere, Ghosts, Trail, type Sample } from './light'

type Pose = { p: T.Vector3; q: T.Quaternion }
function pose(b: Bar): Pose {
  const shape = new T.Matrix4().makeBasis(v3(b.along), v3(b.across), v3(b.normal))
  return { p: v3(b.center), q: new T.Quaternion().setFromRotationMatrix(shape) }
}
const copyPose = (mesh: T.Object3D) => ({ p: mesh.position.clone(), q: mesh.quaternion.clone() })

export class Gallery {
  readonly scene = new T.Scene()
  readonly renderer: T.WebGLRenderer
  readonly rig = new CameraRig()
  readonly bank = new Foundry()
  readonly bars = BASE.bars.map((b) => this.bank.bar(b))
  readonly marble = this.bank.ball()
  readonly cup = this.bank.cup(BASE.cup)
  readonly ghosts = new Ghosts(this.scene)
  readonly trail = new Trail(this.scene)
  readonly dust = atmosphere(this.scene)
  private halo = glow(this.bank.soft, 0xfff3d9)
  private sparkle = glow(this.bank.glint, 0xfff9ea)
  private shadow = new T.Mesh(
    new T.PlaneGeometry(1, 1),
    new T.MeshBasicMaterial({
      map: this.bank.soft,
      color: 0x110b04,
      transparent: true,
      depthWrite: false,
      opacity: 0,
    })
  )
  private flares = BASE.bars.map(() => glow(this.bank.soft, 0xffad4c))
  private from: Pose[] = []
  private to: Pose[] = []
  private initialCup = new T.Vector3()
  private initialWidth = 1
  private cupRadius = BASE.cup.radius
  private morphTime = 0
  private morphDuration = 0
  private explode = false
  private machine = BASE
  private time = 0
  private impacts = BASE.bars.map(() => ({ time: -100, speed: 0 }))
  private ray = new T.Raycaster()
  private mouse = new T.Vector2()
  private width = 0
  private height = 0
  private dpr = 1
  private detail = 1
  private slowFrames = 0
  private still = false
  hover = 0
  selected = 0
  frame: Framing = { kind: 'home' }
  ballPosition: Vec = BASE.release
  ballVisible = true
  trailPoints: Sample[] = []
  clock = 0

  constructor(readonly canvas: HTMLCanvasElement) {
    this.renderer = new T.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: true,
      powerPreference: 'high-performance',
    })
    this.renderer.outputColorSpace = T.SRGBColorSpace
    this.renderer.toneMapping = T.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = 1.08
    this.renderer.setClearColor(0x080a0f, 0)
    this.scene.add(
      ...this.bars,
      this.marble,
      this.cup,
      this.halo,
      this.sparkle,
      ...this.flares,
      this.shadow
    )
    this.scene.fog = new T.FogExp2(0x080a0f, 0.068)
    this.setMachine(BASE)
    this.resize()
  }
  get camera() {
    return this.rig.camera
  }
  get morphing() {
    return this.morphTime < this.morphDuration
  }

  resize() {
    const w = this.canvas.clientWidth,
      h = this.canvas.clientHeight
    const dpr = Math.min(window.devicePixelRatio || 1, 2.25, Math.sqrt(4_400_000 / (w * h))) * this.detail
    if (!w || !h || (w === this.width && h === this.height && this.dpr === dpr)) return
    this.still = false
    this.dpr = dpr
    this.renderer.setPixelRatio(dpr)
    this.renderer.setSize(w, h, false)
    if (w !== this.width || h !== this.height) this.rig.resize(w, h)
    this.width = w
    this.height = h
  }
  // Exercise the real trail, shadow and metal pipelines at a tiny viewport.
  // The first live impact should never be waiting for a new GPU material.
  prepare(first: Hit) {
    this.rig.update(this.machine, this.frame, 0, true)
    this.lightBall()
    this.trail.draw(
      [
        { t: 0, p: this.machine.release },
        { t: first.t, p: first.p },
      ],
      this.camera,
      first.t,
      0.5
    )
    this.shadow.visible = true
    this.renderer.setViewport(0, 0, 12, 12)
    this.renderer.render(this.scene, this.camera)
    const inspection = this.camera.clone()
    inspection.position.copy(this.cup.position).add(new T.Vector3(0, 0.35, 0.6))
    inspection.lookAt(this.cup.position)
    this.renderer.render(this.scene, inspection)
    this.renderer.setViewport(0, 0, this.width, this.height)
  }

  setMachine(m: Machine, duration = 0, explode = false) {
    this.still = false
    this.from = this.bars.map(copyPose)
    this.to = m.bars.map(pose)
    this.initialCup.copy(this.cup.position)
    this.initialWidth = (this.cup.scale.x * this.cupRadius) / BASE.cup.radius
    this.morphTime = 0
    this.morphDuration = duration
    this.explode = explode
    this.machine = m
    this.ballPosition = m.release
    this.trailPoints = []
    this.impacts.forEach((hit) => {
      hit.time = -100
    })
    if (!duration) this.arrange(1)
  }

  previewBar(b: Bar) {
    const next = pose(b),
      i = b.id - 1
    this.to[i] = next
    this.bars[i].position.copy(next.p)
    this.bars[i].quaternion.copy(next.q)
  }

  private arrange(t: number) {
    const c = this.machine.cup,
      u = ease(t)
    for (const [i, mesh] of this.bars.entries()) {
      const a = this.from[i],
        b = this.to[i]
      const x = ease(clamp(t * 1.24 - i * 0.01, 0, 1))
      mesh.position.lerpVectors(a.p, b.p, x)
      mesh.quaternion.slerpQuaternions(a.q, b.q, x)
      if (this.explode && x > 0 && x < 1) {
        // A presentation transition between trials, with no ball in flight.
        const amount = Math.sin(x * Math.PI) ** 2
        const theta = i * 2.39996
        mesh.position.x += Math.cos(theta) * amount * 0.45
        mesh.position.z += Math.sin(theta) * amount * 0.47
        mesh.position.y += 0.1 * Math.cos(i * 5) * amount
        mesh.rotateY(amount * (i % 2 === 0 ? 1 : -1) * 0.82)
        mesh.rotateZ(amount * 0.26)
      }
    }
    this.cup.position.lerpVectors(this.initialCup, v3(c.floor), u)
    const sx = mix(this.initialWidth, c.radius / BASE.cup.radius, u)
    if (t === 1 && this.cupRadius !== c.radius) {
      for (const part of this.cup.children) (part as T.Mesh).geometry.dispose()
      this.cup.clear().add(...this.bank.cup(c).children)
      this.cupRadius = c.radius
    }
    const factor = (sx * BASE.cup.radius) / this.cupRadius
    this.cup.scale.set(factor, 1, factor)
  }

  hit(h: Hit, age: number) {
    if (!h.bar) return
    this.impacts[h.bar - 1] = { time: this.time - age, speed: incident(h) }
  }

  private lightBars() {
    for (const [i, mesh] of this.bars.entries()) {
      const bar = this.machine.bars[i]
      const { time, speed } = this.impacts[i]
      const a = Math.max(0, this.time - time),
        gain = clamp(Math.sqrt(speed / 3), 0.5, 1.4)
      const pulse = gain * Math.exp(-6.1 * a)
      const hot = this.hover === i + 1 || this.selected === i + 1
      if (!this.morphing) {
        const p = this.to[i]
        mesh.position.copy(p.p)
        mesh.quaternion.copy(p.q)
        if (a < 1) {
          // Mechanical response is visual only. Every collider stays at
          // its exact solved pose, including during recoil.
          const spring = Math.sin(a * 55) * Math.exp(-a * 13) * gain
          mesh.translateZ(-0.0084 * spring)
          mesh.rotateY(0.024 * spring)
        }
      }
      mesh.material.uniforms.heat.value = pulse * 1.9 + (hot ? 0.49 : 0)
      mesh.material.uniforms.dim.value = this.frame.kind === 'edit' && !hot ? 0.28 : 1
      mesh.material.uniforms.fog.value = (this.scene.fog as T.FogExp2).density
      const flare = this.flares[i]
      flare.visible = pulse > 0.008 || hot
      if (flare.visible) {
        flare.position.copy(mesh.position)
        flare.position.lerp(this.camera.position, 0.021)
        flare.scale.setScalar(bar.length * (1.52 + pulse))
        flare.material.opacity = 0.33 * pulse + (hot ? 0.12 : 0)
      }
    }
  }

  private lightBall() {
    const p = this.marble.position.set(...this.ballPosition)
    this.marble.visible = this.ballVisible
    this.halo.visible = this.sparkle.visible = this.ballVisible
    this.shadow.visible = false
    if (!this.ballVisible) return
    this.bank.reflect(this.marble, this.bars, this.machine.cup)
    const height = this.rig.frameHeight
    const up = new T.Vector3(-0.41, 0.58, 0.69).applyQuaternion(this.camera.quaternion)
    this.halo.position.copy(p)
    this.halo.scale.setScalar(Math.max(0.13, height * 0.042))
    this.halo.material.opacity = this.frame.kind === 'overview' ? 0.43 : 0.145
    this.sparkle.position.copy(p).addScaledVector(up, R * 1.01)
    this.sparkle.scale.setScalar(Math.max(0.018, height * 0.007))
    this.sparkle.material.opacity = 0.55
    const cup = this.machine.cup
    let best = 0.13
    let normal: T.Vector3 | undefined
    if (Math.hypot(p.x - cup.floor[0], p.z - cup.floor[2]) < cup.radius && p.y >= cup.floor[1]) {
      best = Math.min(best, p.y - cup.floor[1])
      if (best < 0.13) normal = new T.Vector3(0, 1, 0)
    }
    for (const bar of this.machine.bars) {
      const n = v3(bar.normal),
        d = p.clone().sub(v3(bar.center))
      const h = d.dot(n) - bar.thickness / 2
      if (
        h >= 0 &&
        h < best &&
        Math.abs(d.dot(v3(bar.along))) < bar.length * 0.44 &&
        Math.abs(d.dot(v3(bar.across))) < bar.width * 0.36
      ) {
        best = h
        normal = n
      }
    }
    if (normal) {
      this.shadow.visible = true
      this.shadow.position.copy(p).addScaledVector(normal, -best + 0.00055)
      this.shadow.quaternion.setFromUnitVectors(new T.Vector3(0, 0, 1), normal)
      this.shadow.scale.setScalar(0.028 + best * 0.84)
      this.shadow.material.opacity = clamp(0.85 * (1 - best / 0.13) ** 2, 0, 1)
    }
  }

  project(pos: Vec) {
    const ndc = v3(pos).project(this.camera)
    return { x: (ndc.x + 1) * 0.5 * this.width, y: (1 - ndc.y) * 0.5 * this.height, z: ndc.z }
  }
  rayAt(x: number, y: number) {
    this.mouse.set((2 * x) / this.width - 1, 1 - (2 * y) / this.height)
    this.ray.setFromCamera(this.mouse, this.camera)
    return this.ray.ray
  }
  pick(x: number, y: number, wide = false) {
    this.rayAt(x, y)
    const hits = this.ray.intersectObjects(this.bars, false)
    if (hits.length) return hits[0].object.userData.id as number
    // A little extra touch area for distant or edge-on bars, still in
    // world geometry. The closest projected center wins a tie.
    let bestId = 0,
      minDistance = wide ? 23 : 12
    for (const [i, b] of this.bars.entries()) {
      const point = this.project(b.position.toArray())
      if (point.z < -1 || point.z > 1) continue
      const distance = Math.hypot(point.x - x, point.y - y)
      if (distance < minDistance) {
        minDistance = distance
        bestId = i + 1
      }
    }
    return bestId
  }
  render(dt: number, snap = false) {
    // Only reduce buffer resolution when frames are persistently slow. CSS
    // dimensions, collision geometry, and audio all remain unchanged.
    if (dt > 0.05) this.slowFrames++
    else this.slowFrames = Math.max(0, this.slowFrames - 1)
    if (this.slowFrames >= 9 && this.dpr > 0.8) {
      this.detail *= 0.8
      this.slowFrames = 0
      this.resize()
    }
    this.time += dt
    if (this.morphing) {
      this.morphTime = Math.min(this.morphDuration, this.morphTime + dt)
      this.arrange(this.morphTime / this.morphDuration)
    }
    this.rig.update(this.machine, this.frame, Math.min(0.35, dt), snap)
    // At rest both the marble and its reflections are stationary. Leave
    // the last frame on screen until the viewer or the camera moves.
    const still =
      this.frame.kind === 'follow' &&
      this.frame.caught &&
      !this.trailPoints.length &&
      !this.rig.moving &&
      !this.morphing &&
      !this.hover
    if (still && this.still && !snap) return
    this.still = still
    const fog = this.scene.fog as T.FogExp2
    fog.density = Math.min(0.086, 0.12 / this.rig.frameHeight)
    this.dust.position.y = 0.21 * Math.sin(0.061 * this.time)
    this.dust.rotation.y = this.time * 0.0018
    this.lightBars()
    this.lightBall()
    this.trail.draw(this.trailPoints, this.camera, this.clock, this.rig.frameHeight)
    this.renderer.render(this.scene, this.camera)
  }
}
