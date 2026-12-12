"""Freeze the investigated task, or check it against the parent project."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime, timezone
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import solve_machine as s

# Rerunning the long optimizer uses an isolated workspace. Committed
# observations and the three published-in-folder layouts remain untouched.
RUN = HERE / 'work' if os.environ.get('THREE_RESEARCH')=='1' else HERE
E = RUN / 'evidence'
L = HERE / 'layouts'
S = RUN / 'search'
T = HERE / 'media'
FILES = ['solution.json', 'solve_machine.py', 'src/audio.ts', 'src/gallery/studio.ts',
         'src/gallery/brass.ts', 'src/gallery/light.ts', 'src/gallery/camera.ts']
LOCK = HERE / 'protocol.json'


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace('+00:00', 'Z')


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.part')
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)+'\n')
    tmp.replace(path)


def load(path):
    return json.loads(Path(path).read_text())


def spec():
    p = load(HERE.parent/'solution.json')
    return dict(
        source_sha256={f: digest(HERE.parent/f) for f in FILES},
        time_origin='Release from rest at t=0 in each local frame. No offsets. All solids stationary.',
        initial_state=p['initial_state'], score=p['score'], physics=p['physics'], marble=p['marble'],
        identical_stock=[{k: b[k] for k in ('id','midi','frequency_hz','length','width','thickness','material')}
                         for b in p['bars']],
        identical_cup={k:v for k,v in p['cup'].items() if k not in ('floor_center','rim_center')},
        mandatory=dict(
            verifier='Unmodified solve_machine.verify_solution including verify, inspect_run, check_layout and independent reference_replay. Source hash above fixes every threshold.',
            contacts='Exactly bars 1 through 25 once each on the prescribed finite playing faces, then one pad. Positive clearance throughout cup entry and roll to rest.',
            max_abs_errors_ms={k:1000*s.TOL for k in ('from_release','from_first_onset','successive_interval','cup_entry','cup_pad')},
            max_rk4_step_s=s.DT, half_step_s=s.DT/2, independent='40-digit Taylor order 18 + separate solid query and Simpson roll',
            max_contact_disagreement_s=2e-8, max_contact_disagreement_m=2e-7,
            max_velocity_disagreement_m_s=2e-7, max_energy_closure_error_J=1e-9,
            minimum_SAT_gap_strict_m=1e-10, restitution_bound=s.E, no_tangent_impulse=True),
        additional_target=dict(max_note_spread_ms=1, statistic='max across the 25 per-note ranges, from measured times only'),
        selection=dict(baseline_drop_m=p['verification']['drop_height_m'],
                       aim='Match drop, cup, bar stock and mounting robustness. Seek contrasting XZ bearings and maximize the smallest pairwise residual among tested feasible triples.',
                       shape='25 corresponding 3D sphere centers at attacks. Subtract each centroid, solve orthogonal Procrustes including reflections plus least-squares uniform scale. Residual RMS divided by centered target RMS.',
                       near_copy_if_normalized_residual_below=0.15,
                       control='Translate, rotate, reflect and scale a copy of A. Its residual must be below 1e-12.',
                       turns='Wrapped horizontal direction changes of 24 note-to-note displacements. Compare unsigned turns and also full 3D bend angles. Exclude release and pad.'),
        robustness=dict(status='Separate from nominal verification. No repairs. Reuse parent tolerance_tests with matched draws across instruments.',
                        seed=214,trials_per_strength=40,xyz_mm_and_local_tilts_degrees=[[.1,.01],[.5,.05]]))


def check():
    protocol = load(LOCK)
    protocol.pop('locked_utc')
    # The release adds an optional filename to --verify. Accept only that
    # exact revision alongside the archived solver. All other inputs,
    # including the numerical tolerances, stay pinned by the original lock.
    release = {**protocol, 'source_sha256': {
        **protocol['source_sha256'],
        'solve_machine.py': '974250c8494fe75972dc410b50e9afb7a06db5036e9dc639d9e813a7cfbbc0fd',
    }}
    if spec() not in (protocol, release) or digest(L/'A.json') != protocol['source_sha256']['solution.json']:
        raise ValueError('Inputs differ from the locked experiment')
    return protocol


if __name__ == '__main__':
    if not LOCK.exists():
        s.verify_solution(s.read_json(L/'A.json'))
        save(LOCK, {'locked_utc': utc(), **spec()})
    check()
    print('Verified protocol', load(LOCK)['locked_utc'], digest(LOCK))
