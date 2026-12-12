import {
  type Bar,
  type Cup,
  type Feature,
  type Machine,
  type Solid,
  R,
  G,
  axes,
  half,
  outer,
  distanceBox,
  distanceCup,
} from './model'
import { type Vec, Y, add, mul, sub, dot, norm, dist, shift, clamp, unit, Invalid } from './math'

// Exact feature sweeps on a cubic Hermite extension of each RK4 step.
// Polynomial coefficients are in ascending powers of the step fraction.
type Poly = number[]
type Curve = [Vec, Vec, Vec, Vec]
function peval(a: Poly, t: number) {
  let y = a[a.length - 1]
  for (let i = a.length - 2; i >= 0; i--) y = y * t + a[i]
  return y
}
function padd(a: Poly, b: Poly, scale = 1) {
  const c = a.slice()
  for (let i = 0; i < b.length; i++) c[i] = (c[i] ?? 0) + b[i] * scale
  return c
}
function square(a: Poly) {
  const c: Poly = Array(a.length * 2 - 1).fill(0)
  for (let i = 0; i < a.length; i++) for (let j = 0; j < a.length; j++) c[i + j] += a[i] * a[j]
  return c
}

// Derivative roots partition the interval into monotone parts. Include
// critical points themselves so that an even-multiplicity contact survives.
export function roots(a: Poly, lo = 0, hi = 1): number[] {
  while (a.length > 1 && a[a.length - 1] === 0) a = a.slice(0, -1)
  if (a.length === 1) return a[0] === 0 ? [lo] : []
  if (a.length === 2) {
    const t = -a[0] / a[1]
    return lo <= t && t <= hi ? [t] : []
  }
  const cuts = [
    lo,
    ...roots(
      a.slice(1).map((x, i) => (i + 1) * x),
      lo,
      hi
    ),
    hi,
  ]
  const eps = 8e-15 * a.reduce((s, x) => s + Math.abs(x), 0)
  const out: number[] = []
  let left = lo,
    fl = peval(a, lo)
  for (const right of cuts) {
    const fr = peval(a, right)
    if ((fl < 0 && fr > 0) || (fr < 0 && fl > 0)) {
      let l = left,
        r = right
      for (let j = 0; j < 54; j++) {
        const mid = 0.5 * (l + r),
          fm = peval(a, mid)
        if (fm === 0 || mid === l || mid === r) {
          l = mid
          r = mid
          break
        }
        if (fm < 0 === fl < 0) l = mid
        else r = mid
      }
      out.push((l + r) / 2)
    }
    if (Math.abs(fr) <= eps) out.push(right)
    left = right
    fl = fr
  }
  return out
}
export function dense(p: Vec, v: Vec, q: Vec, w: Vec, h: number): Curve {
  const d = sub(q, p)
  return [p, mul(v, h), sub(mul(d, 3), mul(add(mul(v, 2), w), h)), sub(mul(add(v, w), h), mul(d, 2))]
}
export const heightRoots = (curve: Curve, height: number) =>
  roots(
    padd(
      curve.map((c) => c[1]),
      [-height]
    )
  )
function at([p, b, c, d]: Curve, t: number) {
  return shift(p, shift(b, shift(c, d, t), t), t)
}

export function closestBox(p: Vec, bar: Bar) {
  const d = sub(p, bar.center),
    basis = axes(bar),
    sizes = half(bar)
  let point = bar.center,
    active = 0
  for (let i = 0; i < 3; i++) {
    const proj = dot(d, basis[i]),
      extent = sizes[i]
    if (Math.abs(proj) > extent) active++
    point = shift(point, basis[i], clamp(proj, -extent, extent))
  }
  if (active === 0) throw new Invalid('Center inside box')
  let n = unit(sub(p, point))
  let feature: Feature = active === 1 ? 'face' : active === 2 ? 'edge' : 'corner'
  if (active === 1) {
    for (const axis of basis) {
      if (Math.abs(dot(axis, n)) > 0.999999999) {
        n = dot(axis, n) > 0 ? axis : mul(axis, -1)
        break
      }
    }
    if (dot(n, bar.normal) > 0.999999999) feature = 'playing_face'
  }
  return { point, n, feature }
}

function boxRoots(curve: Curve, bar: Bar) {
  const local = [sub(curve[0], bar.center), ...curve.slice(1)]
  const polys = axes(bar).map((a) => local.map((d) => dot(d, a)))
  const cuts = new Set([0, 1]),
    sizes = half(bar)
  polys.forEach((f, i) => {
    for (const face of [-sizes[i], sizes[i]]) {
      for (const t of roots(padd(f, [-face]))) cuts.add(t)
    }
  })
  const order = [...cuts].sort((a, b) => a - b)
  const out: number[] = []
  for (let i = 1; i < order.length; i++) {
    const lo = order[i - 1],
      hi = order[i],
      mid = (lo + hi) / 2
    const active: [Poly, number][] = []
    polys.forEach((f, k) => {
      const x = peval(f, mid),
        b = sizes[k]
      if (Math.abs(x) > b) {
        const sign = Math.sign(x)
        active.push([padd(f, [-sign * b]), sign])
      }
    })
    if (active.length === 1) {
      const [f, sign] = active[0]
      out.push(...roots(padd(f, [-sign * R]), lo, hi))
    } else if (active.length) {
      let sq = [-R * R]
      for (const [f] of active) sq = padd(sq, square(f))
      out.push(...roots(sq, lo, hi))
    }
  }
  return out
}

function cupRoots(curve: Curve, cup: Cup) {
  const d = [sub(curve[0], cup.floor), ...curve.slice(1)]
  const x = d.map((c) => c[0]),
    y = d.map((c) => c[1]),
    z = d.map((c) => c[2])
  const rho2 = padd(square(x), square(z)),
    r = outer(cup)
  const candidates: number[] = []
  for (const h of [R, -cup.base - R, cup.depth + R]) candidates.push(...roots(padd(y, [-h])))
  for (const a of [r + R, cup.radius - R]) candidates.push(...roots(padd(rho2, [-(a ** 2)])))
  // Sweeping a sphere around each circular lip gives a torus.
  for (const [a, h] of [
    [r, -cup.base],
    [r, cup.depth],
    [cup.radius, cup.depth],
  ]) {
    const f = padd(padd(rho2, square(padd(y, [-h]))), [a * a - R * R])
    candidates.push(...roots(padd(square(f), rho2, -4 * a * a)))
  }
  return candidates
    .filter((s) => Math.abs(distanceCup(at(curve, s), cup) - R) < 2e-10)
    .sort((a, b) => a - b)
}

export type Bound = { object: Solid; center: Vec; radius: number }
export function bounds(m: Machine, prefix = false): Bound[] {
  const b: Bound[] = m.bars.map((bar) => ({ object: bar, center: bar.center, radius: norm(half(bar)) + R }))
  const c = m.cup
  if (!prefix)
    b.push({
      object: c,
      center: shift(c.floor, Y, (c.depth - c.base) / 2),
      radius: Math.hypot(outer(c), (c.depth + c.base) / 2) + R,
    })
  return b
}

// d|v|/dt <= g during an uninterrupted flight. Rebuild this list on every collision.
export function nearby(all: Bound[], p: Vec, v: Vec, span: number) {
  const travel = (norm(v) + G * span) * span + 2e-11
  const objects: Solid[] = []
  for (const b of all) if (dist(p, b.center) <= b.radius + travel) objects.push(b.object)
  return objects
}

export function firstContact(p: Vec, v: Vec, q: Vec, w: Vec, h: number, objects: Solid[]) {
  const travel = (norm(v) + G * h) * h + 2e-11
  let curve: Curve | undefined,
    which: Solid | undefined,
    first = 2
  for (const obj of objects) {
    const isBox = 'id' in obj
    const gap = (isBox ? distanceBox(p, obj) : distanceCup(p, obj)) - R
    if (gap > travel) continue
    if (gap < -2e-10) throw new Invalid('Penetration at start of CCD step')
    curve ??= dense(p, v, q, w, h)
    const times = isBox ? boxRoots(curve, obj) : cupRoots(curve, obj)
    for (const s of times) {
      if (isBox) {
        const { n } = closestBox(at(curve, s), obj)
        const tangent = shift(shift(curve[1], curve[2], 2 * s), curve[3], 3 * s * s)
        if (dot(n, tangent) > 1e-12 * h) continue // departing root, never a cooldown
      }
      if (which && which !== obj && Math.abs(first - s) * h < 1e-12)
        throw new Invalid('Simultaneous contacts')
      if (s < first) {
        first = s
        which = obj
      }
      break
    }
  }
  return { s: first, obj: which }
}
