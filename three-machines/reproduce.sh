#!/bin/sh
# Run from this directory or pass the path to this file. All inputs are local.
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
unset THREE_RESEARCH
mkdir -p evidence/review media/stems

test_new() {
  python3 -B -m unittest discover -s tests -v
  node --import tsx --test tests/*.test.ts
  ../node_modules/.bin/tsc --noEmit -p tsconfig.json
  node --check check-ui.mjs
  node --check browser-review.mjs
}

verify_trio() {
  python3 -B lock.py
  python3 -B rebuild.py
  python3 -B verify.py
  python3 -B counterexample.py
  test_new
}

compose_audio() {
  node --import tsx film/excite.ts
  python3 -B sound.py
}

view_artifacts() {
  python3 -B classroom.py
  node viewer/build.mjs
}

run_browser() {
  for engine in chromium webkit
  do
    node check-ui.mjs review lesson "$engine"
    node check-ui.mjs review viewer "$engine" full
    node check-ui.mjs review playback "$engine" wide
    node check-ui.mjs review playback "$engine" vertical
  done
}

check_media() {
  python3 -B review.py
  python3 -B projection_check.py
  python3 -B registration.py
  python3 -B spectra.py
  python3 -B exhibits.py
}

case "${1:-verify}" in
  baseline)
    cd ..
    python3 -B solve_machine.py --verify solution.json --history learning_log.json
    npm test
    npm run check
    node check-ui.mjs
    ;;
  test) test_new ;;
  verify) verify_trio ;;
  search) python3 -B -u replay_search.py ;;
  history) python3 -B -u replay_search.py --history ;;
  mounting)
    python3 -B mounting.py
    python3 -B holdout.py
    python3 -B sensitivity.py
    ;;
  diagrams) python3 -B diagrams.py ;;
  # Only this target redoes the expensive choice of view. The film target
  # uses the selected camera settings to generate exposures.
  scout)
    python3 -B diagrams.py
    python3 -B optics.py
    python3 -B sightlines.py
    python3 -B landing_view.py
    python3 -B teaser.py
    python3 -B clear_lens.py
    python3 -B lens_path.py
    python3 -B fine_lens.py --promote
    python3 -B choreograph.py
    python3 -B introduction.py
    python3 -B camera_plan.py
    python3 -B projection_check.py
    ;;
  camera)
    python3 -B camera_plan.py
    python3 -B projection_check.py
    ;;
  sound) compose_audio ;;
  viewer) view_artifacts ;;
  film)
    python3 -B lock.py
    compose_audio
    python3 -B camera_plan.py
    python3 -B projection_check.py
    node check-ui.mjs render both 1.5
    view_artifacts
    check_media
    ;;
  review) check_media ;;
  browser) run_browser ;;
  original)
    cd ..
    python3 -B three-machines/lock.py
    shasum -a 256 -c three-machines/parent.sha256
    ;;
  *)
    echo "Use sh reproduce.sh {baseline|test|verify|search|history|mounting|diagrams|scout|camera|sound|viewer|film|review|browser|original}" >&2
    exit 2
    ;;
esac
