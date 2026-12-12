import * as T from 'three'
import { type Vec, clamp, norm, sub } from '../physics/math'
import { rng, softTexture } from './studio'
import { v3 } from './camera'

export interface Sample {
  t: number
  p: Vec
}

// Camera-facing tapered ribbons. Vertices sample the real, past motion of
// the ball and include exact contacts so there are no rounded-off impacts.
class Ribbon {
  private positions: Float32Array
  private colors: Float32Array
  private geo = new T.BufferGeometry()
  readonly mesh: T.Mesh<T.BufferGeometry, T.MeshBasicMaterial>
  constructor(
    private width: number,
    private opacity: number,
    private count = 180
  ) {
    this.positions = new Float32Array(count * 6)
    this.colors = new Float32Array(count * 8)
    const indices: number[] = []
    for (let i = 0; i < count - 1; i++) {
      const a = i * 2
      indices.push(a, a + 1, a + 2, a + 2, a + 1, a + 3)
    }
    this.geo.setAttribute('position', new T.BufferAttribute(this.positions, 3).setUsage(T.DynamicDrawUsage))
    this.geo.setAttribute('color', new T.BufferAttribute(this.colors, 4).setUsage(T.DynamicDrawUsage))
    this.geo.setIndex(indices)
    this.geo.setDrawRange(0, 0)
    this.mesh = new T.Mesh(
      this.geo,
      new T.MeshBasicMaterial({
        vertexColors: true,
        transparent: true,
        toneMapped: false,
        side: T.DoubleSide,
        depthWrite: false,
        blending: T.AdditiveBlending,
      })
    )
    this.mesh.material.forceSinglePass = true
    this.mesh.frustumCulled = false
  }
  render(points: Sample[], camera: T.Camera, t: number, period: number, scale: number) {
    const p = new T.Vector3(),
      q = new T.Vector3(),
      dir = new T.Vector3(),
      normal = new T.Vector3(),
      eye = new T.Vector3()
    const first = Math.max(0, points.length - this.count)
    let k = 0
    for (let i = first; i < points.length; i++) {
      const row = points[i]
      const strength = clamp(1 - (t - row.t) / period, 0, 1)
      if (strength <= 0) continue
      p.set(...row.p)
      q.set(...points[Math.min(points.length - 1, i + 1)].p)
      dir.set(...points[Math.max(0, i - 1)].p).sub(q)
      eye.subVectors(camera.position, p)
      normal.crossVectors(dir, eye).normalize()
      const width = this.width * Math.pow(strength, 0.72) * scale
      const alpha = this.opacity * strength ** 1.3
      for (let j = 0; j < 2; j++) {
        const sign = j === 0 ? 1 : -1
        p.clone()
          .addScaledVector(normal, width * sign)
          .toArray(this.positions, k * 3)
        const a = k * 4
        this.colors[a] = 1
        this.colors[a + 1] = 0.62 + strength * 0.28
        this.colors[a + 2] = 0.31 + strength * 0.48
        this.colors[a + 3] = alpha
        k++
      }
    }
    this.geo.attributes.position.needsUpdate = true
    this.geo.attributes.color.needsUpdate = true
    this.geo.setDrawRange(0, Math.max(0, k / 2 - 1) * 6)
    this.mesh.visible = k >= 4
  }
}

export class Trail {
  private layers = [
    new Ribbon(0.0021, 0.86),
    new Ribbon(0.0049, 0.23),
    new Ribbon(0.011, 0.081),
    new Ribbon(0.019, 0.032),
  ]
  constructor(scene: T.Scene) {
    for (const r of this.layers) scene.add(r.mesh)
  }
  draw(history: Sample[], camera: T.Camera, t: number, height: number) {
    for (const r of this.layers) r.render(history, camera, t, 0.33, Math.max(1, height / 3.2))
  }
}

export class Ghosts {
  private paths: T.Line<T.BufferGeometry, T.LineBasicMaterial>[] = []
  private group = new T.Group()
  constructor(scene: T.Scene) {
    scene.add(this.group)
  }
  add(points: Vec[]) {
    if (points.length < 2 || this.paths.length >= 14) return
    const geometry = new T.BufferGeometry().setFromPoints(points.map(v3))
    const line = new T.Line(
      geometry,
      new T.LineBasicMaterial({
        color: 0xffdd9a,
        transparent: true,
        opacity: 0,
        depthWrite: false,
        toneMapped: false,
        blending: T.AdditiveBlending,
      })
    )
    this.paths.push(line)
    this.group.add(line)
  }
  show(age: number) {
    for (const [i, line] of this.paths.entries()) {
      const phase = (Math.max(0, age) * 2.1 + i / this.paths.length) % 1
      const count = line.geometry.attributes.position.count
      line.material.opacity = 0.09 + Math.sin(Math.PI * phase) ** 2 * 0.66
      const first = Math.floor(Math.max(0, phase * 1.6 - 0.6) * count)
      line.geometry.setDrawRange(first, Math.ceil(Math.min(1, phase * 1.6) * count) - first)
    }
  }
  clear() {
    for (const line of this.paths) {
      line.geometry.dispose()
      line.material.dispose()
    }
    this.paths = []
    this.group.clear()
  }
}

export function atmosphere(scene: T.Scene) {
  const random = rng(953)
  const particles = new T.BufferGeometry(),
    points = []
  for (let i = 0; i < 1600; i++) {
    const p: Vec = [14 * random() - 7, 16 * random() - 12, 15 * random() - 6]
    if (norm(sub(p, [0, 0, 0])) > 0.95) points.push(...p)
  }
  particles.setAttribute('position', new T.Float32BufferAttribute(points, 3))
  const dust = new T.Points(
    particles,
    new T.PointsMaterial({
      color: 0xf8deb8,
      map: softTexture(1),
      size: 0.006,
      transparent: true,
      opacity: 0.15,
      depthWrite: false,
      blending: T.AdditiveBlending,
      toneMapped: false,
    })
  )
  scene.add(dust)
  return dust
}
