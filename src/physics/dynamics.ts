import { G, R, DT, E, DRAG, MASS, C_RR, MU } from './model'
import { Y, type Vec, next, dot, mul, shift, norm, upperDot, cross, Invalid, Infeasible } from './math'

export type State = [Vec, Vec]

// Classical RK4. In still air the two horizontal components have the same
// stage multipliers. The evaluation order follows solve_machine.py.
export function rk4(p: Vec, v: Vec, h: number): State {
  if (!(h >= 0 && h <= DT)) throw new Invalid('RK4 substep outside 0..0.5 ms')
  const [x, y, z] = v,
    q = x * x + z * z,
    hh = 0.5 * h,
    w = h / 6
  const a1 = -DRAG * Math.sqrt(q + y * y),
    b1 = a1 * y - G
  const s2 = 1 + hh * a1,
    y2 = y + hh * b1
  const d2 = -DRAG * Math.sqrt(q * s2 * s2 + y2 * y2)
  const a2 = d2 * s2,
    b2 = d2 * y2 - G
  const s3 = 1 + hh * a2,
    y3 = y + hh * b2
  const d3 = -DRAG * Math.sqrt(q * s3 * s3 + y3 * y3)
  const a3 = d3 * s3,
    b3 = d3 * y3 - G
  const s4 = 1 + h * a3,
    y4 = y + h * b3
  const d4 = -DRAG * Math.sqrt(q * s4 * s4 + y4 * y4)
  const a4 = d4 * s4,
    b4 = d4 * y4 - G
  const dp = w * (1 + 2 * (s2 + s3) + s4),
    dv = 1 + w * (a1 + 2 * (a2 + a3) + a4)
  return [
    [p[0] + dp * x, p[1] + w * (y + 2 * (y2 + y3) + y4), p[2] + dp * z],
    [dv * x, y + w * (b1 + 2 * (b2 + b3) + b4), dv * z],
  ]
}

// Flight for inverse design only. The drop engine checks every solid.
export function fly(p: Vec, v: Vec, t: number): State {
  if (t < 0) throw new Infeasible('Negative flight time')
  const steps = Math.max(1, Math.ceil(t / DT)),
    h = t / steps
  for (let i = 0; i < steps; i++) [p, v] = rk4(p, v, h)
  return [p, v]
}

export function bounce(v: Vec, n: Vec): Vec {
  const incoming = -dot(v, n)
  if (incoming <= 0) throw new Invalid('Collision normal is separating')
  let j = ((1 + E) * incoming) / dot(n, n)
  const bound = next(-next(E, false) * upperDot(v, n), false)
  for (let i = 0; i < 48; i++) {
    const out = shift(v, n, j)
    if (upperDot(out, n) <= bound) return out
    j = next(j, false)
  }
  throw new Invalid('Ill-conditioned grazing contact')
}

export const energy = (p: Vec, v: Vec) => MASS * (G * p[1] + 0.5 * dot(v, v))
export const rollA = (5 / 7) * C_RR * G,
  rollB = (5 / 7) * DRAG

// Perfectly plastic normal contact and a tangential impulse with I = 2mr²/5.
// During no-slip rolling, du/dt = -rollA - rollB u² until the first zero.
export function landing(v: Vec) {
  const horiz: Vec = [v[0], 0, v[2]]
  if (v[1] >= 0 || (2 / 7) * norm(horiz) > -MU * v[1]) throw new Invalid('Insufficient pad friction')
  const roll = mul(horiz, 5 / 7),
    spin = mul(cross(Y, roll), 1 / R),
    speed = norm(roll)
  const a = rollA,
    b = rollB
  const grip = Math.max(...[0, speed].map((s) => Math.abs((2 * DRAG * s * s - 5 * C_RR * G) / 7)))
  if (grip > MU * G) throw new Invalid('Slip while rolling')
  const seconds = Math.atan(speed * Math.sqrt(b / a)) / Math.sqrt(a * b)
  const distance = Math.log1p((b / a) * speed ** 2) / (2 * b)
  return { roll, spin, seconds, distance }
}
