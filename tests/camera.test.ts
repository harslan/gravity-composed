import test from 'node:test'
import assert from 'node:assert/strict'
import { Box3, Matrix4, Ray, Vector3 } from 'three'
import { CameraRig, v3 } from '../src/gallery/camera'
import type { Gallery } from '../src/gallery/gallery'
import { BASE, R, half } from '../src/physics/model'
import { AudioEngine } from '../src/audio'
import { LiveDrop } from '../src/performance'

Object.defineProperty(globalThis, 'matchMedia', { value: () => ({ matches: false }) })
const viewports = [
  [1440, 900],
  [1366, 768],
  [1024, 768],
  [812, 375],
  [768, 1024],
  [390, 844],
  [320, 568],
]
const boxes = BASE.bars.map((b) => {
  const r = v3(half(b))
  return {
    id: b.id,
    bounds: new Box3(r.clone().negate(), r),
    local: new Matrix4()
      .makeBasis(v3(b.along), v3(b.across), v3(b.normal))
      .setPosition(...b.center)
      .invert(),
  }
})

test('overview separates all 25 centers and keeps the release and cup on screen', () => {
  for (const [w, h] of viewports) {
    const rig = new CameraRig()
    rig.resize(w, h)
    rig.update(BASE, { kind: 'overview' }, 0, true)
    const points = [BASE.release, ...BASE.bars.map((b) => b.center), BASE.cup.floor]
    const projected = points.map((p) => v3(p).project(rig.camera))
    for (const [i, p] of projected.entries()) {
      assert.ok(Math.abs(p.y) < 0.82 && Math.abs(p.x) < 1 && Math.abs(p.z) < 1)
      for (const q of projected.slice(0, i)) {
        assert.ok(Math.hypot((p.x - q.x) * w, (p.y - q.y) * h) / 2 > 3, 'Unpickable at ' + w + '×' + h)
      }
    }
  }
})

test('follow keeps a sightline to the nominal marble at 60 Hz', () => {
  const scratch = new Vector3(),
    ray = new Ray(),
    localRay = new Ray()
  for (const [w, h] of viewports) {
    const rig = new CameraRig()
    rig.resize(w, h)
    const live = new LiveDrop(BASE, new AudioEngine(), 0)
    const scene = { hit() {} } as unknown as Gallery
    for (let frame = 0; frame / 60 <= live.end && frame <= 900; frame++) {
      const t = frame / 60
      live.present(scene, t, false)
      rig.update(BASE, scene.frame, 1 / 60, !frame)
      const ball = v3(scene.ballPosition)
      const xy = ball.clone().project(rig.camera)
      assert.ok(Math.abs(xy.x) < 0.95 && Math.abs(xy.y) < 0.8)
      const distance = ball.distanceTo(rig.camera.position)
      ray.set(rig.camera.position, ball.sub(rig.camera.position).normalize())
      for (const bar of boxes) {
        localRay.copy(ray).applyMatrix4(bar.local)
        const contact = localRay.intersectBox(bar.bounds, scratch)
        if (contact)
          assert.ok(
            contact.distanceTo(localRay.origin) > distance - R,
            'Bar ' + bar.id + ' blocked the marble at ' + t + 's on ' + w + '×' + h
          )
      }
    }
    assert.equal(live.run.stop, 'settled')
  }
})
