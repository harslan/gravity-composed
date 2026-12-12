#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
out=three-machines/evidence/baseline
mkdir -p "$out"
run() {
  name=$1
  shift
  (
    date -u '+%FT%TZ'
    echo "$ $*"
    "$@" || { rv=$?; echo "exit $rv"; exit "$rv"; }
    echo "exit 0"
    date -u '+%FT%TZ'
  ) > "$out/$name.txt" 2>&1
  cat "$out/$name.txt"
}
run python python3 -B solve_machine.py --verify solution.json --history learning_log.json
run node npm test
run types npm run check
