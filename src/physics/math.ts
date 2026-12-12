// Float64 tuples keep all geometry independent of Three.js and of world transforms.
export type Vec = [number, number, number]
export const O: Vec = [0, 0, 0]
export const Y: Vec = [0, 1, 0]
export const add = (a: Vec, b: Vec): Vec => [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
export const sub = (a: Vec, b: Vec): Vec => [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
export const mul = (a: Vec, s: number): Vec => [a[0] * s, a[1] * s, a[2] * s]
export const shift = (a: Vec, b: Vec, s: number): Vec => [a[0] + s * b[0], a[1] + s * b[1], a[2] + s * b[2]]
export const dot = (a: Vec, b: Vec) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
export const cross = (a: Vec, b: Vec): Vec => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
]
export const norm = (v: Vec) => Math.sqrt(dot(v, v))
export const dist = (a: Vec, b: Vec) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])
export const clamp = (t: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, t))
export const radians = (d: number) => d * (Math.PI / 180)

export class Invalid extends Error {}
export class Infeasible extends Error {}

export function requirePhysics(valid: boolean, why: string): asserts valid {
  if (!valid) throw new Invalid(why)
}

export function unit(a: Vec): Vec {
  const size = norm(a)
  if (!(size > 1e-14)) throw new Infeasible('Degenerate direction')
  return mul(a, 1 / size)
}

export function rotate(v: Vec, axis: Vec, angle: number): Vec {
  const c = Math.cos(angle)
  return shift(shift(mul(v, c), cross(axis, v), Math.sin(angle)), axis, (1 - c) * dot(v, axis))
}

// One representable double toward the indicated infinity, including signed zero.
const words = new DataView(new ArrayBuffer(8))
export function next(x: number, up = true) {
  if (Number.isNaN(x) || x === (up ? Infinity : -Infinity)) return x
  if (x === 0) return up ? Number.MIN_VALUE : -Number.MIN_VALUE
  words.setFloat64(0, x)
  words.setBigUint64(0, words.getBigUint64(0) + (x > 0 === up ? 1n : -1n))
  return words.getFloat64(0)
}

export function upperDot(a: Vec, b: Vec) {
  const x = next(a[0] * b[0]),
    y = next(a[1] * b[1]),
    z = next(a[2] * b[2])
  return next(Math.max(next(x + y) + z, next(y + z) + x, next(z + x) + y))
}
