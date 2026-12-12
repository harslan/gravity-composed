# Picture and sound review

Watch [wide](media/Three-Machines-One-Song-wide.mp4) for the three columns or [portrait](media/Three-Machines-One-Song-vertical.mp4) for the stacked close view. A is at the left or top. Follow B down the middle and look for the delayed-looking approach from C.

## Edit and camera

The opening is the end of the two-beat flight from 6 to 7. I translated each departure to zero, then compared simultaneous displacement vectors along the three paths. The square root of the mean squared pairwise difference, averaged over time and all three pairs, was [1.00283 m](evidence/intervals.csv), highest among the 24 intervals. The teaser reuses the same simulation at a closer scale.

| Film time | Event |
|---|---|
| 0.000 s | Already in flight, at simulation frame 206 |
| 0.220, 0.637, 0.776 s | Actual strikes 7, 8 and 9 |
| 1.200 s | Cut to the three stationary spheres |
| 1.767–4.633 s | Question and reveal. The faint paths are sampled at 120 Hz from the drops. |
| 5.300 s | Shared release, frame 318. The following shot continues to the end. |
| 5.620–18.398 s | All 25 attacks, real time |
| 19.223–19.231 s | Rim crossings and pad contacts |
| 19.617 s | All three at rest |
| 20.550–22.500 s | Title, then credit, over the filled cups |

The [direction study](evidence/camera-sheet.png) preceded the expensive renders. During the take, all panels share orientation, scale and a continuously moving vertical reference. Lateral tracking follows each separate footprint. Portrait uses three horizontal bands for motion and three columns for the whole-instrument reveal. It changes to bands 24 frames before release. After settling, the camera approaches each physical cup and makes room for the words. The scene has no animated plate poses. Glint intensity uses contact speed and elapsed time since an actual hit.

[Camera settings](film/cameras.json) contain only orientation, extent and focus. [Motion](film/clock.ts) integrates the parent TypeScript Drop from the solids, retains physical substeps, and takes a fractional RK4 step of at most 0.5 ms to sample an exposure. The post-pad motion uses the parent rolling solution. All three panels use one simulation time for every frame. This is also how the [local player](viewer.html) steps and scrubs.

[Before and after](evidence/review/compare.png) show the specific pullback and first glint revisions. [The phone test](evidence/review/phone-375.png) compares the same frame numbers in the first draft and delivery. At 375 px the minimum moving sphere diameter increased from 2.42 to 4.74 px. The title clears the top cup. The 15 mm radius stayed fixed.

## What was checked

- **Encoded files.** FFprobe checked 1,350 presentation timestamps and packet durations per file. FFmpeg decoded 1,350 pictures in each orientation. Both are H.264 High 4.2, 4:2:0 BT.709, 60 fps, starting at zero. [Wide report](evidence/review/wide-delivery.json) and [portrait report](evidence/review/vertical-delivery.json) identify the actual files by SHA-256.
- **Geometry.** [Sight lines](evidence/projected-sightlines.json) passed at every teaser and take exposure for three center rays and 24 near-edge rays per sphere against the bars. The center-to-camera lines also cleared the cups. Sampling the interpolated view at 2,400 Hz found no blocked centers. Away from the exposures some peripheral rays intersect brass. This is a sampled visibility test.
- **Clock.** [Independent projected positions](evidence/review/registration.json) use the Decimal verifier’s discovered contacts. An eighth-order adaptive integrator samples the flights and solves the roll to zero speed. All 3,312 projections per format match the render log to less than 2.32 × 10⁻¹⁰ px. A synthetic one-frame shift under the same camera displaced the median by 14–16 px. This compares computed coordinates. It does not measure subpixel accuracy of an encoded image.
- **Pixels.** The decoder checked the predicted disks at 1,280 × 720 and 375 × 667. Every disk stayed inside its panel. Each of the 84 projected contacts per file brightened on the first exposure at or after impact. The test compares red intensity in a 22–87 mm annulus between consecutive frames. Maximum visual delay was 13.33 ms. See all [wide](evidence/review/wide-attacks.png) and [portrait](evidence/review/vertical-attacks.png) triplets and the [pickup frames](evidence/review/after/pickups.png).
- **Visual review.** I inspected the muted decoded sequences, the opening, full reveal and each catch including the roll and final hold. The [wide](evidence/review/wide-landing.png) and [portrait](evidence/review/vertical-landing.png) sheets show frames 1146, 1153, 1154, 1162, 1178 and 1349 in reading order. I reviewed the portrait at a 375-pixel display width. These are software checks without a physical phone.

## Listening and measurements

[The excitations](evidence/excitations.json) come from the collision callbacks in [excite.ts](film/excite.ts). Every strike uses the parent five-mode beam model with incident-speed dynamics. [sound.py](sound.py) adds a 22 ms impact transient and a quiet diffuse room decay. Decay, radiation gains and room response are artistic choices. There are no added beats or pad sounds.

The three 24-bit mono stems include the opening, full performance and tails. I auditioned each separately. All three feed the [stereo mix](evidence/audio.json) with equal common gain and pan positions −0.32, 0 and +0.32. Their direct paths receive no delays. All three use the same edit. A sample starts at or after the physical excitation and keeps its fractional phase. The greatest rounding spread is one 48 kHz sample, about 20.83 µs. The stereo mix reconstructed from the solo files agrees within 1.0 × 10⁻⁷ full scale.

I listened to local mono downmixes of both decoded AAC tracks. I heard distinct pickups, the long gaps after held notes, and a continuous decay after the last C. The stereo checks were numerical. I could not test loudspeakers, headphones or a physical playback device.

- The decoded 4× oversampled peak was −4.246 dBFS. Left-right correlation was +0.99962. Relative mono power was −0.00083 dB, consistent with a deliberately narrow, coherent mix. The final half-second peak was below −132 dBFS.
- All 28 attack windows had their strongest signed correlation with the PCM master at zero samples lag in L, R and mono. The minimum correlation was 0.99950. The search covers ±12 ms, using a high-pass at 1.7 kHz and a 28 ms window from 3 ms before to 25 ms after the onset. This measures drift relative to the source and allows for AAC pre-echo. A control signal delayed by 73 samples recovered a lag of 73.
- The 22.50 s track contains 1,080,000 presentation samples per channel. The raw AAC decoder returned 320 additional padding samples at the end. Alignment starts at sample zero. [Wide measurements](evidence/review/wide-audio.csv) and [portrait measurements](evidence/review/vertical-audio.csv) include the first and last attacks.
- [Pitch readback](evidence/review/spectra.csv) used a 120 ms Hann window starting 6 ms after each group onset. I measured the strongest peak above 50 Hz, with three-bin interpolation of log magnitude. All 140 nearest-MIDI estimates matched the 28 expected groups across three solos and two AAC downmixes. The largest estimated deviations were 1.431 cents among the solos and 0.453 cents or less in each mix. These are [short-window estimates](evidence/review/spectra.json) with overlapping decays.

## Browser playback

I played the actual MP4s through the ended event at 1× in local, headless Playwright. The first pass had sound enabled, the second was muted. Each reached 22.50 s with a monotone clock, a recognized audio track or decoded audio bytes, no page or console errors and no external requests. **Use Chromium for the smoothest playback on this test system.** WebKit had a display performance problem even though the files decoded completely.

| Engine and viewport | Reported drops, sound / muted | Last presented-frame counter, sound / muted |
|---|---:|---:|
| [Chromium wide, 1280 × 720](evidence/review/player-chromium-wide.json) | 0 / 0 | 1,350 / 1,350 |
| [Chromium portrait, 375 × 667](evidence/review/player-chromium-vertical.json) | 0 / 0 | 1,350 / 1,350 |
| [WebKit wide, 1280 × 720](evidence/review/player-webkit-wide.json) | 405 / 413 | 1,221 / 1,221 |
| [WebKit portrait, 375 × 667](evidence/review/player-webkit-vertical.json) | 386 / 386 | 1,208 / 1,209 |

The two columns come from different APIs, video playback quality and the last video-frame callback. They do not sum to the encoded frame count. WebKit refreshes the quality counters in batches in this test. The [first checks](evidence/review/initial-playback/) and [preloaded checks](evidence/review/preloaded/) also reported losses. On the same machine [the first cut](evidence/review/player-webkit-wide-control-dd62ec0a79.json) reached a last presentation count of 1,207 with 433 reported drops. A [simpler encode](evidence/review/player-webkit-wide-control-77f06ab0d7.json) reached 1,199 with 187 reported drops. It used Constrained Baseline, no B-frames and a one-second keyframe interval. It did not increase the presentation count. I retained the original full-quality render. [The control script](tests/decode-control.sh) creates an isolated copy in the scratch directory.

Sound-enabled playback at native pixel dimensions also showed losses. WebKit reached 1,223 on the [1920 × 1080 test](evidence/review/player-webkit-wide-native.json) and 1,213 on the [1080 × 1920 test](evidence/review/player-webkit-vertical-native.json). The cause remains unresolved. These headless measurements cannot predict every device.

**Interactive replay.** The viewer uses one three-channel PCM buffer and a common Web Audio clock. [Chromium](evidence/review/viewer-chromium.json) and [WebKit](evidence/review/viewer-webkit.json) exercised play, pause, all solos, mix, seek, pointer drag, frame steps, release, Routes, phone rotation and full replay at 1,360 × 880 and 375 × 812. Solo selection changed the gains without starting a new source. Both engines finished on frame 1349. Live WebGL draws can skip frames to keep up with sound. In this run, the monitored desktop / phone frame updates were 977 / 1,089 for Chromium and 563 / 616 for WebKit. Paused stepping visits frames individually. The exported movies use independent offline capture of every exposure.
