"""Rebuild the selected solids from design inputs, without rerunning the search."""
import argparse
import numpy as np
from finalists import exact
from lock import E, L, check, s, load, save


def rebuild(key):
    request = load(L/'selection.json')['requests'][key]
    model, history = exact(np.array(request['bearings_rad']),np.array(request['speed_request_m_s']),
                           request['twist_rad'])
    original = s.parse_machine(load(L/(key+'.json')))
    s.check_layout(model)
    s.same_data(s.geometry(original), s.geometry(model), tolerance=1.e-10)
    delta = max(abs(x-y) for a,b in zip(original.bars, model.bars) for v,w in zip(
        (a.center,*a.axes),(b.center,*b.axes)) for x,y in zip(v,w))
    return model, dict(exact_match=original==model, height_correction_iterations=history,
                       largest_bar_coordinate_or_axis_difference=delta)


def check_all(dest=None):
    check()
    out = {}
    for key in 'BC':
        machine, stats = rebuild(key)
        print(key, stats)
        if dest is not None:
            run, report = s.verify(machine)
            data = s.solution_data(machine, run, report)
            s.check_claims(data, machine, run, report)
            save(dest/(key+'.json'),data)
        out[key] = stats
    save(E/'reconstruction.json', out)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--export', action='store_true', help='Save reverified results in evidence/rebuilt')
    check_all(E/'rebuilt' if p.parse_args().export else None)
