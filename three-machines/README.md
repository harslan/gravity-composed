# THREE MACHINES. ONE SONG.

**[Watch the wide film first](media/Three-Machines-One-Song-wide.mp4)** · [Portrait cut](media/Three-Machines-One-Song-vertical.mp4) · [Interactive replay](viewer.html) · [Classroom vote](classroom.html) · [One-page print](classroom.pdf)

How different can three instruments look if gravity has to play the same 25 notes at the same times?

Follow the center marble through the first long fall. The outside marbles come in from the other side. After the opening, the three are released from rest together at **5.300 s**. The camera stays with them through all 25 attacks, the catch and the roll to rest at **19.617 s**. The film runs for 22.50 s. Both versions are H.264 at 60 fps with stereo 48 kHz AAC. On this machine Chromium presented every frame. Headless WebKit reported [display drops](PLAYBACK.md) in both formats.

Machine A is the original. B makes broad switchbacks. C coils and crosses back on itself. Read A, B, C left to right in the wide version and the full-layout reveal. During motion in portrait, read top to bottom.

## Try it

Open [viewer.html](viewer.html) directly in a browser with WebGL 2 and Web Audio. Everything needed for playback is embedded. **Release** skips the teaser. **Routes** holds the full instruments at a fixed scale. Select A, B or C to listen to a solo without restarting the clock. Mix restores all three. Scrub to a shared frame or step with ← and →. Shift plus an arrow jumps between strikes and the release, landing and rest. If the device skips draws, pause and step, or watch the rendered movie.

For a class, start with [the vote](classroom.html). It uses a real rejected mounting trial and hides the answer until a vote. The [A4 version](classroom.pdf) folds below the plot. No network or server is needed.

## What the simulation found

| Machine | Correct faces | RMS error in ms | Rim in s | Pad in s | Rest in s | X × Z extent in m |
|---|---:|---:|---:|---:|---:|---:|
| [A](layouts/A.json) | 25/25 | 2.784 × 10⁻¹¹ | 13.923225 | 13.931111 | 14.317010 | 2.979 × 3.072 |
| [B](layouts/B.json) | 25/25 | 1.728 × 10⁻¹¹ | 13.923028 | 13.931111 | 14.317041 | 3.725 × 3.636 |
| [C](layouts/C.json) | 25/25 | 1.926 × 10⁻¹¹ | 13.923364 | 13.931111 | 14.316984 | 2.731 × 3.450 |

Times are measured from release. All three use the same 25 brass blanks, 15 mm radius steel sphere, catch geometry and 9.606002206 m center drop. Each made exactly one contact per playing face, then one pad contact and a contained roll. All 300 bar pairs per machine separated.

The largest spread was **8.704 × 10⁻¹¹ ms on attack 22, E5**. The independent replay found **6.928 × 10⁻¹¹ ms** on attacks 21 and 22. These differences are at numerical resolution. Both passed the extra 1 ms target. A frame lasts 16.67 ms. The film lets you check the sequence visually, while the [times](evidence/timing.csv), [independent times](evidence/independent-timing.csv) and [catches](evidence/catches.csv) resolve finer differences.

Even after allowing translation, any rotation or reflection and uniform scale, the normalized RMS distances between the 25 impact centers were **0.43464 A–B**, **0.43305 A–C** and **0.46012 B–C**. The transformed-copy control returned **4.14 × 10⁻¹⁶**. These are the best retained families in this search. See [equal-scale front and top views](evidence/front-top.png), [turns](evidence/turns.csv) and [full measurements](evidence/verification.json).

**The nominal result is sensitive to mounting.** With matched errors of up to ±0.1 mm and ±0.01° per axis, 119 of 128 held-out trios passed the original checks. Zero held the 1 ms range throughout. See the [spread plot](evidence/mounting/spread.png) and [trial table](evidence/mounting/holdout.csv). This is an idealized rigid-body simulation. There has been no hardware test.

## Inspect the work

- [Experiment log](experiment.md) · [Detailed time-stamped notes](notebook.md) · [Methods, seeds and limitations](METHODS.md) · [Locked protocol](protocol.json)
- [Camera contact sheet](evidence/camera-sheet.png) · [Where the flights differ most](evidence/intervals.csv) · [Revision comparison](evidence/review/compare.png) · [375 px phone comparison](evidence/review/phone-375.png)
- [25 strike triplets](evidence/review/wide-attacks.png) · [Wide catches](evidence/review/wide-landing.png) · [Portrait catches](evidence/review/vertical-landing.png) · [Playback checks](PLAYBACK.md)
- [Solo A](media/stems/A.wav) · [Solo B](media/stems/B.wav) · [Solo C](media/stems/C.wav) · [PCM mix](media/mix.wav) · [Attack samples](evidence/audio-events.csv)

## Reproduce locally

Use the parent project's installed Node modules and browsers. Python versions are pinned in [requirements.txt](requirements.txt). This run used Python 3.11.6, Node 22.17.1, the parent lockfile, Playwright Chromium and WebKit, FFmpeg and ffprobe 7.1.1 with libx264 and AAC on macOS. The render uses WebGL 2. Set `CHROMIUM_PATH` and `WEBKIT_PATH` if local browser executables need a path override. Leave Python assertions enabled.

From the project root, the following checks use the included artifacts.

```sh
cd three-machines
shasum -a 256 -c SHA256SUMS
sh reproduce.sh original
sh reproduce.sh baseline
sh reproduce.sh verify
sh reproduce.sh review
sh reproduce.sh browser
python3 -B delivery.py
```

These rebuild the search, tests under perturbation, and both films.

```sh
sh reproduce.sh search
sh reproduce.sh mounting
sh reproduce.sh film
sh reproduce.sh browser
```

`search` writes to `work/` and compares with the frozen layouts. Use `history` instead to include the archived failed screening branch. `verify` also reconstructs B and C directly from their saved design parameters. `film` uses the selected directions, rebuilds audio and cameras, renders both formats at 1.5× resolution, bundles the HTML files and decodes the exports for review. The separate `scout` command repeats the longer camera search. `browser` runs the two engines, prints the classroom PDF in Chromium and checks playback with sound enabled and muted.

The checksum file describes this delivery before reruns. Tests, rebuilds and browser checks refresh generated files in this directory. Timing logs, PDF creation dates, GPU pixels and codec bytes can vary by run or host. The existing single-machine app and its exports remain separate.

The [original inventory](evidence/baseline/original.sha256) records the pre-release workspace, including local ZIPs, captures and build output. For a clean checkout, `sh reproduce.sh original` checks the [public parent inputs](parent.sha256) and the original experiment protocol. The lock also recognizes the exact solver revision that makes the filename after `--verify` optional. Only that argument declaration changed. The protocol, layouts, measurements and films are unchanged.
