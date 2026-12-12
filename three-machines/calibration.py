import numpy as np
from propose import screen
from design import A, s, PREF, S, ALPHA, load, E, save, check
from shapes import centers


def calibration():
    check()
    probes=load(S/'first/screen.json')['candidates']
    angles=np.array([ALPHA]+[np.deg2rad(probes[k]['bearings_deg']) for k in 'BC'])
    xyz,screening=screen(angles,np.repeat(PREF[None,:],3,axis=0))
    rows={}
    for i,(k,stats) in enumerate(zip('ABC',screening)):
        rows[k]=dict(adjustment=float(stats[0]),residual_m=float(stats[1]),min_distance_m=float(stats[2]),
                     diameter_m=float(stats[3]),width_depth=stats[4:6].tolist(),
                     sensitivity_mm_ms_ms=stats[6:9].tolist())
        if not i:
            rows[k]['max_A_prediction_error_m']=float(np.max(np.linalg.norm(
                xyz[0,:25]-centers(s.simulate(A)),axis=1)))
    save(S/'calibration.json',rows)
    print(rows)


if __name__=='__main__':
    calibration()
