#!/usr/bin/env python3
"""GRAVITY, COMPOSED • One steel sphere, 25 fixed bars, a passive catch.

Python 3.10+, standard library. SI units, right-handed, +Y up, bar IDs 1..25.
Run `python3 solve_machine.py` to solve, replay, independently audit and export.
Use --help for replay, tests, repairs and optional contact-driven WAV rendering.

The design side may consult the score. The forward dynamics have no note times,
target velocities or expected hit order. They take static solids and a release.
The separate Decimal auditor never reads the primary trajectory to find hits.

Porting the live path
---------------------
Use the immutable Bar, Cup and Machine records, the vector/RK4/CCD functions,
and the inverse design and repair sections. Float64 is sufficient. Implement
nextafter with a DataView when bounding the rounded scalar impulse. The only
linear solve is 3 x 3. Neither a trained model nor an external service is used.
Keep the directed-rounding checks in the browser. The redundant Decimal checks
of JSON values, Taylor audit, offline search log and WAV writer can stay in
Python. The public repair functions use radians, metres and 1-based
IDs. The command-line twist input is in degrees.

Examples
--------
python3 solve_machine.py --wav gravity_composed.wav
python3 solve_machine.py --verify solution.json --history learning_log.json
python3 solve_machine.py --verify solution.json --twist 11 8
python3 solve_machine.py --verify solution.json --move 14 .10 .05 .10
python3 solve_machine.py --verify solution.json --stress
"""
from __future__ import annotations

import argparse
import json
import math
import wave
from array import array
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Callable, Sequence

Vec = tuple[float, float, float]
State = tuple[Vec, Vec]
Poly = tuple[float, ...]  # ascending powers
O = (0., 0., 0.)
X, Y, Z = (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)
G, R, E, DT = 9.81, .015, .78, .0005
STEEL, AIR, CD = 7850., 1.225, .47
MASS = 4 * math.pi * R**3 * STEEL / 3
# Still air, constant-Cd sphere, frontal area pi r^2. See NASA Glenn, Drag of a Sphere.
DRAG = .5 * CD * AIR * math.pi * R**2 / MASS
BRASS_DENSITY, YOUNG = 8500., 100e9
WIDTH, THICKNESS = .085, .009
BETA = 4.730040744862704  # first nonzero free-free root of cos(b)cosh(b)=1
PITCH_FACTOR = BETA**2 / (2*math.pi) * THICKNESS * math.sqrt(YOUNG/(12*BRASS_DENSITY))
BPM = 108
# Quarter-beat ticks avoid rounding the beat duration.
MIDI = (67,67,69,67,72,71, 67,67,69,67,74,72, 67,67,79,76,72,71,69, 77,77,76,72,74,72)
TICKS = (3,1,4,4,4,8, 3,1,4,4,4,8, 3,1,4,4,4,4,8, 3,1,4,4,4,6)
NAMES = {67:'G4',69:'A4',71:'B4',72:'C5',74:'D5',76:'E5',77:'F5',79:'G5'}
GRID = tuple(sum(TICKS[:i]) * 15 / BPM for i in range(26))
DUR = tuple(t * 15 / BPM for t in TICKS)
LEAD, TOL = .32, .012
# The gold shell has a thick, yielding liner. Perfectly plastic normal impact,
# Coulomb grip, solid-sphere inertia and a constant rolling resistance moment.
MU, C_RR = .48, .10
TIME_LIMIT = 17.0


class Invalid(ValueError):
    """A violation of a model, contact or verification invariant."""


class Infeasible(ValueError):
    """No verified geometry was found for this edit."""


def require(ok, why):
    if not ok:
        raise Invalid(why)


def add(a: Vec, b: Vec) -> Vec:
    return (a[0]+b[0], a[1]+b[1], a[2]+b[2])


def sub(a: Vec, b: Vec) -> Vec:
    return (a[0]-b[0], a[1]-b[1], a[2]-b[2])


def mul(a: Vec, s: float) -> Vec:
    return (a[0]*s, a[1]*s, a[2]*s)


def shift(a: Vec, b: Vec, s: float) -> Vec:
    return (a[0]+s*b[0], a[1]+s*b[1], a[2]+s*b[2])


def dot(a: Vec, b: Vec) -> float:
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def cross(a: Vec, b: Vec) -> Vec:
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def norm(a: Vec) -> float:
    return math.sqrt(dot(a, a))


def unit(a: Vec) -> Vec:
    s = norm(a)
    if not s > 1e-14:
        raise Infeasible("Degenerate direction")
    return mul(a, 1/s)


def rotate(v: Vec, axis: Vec, angle: float) -> Vec:
    c, s = math.cos(angle), math.sin(angle)
    return shift(shift(mul(v, c), cross(axis, v), s), axis, (1-c)*dot(v, axis))


def frequency(midi: int) -> float:
    return 440 * 2**((midi-69)/12)


@dataclass(frozen=True, slots=True)
class Bar:
    id: int
    center: Vec
    along: Vec  # length axis
    across: Vec  # width axis
    normal: Vec  # outward playing face, along x across
    length: float
    width: float = WIDTH
    thickness: float = THICKNESS

    @property
    def axes(self):
        return (self.along, self.across, self.normal)

    @property
    def half(self):
        return (self.length/2, self.width/2, self.thickness/2)

    @property
    def face(self):
        return shift(self.center, self.normal, self.thickness/2)

    @property
    def target(self):
        """Marble center for a centered contact. Only used by the designer."""
        return shift(self.face, self.normal, R)


@dataclass(frozen=True, slots=True)
class Cup:
    floor: Vec  # center of the exposed top of the pad
    radius: float = .130  # inner
    depth: float = .060
    wall: float = .008
    base: float = .045

    @property
    def outer(self):
        return self.radius + self.wall


@dataclass(frozen=True, slots=True)
class Machine:
    release: Vec
    bars: tuple[Bar, ...]
    cup: Cup


@dataclass(frozen=True, slots=True)
class Hit:
    bar: int  # zero = cup
    t: float
    p: Vec  # marble center
    point: Vec  # closest solid point
    n: Vec
    vin: Vec
    vout: Vec
    feature: str

    @property
    def impulse(self):
        return MASS * norm(sub(self.vout, self.vin))


@dataclass(frozen=True, slots=True)
class Catch:
    entry_t: float
    entry: Vec
    clearance: float
    spin: Vec
    rolling_distance: float
    rest_t: float
    rest: Vec


@dataclass(frozen=True, slots=True)
class Run:
    hits: tuple[Hit, ...]
    catch: Catch | None
    stop: str
    end_t: float
    end_p: Vec
    steps: int


# ---- Dynamics. No position correction, nudges, speed targets or beat clock. ----

def rk4(p: Vec, v: Vec, h: float) -> State:
    """Classical RK4 for p'=v, v'=-g Y - DRAG |v| v.

    Horizontal velocity at every stage is a scalar times (vx,vz). Computing
    that scalar once avoids redundant work and also preserves the flight plane.
    """
    if not 0. <= h <= DT:
        raise Invalid('RK4 substep outside 0..0.5 ms')
    x, y, z = v
    q = x*x + z*z
    hh, w = .5*h, h/6
    a1 = -DRAG * math.sqrt(q + y*y)
    b1 = a1*y - G
    s2, y2 = 1 + hh*a1, y + hh*b1
    d2 = -DRAG * math.sqrt(q*s2*s2 + y2*y2)
    a2, b2 = d2*s2, d2*y2 - G
    s3, y3 = 1 + hh*a2, y + hh*b2
    d3 = -DRAG * math.sqrt(q*s3*s3 + y3*y3)
    a3, b3 = d3*s3, d3*y3 - G
    s4, y4 = 1 + h*a3, y + h*b3
    d4 = -DRAG * math.sqrt(q*s4*s4 + y4*y4)
    a4, b4 = d4*s4, d4*y4 - G
    dp = w * (1 + 2*(s2+s3) + s4)
    dv = 1 + w * (a1 + 2*(a2+a3) + a4)
    return ((p[0]+dp*x, p[1]+w*(y+2*(y2+y3)+y4), p[2]+dp*z),
            (dv*x, y+w*(b1+2*(b2+b3)+b4), dv*z))


def fly(p: Vec, v: Vec, t: float) -> State:
    """Free shot for geometry design. Replay always checks every solid."""
    if t < 0:
        raise Infeasible("Negative flight time")
    steps = max(1, math.ceil(t/DT))
    h = t / steps
    for _ in range(steps):
        p, v = rk4(p, v, h)
    return p, v


def upper_dot(a: Vec, b: Vec) -> float:
    """Outward rounding covers a*b+c fusion and plain multiply/add."""
    inf = math.inf
    x, y, z = (math.nextafter(u*v, inf) for u, v in zip(a, b))
    hi = max(math.nextafter(x+y, inf)+z, math.nextafter(y+z, inf)+x,
             math.nextafter(z+x, inf)+y)
    return math.nextafter(hi, inf)


def bounce(v: Vec, n: Vec) -> Vec:
    """Normal impulse only. Enclose dot products when rounding to binary64.

    Round the scalar impulse down to the closest representable value whose
    outward-rounded normal speed is within the e=0.78 bound. A verifier may
    use fused products, or sum the components in a different order.
    """
    incoming = -dot(v, n)
    if incoming <= 0:
        raise Invalid("Collision normal is separating")
    j = (1+E) * incoming / dot(n, n)
    bound = math.nextafter(-math.nextafter(E, 0.)*upper_dot(v, n), -math.inf)
    for _ in range(48):
        out = shift(v, n, j)
        if upper_dot(out, n) <= bound:
            return out
        j = math.nextafter(j, 0.)
    raise Invalid("Grazing impact too ill-conditioned for directed rounding")


def energy(p: Vec, v: Vec) -> float:
    return MASS * (G*p[1] + .5*dot(v, v))


def landing(v: Vec) -> tuple[Vec, Vec, float, float]:
    """A completely inelastic pad, followed by rolling to rest.

    J_n/m=-vy. With I=2 m r^2/5, cancelling slip costs J_t/m=-2 v_t/7.
    The check below is essential. A pad with inadequate friction cannot grab.
    For a resisting moment C_RR r N, du/dt = -(5/7)(C_RR g + DRAG u^2).
    Integration to the *first zero* gives finite stop time and distance.
    """
    horiz = (v[0], 0., v[2])
    if v[1] >= 0 or (2/7)*norm(horiz) > -MU*v[1]:
        raise Invalid("Cup pad cannot establish rolling within its friction cone")
    roll = mul(horiz, 5/7)
    spin = mul(cross(Y, roll), 1/R)
    speed = norm(roll)
    a, b = 5/7*C_RR*G, 5/7*DRAG
    grip = max(abs((2*DRAG*s*s-5*C_RR*G)/7) for s in (0., speed))
    if grip > MU*G:
        raise Invalid("Cup pad would slip while rolling")
    seconds = math.atan(speed*math.sqrt(b/a)) / math.sqrt(a*b)
    distance = math.log1p((b/a)*speed**2) / (2*b)
    return roll, spin, seconds, distance

# ---- Continuous, finite-solid CCD on the RK4 dense position curve. ----
# A normalized cubic Hermite interpolant uses both endpoint positions and
# velocities. Resolve *all* feature roots, including entry and exit between
# clear endpoints. Reintegrate a fractional RK4 step at time of impact.
# CCD is exact for the interpolant up to floating-point root isolation. The
# nonlinear drag ODE itself is numerical. The independent audit uses neither
# this interpolation nor this collision algorithm.

def peval(a: Poly, t: float) -> float:
    y = a[-1]
    for c in reversed(a[:-1]):
        y = y*t + c
    return y


def padd(a: Poly, b: Poly, scale=1.) -> Poly:
    c = list(a) + [0.] * max(0, len(b)-len(a))
    for j, x in enumerate(b):
        c[j] += x*scale
    return tuple(c)


def square(a: Poly) -> Poly:
    c = [0.] * (2*len(a)-1)
    for i, x in enumerate(a):
        for j, y in enumerate(a):
            c[i+j] += x*y
    return tuple(c)


def roots(a: Poly, lo=0., hi=1.) -> list[float]:
    """Isolate real roots on a closed interval by derivative partitioning.

    Between consecutive critical points there is at most one crossing.
    Evaluate the critical points too, to retain even-multiplicity touches.
    """
    while len(a) > 1 and a[-1] == 0.:
        a = a[:-1]
    if len(a) == 1:
        return [lo] if a[0] == 0. else []
    if len(a) == 2:
        t = -a[0]/a[1]
        return [t] if lo <= t <= hi else []
    cuts = [lo, *roots(tuple(i*a[i] for i in range(1, len(a))), lo, hi), hi]
    eps = 8.e-15 * sum(map(abs, a))
    out = []
    left, fl = lo, peval(a, lo)
    for right in cuts:
        fr = peval(a, right)
        if (fl < 0 < fr) or (fr < 0 < fl):
            l, r = left, right
            for _ in range(54):
                mid = .5*(l+r)
                fm = peval(a, mid)
                if fm == 0 or mid == l or mid == r:
                    l = r = mid
                    break
                if (fm < 0) == (fl < 0):
                    l = mid
                else:
                    r = mid
            out.append((l+r)/2)
        if abs(fr) <= eps:
            out.append(right)
        left, fl = right, fr
    return out


def dense(p: Vec, v: Vec, q: Vec, w: Vec, h: float) -> tuple[Vec, ...]:
    d = sub(q, p)
    return (p, mul(v, h), sub(mul(d, 3), mul(add(mul(v, 2), w), h)),
            sub(mul(add(v, w), h), mul(d, 2)))


def eval_curve(curve, t: float) -> Vec:
    p, b, c, d = curve
    return shift(p, shift(b, shift(c, d, t), t), t)


def distance_box(p: Vec, bar: Bar) -> float:
    d = sub(p, bar.center)
    a = max(abs(dot(d, bar.along))-bar.length/2, 0.)
    b = max(abs(dot(d, bar.across))-bar.width/2, 0.)
    c = max(abs(dot(d, bar.normal))-bar.thickness/2, 0.)
    return math.sqrt(a*a+b*b+c*c)


def closest_box(p: Vec, bar: Bar) -> tuple[Vec, Vec, str]:
    d = sub(p, bar.center)
    point = bar.center
    active = 0
    for axis, half in zip(bar.axes, bar.half):
        proj = dot(d, axis)
        active += abs(proj) > half
        point = shift(point, axis, min(half, max(-half, proj)))
    if not active:
        raise Invalid("Center inside box")
    normal = unit(sub(p, point))
    feature = ('inside', 'face', 'edge', 'corner')[active]
    if active == 1:
        for axis in bar.axes:
            if abs(dot(axis, normal)) > .999999999:
                normal = axis if dot(axis, normal) > 0 else mul(axis, -1)
                break
        if dot(normal, bar.normal) > .999999999:
            feature = 'playing_face'
    return point, normal, feature


def box_roots(curve, bar: Bar) -> list[float]:
    # Clamp the local path to the OBB. On each open slab interval, each
    # component of the displacement to the closest feature is cubic or zero.
    local = (sub(curve[0], bar.center), *curve[1:])
    polys = [tuple(dot(d, a) for d in local) for a in bar.axes]
    cuts = {0., 1.}
    for f, b in zip(polys, bar.half):
        for face in (-b, b):
            cuts.update(roots(padd(f, (-face,))))
    order = sorted(cuts)
    out = []
    for lo, hi in zip(order, order[1:]):
        mid = (lo+hi)/2
        active = []
        for f, b in zip(polys, bar.half):
            x = peval(f, mid)
            if abs(x) > b:
                sign = math.copysign(1, x)
                active.append((padd(f, (-sign*b,)), sign))
        if len(active) == 1:  # direct face root avoids a needless squaring
            f, sign = active[0]
            out.extend(roots(padd(f, (-sign*R,)), lo, hi))
        elif active:
            sq = (-R*R,)
            for f, _ in active:
                sq = padd(sq, square(f))
            out.extend(roots(sq, lo, hi))
    return out


def radial(p: Vec, cup: Cup) -> float:
    return math.hypot(p[0]-cup.floor[0], p[2]-cup.floor[2])


def distance_cup(p: Vec, cup: Cup) -> float:
    rho, y = radial(p, cup), p[1]-cup.floor[1]
    dr = max(rho-cup.outer, 0.)
    disk = math.hypot(dr, max(-cup.base-y, y, 0.))
    wall = math.hypot(max(dr, cup.radius-rho), max(-y, y-cup.depth, 0.))
    return min(disk, wall)


def cup_roots(curve, cup: Cup) -> list[float]:
    """Swept sphere vs. closed disk plus annular wall, including round rim TOI."""
    x, y, z = zip(sub(curve[0], cup.floor), *curve[1:])
    rho2 = padd(square(x), square(z))
    candidates = []
    for height in (R, -cup.base-R, cup.depth+R):
        candidates.extend(roots(padd(y, (-height,))))
    for radius in (cup.outer+R, cup.radius-R):
        candidates.extend(roots(padd(rho2, (-radius**2,))))
    # Circular edges sweep tori: (rho^2 + dy^2 + a^2 - r^2)^2 = 4 a^2 rho^2.
    for a, h in ((cup.outer, -cup.base), (cup.outer, cup.depth), (cup.radius, cup.depth)):
        f = padd(padd(rho2, square(padd(y, (-h,)))), (a*a-R*R,))
        candidates.extend(roots(padd(square(f), rho2, -4*a*a)))
    return sorted(s for s in candidates if abs(distance_cup(eval_curve(curve, s), cup)-R) < 2e-10)


def bound_spheres(m: Machine):
    for bar in m.bars:
        yield bar, bar.center, norm(bar.half) + R
    cup = m.cup
    yield cup, shift(cup.floor, Y, (cup.depth-cup.base)/2), (
        math.hypot(cup.outer, (cup.depth+cup.base)/2) + R)


def nearby(bounds, p, v, duration):
    # d|v|/dt <= g. No velocity change in this block unless we hit a solid,
    # in which case the list is rebuilt immediately from the new velocity.
    travel = (norm(v) + G*duration)*duration + 2e-11
    return [obj for obj, center, rad in bounds if math.dist(p, center) <= rad+travel]


def first_contact(p, v, q, w, h, objects):
    travel = (norm(v)+G*h)*h + 2.e-11
    curve = None
    first, which = 2., None
    for obj in objects:
        is_box = isinstance(obj, Bar)
        gap = (distance_box(p, obj) if is_box else distance_cup(p, obj)) - R
        if gap > travel:
            continue
        if gap < -2.e-10:
            raise Invalid("Penetration at start of CCD step")
        if curve is None:
            curve = dense(p, v, q, w, h)
        times = box_roots(curve, obj) if is_box else cup_roots(curve, obj)
        for s in times:
            if is_box:
                # Reject exits by the derivative at the root. No cooldown,
                # contact masking or epsilon advance after a previous hit.
                _, n, _ = closest_box(eval_curve(curve, s), obj)
                tangent = shift(shift(curve[1], curve[2], 2*s), curve[3], 3*s*s)
                if dot(n, tangent) > 1e-12*h:
                    continue
            if which is not None and which is not obj and abs(first-s)*h < 1.e-12:
                raise Invalid("Simultaneous contacts")
            if s < first:
                first, which = s, obj
            break
    return first, which


def simulate(m: Machine, dt: float = DT, on_strike: Callable[[Hit], None] | None = None,
             stop_at: int | None = None, *,
             on_sample: Callable[[float, Vec], None] | None = None) -> Run:
    """Blind forward replay. A strike callback fires only inside the CCD branch.

    stop_at is used to measure the incoming state at a locked bar in a repair.
    The probe has just the fixed prefix. Final replays contain every solid.
    """
    require(0 < dt <= DT, "RK4 step exceeds 0.5 ms")
    bounds = tuple(bound_spheres(m))
    if stop_at is not None:
        bounds = bounds[:-1]  # prefix measurement has no catch yet
    bottom = min(c[1]-r for _, c, r in bounds)
    p, v = m.release, O
    t = 0.
    cup = m.cup
    t0, steps, j = 0., 0, 0
    hits, seen = [], set()
    entry = guard = None
    top = cup.floor[1]+cup.depth
    if on_sample:
        on_sample(t, p)

    def done(reason, catch=None):
        return Run(tuple(hits), catch, reason, t, p, steps)

    while t < TIME_LIMIT:
        if j % 64 == 0:
            if p[1] < bottom and v[1] < 0:
                return done("fell below all solids")
            objects = nearby(bounds, p, v, 64*dt)
        q, w = rk4(p, v, dt)
        steps += 1
        s, obj = first_contact(p, v, q, w, dt, objects) if objects else (2., None)
        if p[1] >= top and q[1] <= top+R and w[1] < 0:
            # A free arc has a straight, monotone horizontal projection. The
            # maximum radial distance on its descent into the cup is at an end.
            for height in (top+R, top):
                if p[1] >= height >= q[1]:
                    path = dense(p, v, q, w, dt)
                    for f in roots(padd(tuple(c[1] for c in path), (-height,))):
                        if f <= s:
                            pos, vel = rk4(p, v, f*dt)
                            if vel[1] < 0:
                                if height == top+R:
                                    guard = radial(pos, cup)
                                else:
                                    entry = (t+f*dt, pos)
        if obj is None:
            if energy(q, w) > energy(p, v)+1.e-12:
                raise Invalid("Free-flight substep gained mechanical energy")
            p, v = q, w
            j += 1
            t = t0 + j*dt
            if on_sample:
                on_sample(t, p)
            continue
        q, w = rk4(p, v, s*dt)
        if energy(q, w) > energy(p, v)+1.e-12:
            raise Invalid("Fractional substep gained mechanical energy")
        p, v = q, w
        t += s*dt
        t0, j = t, 0
        if on_sample:
            on_sample(t, p)
        if isinstance(obj, Bar):
            point, n, feature = closest_box(p, obj)
            if dot(n, v) >= -1.e-9:
                return done(f"grazing contact on bar {obj.id}")
            out = bounce(v, n)
            h = Hit(obj.id, t, p, point, n, v, out, feature)
            hits.append(h)
            if on_strike is not None:
                on_strike(h)
            if obj.id in seen:
                return done(f"repeat hit on bar {obj.id}")
            seen.add(obj.id)
            if obj.id == stop_at:
                return done("prefix measured")
            entry = guard = None
            v = out
            continue
        if (abs(p[1]-cup.floor[1]-R) > 2e-10 or
                radial(p, cup) >= cup.radius-R or entry is None or guard is None):
            return done("cup wall, underside or rim contact")
        try:
            roll, spin, seconds, length = landing(v)
        except Invalid as exc:
            return done(str(exc))
        hits.append(Hit(0, t, p, shift(p, Y, -R), Y, v, roll, 'pad'))
        rest = shift(p, roll, length/norm(roll)) if norm(roll) else p
        clear = cup.radius-R-max(guard, radial(p, cup), radial(rest, cup))
        if clear <= 0:
            return done("insufficient clearance for entry or roll")
        catch = Catch(*entry, clear, spin, length, t+seconds, rest)
        if on_sample and seconds:
            # Exact rolling solution sampled only for the inspection trace.
            a, b = 5/7*C_RR*G, 5/7*DRAG
            direction = unit(roll)
            for ii in range(1, math.ceil(seconds/dt)):
                remaining = seconds-ii*dt
                distance_left = -math.log(math.cos(math.sqrt(a*b)*remaining))/b
                on_sample(t+ii*dt, shift(rest, direction, -distance_left))
            on_sample(catch.rest_t, rest)
        t, p = catch.rest_t, rest
        return done("settled", catch)
    return done("replay time limit")


# ---- Rigid-body layout constraints. ----

def sat_gap(a: Bar, b: Bar) -> float:
    """Largest separating gap on the 15 OBB SAT axes. Positive proves disjoint."""
    d = sub(b.center, a.center)
    axes = (*a.axes, *b.axes, *(cross(u, v) for u in a.axes for v in b.axes))
    best = -math.inf
    for direction in axes:
        if dot(direction, direction) < 1e-24:
            continue
        u = unit(direction)
        ra = sum(h*abs(dot(u, v)) for h, v in zip(a.half, a.axes))
        rb = sum(h*abs(dot(u, v)) for h, v in zip(b.half, b.axes))
        best = max(best, abs(dot(d, u))-ra-rb)
    return best


def check_layout(m: Machine) -> float:
    require(len(m.bars) == len(MIDI), "Expected exactly 25 bars")
    cup = m.cup
    require(all(math.isfinite(x) for x in (*m.release, *cup.floor, cup.radius,
                                             cup.depth, cup.wall, cup.base)), "Non-finite geometry")
    require(cup.radius > R and cup.depth > 2*R and cup.wall > 0 and cup.base > 0, "Bad cup")
    require(distance_cup(m.release, cup) > R, "Release intersects cup")
    gap = math.inf
    for i, bar in enumerate(m.bars):
        require(bar.id == i+1, "Bar identifiers are not unique and ordered")
        require(all(math.isfinite(x) for v in (*bar.axes, bar.center) for x in v), "Non-finite bar")
        require(all(abs(norm(a)-1) < 2e-12 for a in bar.axes)
                and abs(dot(bar.along, bar.across)) < 2e-12
                and math.dist(cross(bar.along, bar.across), bar.normal) < 2e-12,
                f"Invalid orientation on bar {i+1}")
        require(bar.width == WIDTH and bar.thickness == THICKNESS
                and abs(bar.length - math.sqrt(PITCH_FACTOR/frequency(MIDI[i]))) < 2e-13,
                f"Bar {i+1} is not tuned to its note")
        require(distance_box(m.release, bar) > R, "Release overlaps bar")
        # Conservative bound excludes even a bar fully inside the catch.
        require(distance_cup(bar.center, cup) > norm(bar.half) and
                (radial(bar.center, cup) > cup.outer + norm(bar.half) or
                 bar.center[1]-cup.floor[1] > cup.depth+norm(bar.half) or
                 cup.floor[1]-bar.center[1] > cup.base+norm(bar.half)), "Bar overlaps cup bounds")
        for other in m.bars[:i]:
            sep = sat_gap(other, bar)
            require(sep > 1e-10, f"Bars {other.id} and {bar.id} intersect")
            gap = min(gap, sep)
    return gap


# ---- Inverse design. The schedule determines geometry only. ----

def heading(i: int, phase=0.) -> Vec:
    # Piecewise constant turns reduce propagation of mounting-angle errors.
    # Bearings are a design preference for the horizontal chords, in degrees.
    for start, bearing, increment in ((20, 445, 6), (13, 259, 28), (7, 185, 6),
                                      (5, 118, 18), (0, 0, 25)):
        if i >= start:
            break
    a = math.radians(bearing+increment*(i-start)) + phase
    return (math.cos(a), 0., math.sin(a))


def preferred_speed(i: int) -> float:
    # Nominal horizontal chords from a stability/clearance survey. They are
    # design preferences, never assigned to the state of the simulated ball.
    if i == 0:
        return .57/DUR[i]
    if i == 1:
        return 2.13
    return {1: 1.21, 3: .26/DUR[i], 4: (.49 if i < 5 else .44)/DUR[i],
            8: .59/DUR[i], 6: .38}[TICKS[i]]


def aim(i: int, v: Vec, phase=0., scale=1.) -> Vec:
    """Find a normal by intersecting a preferred heading with the impact sphere.

    Eliminating the normal from u = v - (1+e)(v.n)n yields
    |u - (1-e)v/2| = (1+e)|v|/2. Project unreachable horizontal
    requests inward on that sphere. Choose a vertical branch opposing arrival.
    """
    direction = heading(i, phase)
    c, rad = mul(v, .5*(1-E)), .5*(1+E)*norm(v)
    along = dot(c, direction)
    plane = (c[0], 0., c[2])
    side2 = max(0., dot(plane, plane)-along**2)
    largest = along + math.sqrt(max(0., (.97*rad)**2-side2))
    h = min(preferred_speed(i)*scale, largest)
    diff = sub(mul(direction, h), plane)
    dy = math.sqrt(max(0., rad**2-dot(diff, diff)))
    u = shift(mul(direction, h), Y, c[1]+(dy if v[1] < 0 else -dy))
    n = unit(sub(u, v))
    if -dot(n, v) < .15:
        raise Infeasible(f"Insufficient normal speed at {i+1}")
    return n


def place(i: int, p: Vec, n: Vec, phase=0.) -> Bar:
    # p is the marble center at the desired contact. The actual bar
    # center is offset by both marble radius and slab half-thickness.
    axis = cross(n, heading(i, phase))
    if norm(axis) < .05:
        axis = cross(n, Y)
    along = unit(axis)
    return Bar(i+1, shift(p, n, -R-THICKNESS/2), along, unit(cross(n, along)), n,
               math.sqrt(PITCH_FACTOR/frequency(MIDI[i])))


def catch_at(p: Vec, v: Vec) -> Cup:
    roll, _, _, d = landing(v)
    mid = shift(p, roll, .5*d/norm(roll)) if norm(roll) else p
    # Center the usable pad on the entire roll. Give high-speed edits room
    # for the additional horizontal distance between rim and floor.
    needed = R + .5*d + .025 + .12*math.hypot(v[0], v[2])/max(.1, -v[1])
    return Cup(shift(mid, Y, -R), max(.130, needed))


@dataclass(frozen=True, slots=True)
class Trial:
    attempt: int
    machine: Machine
    run: Run
    defect: float | None


def observations(run: Run):
    """Grade AFTER dynamics. RMSE covers the assigned bar prefix only.

    A completed melody must also pass the rim, pad and interval timing checks.
    Preserve the first musically meaningful failure as the top-level cause.
    """
    errors = []
    failure = None
    for i, h in enumerate(run.hits):
        if i == 25 or h.bar != i+1 or h.feature != 'playing_face':
            if h.bar == i+1:
                failure = f"struck the {h.feature} of bar {h.bar} outside its playing face"
            elif i != 25 or h.bar != 0:
                failure = f"expected bar {i+1}, got {h.bar or 'cup'} ({h.feature})"
            break
        errors.append((h.t-LEAD-GRID[i])*1000)
    n = len(errors)
    off = next((i for i, e in enumerate(errors) if abs(e) > TOL*1000), None)
    if failure is None and n < 25:
        failure = f"missed bar {n+1}"
    if off is not None:
        timing = f"bar {off+1} off grid by {errors[off]:+.6f} ms"
        failure = f"{timing}, {failure}" if failure else timing
    if not run.catch:
        failure = f"{failure or 'missed catch'} — {run.stop}"
    elif failure is None:
        pad = run.hits[-1].t - LEAD - GRID[-1]
        rim = run.catch.entry_t - LEAD - GRID[-1]
        if abs(pad) > TOL:
            failure = f"cup pad off grid by {pad*1000:+.6f} ms"
        elif abs(rim) > TOL:
            failure = f"cup entry off grid by {rim*1000:+.6f} ms"
        else:
            for i, h in enumerate(run.hits[1:], 1):
                phase = h.t-run.hits[0].t-GRID[i]
                interval = h.t-run.hits[i-1].t-DUR[i-1]
                if abs(phase) > TOL or abs(interval) > TOL:
                    failure = (f"after bar {i}, phase error {phase*1000:+.6f} ms, "
                               f"interval error {interval*1000:+.6f} ms")
                    break
    return dict(notes_hit=n, on_beat_prefix=n if off is None else off,
                timing_rmse_ms=math.sqrt(sum(e*e for e in errors)/n) if n else None,
                max_abs_error_ms=max(map(abs, errors), default=None), failure_cause=failure)


def initial_guess() -> tuple[Machine, tuple[Vec, ...]]:
    """Naive helix: steady-state vacuum drop at each local tempo.

    For repeated equal-time vertical flights, s_in = g T / (1+e).
    That approximation ignores the transitions between different durations.
    """
    p = shift(O, Y, -.5*G*LEAD**2)
    v = shift(O, Y, -G*LEAD)
    bars, velocities = [], []
    for i, duration in enumerate(DUR):
        velocities.append(v)
        bars.append(place(i, p, aim(i, v)))
        lateral = mul(heading(i), preferred_speed(i))
        down = G*duration/(1+E)
        p = shift(shift(p, lateral, duration), Y, -.5*duration*down*(1-E))
        v = shift(lateral, Y, -down)
    return Machine(O, tuple(bars), catch_at(p, v)), tuple(velocities)


def shooting_sweep(old: tuple[Vec, ...]) -> tuple[Machine, tuple[Vec, ...], float]:
    """Block Jacobi multiple shooting for the incident velocities.

    Each residual is old[i+1] - flight_i(bounce(old[i], n_i)). Velocities do
    not depend on absolute location, so the new shot displacements can be
    prefix-summed in one pass. Only old[] enters the independent local shots.
    The triangular dependencies make the update exact after a finite number
    of sweeps. Repairs can evaluate the same equations in forward order.
    """
    p, first = fly(O, O, LEAD)
    new, bars = [first], []
    for i, v in enumerate(old):
        n = aim(i, v)
        bars.append(place(i, p, n))
        p, incoming = fly(p, bounce(v, n), DUR[i])
        if i+1 < len(old):
            new.append(incoming)
    defect = max(math.dist(a, b) for a, b in zip(old, new))
    return Machine(O, tuple(bars), catch_at(p, incoming)), tuple(new), defect


def optimize() -> list[Trial]:
    """Every proposed complete layout gets one full collision-driven attempt."""
    m, incoming = initial_guess()
    history = [Trial(1, m, simulate(m), None)]
    for _ in range(len(MIDI)+1):
        m, incoming, defect = shooting_sweep(incoming)
        run = simulate(m)
        history.append(Trial(len(history)+1, m, run, defect))
        if defect < 2.e-12 and observations(run)['failure_cause'] is None:
            check_layout(m)
            return history
    raise Infeasible("Multiple shooting did not converge to a clean replay")


# ---- Independent audit. No RK4, design, root or bounce helpers used. ----
# Expand v'= -g Y - k s v and s*s = v.v as high-precision power series.
# One local expansion can serve several 0.5 ms subintervals. Distance bounds
# can discharge a whole window at once. Near a solid we prove separation or
# bracket a unique inward face crossing. Any unresolved edge, graze or other
# surface is an audit failure, never an exemption for the intended next bar.

D = Decimal
DZ, ONE = D(0), D(1)
DG, DR, DE = D('9.81'), D('0.015'), D('0.78')
DH = D('0.0005')


def dv(a):
    return tuple(D(str(x)) for x in a)


def floats(a):
    return tuple(map(float, a))


def ddot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def dnorm(a):
    return ddot(a, a).sqrt()


def dunit(a):
    size = dnorm(a)
    return tuple(x/size for x in a)


def dpoly(c, t):
    acc = c[-1]
    for x in reversed(c[:-1]):
        acc = x + t*acc
    return acc


def series(p, v, k, order):
    """Velocity and position Taylor coefficients about an independent state."""
    x, y, z = [v[0]], [v[1]], [v[2]]
    s = [dnorm(v)]
    falling_vertical = v[0] == v[2] == 0 and v[1] <= 0
    for j in range(order):
        if j and falling_vertical:
            s.append(-y[j])  # analytic continuation from the release at rest
        elif j:
            # Symmetric convolution, remove the two s_0*s_j terms.
            b = 2*(x[0]*x[j]+y[0]*y[j]+z[0]*z[j])
            for i in range(1, j//2+1):
                l = j-i
                term = x[i]*x[l]+y[i]*y[l]+z[i]*z[l]-s[i]*s[l]
                b += term if i == l else 2*term
            s.append(b/(2*s[0]))
        for a in (x, y, z):
            acc = sum(s[i]*a[j-i] for i in range(j+1))
            a.append((-k*acc-(DG if j == 0 and a is y else DZ))/(j+1))
    vc = (x, y, z)
    pc = tuple([origin]+[c/(j+1) for j, c in enumerate(a)] for origin, a in zip(p, vc))
    return pc, vc


def dstate(curves, t):
    return tuple(dpoly(c, t) for c in curves)


def plane_time(pc, normal, offset, lo, hi):
    """Isolate the unique root of an independently proven monotone projection."""
    f = [ddot(c, normal) for c in zip(*pc)]
    f[0] -= offset
    fl, fh = dpoly(f, lo), dpoly(f, hi)
    if fh > 0:
        return None
    require(fl >= -D('1e-29'), "Reference trajectory already inside a surface")
    for _ in range(112):
        mid = (lo+hi)/2
        if dpoly(f, mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo+hi)/2


class AuditSolid:
    """Bounding tests in a second representation, with decimal face equations."""

    def __init__(self, obj):
        self.cup = isinstance(obj, Cup)
        self.id = 0 if self.cup else obj.id
        self.c = dv(obj.floor if self.cup else obj.center)
        if self.cup:
            self.axes = (dv(X), dv(Z), dv(Y))
            self.height = D(str(obj.depth))
            self.radius = D(str(obj.radius))
            self.outer = self.radius+D(str(obj.wall))
            self.base = D(str(obj.base))
            self.half = (self.radius, self.radius, DZ)
            self.bound = math.hypot(float(self.outer), max(obj.base, obj.depth))
        else:
            self.axes = tuple(dunit(dv(a)) for a in (obj.along, obj.across, obj.normal))
            self.half = tuple(D(str(a))/2 for a in (obj.length, obj.width, obj.thickness))
            self.bound = float(dnorm(self.half))
        self.n = self.axes[2]
        self.offset = ddot(self.c, self.n)+self.half[2]+DR
        self.cf = floats(self.c)

    def possible(self, p, travel):
        # One-axis separations suffice to reject a whole swept region.
        d = tuple(a-b for a, b in zip(p, self.c))
        u, w, y = (ddot(d, a) for a in self.axes)
        pad = DR+travel
        if self.cup:
            rho = (u*u+w*w).sqrt()
            if y > self.height+pad or y < -self.base-pad or rho > self.outer+pad:
                return False, False
            interior = rho + pad < self.radius
            if interior and y > pad:
                return False, False
            return True, interior and y >= DR-D('1e-28')
        l, b, t = self.half
        if abs(u) > l+pad or abs(w) > b+pad or abs(y) > t+pad:
            return False, False
        # Near a rounded edge, an inflated OBB alone is too conservative.
        lower2 = sum(max(abs(x)-h, DZ)**2 for x, h in zip((u, w, y), self.half))
        if lower2 > pad**2:
            return False, False
        return True, abs(u)+travel < l and abs(w)+travel < b and y >= t+DR-D('1e-28')

    def find(self, pc, vc, lo, hi, p, v, acc, speed):
        possible, over_face = self.possible(p, speed*(hi-lo)+D('1e-28'))
        if not possible:
            return None
        if over_face:
            vn = ddot(v, self.n)
            margin = acc*(hi-lo)
            if vn > margin:  # strictly opening, including the departing solid
                return None
            if vn < -margin:
                return plane_time(pc, self.n, self.offset, lo, hi)
        require(hi-lo > D('1e-15'), f"Unexcluded graze, edge or wrong face on solid {self.id}")
        mid = (lo+hi)/2
        early = self.find(pc, vc, lo, mid, p, v, acc, speed)
        if early is not None:
            return early
        return self.find(pc, vc, mid, hi, dstate(pc, mid), dstate(vc, mid), acc, speed)


def audit_pad(t, p, v, entry, guard, cup: AuditSolid):
    """Recompute pad impulse and integrate rolling time/distance in speed space."""
    require(entry is not None and guard is not None, "Reference missed the cup mouth")
    inertia_per_mass = D(2)*DR**2/5
    delta = tuple(-c/(1+DR**2/inertia_per_mass) for c in (v[0], DZ, v[2]))
    require(dnorm(delta) <= -D('.48')*v[1], "Reference pad would slip")
    roll = (v[0]+delta[0], DZ, v[2]+delta[2])
    spin = (-DR*delta[2]/inertia_per_mass, DZ, DR*delta[0]/inertia_per_mass)
    # Simpson quadrature of dt/du and dx/du from zero to initial roll speed.
    u = dnorm(roll)
    k = D(3)*D('1.225')*D('.47')/(8*7850*DR)
    seconds = length = DZ
    n = 128
    for j in range(n+1):
        speed = u*j/n
        a = (D('.10')*DG+k*speed**2)/(1+inertia_per_mass/DR**2)
        weight = 1 if j in (0, n) else 4 if j % 2 else 2
        seconds += weight/a
        length += weight*speed/a
    seconds, length = seconds*u/(3*n), length*u/(3*n)
    rest = tuple(a+b*length/u for a, b in zip(p, roll)) if u else p
    clearance = cup.radius-DR-max(((a[0]-cup.c[0])**2+(a[2]-cup.c[2])**2).sqrt()
                                  for a in (guard, p, rest))
    require(clearance > 0 and cup.height > 2*DR, "Reference roll leaves cup")
    caught = Catch(float(entry[0]), floats(entry[1]), float(clearance), floats(spin),
                   float(length), float(t+seconds), floats(rest))
    return roll, caught


def reference_replay(m: Machine, *, order=18, window=32) -> Run:
    """Independent arbitrary-precision trajectory. No production events as input."""
    with localcontext() as ctx:
        ctx.prec = 40
        k = D(3)*D('1.225')*D('.47')/(8*7850*DR)
        solids = [AuditSolid(obj) for obj in (*m.bars, m.cup)]
        cup = solids[-1]
        p, v, t = dv(m.release), (DZ, DZ, DZ), DZ
        hits, steps = [], 0
        entry = guard = None
        while t < 17 and len(hits) <= 25:
            s = dnorm(v)
            acc = DG + k*(s+DG*DH*window)**2
            # Keep the fractional change in velocity small to bound the
            # series tail. The initial vertical branch is analytic at rest.
            h = DH if not s else min(DH, s/(15*acc))
            count = window if not s else min(window, max(1, int(s/(15*acc*h))))
            span = count*h
            speed = s+DG*span
            pc, vc = series(p, v, k, order)
            require(max(abs(c[-1])*span**order for c in vc) < D('1e-19'),
                    "Taylor window has not converged")
            near = [a for a in solids if math.dist(floats(p), a.cf)
                    <= a.bound + float(DR+speed*span) + 1e-9
                    and a.possible(p, speed*span+D('1e-28'))[0]]
            found = None
            if near:
                for j in range(count):
                    lo, hi = j*h, (j+1)*h
                    a0 = dstate(pc, lo) if j else p
                    b0 = dstate(vc, lo) if j else v
                    for obj in near:
                        tau = obj.find(pc, vc, lo, hi, a0, b0, acc, speed)
                        if tau is not None:
                            require(found is None or abs(tau-found[0]) > D('1e-14'),
                                    "Simultaneous reference collisions")
                            if found is None or tau < found[0]:
                                found = (tau, obj)
                    if found is not None:
                        break
            length = span if found is None else found[0]
            q, w = dstate(pc, length), dstate(vc, length)
            if v[1] < -acc*span:
                for dy in (DR, DZ):
                    height = cup.c[1]+cup.height+dy
                    if p[1] >= height >= q[1]:
                        tau = plane_time(pc, cup.n, height, DZ, length)
                        pos = dstate(pc, tau)
                        if dy:
                            guard = pos
                        else:
                            entry = (t+tau, pos)
            t, p, v = t+length, q, w
            steps += count if found is None else j+1
            if found is None:
                continue
            obj = found[1]
            n = obj.n
            point = tuple(a-DR*b for a, b in zip(p, n))
            if obj.cup:
                u, caught = audit_pad(t, p, v, entry, guard, cup)
                hits.append(Hit(0, float(t), floats(p), floats(point), Y, floats(v), floats(u), 'pad'))
                return Run(tuple(hits), caught, "settled", caught.rest_t, caught.rest, steps)
            # Decompose and recombine tangent and normal in high precision.
            vn = ddot(v, n)
            require(vn < 0, "Reference separating strike")
            tangent = tuple(a-vn*b for a, b in zip(v, n))
            u = tuple(a-DE*vn*b for a, b in zip(tangent, n))
            hits.append(Hit(obj.id, float(t), floats(p), floats(point), floats(n),
                            floats(v), floats(u), 'playing_face'))
            v = u
            entry = guard = None
        raise Invalid("Reference replay did not settle after 25 contacts")


# ---- Anti-cheat tests. All times are measured after the fact. ----

def inspect_run(m: Machine, run: Run) -> dict:
    """Check loss, contact location, note assignment, timing, entry and rest."""
    require(run.stop == 'settled' and run.catch is not None, f"Catch failed: {run.stop}")
    require(tuple(h.bar for h in run.hits) == (*range(1, 26), 0),
            "Missing, repeated or out-of-order contact")
    time_errors, interval_errors = [], []
    p, v, last_t = m.release, O, 0.
    margin = min_incident = math.inf
    bar_loss = air_loss = loss_residual = 0.
    for i, h in enumerate(run.hits):
        require(h.t > last_t and all(math.isfinite(a) for a in
                (*h.p, *h.point, *h.vin, *h.vout, *h.n, h.t)), "Invalid event data")
        require(abs(h.t-LEAD-GRID[i]) <= TOL, f"Absolute time off grid at event {i+1}")
        require(abs(h.t-run.hits[0].t-GRID[i]) <= TOL, f"Relative time off grid at event {i+1}")
        if i:
            interval_errors.append((h.t-last_t-DUR[i-1])*1000)
            require(abs(interval_errors[-1]) <= TOL*1000, f"Bad interval after {i}")
        loss = energy(p, v)-energy(h.p, h.vin)
        require(loss > 0, f"Free-flight energy failed to dissipate before event {i+1}")
        air_loss += loss
        require(math.dist(shift(h.p, h.n, -R), h.point) < 3e-10, "Incorrect sphere offset")
        if h.bar:
            b = m.bars[i]
            require(h.feature == 'playing_face' and math.dist(b.normal, h.n) < 1e-12,
                    "Wrong playing surface")
            rel = sub(h.point, b.center)
            edge = min(b.length/2-abs(dot(rel, b.along)), b.width/2-abs(dot(rel, b.across)))
            require(abs(dot(rel, b.normal)-b.thickness/2) < 3e-10 and edge > 0,
                    "Contact off the finite rectangle")
            margin = min(margin, edge)
            before, after = -dot(h.vin, b.normal), dot(h.vout, b.normal)
            min_incident = min(min_incident, before)
            require(before > 0 and 0 < after <= E*before, "Restitution bound exceeded")
            require(abs(after-E*before) < 1e-12, "Inconsistent restitution")
            # Check the decimal values that a JSON consumer actually reads.
            nd = dv(b.normal)
            require(ddot(dv(h.vout), nd) <= -DE*ddot(dv(h.vin), nd),
                    "Decimal rebound bound exceeded")
            expected = shift(h.vin, b.normal, (1+E)*before)
            require(math.dist(expected, h.vout) < 2e-12, "Tangential velocity manipulation")
            dissipated = .5*MASS*(dot(h.vin, h.vin)-dot(h.vout, h.vout))
            defect = abs(dissipated-.5*MASS*(1-E**2)*before**2)
            require(dissipated > 0 and defect < 2.e-12, "Incorrect kinetic energy loss")
            loss_residual = max(loss_residual, defect)
            bar_loss += dissipated
            time_errors.append((h.t-LEAD-GRID[i])*1000)
        else:
            require(h.feature == 'pad' and h.n == Y and h.vin[1] < 0 and
                    abs(h.point[1]-m.cup.floor[1]) < 3.e-10, "Not a pad landing")
        p, v, last_t = h.p, h.vout, h.t
    hit, c, cup = run.hits[-1], run.catch, m.cup
    require(run.hits[-2].t < c.entry_t < hit.t <= c.rest_t, "Invalid catch chronology")
    require(abs(c.entry_t-LEAD-GRID[-1]) <= TOL, "Entry off grid")
    require(abs(c.entry[1]-cup.floor[1]-cup.depth) < 3e-10 and c.clearance > 0,
            "Cup mouth not cleared")
    require(all(radial(a, cup)+R < cup.radius for a in (c.entry, hit.p, c.rest))
            and abs(c.rest[1]-cup.floor[1]-R) < 3e-10, "Sphere not inside cup")
    require(norm(sub(v, mul(cross(c.spin, Y), R))) < 1e-11, "Unexpected pad slip")
    require(norm(sub(hit.vout, (hit.vin[0], 0., hit.vin[2]))) <= -MU*hit.vin[1],
            "Tangential pad impulse outside friction cone")
    require(math.dist(c.rest, run.end_p) < 1e-12 and run.end_t == c.rest_t,
            "Rest state mismatch")
    roll_loss = MASS*(.5*dot(v, v)+.2*R**2*dot(c.spin, c.spin))
    pad_loss = .5*MASS*dot(hit.vin, hit.vin)-roll_loss
    drop = m.release[1]-c.rest[1]
    total = MASS*G*drop
    require(pad_loss > 0 and abs(total-air_loss-bar_loss-pad_loss-roll_loss) < 1e-9,
            "Energy budget does not close")
    return dict(notes_hit=25, timing_rmse_ms=math.sqrt(sum(e*e for e in time_errors)/25),
                max_abs_error_ms=max(map(abs, time_errors)),
                max_interval_error_ms=max(map(abs, interval_errors)),
                drop_height_m=drop, flight_to_pad_s=hit.t, music_duration_s=hit.t-run.hits[0].t,
                entry_error_ms=(c.entry_t-LEAD-GRID[-1])*1000,
                pad_error_ms=(hit.t-LEAD-GRID[-1])*1000, min_edge_margin_m=margin,
                min_incident_normal_speed_m_s=min_incident, rk4_steps=run.steps,
                cup_caught=True, settled_at_s=c.rest_t, cup_clearance_m=c.clearance,
                energy_J=dict(gravity=total, airborne_drag=air_loss, bar_impacts=bar_loss,
                              pad_impact=pad_loss, rolling=roll_loss,
                              max_impact_law_residual=loss_residual))


def compare_runs(a: Run, b: Run) -> dict:
    require(a.catch is not None and b.catch is not None and
            tuple(h.bar for h in a.hits) == tuple(h.bar for h in b.hits),
            "Independent contact sequence differs")
    dt = dp = dvmax = 0.
    for x, y in zip(a.hits, b.hits):
        dt = max(dt, abs(x.t-y.t))
        dp = max(dp, math.dist(x.p, y.p), math.dist(x.point, y.point))
        dvmax = max(dvmax, math.dist(x.vin, y.vin), math.dist(x.vout, y.vout))
        require(x.feature == y.feature and math.dist(x.n, y.n) <= 2e-12,
                "Independent contact surface differs")
    require(dt < 2e-8 and dp < 2e-7 and dvmax < 2e-7, "Reference contact discrepancy")
    u, v = a.catch, b.catch
    require(max(abs(u.entry_t-v.entry_t), abs(u.rest_t-v.rest_t), math.dist(u.entry, v.entry),
                math.dist(u.spin, v.spin)*R, math.dist(u.rest, v.rest),
                abs(u.clearance-v.clearance), abs(u.rolling_distance-v.rolling_distance)) < 2.e-7,
            "Reference catch discrepancy")
    return dict(max_contact_time_difference_s=dt, max_contact_position_difference_m=dp,
                max_velocity_difference_m_s=dvmax, max_rest_position_difference_m=math.dist(u.rest, v.rest))


def verify(m: Machine) -> tuple[Run, dict]:
    gap = check_layout(m)
    run = simulate(m)
    report = inspect_run(m, run)
    smaller = simulate(m, DT/2)
    inspect_run(m, smaller)
    other = reference_replay(m)
    ref = compare_runs(run, other)
    stats = observations(other)
    require(stats['failure_cause'] is None, "Independent replay off grid")
    report.update(bar_pairs_checked=300, min_bar_separating_gap_m=gap,
                  half_step=compare_runs(run, smaller),
                  independent=dict(method="40-digit Decimal Taylor order 18", substeps=other.steps,
                                   timing_rmse_ms=stats['timing_rmse_ms'], **ref))
    return run, report


# ---- Local repairs. No I/O or optimizer history is needed at runtime. ----

def continue_from(release: Vec, prefix: tuple[Bar, ...], p: Vec, v: Vec, t: float,
                  phase=0., scale=1.) -> Machine:
    """Forward substitution in the same shooting equations, after a locked hit."""
    bars = list(prefix)
    if bars:
        p, v = fly(p, v, LEAD+GRID[len(bars)]-t)
    for i in range(len(bars), 25):
        n = aim(i, v, phase, scale if i < 24 else 1.)
        bars.append(place(i, p, n, phase))
        p, v = fly(p, bounce(v, n), DUR[i])
    return Machine(release, tuple(bars), catch_at(p, v))


def base_machine() -> Machine:
    """Direct solution for use by the two-argument repair API."""
    p, v = fly(O, O, LEAD)
    return continue_from(O, (), p, v, LEAD)


def finish_edit(old: Machine, release: Vec, prefix: tuple[Bar, ...]) -> Machine:
    k = len(prefix)
    # The old suffix has been removed. Measure the changed hit, especially
    # important for TWIST: a finite-radius ball meets the rotated plane early.
    probe = simulate(Machine(release, prefix, old.cup), stop_at=k)
    if (probe.stop != 'prefix measured' or len(probe.hits) != k or
            any(x.bar != i+1 or x.feature != 'playing_face' or
                abs(x.t-LEAD-GRID[i]) > TOL for i, x in enumerate(probe.hits))):
        raise Infeasible(f"Locked prefix not playable through bar {k}: {probe.stop}")
    h = probe.hits[-1]
    # Collision-aware fallback fan. A failed design is discarded in full.
    issues = []
    for angle, scale in ((0, 1.), (28, 1.), (-28, 1.), (55, .9), (-55, .9),
                         (90, 1.12), (-90, 1.12), (140, .85), (-140, .85), (180, 1.)):
        try:
            m = continue_from(release, prefix, h.p, h.vout, h.t, math.radians(angle), scale)
            check_layout(m)
            result = simulate(m)
            if (len(result.hits) > k and result.hits[k].bar in range(1, k+1)
                    and result.hits[k].t < LEAD+GRID[k]-TOL):
                # This repeat occurs before any legal next strike. Changing
                # the suffix cannot fix it. MOVE can revisit the approach.
                issues.append(result.stop)
                break
            inspect_run(m, result)
            return m
        except (Invalid, Infeasible) as exc:
            issues.append(str(exc))
            if k == 25:
                break
    raise Infeasible(f"No clean continuation after {k}. First rejection: {issues[0]}")


def twist_repair(k: int, delta_angle: float, machine: Machine | None = None, *,
                 axis: Vec | None = None) -> Machine:
    """1-based. Right-handed radians about the width axis or a world-space axis.

    Keep the original material point under the pivot. Earlier bars do not move.
    Returns a new, fully replayed layout. Call verify(result) for the slow audit.
    """
    if type(k) is not int or not 1 <= k <= 25 or not math.isfinite(delta_angle):
        raise ValueError("Use a bar ID 1..25 and a finite rotation in radians")
    m = machine if machine is not None else base_machine()
    run = simulate(m)
    inspect_run(m, run)
    b = m.bars[k-1]
    if delta_angle == 0:
        return m
    a = b.across if axis is None else unit(axis)
    pivot = run.hits[k-1].point

    def turn(u):
        return rotate(u, a, delta_angle)

    locked = replace(b, center=add(pivot, turn(sub(b.center, pivot))),
                     along=turn(b.along), across=turn(b.across), normal=turn(b.normal))
    return finish_edit(m, m.release, (*m.bars[:k-1], locked))


def least_step(cols: list[Vec], residual: Vec) -> list[float]:
    """Damped minimum-norm step -J^T (J J^T + lambda I)^(-1) r.

    Only a 3 by 3 solve regardless of the number of upstream normals. Cramer's
    reciprocal basis keeps the same implementation portable to TypeScript.
    """
    lam = 1e-11 * max(1., sum(dot(c, c) for c in cols))
    a, b, c = (tuple(sum(col[i]*col[j] for col in cols) + (lam if i == j else 0.)
                     for j in range(3)) for i in range(3))
    adj = (cross(b, c), cross(c, a), cross(a, b))
    det = dot(a, adj[0])
    if det <= 0:
        raise Infeasible("Singular upstream response")
    y = tuple(-dot(q, residual)/det for q in adj)
    return [dot(col, y) for col in cols]


def retarget(m: Machine, actual: Run, locked: Bar, count: int, uv=(0., 0.)):
    """Solve for count upstream surface normals, holding the edited bar fixed.

    Tangent variables are small rotations in the two local tangent directions.
    A ballistic Jacobian preconditions Newton. The residual and every accepted
    line-search step use the *full* drag integrator. Re-linearize each iteration.
    """
    end = locked.id - 1
    start = end-count
    initial = actual.hits[start]
    target = shift(shift(locked.target, locked.along, uv[0]*locked.length),
                   locked.across, uv[1]*locked.width)
    span = LEAD+GRID[end]-initial.t
    if math.dist(initial.p, target) > (norm(initial.vin)+.5*G*span)*span + locked.length:
        raise Infeasible("Target beyond the free-flight distance bound")
    normals = [b.normal for b in m.bars[start:end]]

    def evaluate(ns):
        p, v, t = initial.p, initial.vin, initial.t
        bars, dp, dvel = [], [], []
        for i, n in enumerate(ns, start):
            if -dot(v, n) < .15:
                raise Infeasible("Upstream impact lost")
            bar = place(i, p, n)
            bars.append(bar)
            duration = LEAD+GRID[i+1]-t
            # For earlier variables d(bounce)/dv = I - (1+e) n n^T.
            dvel = [shift(w, n, -(1+E)*dot(w, n)) for w in dvel]
            for axis in bar.axes[:2]:
                dvel.append(mul(add(mul(n, dot(v, axis)), mul(axis, dot(v, n))), -(1+E)))
                dp.append(O)
            dp = [shift(a, w, duration) for a, w in zip(dp, dvel)]
            p, v = fly(p, bounce(v, n), duration)
            t = LEAD+GRID[i+1]
        return sub(p, target), dp, bars, v

    state = evaluate(normals)
    for _ in range(18):
        error, jac, bars, vin = state
        if norm(error) < 2e-11:
            if dot(vin, locked.normal) >= -.15:
                raise Infeasible("Moved face would be struck from behind")
            return (*m.bars[:start], *bars, locked)
        step = least_step(jac, error)
        factor = min(1., .30/max(1.e-15, *map(abs, step[:2*count])))
        for _ in range(9):
            ns = [unit(shift(shift(b.normal, b.along, factor*step[2*i]),
                             b.across, factor*step[2*i+1])) for i, b in enumerate(bars)]
            try:
                candidate = evaluate(ns)
                if norm(candidate[0]) < norm(error):
                    state = candidate
                    break
            except Infeasible:
                pass
            factor *= .5
        else:
            break
    raise Infeasible(f"Upstream solve stalled at {norm(state[0]):.5g} m")


def first_bounce(m: Machine, locked: Bar) -> tuple[Bar, Bar]:
    """A single adjustable bounce has only two angular degrees of freedom.

    Invert the drag trajectory to a trial point on bar 2. The signed distance
    from that required launch to the restitution sphere is a scalar. Find a
    zero along the locked face, leaving both that face and the release fixed.
    """
    p, v = fly(m.release, O, LEAD)
    center = mul(v, (1-E)/2)
    radius = norm(v)*(1+E)/2

    def signed(a, b, duration):
        target = shift(shift(locked.target, locked.along, a*locked.length),
                       locked.across, b*locked.width)
        proposal = shift(mul(sub(target, p), 1/duration), Y, .5*G*duration)
        for _ in range(8):
            error = sub(target, fly(p, proposal, duration)[0])
            if norm(error) < 1e-12:
                break
            proposal = shift(proposal, error, 1/duration)
        return math.dist(proposal, center)-radius, proposal

    # Try the exact grid first. The small timing alternatives are explicitly
    # inside the requested tolerance and are always remeasured by CCD.
    for dt in (0., .005, -.005, .010, -.010):
        duration = DUR[0]+dt
        f0, u = signed(0., 0., duration)
        if abs(f0) < 1e-11:
            return place(0, p, unit(sub(u, v))), locked
        # Search edges, then corners. Prefer broad contact margins.
        for limit in (.40, .495):
            for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1),
                         (1, -1), (-1, 1), (1, 1), (-1, -1)):
                hi = limit
                fh, _ = signed(a*hi, b*hi, duration)
                if f0*fh > 0:
                    continue
                lo, fl = 0., f0
                for _ in range(44):
                    frac = max(.08, min(.92, fl/(fl-fh)))
                    z = lo+frac*(hi-lo)
                    f, u = signed(a*z, b*z, duration)
                    if abs(f) < 1e-11:
                        return place(0, p, unit(sub(u, v))), locked
                    if f*fl <= 0:
                        hi, fh = z, f
                    else:
                        lo, fl = z, f
    raise Infeasible("Bar 2 is outside the one-bounce search from the fixed release")


def move_repair(k: int, delta_pos: Vec, machine: Machine | None = None) -> Machine:
    """Translate bar k by a world-space XYZ displacement in metres. No re-tilt.

    Start with two upstream bars. Enlarge the correction if needed. With no
    earlier bar (k=1) translate the rest release as well. For k=2 first try
    a finite-face target with the original release. No initial push is used.
    Infeasible edits raise Infeasible instead of returning an unchecked layout.
    """
    if (type(k) is not int or not 1 <= k <= 25 or len(delta_pos) != 3 or
            not all(math.isfinite(x) for x in delta_pos)):
        raise ValueError("Use a bar ID 1..25 and three finite displacements in metres")
    m = machine if machine is not None else base_machine()
    b = m.bars[k-1]
    locked = replace(b, center=add(b.center, delta_pos))
    if norm(delta_pos) == 0:
        inspect_run(m, simulate(m))
        return m
    if k == 1:
        return finish_edit(m, add(m.release, delta_pos), (locked,))
    if locked.target[1]-norm(locked.half) >= m.release[1]:
        raise Infeasible("Moved bar above available gravitational head")
    reach = .5*G*(LEAD+GRID[k-1]+TOL)**2
    if math.dist(locked.target, m.release) > reach + norm(locked.half):
        raise Infeasible("No passive trajectory can cover this distance in time")
    if k == 2:
        return finish_edit(m, m.release, first_bounce(m, locked))
    actual = simulate(m)
    inspect_run(m, actual)
    failures = []
    counts = sorted({min(k-1, n) for n in (2, 3, 4, 6, 9, 14, 24)})
    # Prefer centered strikes. An alternate contact on the *same* face can
    # also change the outgoing direction enough to prevent a double hit.
    alternatives = ((-.35, 0.), (.35, 0.), (0., -.35), (0., .35),
                    (-.4, .38), (.4, -.38), (-.4, -.38), (.4, .38))
    tried = set()

    def attempt(count, uv):
        tried.add((count, uv))
        prefix = retarget(m, actual, locked, count, uv)
        return finish_edit(m, m.release, prefix)

    for count in counts:
        try:
            return attempt(count, (0., 0.))
        except (Invalid, Infeasible) as exc:
            failures.append(str(exc))
            if "repeat hit" in str(exc):
                for uv in alternatives:
                    try:
                        return attempt(count, uv)
                    except (Invalid, Infeasible) as err:
                        failures.append(str(err))
    for count in reversed(counts):
        for uv in alternatives:
            if (count, uv) in tried:
                continue
            try:
                return attempt(count, uv)
            except (Invalid, Infeasible) as exc:
                failures.append(str(exc))
    raise Infeasible(f"Cannot recover bar {k} from the fixed release: {failures[-1]}")


# ---- Portable, self-describing data. No cached launch/flight state is loaded. ----

def physics_data() -> dict:
    return dict(units="metres, seconds, kilograms, radians. XYZ right handed, +Y upward",
                gravity_m_s2=[0., -G, 0.], max_step_s=DT, integrator="classical RK4",
                ccd="continuous cubic Hermite sweep against solid oriented boxes and annular cup",
                air_density_kg_m3=AIR, sphere_drag_coefficient=CD, drag_factor_per_m=DRAG,
                drag_law="a_drag = -k |v| v, still air", restitution=E,
                bar_contact="stationary, frictionless. Normal impulse only",
                brass_density_kg_m3=BRASS_DENSITY, brass_young_modulus_Pa=YOUNG,
                tuning="uniform free-free flexural fundamental, f = beta^2 h sqrt(E/(12 rho)) / (2 pi L^2)",
                beta=BETA, pitch_factor_Hz_m2=PITCH_FACTOR)


def score_data() -> dict:
    return dict(title="Happy Birthday", key="C major", bpm=BPM, beat_duration_s=60/BPM,
                first_onset_after_release_s=LEAD, duration_to_pad_s=GRID[-1],
                tolerance_ms=TOL*1000, notes=[
                    dict(bar_id=i+1, note=NAMES[n], midi=n, frequency_hz=frequency(n),
                         beats_until_next=TICKS[i]/4, onset_s=GRID[i])
                    for i, n in enumerate(MIDI)])


def geometry(m: Machine) -> dict:
    cup = m.cup
    return dict(marble=dict(count=1, material="solid steel", radius=R,
                            density_kg_m3=STEEL, mass_kg=MASS, inertia_kg_m2=.4*MASS*R**2),
                initial_state=dict(time_s=0., position=m.release, velocity=O, angular_velocity=O),
                bars=[dict(id=b.id, note=NAMES[MIDI[b.id-1]], midi=MIDI[b.id-1],
                           material="satin brass", center=b.center, normal=b.normal,
                           length_axis=b.along, width_axis=b.across, length=b.length,
                           width=b.width, thickness=b.thickness,
                           frequency_hz=PITCH_FACTOR/b.length**2) for b in m.bars],
                cup=dict(material="gold", floor_center=cup.floor,
                         rim_center=shift(cup.floor, Y, cup.depth), axis=Y, inner_radius=cup.radius,
                         depth=cup.depth, wall_thickness=cup.wall, base_thickness=cup.base,
                         liner="yielding pad with plastic normal impact",
                         normal_restitution=0., static_friction=MU,
                         resisting_moment_over_normal_force_times_radius=C_RR))


def event_data(h: Hit) -> dict:
    return dict(type="bar_contact" if h.bar else "cup_floor_contact", bar_id=h.bar or None,
                note=NAMES[MIDI[h.bar-1]] if h.bar else None, midi=MIDI[h.bar-1] if h.bar else None,
                time_s=h.t, score_time_s=h.t-LEAD,
                timing_error_ms=1000*(h.t-LEAD-GRID[h.bar-1]),
                marble_center=h.p, contact_point=h.point, normal=h.n, feature=h.feature,
                velocity_before=h.vin, velocity_after=h.vout, impulse_N_s=h.impulse,
                normal_speed_before=-dot(h.vin, h.n), normal_speed_after=dot(h.vout, h.n))


def run_data(run: Run) -> dict:
    c = run.catch
    return dict(events=[event_data(h) for h in run.hits],
                termination=dict(reason=run.stop, time_s=run.end_t, position=run.end_p),
                catch=None if not c else dict(
                    entry_time_s=c.entry_t, entry_center=c.entry, min_wall_clearance_bound_m=c.clearance,
                    landing_time_s=run.hits[-1].t, spin_after_impact_rad_s=c.spin,
                    rolling_distance_m=c.rolling_distance, settled=True,
                    rest_state=dict(time_s=c.rest_t, position=c.rest, velocity=O, angular_velocity=O)))


def solution_data(m: Machine, run: Run, report: dict) -> dict:
    return dict(name="GRAVITY, COMPOSED", schema_version=1, physics=physics_data(),
                score=score_data(), **geometry(m), **run_data(run), verification=report)


def milestone_trials(history: list[Trial]) -> list[tuple[str, Trial]]:
    """Choose from measured outcomes, without injecting or staging failures."""
    stats = [observations(x.run) for x in history]
    selected = {}

    def pick(title, predicate, key=None):
        eligible = [i for i, t in enumerate(stats) if predicate(t, history[i].run)]
        if eligible:
            ix = eligible[0] if key is None else max(eligible, key=lambda j: key(stats[j]))
            selected[ix] = title

    selected[0] = "Steady-interval estimate"
    pick("First three playing faces", lambda a, r: a['notes_hit'] >= 3)
    pick("Early rhythm breakdown", lambda a, r: a['on_beat_prefix'] < a['notes_hit'] <= 12,
         lambda a: a['timing_rmse_ms'])
    pick("Fifteen consecutive on-beat strikes", lambda a, r: a['on_beat_prefix'] >= 15)
    pick("Complete melody, missed cup", lambda a, r: a['notes_hit'] == 25 and not r.catch)
    pick("Longest incomplete melody", lambda a, r: a['notes_hit'] < 25,
         lambda a: (a['notes_hit'], a['on_beat_prefix']))
    pick("Notes on time, catch off grid",
         lambda a, r: a['on_beat_prefix'] == 25 and r.catch and a['failure_cause'])
    if len(selected) < 7:
        pick("First clean replay", lambda a, r: a['failure_cause'] is None)
    selected[len(history)-1] = "Converged and independently verified"
    return [(title, history[ix]) for ix, title in sorted(selected.items())]


def learning_data(history: list[Trial]) -> dict:
    summaries = [dict(attempt=trial.attempt, max_shooting_defect_m_s=trial.defect,
                      **observations(trial.run)) for trial in history]
    # Ensure the "clean" label means the same thing as in a fresh replay.
    for trial, metrics in zip(history, summaries):
        if metrics['failure_cause'] is None:
            check_layout(trial.machine)
            inspect_run(trial.machine, trial.run)
    milestones = [dict(label=title, **summaries[tr.attempt-1], **geometry(tr.machine),
                       **run_data(tr.run)) for title, tr in milestone_trials(history)]
    return dict(name="GRAVITY, COMPOSED", schema_version=1, physics=physics_data(), score=score_data(),
                method="Steady-interval vacuum helix, then block Jacobi multiple shooting with drag",
                attempt_definition="One full static machine replay. Design probes, repairs and repeat audits excluded.",
                notes_hit_definition="Consecutive assigned playing faces in order, including late strikes",
                rmse_definition="Milliseconds from the absolute grid over that prefix. The cup is separate.",
                clean_definition="All 25 faces in order, intervals, onsets, rim entry and landing within tolerance, passive settling and disjoint geometry",
                stopping_rule="Clean complete replay and maximum incident velocity defect below 2e-12 m/s",
                total_attempts=len(history),
                first_clean_attempt=next(x['attempt'] for x in summaries if x['failure_cause'] is None),
                attempts=summaries, milestones=milestones)


def parse_machine(payload: dict) -> Machine:
    def vec(v):
        require(isinstance(v, (tuple, list)) and len(v) == 3 and
                all(type(x) in (float, int) and math.isfinite(x) for x in v), "Bad XYZ vector")
        return tuple(v)

    bars = tuple(Bar(b['id'], vec(b['center']), vec(b['length_axis']), vec(b['width_axis']),
                     vec(b['normal']), b['length'], b['width'], b['thickness']) for b in payload['bars'])
    c = payload['cup']
    return Machine(vec(payload['initial_state']['position']), bars,
                   Cup(vec(c['floor_center']), c['inner_radius'], c['depth'],
                       c['wall_thickness'], c['base_thickness']))


def same_data(a, b, path='root', *, tolerance=0.):
    """Reject extra, missing, non-finite or altered claims in the export."""
    if isinstance(b, dict):
        require(isinstance(a, dict) and a.keys() == b.keys(), f"Different fields at {path}")
        for k in b:
            same_data(a[k], b[k], f"{path}.{k}", tolerance=tolerance)
    elif isinstance(b, (list, tuple)):
        require(isinstance(a, (list, tuple)) and len(a) == len(b), f"Wrong length at {path}")
        for i, (x, y) in enumerate(zip(a, b)):
            same_data(x, y, f"{path}[{i}]", tolerance=tolerance)
    elif type(b) is float:
        require(type(a) in (int, float) and math.isfinite(a) and abs(a-b) <= tolerance,
                f"Numeric mismatch at {path}")
    else:
        require(type(a) is type(b) and a == b, f"Mismatch at {path}")


def check_claims(payload: dict, m: Machine, run: Run, stats: dict):
    expected = solution_data(m, run, stats)
    require(payload.keys() == expected.keys(), "Unknown or missing solution field")
    for k, value in expected.items():
        tol = 2.e-8 if k in ('events', 'catch', 'termination', 'verification') else 0.
        same_data(payload[k], value, k, tolerance=tol)
    for event in payload['events'][:-1]:
        a, b = event['normal_speed_before'], event['normal_speed_after']
        require(0 < b <= E*a and abs(b-E*a) < 1.e-12, "Reported restitution invalid")
        n = event['normal']
        vi, vo = event['velocity_before'], event['velocity_after']
        require(dot(vo, n) <= -E*dot(vi, n) and
                ddot(dv(vo), dv(n)) <= -DE*ddot(dv(vi), dv(n)),
                "Reported vectors exceed restitution")
        require(abs(a+dot(vi, n)) < 1.e-12 and abs(b-dot(vo, n)) < 1.e-12
                and math.dist(shift(vi, n, (1+E)*a), vo) < 2.e-12, "Reported impulse invalid")


def verify_solution(payload: dict) -> tuple[Machine, Run, dict]:
    m = parse_machine(payload)
    run, stats = verify(m)
    check_claims(payload, m, run, stats)
    return m, run, stats


def replay_milestones(data: dict):
    same_data(data['score'], score_data())
    same_data(data['physics'], physics_data())
    snaps, attempts = data['milestones'], data['attempts']
    require(6 <= len(snaps) <= 8 and len(attempts) == data['total_attempts'], "Bad history length")
    prev = 0
    for row in snaps:
        n = row['attempt']
        require(prev < n <= len(attempts), "Milestone order changed")
        prev = n
        m = parse_machine(row)
        check_layout(m)
        run = simulate(m)
        metrics = observations(run)
        if metrics['failure_cause'] is None:
            inspect_run(m, run)
        expected = dict(label=row['label'], attempt=n, max_shooting_defect_m_s=row['max_shooting_defect_m_s'],
                        **metrics, **geometry(m), **run_data(run))
        same_data(row, expected, f"attempt {n}", tolerance=2e-8)
        same_data(attempts[n-1], dict(attempt=n, max_shooting_defect_m_s=row['max_shooting_defect_m_s'],
                                      **metrics), f"summary {n}", tolerance=2e-8)
    require(prev == len(attempts) and not snaps[-1]['failure_cause'], "Missing final convergence")


def read_json(path):
    def unique(pairs):
        d = dict(pairs)
        require(len(d) == len(pairs), "Duplicate JSON key")
        return d

    def invalid(value):
        raise Invalid(f"Nonfinite JSON value {value}")

    return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique,
                      parse_constant=invalid)


def write_json(path, data):
    path = Path(path)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


# ---- Regression tests and report. No assertions disabled by python -O. ----

def regression_checks(m: Machine, run: Run, stats: dict) -> list[str]:
    checks = []

    def reject(name, fn):
        try:
            fn()
        except Invalid:
            checks.append(name)
            return
        raise Invalid(f"Negative test was accepted: {name}")

    reject("oversize RK4 step", lambda: simulate(m, .00051))
    # Independent exact solution for the straight fall from rest.
    a = math.sqrt(G*DRAG)*run.hits[0].t
    dist = math.log(math.cosh(a))/DRAG
    speed = math.sqrt(G/DRAG)*math.tanh(a)
    require(math.dist(shift(m.release, Y, -dist), run.hits[0].p) < 1e-11
            and math.dist(mul(Y, -speed), run.hits[0].vin) < 1e-11,
            "Release disagrees with the exact vertical solution")
    checks.append("analytic fall from rest")
    box = Bar(1, O, X, Z, (0., -1., 0.), .26)
    # A shallow pass over each rounded feature. Neither endpoint overlaps.
    for feature, z in (("edge", 0.), ("corner", .006)):
        planar = math.sqrt(.01499**2-z**2)/math.sqrt(2)
        p = (-.130-planar-.001, -.0045-planar+.001, .0425+z if z else 0.)
        v = (4., -4., 0.)
        q, w = rk4(p, v, DT)
        s, obj = first_contact(p, v, q, w, DT, [box])
        require(distance_box(p, box) > R and distance_box(q, box) > R
                and obj is box and 0 < s < .5, f"Missed swept {feature}")
        point = rk4(p, v, s*DT)[0]
        require(closest_box(point, box)[2] == feature and abs(distance_box(point, box)-R) < 1e-12,
                f"Bad {feature} root")
        checks.append("intra-step "+feature)
    cup = Cup(O)
    d = .01499/math.sqrt(2)
    p, v = (cup.outer+d-.001, cup.depth+d+.001, 0.), (4., -4., 0.)
    q, w = rk4(p, v, DT)
    s, obj = first_contact(p, v, q, w, DT, [cup])
    require(obj is cup and 0 < s < .5 and min(distance_cup(p, cup), distance_cup(q, cup)) > R
            and abs(distance_cup(rk4(p, v, s*DT)[0], cup)-R) < 1e-11, "Missed annular lip")
    checks.append("intra-step cup rim")
    require(len(roots((.25, -1., 1.))) == 1 and roots((.25, -1., 1.))[0] == .5,
            "Lost even root")
    checks.append("tangent root")
    # Move a non-next bar across the vertical release path. It must fire first.
    blocker = replace(m.bars[19], center=shift(m.release, Y, -.19),
                      along=X, across=(0., 0., -1.), normal=Y)
    changed = replace(m, bars=(*m.bars[:19], blocker, *m.bars[20:]))
    trace = []
    wrong = simulate(changed, on_strike=trace.append)
    require(trace and trace[0].bar == 20 and trace == [h for h in wrong.hits if h.bar],
            "Replay masked an unintended contact")
    reject("intervening solid", lambda: inspect_run(changed, wrong))
    overlap = replace(m.bars[1], center=m.bars[0].center)
    reject("intersecting boxes", lambda: check_layout(replace(m, bars=(m.bars[0], overlap, *m.bars[2:]))))
    reject("wrong pitch length", lambda: check_layout(replace(
        m, bars=(replace(m.bars[0], length=m.bars[0].length+.001), *m.bars[1:]))))
    h = run.hits[0]
    for desc, spoof in (("normal boost", replace(h, vout=shift(h.vout, h.n, 1e-5))),
                        ("tangent boost", replace(h, vout=shift(h.vout, m.bars[0].along, .001))),
                        ("late onset", replace(h, t=h.t+.013)),
                        ("fake contact point", replace(h, point=shift(h.point, Y, .001)))):
        reject(desc, lambda: inspect_run(m, replace(run, hits=(spoof, *run.hits[1:]))))
    reject("duplicate strike", lambda: inspect_run(m, replace(run, hits=(h, *run.hits))))
    reject("absent catch", lambda: inspect_run(m, replace(run, catch=None)))
    early = replace(run, catch=replace(run.catch, entry_t=LEAD+GRID[-1]-.013))
    require(observations(early)['failure_cause'] is not None, "Early entry graded clean")
    reject("early cup entry", lambda: inspect_run(m, early))
    reject("pad without sufficient grip", lambda: landing((4., -1., .1)))
    # A tiny boost hidden behind unaltered scalar speed fields is still illegal.
    fake = solution_data(m, run, stats)
    fake['events'][0]['velocity_after'] = shift(h.vout, h.n, 2.e-13)
    reject("roundoff-scale vector boost", lambda: check_claims(fake, m, run, stats))
    for desc, modify in (
        ("initial push", lambda s: s['initial_state'].update(velocity=[0., -.1, 0.])),
        ("changed drag", lambda s: s['physics'].update(drag_factor_per_m=0.)),
        ("fake event time", lambda s: s['events'][5].update(time_s=2.5)),
        ("wrong note", lambda s: s['events'][4].update(midi=79)),
        ("unmodeled trigger", lambda s: s.update(audio_timer=[1, 2, 3])),
        ("forged stop", lambda s: s['catch']['rest_state'].update(position=O)),
    ):
        fake = solution_data(m, run, stats)
        modify(fake)
        reject(desc, lambda: check_claims(fake, m, run, stats))
    return checks


def repair_test(m: Machine, k: int, delta, *, control=False) -> dict:
    twist = isinstance(delta, (float, int))
    name = "TWIST" if twist else "MOVE"
    changed = (twist_repair if twist else move_repair)(k, delta, m)
    b, c = m.bars[k-1], changed.bars[k-1]
    if twist:
        require(m.bars[:k-1] == changed.bars[:k-1] and m.release == changed.release, "Upstream twist drift")
        pivot = simulate(m).hits[k-1].point
        require(math.dist(c.normal, rotate(b.normal, b.across, delta)) < 1.e-13
                and math.dist(c.center, add(pivot, rotate(sub(b.center, pivot), b.across, delta))) < 1.e-13,
                "Twist angle or pivot unlocked")
    else:
        require(c == replace(b, center=add(b.center, delta)), "Moved bar was not held rigidly")
        require(k == 1 or (m.release == changed.release and m.bars[:k-1] != changed.bars[:k-1]),
                "No genuine upstream correction")
    if control:
        raw = replace(m, bars=(*m.bars[:k-1], c, *m.bars[k:]))
        before = observations(simulate(raw))
        require(before['failure_cause'] is not None, "Control did not break the melody")
    replay, stats = verify(changed)
    upstream = [i+1 for i in range(k-1) if m.bars[i] != changed.bars[i]]
    return dict(kind=name, bar_id=k, delta=delta, upstream_bars=upstream,
                control=before if control else None, cup=geometry(changed)['cup'],
                locked_hit_time_s=replay.hits[k-1].t, **stats)


def stress_cases():
    """Generate three twists and three XYZ moves per bar with fixed seeds."""
    import random
    rng = random.Random(526)
    random_edits = [mul(unit(tuple(rng.gauss(0., 1.) for _ in range(3))), .115) for _ in range(25)]
    batches = [[math.radians(angle)*(-1)**k for k in range(1, 26)] for angle in (10, -12)]
    rng = random.Random(10825)
    bigger_twists = [math.radians((-1)**(k//2)*15) for k in range(1, 26)]
    xyz_moves = [tuple(round(rng.uniform(-.105, .105), 6) for _ in range(3)) for _ in range(25)]
    for batch in [*batches, [(.05, .03, -.04)]*25, random_edits, bigger_twists, xyz_moves]:
        yield from enumerate(batch, 1)


def stress_tests(m: Machine):
    """Each edit starts from m and is independently audited from scratch."""
    cases = list(stress_cases())
    rows = []
    for k, delta in cases:
        row = repair_test(m, k, delta)
        rows.append(row)
        print(f"  {len(rows):3d}/{len(cases)}  {row['kind']:5s} {k:2d}  25/25  "
              f"RMSE {row['timing_rmse_ms']:.6g} ms  settled", flush=True)
    print(f"  {len(rows)} verified repairs, maximum absolute note error "
          f"{max(x['max_abs_error_ms'] for x in rows):.6f} ms", flush=True)
    return rows



def tolerance_tests(m: Machine) -> list[dict]:
    """Seeded mounting-error probes. These deliberately omit all re-solving.

    Simultaneously perturb the release and all bar centers independently in
    XYZ, and both inclinations of every bar. The cup remains where it was.
    Trial results are indicative, not a claim about fabrication yield.
    """
    import random
    rows = []
    for mm, degrees in ((.1, .01), (.5, .05)):
        rng = random.Random(214)

        def perturb(vec):
            return add(vec, tuple(.001*rng.uniform(-mm, mm) for _ in range(3)))

        def skew(b: Bar):
            a, c = (math.radians(rng.uniform(-degrees, degrees)) for _ in range(2))

            def turn(vec):
                return rotate(rotate(vec, b.along, a), b.across, c)

            return replace(b, center=perturb(b.center), along=turn(b.along),
                           across=turn(b.across), normal=turn(b.normal))

        outcomes = []
        for _ in range(40):
            variant = Machine(perturb(m.release), tuple(skew(b) for b in m.bars), m.cup)
            trial = simulate(variant)
            reason = None
            try:
                check_layout(variant)
                inspect_run(variant, trial)
            except Invalid as exc:
                reason = str(exc)
            outcomes.append(dict(passed=reason is None, rejection=reason, **observations(trial)))
        passed = sum(x['passed'] for x in outcomes)
        print(f"  No repairs, ±{mm} mm and ±{degrees}°   {passed}/40 clean replays", flush=True)
        rows.append(dict(seed=214, max_position_error_per_axis_mm=mm,
                         max_tilt_per_axis_deg=degrees, passed=passed, trials=outcomes))
    return rows


# ---- Optional listening copy. No score or saved contact list enters the mix. ----

def render_wav(m: Machine, path: Path, rate=48000):
    """Excite a free-free beam impulse response *only* in the collision callback.

    A listening approximation, not a calibrated acoustic pressure prediction.
    Modal frequencies depend on length. Impact impulse and point determine the
    excitation. Decay constants and stereo perspective are listening choices.
    """
    import sys
    betas = (BETA, 7.853204624095838, 10.99560783800167, 14.13716549125746, 17.27875965739948)
    tau = (.37, .19, .093, .055, .029)
    brightness = (1., .36, .145, .07, .036)
    left, right = array('d'), array('d')
    excited = []

    def strike(hit: Hit):
        bar = m.bars[hit.bar-1]
        x = .5+dot(sub(hit.point, bar.center), bar.along)/bar.length
        f0 = PITCH_FACTOR/bar.length**2
        mass = BRASS_DENSITY*bar.length*bar.width*bar.thickness
        start = math.ceil(hit.t*rate)
        excited.append((hit.bar, start))
        decay = (440/f0)**.35
        frames = math.ceil(8*rate*tau[0]*decay)
        signal = array('d', [0.])*frames
        for beta, sustain, gain in zip(betas, tau, brightness):
            f = f0*(beta/BETA)**2
            sigma = (math.cosh(beta)-math.cos(beta))/(math.sinh(beta)-math.sin(beta))
            a = beta*x
            shape = math.cosh(a)+math.cos(a)-sigma*(math.sinh(a)+math.sin(a))
            if abs(shape) < 1e-6 or f >= .48*rate:
                continue
            amplitude = gain*shape**2*hit.impulse/mass
            omega = 2*math.pi*f/rate
            damp = math.exp(-1/(sustain*decay*rate))
            phase = (start-hit.t*rate)*omega
            u = math.sin(phase)*amplitude
            old = math.sin(phase-omega)*amplitude/damp
            a1, a2 = 2*damp*math.cos(omega), -damp*damp
            for j in range(min(frames, math.ceil(8*rate*sustain*decay))):
                signal[j] += u
                u, old = a1*u+a2*old, u
        pan = math.pi/4 + .29*math.tanh(hit.p[0]-m.release[0]-.35)
        for channel, gain in ((left, math.cos(pan)), (right, math.sin(pan))):
            if start+frames > len(channel):
                channel.extend(array('d', [0.])*(start+frames-len(channel)))
            for j, sample in enumerate(signal, start):
                channel[j] += gain*sample

    played = simulate(m, on_strike=strike)
    require(excited == [(h.bar, math.ceil(h.t*rate)) for h in played.hits if h.bar],
            "Audio/contact mismatch")
    # Static peak normalization after mixing. There is no sample before the
    # first real contact, and a missed bar cannot excite a mode.
    peak = max((max(map(abs, a), default=0.) for a in (left, right)), default=0.)
    gain = 29199./peak if peak else 0.
    pcm = array('h', (round(gain*s) for pair in zip(left, right) for s in pair))
    if sys.byteorder == 'big':
        pcm.byteswap()
    with wave.open(str(path), 'wb') as out:
        out.setparams((2, 2, rate, len(left), 'NONE', 'PCM'))
        out.writeframes(pcm.tobytes())
    return excited


def print_report(stats, history=None, tests=(), repairs=()):
    print("\nGRAVITY, COMPOSED     ·     verification passed")
    if history:
        print(f"  {history['total_attempts']} candidate replays   "
              f"first clean run #{history['first_clean_attempt']}   "
              f"{len(history['milestones'])} replayed milestones")
    print(f"  {stats['notes_hit']}/25 distinct playing faces   "
          f"{stats['bar_pairs_checked']} disjoint bar pairs   "
          f"minimum face margin {1000*stats['min_edge_margin_m']:.3f} mm")
    print(f"  Timing RMSE {stats['timing_rmse_ms']:.7g} ms   "
          f"maximum {stats['max_abs_error_ms']:.7g} ms   limit ±12 ms")
    print(f"  Drop {stats['drop_height_m']:.9f} m   first strike to pad {stats['music_duration_s']:.9f} s")
    print(f"  Golden cup caught and settled   entry {stats['entry_error_ms']:+.4f} ms   "
          f"pad {stats['flight_to_pad_s']:.9f} s   rest {stats['settled_at_s']:.9f} s from release")
    print(f"  Maximum contact Δt   half step {stats['half_step']['max_contact_time_difference_s']:.4g} s"
          f"   Decimal {stats['independent']['max_contact_time_difference_s']:.4g} s")
    if tests:
        print(f"  {len(tests)} regression checks passed")
    for row in repairs:
        change = (f"{math.degrees(row['delta']):+.2f}°" if row['kind'] == 'TWIST'
                  else f"{row['delta']} m")
        print(f"  {row['kind']} #{row['bar_id']} {change}   "
              f"{row['control']['notes_hit']}/25 before repair → 25/25   "
              f"RMSE {row['timing_rmse_ms']:.7g} ms   settled   "
              f"upstream bars {row['upstream_bars'] or 'unchanged'}")
    print(flush=True)


def main(argv: Sequence[str] | None = None):
    parser = argparse.ArgumentParser(description="GRAVITY, COMPOSED • solve and independently verify",
        epilog="By default, solve from scratch, audit both example repairs and export solution.json "
               "and learning_log.json. The handwritten engineering journal is never generated.")
    parser.add_argument('--verify', type=Path, metavar='SOLUTION', nargs='?',
                        const=Path(__file__).with_name('solution.json'),
                        help="audit a saved solution (default: solution.json beside this script)")
    parser.add_argument('--history', type=Path, metavar='LOG', help="also replay milestones and reproduce all attempts")
    parser.add_argument('--output-dir', type=Path, default=Path('.'), help="directory for new JSON files")
    parser.add_argument('--wav', type=Path, metavar='WAV', help="render stereo audio from a fresh collision replay")
    edits = parser.add_mutually_exclusive_group()
    edits.add_argument('--twist', nargs=2, metavar=('K', 'DEGREES'), help="save twist_solution.json")
    edits.add_argument('--move', nargs=4, metavar=('K', 'DX', 'DY', 'DZ'), help="save move_solution.json in SI units")
    parser.add_argument('--stress', action='store_true', help="audit 150 additional edits and write stress_report.json")
    parser.add_argument('--tolerances', action='store_true',
                        help="measure combined mounting errors without repairs and write tolerance_report.json")
    args = parser.parse_args(argv)
    history = None
    repairs = []
    out = args.output_dir
    if args.verify:
        m, run, stats = verify_solution(read_json(args.verify))
    else:
        print("Solving from a steady-interval estimate…", flush=True)
        trials = optimize()
        m = trials[-1].machine
        require(m == base_machine(), "Serial and simultaneous shooting disagree")
        run, stats = verify(m)
        history = learning_data(trials)
        replay_milestones(history)
    if args.history:
        saved = read_json(args.history)
        replay_milestones(saved)
        rebuilt = history or learning_data(optimize())
        same_data(saved, rebuilt, "learning log", tolerance=2e-8)
        require(parse_machine(saved['milestones'][-1]) == m, "History and solution differ")
        history = saved
    tests = regression_checks(m, run, stats)
    if not args.verify:
        print("Checking TWIST and MOVE against their uncorrected controls…", flush=True)
        repairs = [repair_test(m, 11, math.radians(8), control=True),
                   repair_test(m, 14, (.10, .05, .10), control=True)]
        out.mkdir(parents=True, exist_ok=True)
        write_json(out/'solution.json', solution_data(m, run, stats))
        write_json(out/'learning_log.json', history)
        check_claims(read_json(out/'solution.json'), m, run, stats)
        same_data(read_json(out/'learning_log.json'), history)
    print_report(stats, history, tests, repairs)
    if args.stress:
        rows = stress_tests(m)
        out.mkdir(parents=True, exist_ok=True)
        write_json(out/'stress_report.json', rows)
    if args.tolerances:
        rows = tolerance_tests(m)
        out.mkdir(parents=True, exist_ok=True)
        write_json(out/'tolerance_report.json', rows)
    if args.twist or args.move:
        edit = args.twist or args.move
        k = int(edit[0])
        if args.twist:
            m = twist_repair(k, math.radians(float(edit[1])), m)
            name = 'twist_solution.json'
        else:
            m = move_repair(k, tuple(map(float, edit[1:])), m)
            name = 'move_solution.json'
        run, stats = verify(m)
        out.mkdir(parents=True, exist_ok=True)
        write_json(out/name, solution_data(m, run, stats))
        print(f"Repaired bar {k} and wrote {out/name}")
        print_report(stats)
    if args.wav:
        excited = render_wav(m, args.wav)
        print(f"Wrote {args.wav} from {len(excited)} collision callbacks.")


if __name__ == '__main__':
    try:
        main()
    except (Invalid, Infeasible, OSError, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        raise SystemExit(f"GRAVITY, COMPOSED failed — {exc}") from exc
