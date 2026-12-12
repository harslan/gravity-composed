import solution from '../../solution.json'
import { type Vec, cross, dot, dist, norm, shift, sub, unit, requirePhysics as check } from './math'

export interface Bar {
  id: number
  center: Vec
  along: Vec
  across: Vec
  normal: Vec
  length: number
  width: number
  thickness: number
}
export interface Cup {
  floor: Vec
  radius: number
  depth: number
  wall: number
  base: number
}
export interface Machine {
  release: Vec
  bars: Bar[]
  cup: Cup
}
export type Solid = Bar | Cup
export type Feature = 'playing_face' | 'face' | 'edge' | 'corner' | 'pad'
export interface Hit {
  bar: number // Zero denotes the cup pad.
  feature: Feature
  t: number
  p: Vec
  point: Vec
  n: Vec
  vin: Vec
  vout: Vec
}
export interface Catch {
  entryT: number
  entry: Vec
  clearance: number
  spin: Vec
  rollingDistance: number
  restT: number
  rest: Vec
}
type Geometry = Pick<typeof solution, 'bars' | 'cup' | 'initial_state'>
function vec(v: number[]): Vec {
  check(v.length === 3 && v.every(Number.isFinite), 'Invalid vector')
  return [v[0], v[1], v[2]]
}
export function geometry(d: Geometry): Machine {
  const c = d.cup
  check(
    d.initial_state.time_s === 0 &&
      d.initial_state.velocity.every((n) => n === 0) &&
      d.initial_state.angular_velocity.every((n) => n === 0),
    'Release must be from rest'
  )
  return {
    release: vec(d.initial_state.position),
    bars: d.bars.map((b) => ({
      id: b.id,
      center: vec(b.center),
      normal: vec(b.normal),
      along: vec(b.length_axis),
      across: vec(b.width_axis),
      length: b.length,
      width: b.width,
      thickness: b.thickness,
    })),
    cup: {
      floor: vec(c.floor_center),
      radius: c.inner_radius,
      depth: c.depth,
      wall: c.wall_thickness,
      base: c.base_thickness,
    },
  }
}

const { physics, marble, score } = solution
export const G = -physics.gravity_m_s2[1],
  E = physics.restitution,
  DT = physics.max_step_s
export const MASS = marble.mass_kg,
  R = marble.radius,
  DRAG = physics.drag_factor_per_m
export const MU = solution.cup.static_friction
export const C_RR = solution.cup.resisting_moment_over_normal_force_times_radius
export const PITCH = physics.pitch_factor_Hz_m2
export const BASE = geometry(solution)
export const WIDTH = BASE.bars[0].width,
  THICKNESS = BASE.bars[0].thickness
export const NOTES = score.notes,
  COUNT = NOTES.length
export const GRID = [...NOTES.map((n) => n.onset_s), score.duration_to_pad_s]
export const TICKS = NOTES.map((n) => n.beats_until_next * 4)
export const DUR = TICKS.map((t) => (t * 15) / score.bpm)
export const LEAD = score.first_onset_after_release_s,
  TOL = score.tolerance_ms / 1000
export const pitch = (bar: Bar) => PITCH / (bar.length * bar.length)
export const incident = (hit: Hit) => -dot(hit.vin, hit.n)
export const target = (b: Bar) => shift(shift(b.center, b.normal, b.thickness / 2), b.normal, R)
export const axes = (b: Bar): Vec[] => [b.along, b.across, b.normal]
export const half = (b: Bar): Vec => [b.length / 2, b.width / 2, b.thickness / 2]
export const radial = (p: Vec, c: Cup) => Math.hypot(p[0] - c.floor[0], p[2] - c.floor[2])
export const outer = (c: Cup) => c.radius + c.wall

export function distanceCup(p: Vec, c: Cup) {
  const rho = radial(p, c),
    y = p[1] - c.floor[1],
    dr = Math.max(rho - outer(c), 0)
  const disk = Math.hypot(dr, Math.max(-c.base - y, y, 0))
  const wall = Math.hypot(Math.max(dr, c.radius - rho), Math.max(-y, y - c.depth, 0))
  return Math.min(disk, wall)
}

export function distanceBox(p: Vec, bar: Bar) {
  const d = sub(p, bar.center)
  const a = Math.max(Math.abs(dot(d, bar.along)) - bar.length / 2, 0)
  const b = Math.max(Math.abs(dot(d, bar.across)) - bar.width / 2, 0)
  const c = Math.max(Math.abs(dot(d, bar.normal)) - bar.thickness / 2, 0)
  return Math.sqrt(a * a + b * b + c * c)
}

// Separating axis theorem, using all six face normals and up to nine edge cross products.
export function satGap(a: Bar, b: Bar) {
  const d = sub(b.center, a.center),
    aa = axes(a),
    bb = axes(b)
  const ah = half(a),
    bh = half(b)
  let best = -Infinity
  for (const dir of [...aa, ...bb, ...aa.flatMap((u) => bb.map((v) => cross(u, v)))]) {
    if (dot(dir, dir) < 1e-24) continue
    const u = unit(dir)
    const ra = aa.reduce((s, v, i) => s + ah[i] * Math.abs(dot(u, v)), 0)
    const rb = bb.reduce((s, v, i) => s + bh[i] * Math.abs(dot(u, v)), 0)
    best = Math.max(best, Math.abs(dot(d, u)) - ra - rb)
  }
  return best
}

export function checkLayout(m: Machine) {
  const { cup: c, bars, release } = m
  check(bars.length === COUNT && COUNT === 25, 'Expected 25 bars')
  check(
    [...release, ...c.floor, c.radius, c.depth, c.wall, c.base].every(Number.isFinite) &&
      c.radius > R &&
      c.depth > 2 * R &&
      c.wall > 0 &&
      c.base > 0,
    'Bad cup or release'
  )
  check(distanceCup(release, c) > R, 'Release intersects cup')
  let gap = Infinity
  for (let i = 0; i < bars.length; i++) {
    const b = bars[i],
      r = norm(half(b))
    check(
      b.id === i + 1 &&
        b.center.every(Number.isFinite) &&
        axes(b).every((v) => Math.abs(norm(v) - 1) < 2e-12) &&
        Math.abs(dot(b.along, b.across)) < 2e-12 &&
        dist(cross(b.along, b.across), b.normal) < 2e-12,
      'Invalid pose on bar ' + (i + 1)
    )
    check(
      b.width === WIDTH &&
        b.thickness === THICKNESS &&
        Math.abs(b.length - Math.sqrt(PITCH / NOTES[i].frequency_hz)) < 2e-13,
      'Invalid tuning'
    )
    check(distanceBox(release, b) > R, 'Release intersects bar')
    check(
      distanceCup(b.center, c) > r &&
        (radial(b.center, c) > outer(c) + r ||
          b.center[1] - c.floor[1] > c.depth + r ||
          c.floor[1] - b.center[1] > c.base + r),
      'Bar intersects cup bounds'
    )
    for (let j = 0; j < i; j++) {
      const sep = satGap(bars[j], b)
      check(sep > 1e-10, 'Bars ' + (j + 1) + ' and ' + (i + 1) + ' intersect')
      gap = Math.min(gap, sep)
    }
  }
  return gap
}
