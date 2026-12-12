# What was held fixed

The [original verifier’s report](evidence/baseline/python.txt), [Node suite](evidence/baseline/node.txt), [TypeScript check](evidence/baseline/types.txt) and [original browser test](evidence/baseline/browser.txt) record the baseline commands. A is a byte copy of the parent solution. The [protocol](protocol.json) was written at 11:23:03 UTC on 12 December 2026 before the alternative searches. [lock.py](lock.py) compares the source hashes and specification on each verification.

Each independent instrument starts in its own right-handed frame at the origin, at rest, with +Y up. Time zero is the same release for all three. A quarter note lasts 60/108 s. Attack 1 is at 0.320 s, attack 25 at 13.097777778 s. The pad is due 24.5 beats after attack 1, at 13.931111111 s from release. Absolute onset, onset relative to the first attack, interval, rim and pad limits are ±12 ms. The separate trio criterion is the range of measured onset times at every attack, at most 1 ms. The finite-depth cup means the marble’s center crosses the rim plane before it lands.

- Each 15 mm radius steel sphere has mass 0.11097676 kg. Gravity is 9.81 m/s². Still air gives acceleration −0.00183359872611465 |v|v in SI units.
- Each bar is an oriented 85 mm wide, 9 mm thick brass solid. Length in metres is √(31.73162540735562 / frequency in Hz), from the parent free-free beam model. Its +normal face can play from above or below depending on mounting. No support structures are modeled.
- Fixed, frictionless faces give a normal impulse with restitution 0.78. Post-contact outward normal speed is bounded by 0.78 times incident normal speed. Tangential speed is unchanged.
- Each upward cup has 130 mm inner radius, 60 mm depth, 8 mm wall and 45 mm base. A yielding pad removes normal motion. A friction-limited grip brings a solid sphere to rolling speed. Rolling resistance and drag bring it to rest. The friction coefficient is 0.48, the normalized resisting moment 0.10. The planar position of the cup follows each design. Dimensions are identical.
- Each center drops 9.606002206 m. Including the top of the initial sphere and the base, each installation spans 9.681002206 m vertically. The [footprints](README.md) are axis-aligned spans of all solids and the initial sphere. B is wider. The largest X or Z span is 3.725 m.

## From preferences to fixed solids

[design.py](design.py) reuses the original shooting solver. For an incident velocity v, allowable velocities u after one bounce lie on the sphere

```
|u − (1−e)v/2| = (1+e)|v|/2 .
```

An XZ direction and preferred horizontal speed choose a point on this sphere. The solver reduces oversized requests, selects the opposing vertical branch and derives the surface normal from u − v. It places the face one radius from the center. Propagating the actual bounce over the score interval predicts where to place the next face. The last flight locates the cup. A one-dimensional secant solve adjusts several design requests to match A’s drop within 5 × 10⁻¹² m. That ends the use of the score for placement. The independent playback receives solids and a release state.

The fast screen in [propose.py](propose.py) uses approximate drag and a linearized estimate of sensitivity to mounting errors. [search_designs.py](search_designs.py) and [refine.py](refine.py) vary the bearings and speed preferences in seeded populations. They retain diverse shapes with favorable clearance, footprint and error estimates. Every promoted candidate is rebuilt with the full equations. [finalists.py](finalists.py) checks the full drop, cup, solid separation and primary replay. Only selected pairs advance to independent verification.

| Optimizer archive | B / C seeds | Requests across both families | Outcome |
|---|---|---:|---|
| [First paired screen](search/paired/iterations.json) | 49201 / 81233 | 260,000 | Minimum residual 0.40335 at the retained checkpoint |
| [Alternate screen](search/alternate/iterations.json) | 90217 / 69709 | 850,000 | 0.41151, narrow nearby passes |
| [Earlier continuation](search/refined/iterations.json) | 4619 / 3367 | 540,000 | All 28 B finalists hit bar 8 too soon |
| [Corrected continuation](search/clear/iterations.json) | 4619 / 3367 | 540,000 | 56/56 primary replays retained |

These are proposal requests including repeat work. The [corrected trials](search/clear/primary.json) produced [784 B–C combinations](search/clear/pairs.json) with A fixed. A sensitivity-weighted choice gave a minimum of 0.43221. [Selecting the largest minimum](search/maximum/checkpoint.json) gave 0.43305. A further in-plane turn of selected plates improved mounting outcomes. The rule retained at least 75 mm estimated clearance on nearby passes outside ±75 ms of each bar’s own strike. [clearance.py](clearance.py) subtracts half a step times a conservative speed bound from the measured distances. The full collision checks include those excluded windows.

A [bearing study](search/installation/bearing.csv) rotated the entire C installation by −150° in XZ to expose the long crossing at the scout view. Re-solving and rechecking preserved its shape to a normalized residual of 8.47 × 10⁻¹⁵. This contributes no meaningful diversity. The [frozen design requests](layouts/selection.json) and [fresh rerun](evidence/replay-search.json) reproduce the installed layouts. This search establishes existence and a measured comparison among retained solutions. It gives no global upper bound.

## Is it a different shape?

For each pair, place the 25 corresponding measured sphere centers into two 25 × 3 matrices in score order and subtract each centroid. For centered X and Y, take the SVD of XᵀY = UΣVᵀ. The [alignment](shapes.py) uses Q = UVᵀ, permitting both signs of determinant. The optimal uniform scale is the sum of the singular values divided by ‖X‖². The reported residual is ‖sXQ − Y‖ / ‖Y‖ with Frobenius norms. It equals RMS misfit divided by the centered RMS radius and is symmetric. Temporal order stays fixed. The pre-search near-copy cutoff was 0.15.

A [deliberate copy control](evidence/duplicate-control.json) with scale 2.73, rotation, reflection and translation scored 4.14 × 10⁻¹⁶. The B and C solutions clear the threshold by more than a factor of two.

| Pair | Normalized RMS | RMS difference in unsigned XZ turns | RMS difference in 3D bends |
|---|---:|---:|---:|
| A–B | 0.434640 | 32.46° | 14.48° |
| A–C | 0.433055 | 41.54° | 28.57° |
| B–C | 0.460123 | 30.72° | 27.70° |

There are 24 chords and [23 interior turns](evidence/turns.csv). The mean absolute XZ changes are 20.13°, 24.95° and 39.21°. The largest are 49.00°, 132.88° and 113.02°. Total horizontal note-to-note travel is 9.779, 13.936 and 12.832 m. The [front and top views](evidence/front-top.png) show +X to the right, with +Y up in front and −Z up in plan. All panels use 107 pixels/m. Only translation varies across panels.

## Replaying the evidence

[verify.py](verify.py) checks the locked constants, discards event claims and parses the release, oriented boxes and cup. It calls the parent’s independent 40-digit Taylor integrator first. Each step searches potentially reachable solids with its own contact routine. Afterward, it checks the 25 finite playing faces, IDs, pitches recomputed from physical lengths, the single pad contact, position inside the cup and timing. Only after simulation does it compare with the saved events.

The production method uses classical RK4 at steps of at most 0.5 ms and continuous root searches on each cubic Hermite segment for the boxes and annular cup. This is a numerical approximation of the curved drag trajectory. The independent replay uses an order-18 series with shorter windows near turning points, a separate solid query and Simpson integration of the roll. We also ran RK4 with 0.25 and 0.125 ms steps and Taylor order 22 with its maximum window halved. Across ABC the largest contact-time differences from production were 1.812 × 10⁻¹³ s at half step, 8.349 × 10⁻¹⁴ s at quarter step, and 3.731 × 10⁻¹⁴ s against Taylor. Both Taylor runs returned the same times to stored precision. The small differences need not decrease monotonically at floating-point resolution.

[Verification data](evidence/verification.json) include loss budgets, all 300 bar-pair separating-axis tests per rig, the face margins and the [separate catch events](evidence/catches.csv). Each marble rolls about 52.18 mm and stops. The smallest conservative wall clearance exceeds 84.8 mm. See the [regression log](evidence/regressions.txt) for a false contact claim, an altered velocity, the copy control and two real rejected designs.

## Mounting limits

The parent’s seed 214, 40 trials per strength, helped select the plate angles. At ±0.1 mm and ±0.01°, A, B and C each passed 40/40. At ±0.5 mm and ±0.05° the counts were 5, 7 and 3. These are development results.

For [fresh tests](evidence/mounting/holdout.json), seed 20261212 supplied 128 vectors of independent uniform numbers on [−1,1]. Apply the same vector across A, B and C. Scale it for each strength. There are three world-axis release offsets and, per bar, two local tilts and three world-axis center offsets. Cup placement stays fixed. There is no repair. Each perturbation undergoes the production layout and run checks. Full independent convergence tests apply to the three nominal exports.

| Matched bounds per axis | A | B | C | All three pass | All pass and meet 1 ms |
|---|---:|---:|---:|---:|---:|
| 0.1 mm, 0.01° | 121 | 128 | 126 | 119 | 0 |
| 0.5 mm, 0.05° | 8 | 19 | 9 | 0 | 0 |

Among passing trios at the finer strength the median worst spread was 4.542 ms. [Reusing those draws](evidence/mounting/sensitivity.json) with translation alone gave 1.309 ms and with tilt alone 4.449 ms. Reducing both bounds to one fifth brought 69/128 trios within 1 ms. At one tenth, 126/128 did. These latter comparisons are exploratory and describe this particular error model.
