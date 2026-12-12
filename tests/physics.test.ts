import test from 'node:test'
import assert from 'node:assert/strict'
import solution from '../solution.json'
import history from '../learning_log.json'
import twist from '../verification/twist_solution.json'
import move from '../verification/move_solution.json'
import stress from '../verification/stress_report.json'
import { type Vec, O, Y, dist, dot, radians, shift, Infeasible } from '../src/physics/math'
import {
  BASE,
  DT,
  E,
  R,
  checkLayout,
  distanceBox,
  geometry,
  incident,
  pitch,
  type Bar,
  type Hit,
} from '../src/physics/model'
import { Drop, simulate } from '../src/physics/drop'
import { inspectRun, prefixCount, verify } from '../src/physics/audit'
import { rk4 } from '../src/physics/dynamics'
import { closestBox, firstContact, roots } from '../src/physics/ccd'
import { baseMachine, move_repair, twist_repair, withBar } from '../src/physics/repair'

const near = (a: number, b: number, tol = 2e-10) => assert.ok(Math.abs(a - b) <= tol, a + ' ≠ ' + b)
const vector = (a: Vec, b: number[], tol = 2e-9) => near(dist(a, b as Vec), 0, tol)
function compare(r: Drop, d: { events: typeof solution.events; termination: typeof solution.termination }) {
  assert.equal(r.hits.length, d.events.length)
  for (const [i, h] of r.hits.entries()) {
    const e = d.events[i]
    assert.equal(h.bar, e.bar_id ?? 0)
    assert.equal(h.feature, e.feature)
    near(h.t, e.time_s)
    vector(h.p, e.marble_center)
    vector(h.point, e.contact_point)
    vector(h.vin, e.velocity_before)
    vector(h.vout, e.velocity_after)
    vector(h.n, e.normal)
    if (h.bar) assert.ok(dot(h.vout, h.n) <= E * incident(h))
  }
  assert.equal(r.stop, d.termination.reason)
  near(r.t, d.termination.time_s)
  vector(r.p, d.termination.position)
}

test('RK4 at both step sizes and a variable rendering cadence reproduce the Python and Decimal-audited solution', () => {
  const { run, rmse, margin, drop, gap } = verify(BASE)
  compare(run, solution)
  assert.equal(run.steps, solution.verification.rk4_steps)
  near(rmse, solution.verification.timing_rmse_ms, 1e-8)
  near(drop, solution.verification.drop_height_m)
  near(margin, solution.verification.min_edge_margin_m)
  near(gap, solution.verification.min_bar_separating_gap_m)
  near(run.caught!.entryT, solution.catch.entry_time_s)
  near(run.caught!.rollingDistance, solution.catch.rolling_distance_m)
  near(run.caught!.clearance, solution.catch.min_wall_clearance_bound_m)
  vector(run.caught!.spin, solution.catch.spin_after_impact_rad_s)
  assert.deepEqual(run.v, O)
  const half = simulate(BASE, { dt: DT / 2 })
  inspectRun(BASE, half)
  compare(half, solution)
  const strikes: Hit[] = []
  const live = new Drop(BASE, { onStrike: (h) => strikes.push(h) })
  for (let i = 0, t = 0; t < 16; i++) {
    t += [0.008, 0.017, 0.107, 0.023, 0.014][i % 5]
    live.advanceTo(t)
    assert.ok(live.t <= t + 1e-10)
  }
  compare(live, solution)
  assert.deepEqual(live.hits, run.hits)
  assert.deepEqual(strikes, run.hits.slice(0, -1))
  strikes.forEach((h, i) => near(pitch(BASE.bars[h.bar - 1]), solution.score.notes[i].frequency_hz))
})

test('all eight milestone geometries reproduce the original failures, including the edge of 25', () => {
  for (const d of history.milestones) {
    const m = geometry(d),
      r = simulate(m)
    compare(r, d)
    assert.equal(prefixCount(r.hits), d.notes_hit)
    checkLayout(m)
    if (d.failure_cause) assert.throws(() => inspectRun(m, r))
    else inspectRun(m, r)
    if (d.notes_hit === 24) assert.equal(r.hits.at(-1)?.feature, 'edge')
  }
})

test('CCD includes grazing roots, edges, corners and intervening bars', () => {
  const b: Bar = {
    id: 1,
    center: O,
    along: [1, 0, 0],
    across: [0, 0, 1],
    normal: [0, -1, 0],
    length: 0.26,
    width: 0.085,
    thickness: 0.009,
  }
  assert.deepEqual(roots([0.25, -1, 1]), [0.5])
  assert.throws(() => rk4(O, O, 0.000501))
  for (const z of [0, 0.006]) {
    const d = Math.sqrt(0.01499 ** 2 - z ** 2) / Math.sqrt(2)
    const p: Vec = [-0.13 - d - 0.001, -0.0045 - d + 0.001, z ? 0.0425 + z : 0],
      v: Vec = [4, -4, 0]
    const [q, w] = rk4(p, v, DT)
    const { s, obj } = firstContact(p, v, q, w, DT, [b])
    assert.ok(distanceBox(p, b) > R && distanceBox(q, b) > R && s > 0 && s < 0.5 && obj === b)
    assert.equal(closestBox(rk4(p, v, s * DT)[0], b).feature, z ? 'corner' : 'edge')
  }
  const blocker: Bar = {
    ...BASE.bars[19],
    center: shift(O, Y, -0.19),
    along: [1, 0, 0],
    across: [0, 0, -1],
    normal: Y,
  }
  const m = withBar(BASE, blocker),
    r = simulate(m)
  assert.equal(r.hits[0].bar, 20)
  assert.throws(() => inspectRun(m, r))
  assert.throws(() => checkLayout(withBar(BASE, { ...BASE.bars[1], center: BASE.bars[0].center })))
})

test('the two locked repairs reproduce the Python example geometries and trajectories', () => {
  for (const [a, b] of [
    [baseMachine(), solution],
    [twist_repair(11, radians(8)), twist],
    [move_repair(14, [0.1, 0.05, 0.1]), move],
  ] as const) {
    compare(verify(a).run, b)
    for (const [i, bar] of a.bars.entries()) {
      vector(bar.center, b.bars[i].center)
      vector(bar.normal, b.bars[i].normal)
      vector(bar.along, b.bars[i].length_axis)
      vector(bar.across, b.bars[i].width_axis)
    }
    vector(a.cup.floor, b.cup.floor_center)
  }
  const before = JSON.stringify(BASE)
  assert.throws(() => move_repair(14, [0, 12, 0]), Infeasible)
  assert.equal(JSON.stringify(BASE), before)
})

test('150 Python stress cases preserve the edit and recover all 25 notes plus the cup', () => {
  assert.equal(stress.length, 150)
  for (const c of stress) {
    const k = c.bar_id,
      d = c.delta
    const m = typeof d === 'number' ? twist_repair(k, d) : move_repair(k, d as Vec)
    const { run, max, margin, rmse } = verify(m)
    if (typeof d === 'number') {
      assert.deepEqual(m.bars.slice(0, k - 1), BASE.bars.slice(0, k - 1))
      near(dot(m.bars[k - 1].normal, BASE.bars[k - 1].normal), Math.cos(d))
    } else {
      const b = BASE.bars[k - 1]
      vector(m.bars[k - 1].center, shift(b.center, d as Vec, 1))
      assert.deepEqual(m.bars[k - 1].normal, b.normal)
      assert.deepEqual(
        m.bars.slice(0, k - 1).flatMap((bar, i) => (bar === BASE.bars[i] ? [] : [i + 1])),
        c.upstream_bars
      )
    }
    near(run.hits[k - 1].t, c.locked_hit_time_s)
    near(max, c.max_abs_error_ms, 1e-6)
    near(margin, c.min_edge_margin_m)
    near(rmse, c.timing_rmse_ms, 1e-6)
    near(m.cup.radius, c.cup.inner_radius)
    vector(m.cup.floor, c.cup.floor_center)
    near(run.t, c.settled_at_s)
  }
})
