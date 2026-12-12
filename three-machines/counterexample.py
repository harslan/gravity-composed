"""Reconstruct the actual fifth draw from the first C mounting study, untouched."""
from dataclasses import replace
import math
import random
from lock import s,S,E,load,save,check


def draw(m, index):
    rng=random.Random(214)
    def perturb(v):
        return s.add(v,tuple(.001*rng.uniform(-.1,.1) for _ in range(3)))
    def skew(b):
        a,c=(math.radians(rng.uniform(-.01,.01)) for _ in range(2))
        def turn(v):
            return s.rotate(s.rotate(v,b.along,a),b.across,c)
        return replace(b,center=perturb(b.center),along=turn(b.along),across=turn(b.across),normal=turn(b.normal))
    for _ in range(index):
        model=s.Machine(perturb(m.release),tuple(skew(b) for b in m.bars),m.cup)
    return model


def reproduce():
    check()
    m=draw(s.parse_machine(load(S/'first/C.json')),5)
    s.check_layout(m)
    run=s.simulate(m)
    independent=s.reference_replay(m)
    agree=s.compare_runs(run, independent)
    trial=load(S/'first/mounting/C.json')[0]['trials'][4]
    obs=s.observations(run)
    s.same_data({k:trial[k] for k in obs},obs,tolerance=1e-8)
    # Match verify()'s separation of checks. The reference applies exact
    # Decimal restitution. Only production impulses have directed float rounding.
    try:
        s.inspect_run(m,run)
    except s.Invalid as e:
        assert str(e)=='Entry off grid'
    else:
        raise AssertionError('Expected a failed entry check')
    assert s.observations(independent)['failure_cause'].startswith('cup entry off grid')
    out=dict(label='REJECTED · first winding family, mounting trial 5 of 40 · seed 214',
             **s.geometry(m),**s.run_data(run),measurement=trial,
             entry_error_ms=1000*(run.catch.entry_t-s.LEAD-s.GRID[-1]),
             independent_entry_error_ms=1000*(independent.catch.entry_t-s.LEAD-s.GRID[-1]),
             independent_agreement=agree)
    save(E/'rejected-C-trial05.json',out)
    print(out['label'],out['entry_error_ms'],out['independent_entry_error_ms'],agree)


if __name__=='__main__':
    reproduce()
