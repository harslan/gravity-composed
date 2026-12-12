import * as T from 'three'
import { type Vec, O, sub, shift, norm, clamp, radians } from './physics/math'
import { type Bar, COUNT, NOTES } from './physics/model'
import { type Edit, moved, twisted } from './physics/repair'
import { Gizmo, axes } from './gallery/gizmo'
import { v3, tuple } from './gallery/camera'
import { type Gallery } from './gallery/gallery'
import { type Director } from './director'
import { $, label, pressed, toast } from './interface'

interface Drag {
  id: number
  x: number
  y: number
  lastX: number
  lastY: number
  action: 'orbit' | 'move' | 'twist'
  changed: boolean
  startAngle?: number
  handle?: ReturnType<Gizmo['handle']>
  plane?: T.Plane
  anchor?: Vec
  edit?: Edit
  target: number
  overBall: boolean
}
interface Selection {
  original: Bar
  pivot: Vec
  edit: Edit
  bar: Bar
}
const two = (n: number) => String(n).padStart(2, '0')

export class Editor {
  private view: Gallery
  private gizmo: Gizmo
  private selection?: Selection
  private drag?: Drag
  private lastKind: Edit['kind'] = 'twist'
  private touches = new Map<number, [number, number]>()
  private pinch = 0

  constructor(private app: Director) {
    this.view = app.view
    this.gizmo = new Gizmo(this.view)
    app.onClearEditor = () => this.clear()
    app.onRestoreEditor = (p) => this.select(p.edit.k, p.edit)
    $.twist.onclick = () => this.switchTool('twist')
    $.move.onclick = () => this.switchTool('move')
    $.prev.onclick = () => this.cycle(-1)
    $.next.onclick = () => this.cycle(1)
    $.deselect.onclick = () => app.selectAll()
    $.canvas.addEventListener('pointerdown', (e) => this.down(e))
    $.canvas.addEventListener('pointermove', (e) => this.pointer(e))
    $.canvas.addEventListener('pointerup', (e) => this.up(e))
    $.canvas.addEventListener('pointercancel', (e) => this.up(e, true))
    $.canvas.addEventListener('pointerleave', () => {
      if (!this.drag) this.hideTag()
    })
    $.canvas.addEventListener(
      'wheel',
      (e) => {
        e.preventDefault()
        if (this.app.mode !== 'demo' && !this.drag) this.view.rig.zoom(e.deltaY)
      },
      { passive: false }
    )
    window.addEventListener('keydown', (e) => this.key(e))
  }

  private clear() {
    this.selection = undefined
    this.drag = undefined
    this.gizmo.hide()
    this.hideTag()
    $.tools.hidden = true
    $.root.classList.remove('tuning')
    this.view.selected = 0
  }

  private select(k: number, existing?: Edit) {
    const pivot = this.app.select(k)
    const b = this.app.good.bars[k - 1]
    const edit: Edit =
      existing ??
      (this.lastKind === 'twist' ? { kind: 'twist', k, angle: 0 } : { kind: 'move', k, delta: O })
    this.selection = { original: b, pivot, bar: b, edit }
    this.lastKind = edit.kind
    $.tools.hidden = false
    $.root.classList.add('tuning')
    label($.bar, two(k) + ' ' + NOTES[k - 1].note)
    this.preview(edit, false)
    this.view.frame = { kind: 'edit', bar: this.selection.bar, mode: edit.kind }
    this.showTool()
  }
  private cycle(d: number) {
    this.select((((this.selection?.edit.k ?? 1) - 1 + d + COUNT) % COUNT) + 1)
  }
  private switchTool(mode: Edit['kind']) {
    const s = this.selection
    if (!s || s.edit.kind === mode) return
    toast()
    this.lastKind = mode
    const k = s.edit.k
    this.preview(mode === 'twist' ? { kind: mode, k, angle: 0 } : { kind: mode, k, delta: O }, false)
    this.view.frame = { kind: 'edit', bar: s.original, mode }
    this.view.rig.reset()
    this.showTool()
  }
  private showTool() {
    const twist = this.selection!.edit.kind === 'twist'
    pressed($.twist, twist)
    pressed($.move, !twist)
    label($.hint, twist ? 'Drag the ring · Release to drop' : 'Drag the bar or an axis · Release to drop')
  }

  private preview(edit: Edit, measure = true) {
    const s = this.selection!
    s.edit = edit
    s.bar = edit.kind === 'twist' ? twisted(s.original, s.pivot, edit.angle) : moved(s.original, edit.delta)
    this.view.previewBar(s.bar)
    this.gizmo.pose(s.bar, s.pivot, edit.kind === 'twist')
    if (measure) {
      const value =
        edit.kind === 'twist'
          ? ((edit.angle * 180) / Math.PI).toFixed(1) + '°'
          : edit.delta.map((n, i) => 'XYZ'[i] + ' ' + (n * 100).toFixed(1)).join('   ') + ' cm'
      label($.hint, value)
    }
  }
  private commit() {
    const s = this.selection!
    if (s.edit.kind === 'twist' ? Math.abs(s.edit.angle) < 1e-6 : norm(s.edit.delta) < 1e-6) {
      this.showTool()
      return
    }
    this.app.breakWith(s.edit, s.bar)
  }

  private overBall(x: number, y: number) {
    if (!this.view.ballVisible || this.app.playing) return false
    const center = this.view.project(this.view.ballPosition)
    return center.z < 1 && center.z > -1 && Math.hypot(center.x - x, center.y - y) < 22
  }
  private down(e: PointerEvent) {
    if (e.button !== 0) return
    if (this.app.mode === 'demo') {
      this.app.home()
      return
    }
    if (this.app.mode === 'solving') return
    this.app.audio.unlock()
    const x = e.clientX,
      y = e.clientY
    $.canvas.setPointerCapture(e.pointerId)
    this.touches.set(e.pointerId, [x, y])
    if (this.touches.size > 1) {
      this.pinch = this.fingerGap()
      if (this.drag?.edit && this.selection) this.preview(this.drag.edit)
      this.drag = undefined
      return
    }
    this.hideTag()
    const d: Drag = {
      id: e.pointerId,
      x,
      y,
      lastX: x,
      lastY: y,
      changed: false,
      action: 'orbit',
      target: this.view.pick(x, y, e.pointerType !== 'mouse'),
      overBall: this.overBall(x, y),
    }
    this.drag = d
    const s = this.selection
    if (!s) return
    d.edit = s.edit
    const b = s.bar
    const center = this.view.project(b.center)
    const distance = Math.hypot(x - center.x, y - center.y)
    if (s.edit.kind === 'twist') {
      const ring = this.gizmo.angle(x, y)
      if (ring && Math.abs(ring.r - 0.197) < 0.063) {
        d.action = 'twist'
        d.startAngle = ring.angle
      } else if (distance < 36 || d.target === b.id) d.action = 'twist'
    } else {
      d.handle = this.gizmo.handle(x, y)
      if (!d.handle && d.target !== b.id && distance > 40) return
      d.action = 'move'
      const facing = this.view.camera.getWorldDirection(new T.Vector3())
      d.plane = new T.Plane().setFromNormalAndCoplanarPoint(facing, v3(b.center))
      const point = this.view.rayAt(x, y).intersectPlane(d.plane, new T.Vector3())
      if (point) d.anchor = tuple(point)
    }
  }
  private fingerGap() {
    const [a, b] = [...this.touches.values()]
    return Math.max(1, Math.hypot(a[0] - b[0], a[1] - b[1]))
  }

  private pointer(e: PointerEvent) {
    const x = e.clientX,
      y = e.clientY
    if (this.touches.has(e.pointerId)) this.touches.set(e.pointerId, [x, y])
    if (this.touches.size > 1) {
      const next = this.fingerGap()
      this.view.rig.zoom(Math.log(this.pinch / next) / 0.0012)
      this.pinch = next
      return
    }
    const d = this.drag
    if (!d) {
      if (e.pointerType === 'mouse' && this.app.mode !== 'demo') this.hover(x, y)
      return
    }
    if (d.id !== e.pointerId) return
    const dx = x - d.x,
      dy = y - d.y
    if (!d.changed && Math.hypot(dx, dy) < 3) return
    d.changed = true
    $.canvas.style.cursor = 'grabbing'
    if (d.action === 'orbit') {
      this.view.rig.orbit(x - d.lastX, y - d.lastY)
      d.lastX = x
      d.lastY = y
      return
    }
    const edit = d.edit!
    const bar = this.selection!.original
    if (edit.kind === 'twist') {
      const ring = this.gizmo.angle(x, y)
      let angle = edit.angle + (dx * 0.34 - dy) * 0.005
      if (d.startAngle !== undefined && ring) {
        // Angle is measured in the displayed basis, which turns with us.
        const current = this.selection!.edit
        const raw = ring.angle - d.startAngle + (current.kind === 'twist' ? current.angle - edit.angle : 0)
        angle = edit.angle + Math.atan2(Math.sin(raw), Math.cos(raw))
      }
      this.preview({ ...edit, angle: clamp(angle, -Math.PI * 0.48, Math.PI * 0.48) })
    } else {
      let delta = edit.delta
      if (d.handle) {
        const h = d.handle
        delta = shift(delta, h.axis, h.dx * dx + h.dy * dy)
      } else if (e.shiftKey) {
        delta = shift(delta, tuple(this.view.camera.getWorldDirection(new T.Vector3())), dy * 0.0017)
      } else if (d.plane && d.anchor) {
        const end = this.view.rayAt(x, y).intersectPlane(d.plane, new T.Vector3())
        if (end) delta = shift(delta, sub(tuple(end), d.anchor), 1)
      }
      this.preview({ kind: 'move', k: bar.id, delta })
    }
    toast()
  }

  private up(e: PointerEvent, cancel = false) {
    this.touches.delete(e.pointerId)
    if ($.canvas.hasPointerCapture(e.pointerId)) $.canvas.releasePointerCapture(e.pointerId)
    const d = this.drag
    if (!d || d.id !== e.pointerId) return
    this.drag = undefined
    $.canvas.style.cursor = ''
    if (cancel) {
      if (d.edit && this.selection) {
        this.preview(d.edit, false)
        this.showTool()
      }
      return
    }
    if (d.changed) {
      if (d.action !== 'orbit' && this.selection) this.commit()
      return
    }
    if (d.overBall && !this.app.selecting) {
      this.app.drop()
      return
    }
    if (d.target && d.target !== this.selection?.bar.id && !this.app.playing) this.select(d.target)
    else if (this.app.mode === 'choosing') this.app.notice('SELECT A BAR · DRAG TO ORBIT')
  }

  private hideTag() {
    $.tag.hidden = $.release.hidden = true
    this.view.hover = 0
    $.canvas.style.cursor = ''
  }
  private hover(x: number, y: number) {
    this.hideTag()
    if (this.app.playing || this.app.mode === 'solving') return
    if (this.selection) {
      const ring = this.gizmo.angle(x, y)
      const hot =
        this.selection.edit.kind === 'twist'
          ? ring && Math.abs(ring.r - 0.197) < 0.06
          : this.gizmo.handle(x, y)
      if (hot || this.view.pick(x, y)) $.canvas.style.cursor = 'grab'
      return
    }
    if (!this.app.selecting && this.overBall(x, y)) {
      $.canvas.style.cursor = 'pointer'
      $.release.hidden = false
      const p = this.view.project(this.view.ballPosition)
      $.release.style.left = p.x + 'px'
      $.release.style.top = p.y - 23 + 'px'
      return
    }
    const id = this.view.pick(x, y)
    if (!id) return
    this.view.hover = id
    $.canvas.style.cursor = 'pointer'
    label($.tag, two(id) + ' · ' + NOTES[id - 1].note)
    $.tag.hidden = false
    $.tag.style.left = clamp(x, 50, innerWidth - 50) + 'px'
    $.tag.style.top = Math.max(48, y - 20) + 'px'
  }
  private key(e: KeyboardEvent) {
    if ($.journal.open || e.metaKey || e.altKey || e.ctrlKey) return
    if (e.key === 'Escape') {
      this.app.home()
      return
    }
    if (this.app.mode === 'demo') return
    if (e.code === 'Space' && !(e.target instanceof HTMLButtonElement)) {
      e.preventDefault()
      if (!e.repeat && !this.app.selecting) this.app.drop()
      return
    }
    if (!this.app.selecting) return
    if (e.key === '[' || e.key === ']') {
      this.cycle(e.key === '[' ? -1 : 1)
      return
    }
    if (e.key === 't' || e.key === 'm') {
      this.switchTool(e.key === 't' ? 'twist' : 'move')
      return
    }
    if (e.key.startsWith('Arrow') || e.key === 'PageUp' || e.key === 'PageDown') {
      e.preventDefault()
      if (!this.selection) {
        this.select(1)
        return
      }
      const d = this.selection.edit
      const positive = ['ArrowRight', 'ArrowUp', 'PageUp'].includes(e.key)
      const step = positive ? 1 : -1
      if (d.kind === 'twist') {
        this.preview({ ...d, angle: clamp(d.angle + radians(step * 2), -1.5, 1.5) })
      } else {
        const direction = e.key.startsWith('Page')
          ? 2
          : e.key === 'ArrowLeft' || e.key === 'ArrowRight'
            ? 0
            : 1
        this.preview({ ...d, delta: shift(d.delta, axes[direction], step * 0.02) })
      }
      label($.hint, $.hint.textContent + ' · Enter to drop')
      $.canvas.focus({ preventScroll: true })
    }
    if (e.key === 'Enter' && this.selection && e.target === $.canvas) this.commit()
  }

  update() {
    this.gizmo.update()
  }
}
