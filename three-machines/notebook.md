# Experiment log

Times are UTC. This is Codex’s record of decisions and observed reruns. The optimizer keeps separate numeric records under `search/`. All work was local.

### 2026-12-12 11:21–11:23 · Baseline and lock

I hashed the 67 existing project files outside installed packages. I read the score, solids, two contact solvers, design equations, mounting trials, modal code and Three.js materials. The original `solution.json` passed `sh three-machines/baseline.sh` from the parent. A fresh solve reproduced the history. All 24 Python checks and nine Node tests passed, including 150 edit cases. TypeScript passed. See [baseline logs](evidence/baseline/). Redirecting the browser check blocked local listening in this shell. I reran the plain local command.

The simulation puts the first attack at 0.320 s, last at 13.097778 s, pad at 13.931111 s and rest at 14.317010 s. The gap from the first attack to the pad is 24.5 beats. I retained A byte for byte, kept the roll and froze [the protocol](protocol.json) before testing alternatives. All machines must use the same release, bar stock, cup size, score and source-locked verifier. The extra synchrony target is a 1 ms range at each note. A normalized similarity residual below 0.15 disqualifies a near-copy here. This cutoff is a selection rule for this experiment.

### 11:23–11:25 · First families

The transformed-copy control returned 4.14 × 10⁻¹⁶. The direct browser rerun also passed, including 25 mobile pick targets and no console errors. I varied only the per-flight bearings using the parent serial solver. Both [first layouts](search/first/screen.json) settled with all 25 on time in the primary replay. The smallest of the three normalized distances was 0.27618. The planar B was 2.415 mm short and C was 43.024 mm taller than A. They are exploratory layouts.

I ran the parent's mounting study on these uncorrected layouts. At ±0.1 mm and ±0.01°, B passed 40/40 and C passed 35/40. C trial 5 hit every note within 4.196 ms, then entered the cup 12.996 ms early, outside the same ±12 ms limit. I kept the trial for a blind rerun and added a sensitivity screen and a common-height constraint to the search.

### 11:26–11:28 · Counterexample and search calibration

I replayed the fifth draw from its perturbed solids. My first check mistakenly applied the production impulse’s directed floating-point rounding test to the ideal Decimal decomposition recast as floats. I restored the original verifier’s division of responsibilities. Production passes the impulse checks and fails on entry. The separate Taylor replay reports the same missed entry, with a largest contact difference of 3.91 × 10⁻¹⁴ s. See [rejected geometry and measurements](evidence/rejected-C-trial05.json).

For speed I used a reduced flight estimate, a first-variation covariance calculation and a scalar height correction to prioritize proposals. The calibration on A predicted its 25 centers to within 0.277 mm. The estimated catch timing sensitivity of the winding probe was 3.79 ms versus 2.45 ms for A. I started two seeded populations with a joint minimum-distance objective. These estimates have no role in timing the film or validating a candidate.

### 11:29–11:32 · Clearance changes the ranking

The first paired screen (seeds 49201 and 81233) assessed 260,000 requests. Of 40 exact finalists, one returned to bar 20. The best retained [checkpoint](search/paired/checkpoint.json) independently settled with minimum distance 0.40335. Its fine mounting counts were 37 and 39. I tried aligning each long edge to the larger predicted direction of arrival uncertainty. That left all contact times unchanged. B gained one clean trial. C lost 13. Its sampled return gap to bar 12 shrank from 90.680 mm to 3.418 mm about half a second after impact. Bar-to-bar separation alone missed this. See [before](search/paired/C-clearance.json) and [after](search/aligned/C-clearance.json).

The next two seeds, 90217 and 69709, raised the independently checked minimum to 0.41151. Only 10 of 24 B finalists survived my initial filters. The nominal B passed close to bar 8 with a sampled 4.247 mm to spare. I added checks for nearby passes over each whole flight, including departures and returns, and increased the penalty on predicted catch timing sensitivity.

### 11:35–11:38 · A false positive and a mechanical repair

All 28 B finalists in the first continuation hit bar 8 before bar 7. The [first replay](search/refined/rejected-B.json) struck the back at 3.386828 s. I found that my inexpensive chord screen subtracted the candidate bar height twice. Correcting the expression changed its capped 350 mm proximity estimate to 108 mm, within reach of the long edge. The underlying rigid-body replay had stayed unchanged. I kept the original batch and restarted with the same seeds, 4619 and 3367.

Separately I swept bar 8 in its own plane in 15° increments. [The measured trials](search/refined/angle-study.json) show that 105° gave the most room on the return among those 12 settings. Its sampled gap was 51.177 mm. Applying that orientation to the original shortlist gave a new independent checkpoint with minimum distance 0.41832.

### 11:39–11:43 · Selection before filming

The in-plane repair passed 40/40 at the smaller mounting errors for each instrument, then 4/40 each at fivefold errors. The corrected search returned 56/56 valid primary replays. Among the 28 × 28 combinations the largest measured minimum distance was 0.43305. B passed 40/40 and C passed 39/40 on the fine set. C lost a trial at the edge of bar 24. The new rule for rotating long edges requires predicted width error above one quarter of half-width and at least 75 mm conservative clearance outside the ±75 ms immediate contact window. B and C then passed 40/40 with unchanged nominal times.

I compared a full turn of fixed installation bearings for C in 3° increments. A −150° change in the XZ bearing increased C’s projected long crossing at the scout azimuth from 1.901 to 2.506 m. I re-solved and independently replayed this physical installation. The old and new C shapes match to 8.47 × 10⁻¹⁵ after alignment. The rotation contributes nothing to the reported diversity. B kept its selected geometry. I froze the trio before examining a fresh sample of 128 mountings per error level with seed 20261212. I will keep that sample separate from selection.

### 11:43–11:46 · Nominal synchrony, held-out limits and shot choice

I stripped event claims from the input to each replay. RK4/CCD found the largest range at attack 22 (8.70415 × 10⁻¹¹ ms). The independent method found a tie at 21 and 22 (6.92779 × 10⁻¹¹ ms). This ordering is at numerical resolution. The stronger claim failed on perturbed mounts. Of 128 matched fine-error draws, each instrument passed 121, 128 and 126 individually. All three passed together in 119, with zero meeting the extra 1 ms condition throughout. I kept the frozen layouts.

I plotted front and top views at one scale and compared eight views in the [camera sheet](evidence/camera-sheet.png). For each flight I subtracted the starting point, then computed the RMS of pairwise displacement differences over the same physical times. The two beats from 6 to 7 had the highest value at 1.003 m. I chose their last part for the opening. I also tested rays from the centers and eight points on each apparent marble disk. A common azimuth of 40° with a shallow crane move kept all center rays clear through the last musical contact on the 60 Hz frame grid. The planner changes only camera coordinates.

### 11:47–12:03 · Listening and optical revisions

The parent TypeScript Drop and modal callback emitted 25 excitations per instrument, with zero time differences from Python here. I listened to each isolated performance. The three-note opening repeats in context, attack strengths vary after the long falls and the final pitch rings out into silence. I mixed all three. The PCM master measured −4.24 dBFS peak. I kept the same gain and pan when making a five-frame change to the common teaser in-point.

The first portrait review at 375 px showed a minimum ball diameter of 2.42 px and a title touching the upper cup. I reduced unused headroom, changed the end framing and limited trail length by both age and distance traveled. The minimum during the take rose to 4.91 px. A subsequent check showed a sliver of a neighboring bar on the end card. I tightened the portrait cup shot again. For the landing, a first camera move put bar 23 across C’s center on one frame, t = 13.5667 s. I tested 225 common moves and chose a 40° to 30° azimuth change from 13.15 to 13.90 s. All nine sight-line probes per ball then cleared the bars during that move. I rescouted the opening from above. A 65° down angle kept all center rays clear and showed the three arrival targets, with the first impact 0.220 s into the cut.

### 12:05–12:14 · Pilot projection and transfer check

Tightening the last frame still left part of bar 20 visible below C's cup. A projection check against all bar corners identified a clear 14° camera turn after all three rolls have stopped. Frame 1349 shows only the three filled cups and titles at a 375 px display width.

I timed two 85-frame capture paths. Raw transfer took 292.48 s wide and 302.50 s vertical. Removing the background dither and piping lossless PNG exposures brought the vertical test to 20.3 s. The two decoded pilot pairs had FFmpeg all-channel SSIM of 0.99507 wide and 0.99504 vertical. I started a 1.5× supersampled master through the PNG path. The nine opening flashes in each test appeared on the first frames after the attacks. On decoded wide pilot audio, the three transient checks returned a zero-sample lag in both channels and mono.

### 12:15–12:28 · What the first masters revealed

On [the first wide pullback](evidence/review/first-cut/wide-180.png), the bars were little isolated dashes. I tested thin overview drawings generated from the same simulation, including contact points, at 120 samples per second. Their whole opacity fades before release. The separate switchbacks and crossing came through on the phone. I also reduced the intense highlights on the playing faces. The bars do not move.

Both first cuts were 22.50 s, 1,350 frames with all presentation timestamps checked. On both decodes all 28 attacks matched PCM at zero samples of measured lag. The 84 flash locations brightened on the next exposure. I listened to the decoded mix. I tried muted and unmuted playback. While other processes ran, WebKit reported 5 and 4 dropped display frames on the wide cut. Chromium reported 2 and 0 in portrait. I kept playback performance separate from the bitstream check. Rebuilding B and C from their design vectors reproduced every coordinate exactly on this machine.

The 375 px [pickup study](evidence/review/first-cut/pickups.png) showed marginal separation of steel and brass under the inverted surfaces. At 60 Hz there were no hidden centers. Testing the same interpolated view at 600 Hz revealed 41 intersections with center rays between exposures through 13.15 s. A pitch-only search brought the count down to eight. I next allowed a small shared change in yaw too.

The first printable voting chart revealed the answer prematurely. I concealed both catch points until a vote on screen and put the printable result below a fold line. Chromium and WebKit exercised both votes and reset. The revised PDF has one A4 page.

### 12:28–12:40 · Seeing a collision from all three lanes

I tested 429 joint paths, scoring direction, projected bars and smoothness. The best cleared nine probes at the 60 Hz exposures but the 2,400 Hz center check still found short interruptions on C. Local edits left two clusters, near 6.79 and 10.61 s. Extending the first yaw range cleared the former and left six center samples occluded near bar 21. That bar is not struck until 11.292 s.

I tested the far side of the installations as well and relaxed my preference to return to the starting yaw at the last strike. The two-sided search tested 4,032 directions and 96 smoothed paths. I kept the lower-motion alternative and varied local orientations with seeds 732 and 311. The selected camera went from 40° to −26°. Its average angular speed through 13.15 s was 13.38°/s. The tests at 2,400 Hz found zero blocked centers. The [trials](evidence/joint-lens-study.json) and [refinement](evidence/lens-refinement.json) affect only cameras.

For the player I used one three-channel buffer per play, gain selection and a shared simulation clock. The first desktop layout overflowed the screen by 7 px. I allowed 14 px more for the controls and reran the 1,360 × 880 and 375 × 812 layouts. Both fit and the solo changes started no extra audio source. Ten new tests per language passed after correcting a test that tried to assign into an immutable Python tuple.

### 12:40–12:45 · Final shot choices

I evaluated 1,020 landing moves and 2,094 opening moves after initial framing filters. The chosen opening reduced the speed of the camera turn while keeping the first attack at 220 ms. The landing held the direction until after the last roll. A turn to −8° and 54° elevation cleared all three cups. I delayed the final words to frame 1233, after the last stray sliver left the edge. The title still has over 1.5 s at full opacity.

At all 60 Hz teaser and take frames, each center and 24 near-edge rays missed all bars. The [denser test](evidence/projected-sightlines.json) checks interpolated angles at 2,400 Hz and a separate analytic cup query. Center rays still cleared. Between exposures a small part of the projected disks can pass behind the brass. I checkpointed the chosen inputs in [pre-render hashes](evidence/review/pre-render.sha256) and started the final pair of renders at 12:45.

### 12:46–12:49 · Follow-up tests

The held-out 119 passing trios had a 4.542 ms median maximum spread. I kept the same draws and looked separately at position and angular errors. Translation alone gave 128/128 passes and 41 meeting 1 ms. Tilts alone gave 119/128 and zero meeting 1 ms. Median maximum spreads were 1.309 and 4.449 ms respectively, conditional on passing the original rules. These same-data comparisons are exploratory. I also launched a clean optimizer rerun into a separate work directory to compare its outputs to the ones used for the film.

### 12:50–12:56 · Rerun and wide review

With one fifth of the paired mounting errors, 69 of 128 trios held the 1 ms limit throughout. With one tenth, 126 did. The [plot](evidence/mounting/spread.png) shows the actual worst attack for each passing trio. The 4.196 ms upper bound in my early notes for rejected trial 5 is 4.195214 ms measured. The worksheet rounds it to 4.195 ms.

The new wide cut decoded to 1,350 pictures on the required grid. All 84 measured glints rose on the first exposure after the strike, with at most 13.33 ms from contact to that frame. I listened to the decoded mono fold. The opening pickup, long two-beat gaps and decay after the last C were clear. I also reviewed the muted frame sequence and the 25 sets of three attack crops. Two shell commands tried to store their exit codes in a reserved zsh variable after producing the logs. I reran verification directly and will rerun the joint media checks. The new test run passed all 20 tests plus the type check. All 67 original hashes matched. Both browsers exercised both answers and reset on the classroom page. A fresh print was one A4 page.

### 12:56–13:06 · Independent positions, portrait and browser checks

The [fresh seeded rerun](evidence/replay-search.json) finished at 12:56:50 UTC with byte-identical B and C, including the same contacts. The revised portrait master finished at 12:57. I listened to the decoded mix and examined the pickup and landing frames at 375 px. The narrowest sphere was 4.738 px. The title clears the cups and each sphere can be seen inside. I added [an independent camera check](registration.py) using DOP853 to sample between the Decimal replay’s contacts. Its predicted centers agreed with the 6,624 reported projections to less than 2.32 × 10⁻¹⁰ px. A labeled one-exposure offset control displaced the median by 14–16 px. These are render coordinates. MP4 pixel tests are separate.

I added a pointer drag to the viewer smoke test. It reached the desktop ending but timed out trying to click the [hidden phone release shortcut](evidence/review/initial-playback/phone-without-release.png). I freed room for the shortcut and made screen rotation retain the clock. Both Chromium viewports then passed through 22.50 s.

Both Chromium MP4s completed muted and unmuted with zero reported drops. WebKit also completed them but reported hundreds of dropped frames. [The first counts](evidence/review/initial-playback/) persisted after waiting for the local files to preload. Total and dropped counts refreshed in the same two-second batches. This made the apparent bursts ambiguous. I added video-frame callbacks to check presentation separately. Editing the shell wrapper while an earlier review was still running caused a trailing shell parse error after it made the exhibits. The saved wrapper passes syntax checks. A full rerun is required.

### 13:07–13:13 · Control clips, waveform readback and local playback

I replayed the earlier wide cut and a Constrained Baseline re-encode as playback controls in WebKit. The latter had fewer reported drops but its last presentation counter was 1,199 against 1,207 on the older cut and 1,221 on the master with the same callback instrumentation. Native-size playback reached 1,223 wide and 1,213 in portrait. I kept the higher-quality master. The underlying reason for the WebKit losses is unresolved. In Chromium the final presentation counter reached 1,350 in both formats, sound on and muted. The [review](PLAYBACK.md) records both APIs and their limits.

I read pitches from a 120 ms segment of each solo and decoded mono mix. The [140 peak estimates](evidence/review/spectra.csv) agreed with the expected nearest MIDI numbers. At most 1.431 cents deviation appeared among solos and 0.453 cents or less in either mix. I regenerated the classroom PDF, checked the single page visually and confirmed that the unresolved chart hides the rim and pad before the fold.

### 13:13–13:15 · Final checks

The complete `sh reproduce.sh review` rerun exited successfully. It covered the two decodes, visibility, independent projection, spectral estimates and exhibits. The [decode log](evidence/review/decoding.log) and [render progress](evidence/review/render.log) are separate. The final verification rerun passed all 20 new tests plus TypeScript. [All 67 originals](evidence/original-check.txt) and [all 20 pre-render inputs](evidence/review/pre-render.sha256) matched their checksums. The browser reports identify the tested files by hash. I kept the two final masters in the media folder and moved scratch runs and the control encode out of the delivery.
