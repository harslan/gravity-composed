# Controls, solver and evidence

Follow the [quick start](README.md#run-locally) first.

## Controls

Open the local address Vite prints. Click the marble or press Space with the canvas focused to play the complete machine immediately. The first gesture enables sound. Drag empty space to orbit, use the wheel or pinch to zoom, and switch between Follow Cam and Overview in the top left.

- **Watch It Learn** takes eight historical layouts through live drops. Later excerpts start with the preceding collisions calculated silently from rest. Attempt 16 catches the edge of bar 25 and earns no last note. Attempts 17 and 19 show the landing error before the final full run on 27. Click Watch It Learn again during the sequence to go straight to the complete performance.
- **Break It** opens the whole sculpture. Choose any bar, then drag the Twist ring or use Move. Drag the body in the view plane, use the three world-axis handles or hold Shift and drag vertically for depth. Release to drop immediately. The counter continues from attempt 27 with local session attempts.
- **Fix It** keeps the chosen edit fixed. The worker measures the new contact, searches for a playable layout, checks it and returns it to the gallery. Its trial paths appear as brief translucent traces. An unsuccessful search returns to the same edit so you can nudge it. Escape restores the last verified layout. Watch It Learn and Demo return to the original machine.
- **Demo** hides the controls for capture. It shows attempt 1, cuts to the end of attempt 16 at 3 seconds and rearranges the bars from 6 seconds. The release at 7.68 seconds puts the first G at 8 seconds. The full melody reaches the pad 13.611 seconds later. The marble stops at about 22 seconds, followed by a silent title hold. The complete clip lasts about 23.5 seconds. Click the canvas or press Escape to leave early.
- **How Astra Solved It** opens the 21 original journal entries, verification results and mounting-tolerance trials. The journal and hidden tabs pause the drop and its audio together.

For keyboard editing, click Break It and press an arrow to select bar 1. Use `[` and `]` to cycle, `T` or `M` to choose a tool, and the arrows to twist by 2° or move by 2 cm in X or Y. Page Up and Page Down move along Z. Press Enter after a nudge to drop.

## Production browser test

Run `npm run build` first. The optional production browser check uses Playwright. Install its Chromium once if needed, or set `CHROMIUM_PATH` to a compatible executable.

```sh
npx playwright install chromium
npm run test:browser
```

The browser check serves the output under `/gravity-composed/` on a local port. It observes live oscillator frequencies and onset intervals, samples the audio output, drives the editor with a pointer and keyboard, checks both repairs and tests the unreachable case. Allow a few minutes for real-time performances. The [browser verification report](verification/browser_report.md) gives the run and capture measurements.

## What is simulated

- [The TypeScript engine](src/physics/drop.ts) starts at the specified release point with zero velocity. It integrates gravity and quadratic drag with RK4 steps of at most 0.5 ms. Continuous collision detection finds the first finite face, edge, corner or cup contact. The score is used for design and auditing. It cannot apply an impulse.
- [The build](vite.config.ts) reads the three original JSON files and removes the recorded events before bundling. The [render queue](src/performance.ts) integrates up to 400 ms ahead, independent of frame rate. Only a measured playing-face collision can start [brass synthesis](src/audio.ts). The pitch comes from the actual bar length. Normal impact speed affects level and brightness. The five partials and filtered mallet transient feed a short stereo room response.
- The dotted idle guide comes from a separate silent simulation. During a drop, the light trail follows the live marble. The recoil and illumination are visual responses to each impact. The rigid collision surfaces stay fixed as in the Python model. Geometry transitions occur between drops.
- [Twist and Move](src/physics/repair.ts) port the shooting, locked-prefix, finite-face, damped Newton and continuation searches from [the solver](solve_machine.py). The bundled worker executes locally. The cup is resized from the final predicted arrival and rolling distance. A failed search can reflect limits of the search as well as physical impossibility.
- The numerical suite compares the TypeScript engine against the original independently audited event vectors and all eight histories, repeats the solved drop at half the step size, checks the two example repairs and reruns all 150 stress cases. The Python precision figures in the journal describe simulated timings. Real-world timing depends on construction, losses and tuning.

## Original Python solver and evidence

Open [inspect_machine.html](inspect_machine.html) with `gravity_composed.wav` beside it. Play the verified drop, orbit the machine, or select a bar to inspect the contact. The replay menu also includes eight optimization milestones and the two edits before and after repair. Only the verified original has a listening copy.

### Reproduce the result

Run these commands from the repository root with Python 3.10 or newer. The solver uses only the standard library.

```sh
python3 solve_machine.py --verify solution.json --history learning_log.json
python3 solve_machine.py --output-dir rebuilt --wav rebuilt/gravity_composed.wav
python3 solve_machine.py --verify solution.json --stress --tolerances --output-dir rebuilt
```

The first command replays the saved solids, verifies the claims, and regenerates all 27 optimizer attempts. The second solves from scratch, verifies the example repairs, and renders a new WAV. The last runs 150 independent edit audits and 80 mounting tests. It takes longer because each edit is integrated three ways. The inspection view preserves the supplied runs.

### Try an edit

```sh
python3 solve_machine.py --verify solution.json --twist 11 8 --output-dir edits
python3 solve_machine.py --verify solution.json --move 14 .10 .05 .10 --output-dir edits
python3 solve_machine.py --verify edits/move_solution.json
```

The command line takes degrees for TWIST. The Python API takes radians. In both, IDs start at 1 and XYZ displacements are metres with +Y up. A new machine can be passed as the third argument to either repair function. A failed search raises `Infeasible`.

- TWIST rotates about the width axis through the original contact point. The prefix remains fixed. The actual impact is measured again because the ball has finite radius.
- MOVE locks center and orientation. The solver adjusts upstream bounces, checks the new strike, and rebuilds the remaining bars and cup. A move of 1 translates the release with the first bar. Every other move leaves the release fixed. Edits to 25 can need a wider cup.

### Read the evidence

- `solution.json` includes the score, geometry, event vectors, entry, roll, stop and energy budget. Event times start at release. Score time starts 0.320 s later. The pad is reached after 24.5 beats. Both rim entry and pad landing are checked.
- `learning_log.json` counts complete candidate replays within the final optimization. It includes a summary per attempt and eight full snapshots. The log counts consecutive assigned playing faces. The edge hit on attempt 16 is retained as an event and excluded from the note count.
- `engineering_journal.json` records Astra’s UTC work notes, design changes, measured limits and physical assumptions. The first design and later revised design have distinct attempt sequences.
- `verification/` contains the printed results, both example solutions, all stress cases and mounting-error trials. Stress report TWIST deltas use radians and MOVE deltas use metres. Each edit starts from the unmodified solution.

These are numerical results for a specific model. The bars are stationary frictionless impact surfaces. The gold cup has a yielding pad. Constant drag coefficient, brass properties, restitution, pad friction and musical decay are assumed. The solver does not simulate supports, machining tolerances in the nominal design, or coupled elastic vibration. Check the mounting-error results before interpreting the timing precision.
