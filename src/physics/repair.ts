import {
  type Vec,
  O,
  Y,
  add,
  mul,
  shift,
  dist,
  sub,
  norm,
  dot,
  cross,
  unit,
  rotate,
  clamp,
  radians,
  Invalid,
  Infeasible,
} from './math'
import {
  type Machine,
  type Bar,
  type Cup,
  BASE,
  COUNT,
  LEAD,
  GRID,
  DUR,
  TICKS,
  NOTES,
  TOL,
  THICKNESS,
  WIDTH,
  E,
  G,
  R,
  PITCH,
  checkLayout,
  half,
  target,
} from './model'
import { fly, bounce, landing } from './dynamics'
import { type Drop, simulate } from './drop'
import { inspectRun } from './audit'

export type Edit =
  | { kind: 'twist'; k: number; angle: number; axis?: Vec }
  | { kind: 'move'; k: number; delta: Vec }
export type Trace = (points: Vec[]) => void

// The same shooting equations, turn preferences and branch choices as the Python
// solver. They construct rigid geometry. No shot is applied to a running drop.
function heading(i: number, phase = 0): Vec {
  for (const [start, bearing, increment] of [
    [20, 445, 6],
    [13, 259, 28],
    [7, 185, 6],
    [5, 118, 18],
    [0, 0, 25],
  ]) {
    if (i < start) continue
    const a = radians(bearing + increment * (i - start)) + phase
    return [Math.cos(a), 0, Math.sin(a)]
  }
  throw new Invalid('Unknown bar')
}
function preferredSpeed(i: number) {
  if (i === 0) return 0.57 / DUR[i]
  if (i === 1) return 2.13
  return (
    { 1: 1.21, 3: 0.26 / DUR[i], 4: (i < 5 ? 0.49 : 0.44) / DUR[i], 8: 0.59 / DUR[i], 6: 0.38 } as Record<
      number,
      number
    >
  )[TICKS[i]]
}
function aim(i: number, v: Vec, phase = 0, scale = 1) {
  // The permitted outgoing states lie on |u - (1-e)v/2| = (1+e)|v|/2.
  const direction = heading(i, phase),
    c = mul(v, 0.5 * (1 - E)),
    rad = 0.5 * (1 + E) * norm(v)
  const along = dot(c, direction),
    plane: Vec = [c[0], 0, c[2]]
  const side2 = Math.max(0, dot(plane, plane) - along ** 2)
  const largest = along + Math.sqrt(Math.max(0, (0.97 * rad) ** 2 - side2))
  const h = Math.min(preferredSpeed(i) * scale, largest)
  const diff = sub(mul(direction, h), plane)
  const dy = Math.sqrt(Math.max(0, rad ** 2 - dot(diff, diff)))
  const u = shift(mul(direction, h), Y, c[1] + (v[1] < 0 ? dy : -dy))
  const n = unit(sub(u, v))
  if (-dot(n, v) < 0.15) throw new Infeasible('Insufficient normal speed at ' + (i + 1))
  return n
}
function place(i: number, p: Vec, n: Vec, phase = 0): Bar {
  let axis = cross(n, heading(i, phase))
  if (norm(axis) < 0.05) axis = cross(n, Y)
  const along = unit(axis)
  return {
    id: i + 1,
    center: shift(p, n, -R - THICKNESS / 2),
    along,
    across: unit(cross(n, along)),
    normal: n,
    length: Math.sqrt(PITCH / NOTES[i].frequency_hz),
    width: WIDTH,
    thickness: THICKNESS,
  }
}
function catchAt(p: Vec, v: Vec): Cup {
  const { roll, distance: d } = landing(v)
  const mid = norm(roll) ? shift(p, roll, (0.5 * d) / norm(roll)) : p
  const needed = R + 0.5 * d + 0.025 + (0.12 * Math.hypot(v[0], v[2])) / Math.max(0.1, -v[1])
  return { ...BASE.cup, floor: shift(mid, Y, -R), radius: Math.max(0.13, needed) }
}
function continueFrom(
  release: Vec,
  prefix: Bar[],
  p: Vec,
  v: Vec,
  t: number,
  phase = 0,
  scale = 1
): Machine {
  const bars = prefix.slice()
  if (bars.length) [p, v] = fly(p, v, LEAD + GRID[bars.length] - t)
  for (let i = bars.length; i < COUNT; i++) {
    const n = aim(i, v, phase, i < COUNT - 1 ? scale : 1)
    bars.push(place(i, p, n, phase))
    ;[p, v] = fly(p, bounce(v, n), DUR[i])
  }
  return { release, bars, cup: catchAt(p, v) }
}

export function baseMachine() {
  const [p, v] = fly(O, O, LEAD)
  return continueFrom(O, [], p, v, LEAD)
}

// Only the solver's own measured paths are sent to the ghost renderer.
export function traced(m: Machine, trace?: Trace, stopAt?: number) {
  if (!trace) return simulate(m, { stopAt })
  const points: Vec[] = []
  let i = 0
  const run = simulate(m, {
    stopAt,
    onSample: (_, p) => {
      if (i++ % 24 === 0) points.push(p)
    },
    onStrike: (h) => points.push(h.p),
  })
  trace([...points, run.p])
  return run
}

function recoverable(e: unknown) {
  if (e instanceof Invalid || e instanceof Infeasible) return e.message
  throw e
}

function finishEdit(old: Machine, release: Vec, prefix: Bar[], trace?: Trace) {
  const k = prefix.length
  // Remove only the suffix for measurement. A finite sphere meets a rotated
  // plane at a slightly different time, even with a locked surface pivot.
  const probe = traced({ release, bars: prefix, cup: old.cup }, trace, k)
  if (
    probe.stop !== 'prefix measured' ||
    probe.hits.length !== k ||
    probe.hits.some(
      (h, i) => h.bar !== i + 1 || h.feature !== 'playing_face' || Math.abs(h.t - LEAD - GRID[i]) > TOL
    )
  )
    throw new Infeasible('Locked prefix not playable through bar ' + k + ': ' + probe.stop)
  const h = probe.hits[k - 1],
    issues: string[] = []
  const fan = [
    [0, 1],
    [28, 1],
    [-28, 1],
    [55, 0.9],
    [-55, 0.9],
    [90, 1.12],
    [-90, 1.12],
    [140, 0.85],
    [-140, 0.85],
    [180, 1],
  ]
  for (const [angle, scale] of fan) {
    try {
      const m = continueFrom(release, prefix, h.p, h.vout, h.t, radians(angle), scale)
      checkLayout(m)
      const result = traced(m, trace)
      const hit = result.hits[k]
      if (hit && hit.bar > 0 && hit.bar <= k && hit.t < LEAD + GRID[k] - TOL) {
        issues.push(result.stop)
        break
      }
      inspectRun(m, result)
      return m
    } catch (e) {
      issues.push(recoverable(e))
      if (k === COUNT) break
    }
  }
  throw new Infeasible('No clean continuation after ' + k + '. First rejection: ' + issues[0])
}

// Used by the pointer preview and the repair itself. The same rotation is
// applied to every basis vector and to the offset from the contact point.
export function twisted(b: Bar, pivot: Vec, angle: number, axis?: Vec): Bar {
  const a = axis ? unit(axis) : b.across
  const turn = (v: Vec) => rotate(v, a, angle)
  return {
    ...b,
    center: add(pivot, turn(sub(b.center, pivot))),
    along: turn(b.along),
    across: turn(b.across),
    normal: turn(b.normal),
  }
}

export const moved = (b: Bar, delta: Vec): Bar => ({ ...b, center: add(b.center, delta) })
export function withBar(m: Machine, b: Bar): Machine {
  const bars = m.bars.slice()
  bars[b.id - 1] = b
  return { ...m, bars }
}

export function twist_repair(
  k: number,
  delta_angle: number,
  m: Machine = BASE,
  axis?: Vec,
  trace?: Trace
): Machine {
  if (!Number.isInteger(k) || k < 1 || k > COUNT || !Number.isFinite(delta_angle))
    throw new Invalid('Bad twist')
  const run = traced(m, trace)
  inspectRun(m, run)
  if (delta_angle === 0) return m
  const locked = twisted(m.bars[k - 1], run.hits[k - 1].point, delta_angle, axis)
  return finishEdit(m, m.release, [...m.bars.slice(0, k - 1), locked], trace)
}

// Minimum-norm damped Newton step, -Jᵀ (J Jᵀ + λI)⁻¹ residual.
// The dense solve is always 3 by 3 even as more upstream bars are admitted.
function leastStep(cols: Vec[], residual: Vec) {
  const lam =
    1e-11 *
    Math.max(
      1,
      cols.reduce((s, c) => s + dot(c, c), 0)
    )
  const [a, b, c] = [0, 1, 2].map(
    (i) =>
      [0, 1, 2].map((j) => cols.reduce((s, col) => s + col[i] * col[j], 0) + (i === j ? lam : 0)) as Vec
  )
  const adj = [cross(b, c), cross(c, a), cross(a, b)]
  const det = dot(a, adj[0])
  if (det <= 0) throw new Infeasible('Singular upstream response')
  const y = adj.map((q) => -dot(q, residual) / det) as Vec
  return cols.map((col) => dot(col, y))
}

type UV = [number, number]
function retarget(m: Machine, actual: Drop, locked: Bar, count: number, uv: UV) {
  const end = locked.id - 1,
    start = end - count,
    initial = actual.hits[start]
  const point = shift(
    shift(target(locked), locked.along, uv[0] * locked.length),
    locked.across,
    uv[1] * locked.width
  )
  const span = LEAD + GRID[end] - initial.t
  if (dist(initial.p, point) > (norm(initial.vin) + 0.5 * G * span) * span + locked.length)
    throw new Infeasible('Target beyond free-flight distance bound')
  const normals = m.bars.slice(start, end).map((b) => b.normal)

  // Ballistic tangent Jacobian as a preconditioner. Every residual and line
  // search is measured using the full drag equations and passive impulses.
  function evaluate(ns: Vec[]) {
    let { p, vin: v, t } = initial
    const bars: Bar[] = []
    let dp: Vec[] = [],
      dvel: Vec[] = []
    for (const [j, n] of ns.entries()) {
      const i = start + j
      if (-dot(v, n) < 0.15) throw new Infeasible('Upstream impact lost')
      const bar = place(i, p, n)
      bars.push(bar)
      const duration = LEAD + GRID[i + 1] - t
      dvel = dvel.map((w) => shift(w, n, -(1 + E) * dot(w, n)))
      for (const axis of [bar.along, bar.across]) {
        dvel.push(mul(add(mul(n, dot(v, axis)), mul(axis, dot(v, n))), -(1 + E)))
        dp.push(O)
      }
      dp = dp.map((a, k) => shift(a, dvel[k], duration))
      ;[p, v] = fly(p, bounce(v, n), duration)
      t = LEAD + GRID[i + 1]
    }
    return { error: sub(p, point), jac: dp, bars, vin: v }
  }

  let state = evaluate(normals)
  for (let iter = 0; iter < 18; iter++) {
    const { error, jac, bars, vin } = state
    if (norm(error) < 2e-11) {
      if (dot(vin, locked.normal) >= -0.15) throw new Infeasible('Moved face would be struck from behind')
      return [...m.bars.slice(0, start), ...bars, locked]
    }
    const step = leastStep(jac, error)
    let factor = Math.min(1, 0.3 / Math.max(1e-15, ...step.map(Math.abs)))
    let improved = false
    for (let j = 0; j < 9; j++) {
      const ns = bars.map((b, i) =>
        unit(shift(shift(b.normal, b.along, factor * step[2 * i]), b.across, factor * step[2 * i + 1]))
      )
      try {
        const candidate = evaluate(ns)
        if (norm(candidate.error) < norm(error)) {
          state = candidate
          improved = true
          break
        }
      } catch (e) {
        if (!(e instanceof Infeasible)) throw e
      }
      factor *= 0.5
    }
    if (!improved) break
  }
  throw new Infeasible('Upstream solve stalled at ' + norm(state.error).toPrecision(5) + ' m')
}

function firstBounce(m: Machine, locked: Bar) {
  // With only two adjustable angles, search the finite locked face for a
  // point whose required launch is on the first impact's restitution sphere.
  const [p, v] = fly(m.release, O, LEAD)
  const center = mul(v, (1 - E) / 2),
    radius = (norm(v) * (1 + E)) / 2
  function signed(a: number, b: number, duration: number): [number, Vec] {
    const point = shift(
      shift(target(locked), locked.along, a * locked.length),
      locked.across,
      b * locked.width
    )
    let proposal = shift(mul(sub(point, p), 1 / duration), Y, 0.5 * G * duration)
    for (let i = 0; i < 8; i++) {
      const error = sub(point, fly(p, proposal, duration)[0])
      if (norm(error) < 1e-12) break
      proposal = shift(proposal, error, 1 / duration)
    }
    return [dist(proposal, center) - radius, proposal]
  }
  for (const dt of [0, 0.005, -0.005, 0.01, -0.01]) {
    const duration = DUR[0] + dt
    const [f0, u0] = signed(0, 0, duration)
    if (Math.abs(f0) < 1e-11) return [place(0, p, unit(sub(u0, v))), locked]
    for (const limit of [0.4, 0.495]) {
      for (const [a, b] of [
        [1, 0],
        [-1, 0],
        [0, 1],
        [0, -1],
        [1, -1],
        [-1, 1],
        [1, 1],
        [-1, -1],
      ]) {
        let hi = limit
        let [fh] = signed(a * hi, b * hi, duration)
        if (f0 * fh > 0) continue
        let lo = 0,
          fl = f0
        for (let i = 0; i < 44; i++) {
          const frac = clamp(fl / (fl - fh), 0.08, 0.92),
            z = lo + frac * (hi - lo)
          const [f, u] = signed(a * z, b * z, duration)
          if (Math.abs(f) < 1e-11) return [place(0, p, unit(sub(u, v))), locked]
          if (f * fl <= 0) {
            hi = z
            fh = f
          } else {
            lo = z
            fl = f
          }
        }
      }
    }
  }
  throw new Infeasible('Outside one-bounce reach from fixed release')
}

export function move_repair(k: number, delta_pos: Vec, m: Machine = BASE, trace?: Trace): Machine {
  if (
    !Number.isInteger(k) ||
    k < 1 ||
    k > COUNT ||
    delta_pos.length !== 3 ||
    !delta_pos.every(Number.isFinite)
  )
    throw new Invalid('Bad move')
  const locked = moved(m.bars[k - 1], delta_pos)
  if (norm(delta_pos) === 0) {
    inspectRun(m, simulate(m))
    return m
  }
  if (k === 1) return finishEdit(m, add(m.release, delta_pos), [locked], trace)
  const point = target(locked)
  if (point[1] - norm(half(locked)) >= m.release[1])
    throw new Infeasible('Above available gravitational head')
  const reach = 0.5 * G * (LEAD + GRID[k - 1] + TOL) ** 2
  if (dist(point, m.release) > reach + norm(half(locked))) throw new Infeasible('Too far to reach on time')
  if (k === 2) return finishEdit(m, m.release, firstBounce(m, locked), trace)
  const actual = traced(m, trace)
  inspectRun(m, actual)
  const counts = [...new Set([2, 3, 4, 6, 9, 14, 24].map((n) => Math.min(k - 1, n)))]
  const alternatives: UV[] = [
    [-0.35, 0],
    [0.35, 0],
    [0, -0.35],
    [0, 0.35],
    [-0.4, 0.38],
    [0.4, -0.38],
    [-0.4, -0.38],
    [0.4, 0.38],
  ]
  const tried = new Set<string>()
  let failure = ''
  function attempt(count: number, uv: UV) {
    tried.add([count, ...uv].join(','))
    const prefix = retarget(m, actual, locked, count, uv)
    return finishEdit(m, m.release, prefix, trace)
  }
  for (const count of counts) {
    try {
      return attempt(count, [0, 0])
    } catch (e) {
      failure = recoverable(e)
      if (failure.includes('repeat hit')) {
        for (const uv of alternatives) {
          try {
            return attempt(count, uv)
          } catch (err) {
            failure = recoverable(err)
          }
        }
      }
    }
  }
  for (const count of counts.reverse()) {
    for (const uv of alternatives) {
      if (tried.has([count, ...uv].join(','))) continue
      try {
        return attempt(count, uv)
      } catch (e) {
        failure = recoverable(e)
      }
    }
  }
  throw new Infeasible('Cannot recover bar ' + k + ' from the fixed release: ' + failure)
}

export function repair(m: Machine, edit: Edit, trace?: Trace) {
  return edit.kind === 'twist'
    ? twist_repair(edit.k, edit.angle, m, edit.axis, trace)
    : move_repair(edit.k, edit.delta, m, trace)
}
