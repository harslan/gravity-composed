import test from 'node:test'
import { strict as assert } from 'node:assert'
import { readFileSync } from 'node:fs'
import { Motion } from '../film/clock'
import { type Machine, geometry, R, E, COUNT, radial, checkLayout } from '../../src/physics/model'
import { dist, dot, O } from '../../src/physics/math'
import { simulate } from '../../src/physics/drop'
import { modes } from '../../src/audio'
import edit from '../film/edit.json'
import voices from '../evidence/excitations.json'

const close = (x: number, y: number, tol=1e-11) => assert.ok(Math.abs(x-y)<tol,`${x} vs ${y}`)

for(const key of ['A','B','C'] as const) {
  const data = JSON.parse(readFileSync(`layouts/${key}.json`,'utf-8'))
  // Strip the exported history before replay. The independent double-check
  // runs from the same stationary solids with the RK4 step halved.
  const { initial_state, bars, cup } = data
  const machine: Machine = geometry({ initial_state, bars, cup })
  const staticData = JSON.stringify(machine)
  const shot = new Motion(machine)
  const fine = simulate(machine,{dt:.00025})

  test(`${key} starts from rest and discovers all contacts`,()=>{
    checkLayout(machine)
    assert.deepEqual(shot.state(0),{t:0, p:machine.release, v:O})
    assert.equal(shot.run.stop,'settled')
    assert.equal(shot.notes.length,COUNT)
    assert.equal(shot.run.hits.length,COUNT+1)
    assert.equal(fine.hits.length,COUNT+1)
    assert.equal(fine.stop,'settled')
    for(const [i,h] of shot.run.hits.entries()) {
      const reference=fine.hits[i]
      assert.equal(h.bar, i===COUNT?0:i+1)
      assert.equal(h.bar,reference.bar)
      assert.equal(h.feature, i===COUNT?'pad':'playing_face')
      close(h.t,reference.t,2e-8)
      close(h.t,data.events[i].time_s,2e-8)
      close(dist(h.p,data.events[i].marble_center),0,2e-7)
      close(dist(shot.state(h.t).p,h.p),0)
      close(dist(shot.state(h.t).v,h.vout),0)
      close(dist(shot.state(h.t-1e-10).v,h.vin),0,2e-8)
      close(dist(shot.state(h.t+1e-10).v,h.vout),0,2e-8)
      if(i!==COUNT) {
        assert.ok(dot(h.vout,h.n)<=-E*dot(h.vin,h.n))
        const sound=voices[key].attacks[i]
        close(h.t,sound.t)
        assert.equal(sound.bar,h.bar)
        assert.deepEqual(modes(machine.bars[i],h),sound.partials)
      }
    }
  })
  test(`${key} scrubs in arbitrary order with no resets or changed statics`,()=>{
    const order = Array.from({length:edit.frames-edit.releaseFrame},(_,i)=>i/edit.fps)
    const forward = order.map(s=>shot.state(s))
    for(const t of [...order].reverse()) {
      assert.deepEqual(shot.state(t), forward[Math.round(t*edit.fps)])
    }
    for(const h of shot.notes) {
      const trail = shot.trail(h.t+.005,.32)
      assert.ok(trail.some(q=>q.t===h.t && dist(q.p,h.p)<1e-12))
      assert.ok(trail.every(q=>q.t<=h.t+.005))
    }
    assert.equal(JSON.stringify(machine),staticData)
  })
  test(`${key} stays on the pad after landing`,()=>{
    const caught = shot.run.caught!
    assert.ok(caught.entryT<shot.pad.t&&shot.pad.t<caught.restT&&caught.clearance>0)
    for(let t=shot.pad.t;t<caught.restT+.6;t+=.001) {
      const {p}=shot.state(t)
      assert.ok(radial(p,machine.cup)+R<machine.cup.radius)
      close(p[1],machine.cup.floor[1]+R,2e-10)
    }
    assert.deepEqual(shot.state(999).p,caught.rest)
    assert.deepEqual(shot.state(999).v,O)
  })
}

test('a displaced initial velocity is rejected before playback',()=>{
  const altered = JSON.parse(readFileSync('layouts/A.json','utf-8'))
  altered.initial_state.velocity[0] = .001
  assert.throws(()=>geometry(altered),/rest/)
})

