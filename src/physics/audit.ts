import {
  COUNT,
  DUR,
  GRID,
  E,
  G,
  MASS,
  MU,
  R,
  LEAD,
  TOL,
  radial,
  incident,
  type Hit,
  type Machine,
  checkLayout,
} from './model'
import { type Drop, simulate } from './drop'
import { energy } from './dynamics'
import { dist, sub, dot, mul, cross, shift, norm, O, Y, requirePhysics as check } from './math'

export function prefixCount(hits: Hit[], at = Infinity) {
  let count = 0
  for (const h of hits) {
    if (h.t > at || h.bar !== count + 1 || h.feature !== 'playing_face') break
    count++
  }
  return count
}

// Post-flight audit. None of these score checks feed back into dynamics.
export function inspectRun(m: Machine, run: Drop) {
  const { hits, caught: c } = run
  check(run.stop === 'settled' && !!c, 'Catch failed: ' + run.stop)
  check(
    hits.length === COUNT + 1 && prefixCount(hits) === COUNT && hits[COUNT].bar === 0,
    'Incorrect sequence'
  )
  let lastT = 0,
    p = m.release,
    v = O,
    margin = Infinity,
    airLoss = 0,
    barLoss = 0
  const errors: number[] = []
  for (const [i, h] of hits.entries()) {
    check(
      h.t > lastT && [...h.p, ...h.point, ...h.vin, ...h.vout, ...h.n, h.t].every(Number.isFinite),
      'Invalid event'
    )
    check(Math.abs(h.t - LEAD - GRID[i]) <= TOL && Math.abs(h.t - hits[0].t - GRID[i]) <= TOL, 'Off grid')
    check(!i || Math.abs(h.t - lastT - DUR[i - 1]) <= TOL, 'Incorrect interval')
    const loss = energy(p, v) - energy(h.p, h.vin)
    check(loss > 0, 'Airborne energy failed to dissipate')
    airLoss += loss
    check(dist(shift(h.p, h.n, -R), h.point) < 3e-10, 'Incorrect sphere offset')
    if (h.bar) {
      const b = m.bars[i],
        rel = sub(h.point, b.center)
      const edge = Math.min(
        b.length / 2 - Math.abs(dot(rel, b.along)),
        b.width / 2 - Math.abs(dot(rel, b.across))
      )
      check(
        dist(h.n, b.normal) < 1e-12 && Math.abs(dot(rel, b.normal) - b.thickness / 2) < 3e-10 && edge > 0,
        'Wrong face'
      )
      margin = Math.min(margin, edge)
      const before = incident(h),
        after = dot(h.vout, h.n)
      check(
        before > 0 && after > 0 && after <= E * before && Math.abs(after - E * before) < 1e-12,
        'Restitution bound exceeded'
      )
      check(dist(shift(h.vin, h.n, (1 + E) * before), h.vout) < 2e-12, 'Tangential impulse')
      const dissipated = 0.5 * MASS * (dot(h.vin, h.vin) - dot(h.vout, h.vout))
      check(
        dissipated > 0 && Math.abs(dissipated - 0.5 * MASS * (1 - E ** 2) * before ** 2) < 2e-12,
        'Impact energy loss'
      )
      barLoss += dissipated
      errors.push((h.t - LEAD - GRID[i]) * 1000)
    } else {
      check(
        h.feature === 'pad' &&
          dist(h.n, Y) === 0 &&
          h.vin[1] < 0 &&
          Math.abs(h.point[1] - m.cup.floor[1]) < 3e-10,
        'Missed pad'
      )
    }
    p = h.p
    v = h.vout
    lastT = h.t
  }
  const pad = hits[COUNT],
    cup = m.cup
  check(hits[COUNT - 1].t < c.entryT && c.entryT < pad.t && pad.t <= c.restT, 'Catch chronology')
  check(Math.abs(c.entryT - LEAD - GRID[COUNT]) <= TOL, 'Entry off grid')
  check(Math.abs(c.entry[1] - cup.floor[1] - cup.depth) < 3e-10 && c.clearance > 0, 'Entry clearance')
  check(
    [c.entry, pad.p, c.rest].every((pos) => radial(pos, cup) + R < cup.radius) &&
      Math.abs(c.rest[1] - cup.floor[1] - R) < 3e-10,
    'Roll left cup'
  )
  check(norm(sub(v, mul(cross(c.spin, Y), R))) < 1e-11, 'Unexpected pad slip')
  check(norm(sub(v, [pad.vin[0], 0, pad.vin[2]])) <= -MU * pad.vin[1], 'Excessive pad friction')
  check(dist(c.rest, run.p) < 1e-12 && run.t === c.restT && norm(run.v) === 0, 'Rest state mismatch')
  const rollLoss = MASS * (0.5 * dot(v, v) + 0.2 * R ** 2 * dot(c.spin, c.spin))
  const padLoss = 0.5 * MASS * dot(pad.vin, pad.vin) - rollLoss
  const drop = m.release[1] - c.rest[1]
  check(
    padLoss > 0 && Math.abs(MASS * G * drop - airLoss - barLoss - padLoss - rollLoss) < 1e-9,
    'Energy budget'
  )
  return {
    rmse: Math.sqrt(errors.reduce((s, x) => s + x * x, 0) / COUNT),
    max: Math.max(...errors.map(Math.abs)),
    drop,
    margin,
  }
}

export function verify(m: Machine) {
  const gap = checkLayout(m)
  const run = simulate(m)
  return { run, gap, ...inspectRun(m, run) }
}
