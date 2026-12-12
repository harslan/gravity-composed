import * as T from 'three'
import { type Bar } from '../physics/model'
import { type Vec, mul, shift } from '../physics/math'
import { type Gallery } from './gallery'
import { v3 } from './camera'

export const X: Vec = [1, 0, 0],
  Y: Vec = [0, 1, 0],
  Z: Vec = [0, 0, 1]
export const axes = [X, Y, Z]
const radius = 0.197
const size = 0.184
const zero = new T.Vector3()

function stroke(color: number, opacity = 1) {
  return new T.MeshBasicMaterial({
    color,
    transparent: true,
    opacity,
    depthWrite: false,
    depthTest: false,
    toneMapped: false,
  })
}
function dot(r: number, color: number) {
  const mesh = new T.Mesh(new T.SphereGeometry(r, 20, 12), stroke(color))
  mesh.renderOrder = 12
  return mesh
}
export class Gizmo {
  private root = new T.Group()
  private ring = new T.Group()
  private tripod = new T.Group()
  private labels: HTMLSpanElement[] = []
  private original?: Bar
  private endpoints: Vec[] = []
  private center: Vec = [0, 0, 0]
  private target: Vec = [0, 0, 0]
  private arrows = axes.map((axis, i) => {
    const color = [0xf6bc93, 0xd4e5d6, 0x9dc7ec][i]
    const line = new T.Mesh(new T.CylinderGeometry(0.00085, 0.00085, size, 8), stroke(color, 0.72))
    line.position.y = size / 2
    line.renderOrder = 10
    const tip = new T.Mesh(new T.ConeGeometry(0.0058, 0.016, 18), stroke(color))
    tip.position.y = size
    tip.renderOrder = 11
    const group = new T.Group()
    group.add(line, tip)
    group.quaternion.setFromUnitVectors(v3(Y), v3(axis))
    return group
  })
  constructor(private view: Gallery) {
    const arc = new T.Mesh(new T.TorusGeometry(radius, 0.0009, 8, 128), stroke(0xffda9b, 0.78))
    arc.renderOrder = 10
    this.ring.add(arc)
    for (const sign of [-1, 1]) {
      const handle = dot(0.0078, 0xffedd4)
      handle.position.set(sign * radius, 0, 0)
      this.ring.add(handle)
    }
    for (const [i, g] of this.arrows.entries()) {
      this.tripod.add(g)
      const label = document.createElement('span')
      label.className = 'axis-name'
      label.style.color = ['#f6bc93', '#d4e5d6', '#9dc7ec'][i]
      label.textContent = 'XYZ'[i]
      label.hidden = true
      view.canvas.parentElement!.append(label)
      this.labels.push(label)
    }
    this.root.add(this.ring, this.tripod)
    this.root.visible = false
    this.view.scene.add(this.root)
  }

  pose(b: Bar, pivot: Vec, twist: boolean) {
    this.root.visible = true
    this.ring.visible = twist
    this.tripod.visible = !twist
    this.original = b
    this.target = pivot
    this.center = b.center
    this.ring.position.copy(v3(pivot))
    this.ring.quaternion.setFromRotationMatrix(
      new T.Matrix4().makeBasis(v3(b.along), v3(mul(b.normal, -1)), v3(b.across))
    )
    this.tripod.position.copy(v3(b.center))
    this.endpoints = axes.map((a) => shift(b.center, a, size))
    this.update()
  }
  hide() {
    this.root.visible = false
    this.labels.forEach((e) => {
      e.hidden = true
    })
  }
  update() {
    if (!this.root.visible) return
    this.labels.forEach((e, i) => {
      const p = this.view.project(shift(this.center, axes[i], size + 0.021))
      e.hidden = !this.tripod.visible || p.z > 1 || p.z < -1
      if (!e.hidden) e.style.transform = 'translate(' + p.x + 'px,' + p.y + 'px) translate(-50%,-50%)'
    })
  }
  angle(x: number, y: number) {
    const b = this.original!
    const plane = new T.Plane().setFromNormalAndCoplanarPoint(v3(b.across), v3(this.target))
    const v = this.view.rayAt(x, y).intersectPlane(plane, new T.Vector3())
    if (!v) return undefined
    v.sub(v3(this.target))
    if (v.distanceTo(zero) < 0.033) return undefined
    return { angle: Math.atan2(-v.dot(v3(b.normal)), v.dot(v3(b.along))), r: v.length() }
  }

  // World axis handles use the projection of a known physical length.
  handle(x: number, y: number) {
    const c = this.view.project(this.center)
    const hitRadius = Math.hypot(x - c.x, y - c.y)
    if (hitRadius < 22) return undefined
    let best = 22
    let found: { axis: Vec; dx: number; dy: number } | undefined
    for (const [i, end] of this.endpoints.entries()) {
      const p = this.view.project(end),
        dx = p.x - c.x,
        dy = p.y - c.y
      const len = Math.hypot(dx, dy)
      if (len < 9) continue
      const u = Math.min(1.14, Math.max(0.28, ((x - c.x) * dx + (y - c.y) * dy) / (len * len)))
      const separation = Math.hypot(c.x + u * dx - x, c.y + u * dy - y)
      if (separation < best) {
        best = separation
        found = { axis: axes[i], dx: (size * dx) / (len * len), dy: (size * dy) / (len * len) }
      }
    }
    return found
  }
}
