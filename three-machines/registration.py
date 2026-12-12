"""Compare the physical replay to camera-space sphere centers on the shared clock.

Never imported by the film. Discover contacts from the finite solids via the
Decimal reference verifier, then sample each free flight with DOP853. Solve
the roll to zero speed with a terminal event. Use the camera projections in
the render logs only as observations.
"""
import numpy as np
from scipy.integrate import solve_ivp
from lock import HERE, E, L, T, load, save, check, s, digest
from verify import independent_score, solids
from diagrams import basis

edit = load(HERE/'film/edit.json')
FPS = edit['fps']
CUT = edit['cutFrame']
RELEASE = edit['releaseFrame']
FRAMES = edit['frames']


def flight(t, x):
    v = x[3:]
    a = -s.DRAG * np.linalg.norm(v) * v
    a[1] -= s.G
    return np.r_[v, a]


def rolling(t, x):
    return x[1], -(s.C_RR*s.G+s.DRAG*x[1]**2)*5/7


def stop(t, x):
    return x[1]


stop.terminal = True


def positions(m, times):
    run = s.reference_replay(m)
    independent_score(m, run)
    xyz = np.full((len(times),3), np.nan)
    start = 0.
    state = np.r_[m.release, 0., 0., 0.]
    residuals = []
    opts = dict(method='DOP853', max_step=.014, dense_output=True, atol=1e-14, rtol=2.5e-14)
    for impact in run.hits:
        f = solve_ivp(flight, (start,impact.t), state, **opts)
        assert f.success
        take = (times>=start)&(times<impact.t)
        if np.any(take):
            xyz[take] = f.sol(times[take])[:3].T
        residuals.append(float(np.linalg.norm(f.y[:3,-1]-impact.p)))
        state = np.r_[impact.p, impact.vout]
        start = impact.t
    v = np.linalg.norm(state[3:])
    roll = solve_ivp(rolling, (0,2), (0.,v), events=stop, **opts)
    assert roll.status==1
    elapsed = times[times>=start]-start
    d = roll.sol(np.minimum(elapsed,roll.t[-1]))[0]
    xyz[times>=start] = state[:3] + d[:,None]*state[3:]/v
    err = dict(max_endpoint_m=max(residuals), rest_s=abs(start+roll.t[-1]-run.catch.rest_t),
               rest_m=float(np.linalg.norm(xyz[-1]-run.catch.rest)))
    assert np.isfinite(xyz).all() and max(err.values()) < 1e-10
    return xyz, err



def run():
    protocol = check()
    frame = np.r_[0:CUT, RELEASE:FRAMES]
    source = np.where(frame<CUT,frame+edit['teaserInFrame'],frame-RELEASE)
    times = source/FPS
    # Controlled counterfactual uses the following simulation time under the
    # SAME camera. The movies and the nominal motion remain untouched.
    doubled = np.r_[times,times+1/FPS]
    model = {}
    xyz = []
    for key in 'ABC':
        m = solids(load(L/(key+'.json')), protocol)
        p, model[key] = positions(m, doubled)
        xyz.append(p)
    samples = np.stack(xyz,axis=1)
    actual, control = np.split(samples,2)
    views = load(HERE/'film/cameras.json')
    report = {}
    for fmt,w,h in [('wide',1920,1080),('vertical',1080,1920)]:
        wide = fmt=='wide'
        cell = h if wide else h/3
        origins = np.array([[(i+.5)*w/3,h*.5] if wide else [w*.5,(i+.5)*h/3] for i in range(3)])
        log = load(E/(fmt+'-exposures.json'))
        shot = np.array([log['positions'][i][1:] for i in frame])
        plans = views[fmt]['teaser']+views[fmt]['take']
        assert len(plans)==len(frame)
        focus = np.array([r['focus'] for r in plans])
        rotation = np.array([basis(r['az'],r['tilt'])[:2] for r in plans])
        ppm = cell/np.array([r['span'] for r in plans])
        def project(pts):
            uv = np.einsum('tki,tji->tkj',pts-focus,rotation)
            return origins+uv*ppm[:,None,None]*np.array([1.,-1.])
        residual = np.linalg.norm(project(actual)-shot[:,:,:2],axis=2)
        wrong = np.linalg.norm(project(control)-shot[:,:,:2],axis=2)
        width_error = np.max(np.abs(2*s.R*ppm[:,None]-shot[:,:,2]))
        moving = (source/FPS<13.93)
        shifted = np.median(wrong[moving],axis=0)
        assert np.max(residual)<.00001 and width_error<.00001 and min(shifted)>1.
        movie = T/('Three-Machines-One-Song-'+fmt+'.mp4')
        assert digest(movie)==load(E/'review'/(fmt+'-delivery.json'))['sha256']
        report[fmt] = dict(projections=int(residual.size),sha256=digest(movie),
            max_center_error_px=float(np.max(residual)), max_diameter_error_px=float(width_error),
            synthetic_one_frame_ahead_median_px=dict(zip('ABC',shifted.tolist())))
    save(E/'review/registration.json',dict(
        method='DOP853 flights between contacts independently discovered by the Decimal verifier. '
               'Roll to a zero-speed event. Compare projected centers with Three.js exposure logs in '
               'output pixels. Covers the teaser and the full take through the end card. '
               'This checks render coordinates. Separate MP4 disk tests inspect decoded pixels.',
        control='Synthetic comparison only. Same camera, simulation evaluated 1/60 s later, '
                'median discrepancy for frame times below 13.93 s from release.',
        integration=model,formats=report))
    print(report)


if __name__=='__main__':
    run()
