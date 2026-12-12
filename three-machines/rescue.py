"""Retain the failed shortlist and try an in-plane edit of bar eight only."""
import numpy as np
from lock import S, check, save, load, s
from finalists import exact, evaluate
from design import assess
from clearance import study
from refine import returns


def rescue():
    check()
    folder=S/'refined'
    source=load(folder/'B-proposals.json')
    failing=source[0]
    a,h=np.array(failing['bearings_rad']),np.array(failing['speed_request_m_s'])
    def test(degrees):
        twist=np.zeros(25)
        twist[7]=np.deg2rad(degrees)
        model,_=exact(a,h,twist)
        run,rec=assess(model)
        if rec['valid_primary']:
            rec['gap_8_m']=study(model)['by_bar'][7]['sampled_gap_m']
        return model,run,dict(angle_degrees=degrees,**rec)
    m,r,first=test(0)
    assert [h.bar for h in r.hits]==[1,2,3,4,5,6,8]
    centers=np.array([b.target for b in m.bars]+[m.cup.floor])
    save(folder/'rejected-B.json',dict(label='REJECTED · bar 8 before bar 7',**s.geometry(m),**s.run_data(r),
         old_proxy_gap_cap_035_m=returns.py_func(centers,True),corrected_center_proximity_m=returns.py_func(centers)))
    sweep=[first]
    for degrees in range(15,180,15):
        _,_,rec=test(degrees)
        sweep.append(rec)
    save(folder/'angle-study.json',sweep)
    best=max(sweep,key=lambda rec:rec.get('gap_8_m',0.))
    print('Best of 12 tests',best['angle_degrees'],best['gap_8_m'],flush=True)
    out=S/'rescued'
    for request in source:
        request['twist_rad']=[np.deg2rad(best['angle_degrees']) if i==7 else 0. for i in range(25)]
    save(out/'B-proposals.json',source[:28])
    save(out/'C-proposals.json',load(folder/'C-proposals.json')[:28])
    evaluate(out,28,3)


if __name__=='__main__':
    rescue()
