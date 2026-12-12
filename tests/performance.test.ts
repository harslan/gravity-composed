import test from 'node:test'
import assert from 'node:assert/strict'
import { AudioEngine, modes } from '../src/audio'
import { LiveDrop } from '../src/performance'
import { BASE, type Bar, type Hit, geometry, incident, pitch } from '../src/physics/model'
import { type Gallery } from '../src/gallery/gallery'
import solution from '../solution.json'
import history from '../learning_log.json'

class ClockedSynth extends AudioEngine {
  clock = 0
  notes: { bar: Bar; hit: Hit; when: number }[] = []
  override get time() {
    return this.clock
  }
  override impact(hit: Hit, bar: Bar, when: number) {
    assert.ok(when >= this.clock - 1e-9, 'production clock was late for ' + bar.id)
    if (hit.feature === 'playing_face') this.notes.push({ bar, hit, when })
  }
}

test('only CCD callbacks start sound, even with frame stalls or an editorial cut', () => {
  for (const [m, offset] of [
    [BASE, 0],
    [geometry(history.milestones[4]), 11.04],
  ] as const) {
    const audio = new ClockedSynth()
    const driver = new LiveDrop(m, audio, 0, offset)
    assert.equal(audio.notes.length, 0)
    const view = { hit() {} } as unknown as Gallery
    let hits = 0
    for (let j = 0; j <= 1000; j++) {
      audio.clock = j * 0.016
      driver.pump(audio.clock)
      if (j % 17 === 0) hits = driver.present(view, audio.clock, false)
    }
    if (offset) {
      assert.equal(hits, 24)
      assert.deepEqual(
        audio.notes.map((n) => n.bar.id),
        [21, 22, 23, 24]
      )
      assert.equal(driver.run.hits.at(-1)?.feature, 'edge')
    } else {
      assert.equal(hits, 25)
      assert.equal(audio.notes.length, 25)
      assert.equal(driver.run.stop, 'settled')
      assert.deepEqual(driver.run.v, [0, 0, 0])
      audio.notes.forEach(({ bar, hit, when }, i) => {
        assert.equal(hit, driver.run.hits[i])
        assert.ok(Math.abs(when - solution.events[i].time_s) < 1e-9)
        const partials = modes(bar, hit)
        assert.equal(partials.length, 5)
        assert.equal(partials[0].hz, pitch(bar))
        assert.ok(Math.abs(partials[0].hz - solution.score.notes[i].frequency_hz) < 1e-10)
        assert.ok(partials[1].hz / partials[0].hz > 2.75 && partials[1].hz / partials[0].hz < 2.76)
        const v = incident(hit)
        assert.ok(v > 0)
        const softer = modes(bar, { ...hit, vin: [hit.vin[0] * 0.5, hit.vin[1] * 0.5, hit.vin[2] * 0.5] })
        assert.ok(softer[0].amplitude < partials[0].amplitude)
        assert.ok(softer[1].amplitude / softer[0].amplitude < partials[1].amplitude / partials[0].amplitude)
      })
    }
  }
})

test('the presentation honors the pad impact and analytic rollout between irregular renders', () => {
  const audio = new ClockedSynth()
  const drop = new LiveDrop(BASE, audio, 0)
  for (let i = 0; i <= 90; i++) {
    audio.clock = i * 0.165
    drop.pump(audio.clock)
  }
  const { run } = drop,
    pad = run.hits.at(-1)!
  assert.ok(run.caught)
  assert.deepEqual(drop.at(pad.t), pad.p)
  const roll = run.caught
  const m = drop.at((pad.t + roll.restT) * 0.5)
  assert.ok(Math.abs(m[1] - pad.p[1]) < 1e-12)
  const d = Math.hypot(m[0] - pad.p[0], m[2] - pad.p[2])
  assert.ok(d > 0.74 * roll.rollingDistance && d < 0.76 * roll.rollingDistance)
  assert.deepEqual(drop.at(roll.restT), roll.rest)
  assert.deepEqual(drop.at(roll.restT + 5), roll.rest)
  assert.equal(audio.notes.length, 25)
})
