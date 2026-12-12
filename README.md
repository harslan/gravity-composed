# GRAVITY, COMPOSED.

[Play the interactive sculpture](https://harslan.github.io/gravity-composed/) · [Controls and solver guide](GUIDE.md)

One steel marble plays all 25 notes of *Happy Birthday* at 108 BPM. A TypeScript solver integrates each drop in the browser. Playing-face collisions trigger Web Audio synthesis. Twist or move a brass bar, then ask the local solver to repair the melody while keeping your edit fixed.

## Run locally

Use Node.js 22.12+ and a browser with WebGL2 and Web Audio.

```sh
npm ci
npm run dev
```

Open the printed URL under `/gravity-composed/`. Click the marble to start the drop and enable sound.

## Verify the physics

The Python 3.10+ verifier uses only the standard library. From the repository root, run

```sh
python3 solve_machine.py --verify
npm test
```

The first command replays [solution.json](solution.json) from solids and release conditions. It checks finite contacts, energy loss, timing and retention in the cup. It compares the RK4 simulation (step ≤ 0.5 ms) with a half-step replay and an independent high-precision integrator. Pass another solution path after `--verify` to audit it.

| Simulation check | Result |
| --- | ---: |
| Assigned playing faces hit in order | 25/25 |
| Nonintersecting bar pairs | 300/300 |
| Timing RMSE against the beat grid | 2.784237 × 10⁻¹¹ ms |
| Largest absolute note error (limit ±12 ms) | 4.796163 × 10⁻¹¹ ms |
| Drop to the cup pad | 9.606 m |
| Time from first note to landing | 13.611 s |
| Verified repairs | 75 twists and 75 moves, 150/150 |

These are numerical results for an idealized model. The [verification report](verification/report.txt) also covers mounting errors. The [three-machine experiment](three-machines/README.md) compares distinct layouts playing the same score.

## GitHub Pages

```sh
npm run build
node scripts/check-pages.mjs
npm run preview
```

Vite bundles the geometry, learning history and journal at build time. The static site uses the `/gravity-composed/` base. Set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**. On a push to `main`, the [deployment workflow](.github/workflows/deploy.yml) verifies the solution, runs the tests, builds the app and publishes only `dist/`.

## License

[MIT](LICENSE). See the [third-party notices](public/NOTICE.txt) for Three.js and the bundled fonts.
