# GRAVITY, COMPOSED. Browser verification

Tested on 12 December 2026 UTC with Node 22.17.0, Vite 7.3.8 and Three.js 0.180.0. A separate `npm ci` installation produced the same nine files, byte for byte. Both builds passed strict TypeScript checking.

## Numerical comparison

`npm test` passed all nine test groups. Each replay was computed from solids. The tests read the Python event vectors as reference values. The production bundle excludes those vectors.

- The nominal trajectory struck all 25 assigned playing faces once, entered the cup and came to rest. The run was repeated at 0.5 ms and 0.25 ms integration steps. The independently verified Python result gives a 9.606002206 m drop, 13.611111111 s from first strike to pad and 2.784237 × 10⁻¹¹ ms simulated timing RMSE.
- The eight milestone replays reproduced 1, 3, 9, 15, 24, 25, 25 and 25 consecutive assigned playing faces. On attempt 16 the last contact was an edge. It generated no 25th note.
- All 150 TypeScript repairs passed. Their locked poses, measured contact times, upstream changes, timing errors, cup geometry and settling times were checked against `stress_report.json`.
- The 60 Hz sightline test traced rays from the follow camera to the sphere against all 25 oriented boxes, across seven viewport sizes from 320 × 568 to 1440 × 900.

## Browser playback

`npm run test:browser` serves the release build under `/gravity-composed/` and uses Playwright to exercise Chromium. The final run recorded zero page errors, zero console errors and zero network requests after initial loading. The 21 journal entries, mute switch, orbit, overview and all 25 mobile bar targets passed.

- Demo ran for 23.43 s in the browser check. It generated 30 collision sounds and 150 modal oscillator starts across the first attempt, four-note near-miss excerpt and complete performance. The output analyser detected both sound and the silent ending.
- All 25 final fundamental frequencies matched the reference within 0.001 Hz at the oscillator inputs. The maximum difference in Web Audio start times relative to the first note was 1.78 × 10⁻¹² ms against the corresponding simulated contact intervals. This measures numerical scheduling agreement. Device output latency and actual hardware tolerances are separate quantities.
- A pointer twist on bar 11 left 11 consecutive notes. A pointer move on bar 14 of the repaired machine left 18. Both repairs preserved the edited bar exactly, returned four measured paths and reached 25/25 with a settled catch. Opening the journal paused the twist replay and closing it resumed playback. A move above the available gravitational head restored the same editor with the unreachable notice.
- In a separate WebKit run with a 390 × 844 touch viewport, a +12° twist of bar 25 increased the inner cup radius from 0.130 m to 0.3130604065 m. The repaired run reached 25/25 and rest with no page or console errors.

## Capture check

The separate 1280 × 720, 30 fps MP4 was captured from the live browser with its 48 kHz stereo Web Audio output. Encoding used a constant +6 dB gain and compensated for screen-recording latency. The browser app has no dependency on this file. The 23.47 s clip includes the settling motion and a silent title hold.

A spectrum measured over 11–120 ms after each final strike in the decoded AAC track placed every fundamental within 0.057 Hz of the score. Peak short-window high-frequency transient energy fell 0.44–0.88 ms after the corresponding Web Audio start. These are measurements of this capture.

| Artifact | SHA-256 |
| --- | --- |
| Production entry script | `bb8536a29e4255e61c371f50632948dbd4de034cc8173becb136160f5e92c68c` |
| Separate demo MP4 | `4829691cae17389e57afe488b045f00c10774f67b4a78f8376e31683cc0bae90` |
