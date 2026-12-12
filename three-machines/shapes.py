"""Shape tests. The point correspondence is note identity, never nearest neighbor."""
import numpy as np
from itertools import combinations


def centers(run):
    return np.array([h.p for h in run.hits if h.bar])


def align(x, y):
    """X @ Q * k + b ~= Y. Q may include reflection."""
    x, y = np.array(x), np.array(y)
    a, b = x-x.mean(0), y-y.mean(0)
    u, sv, vt = np.linalg.svd(a.T @ b)
    q = u @ vt
    scale = float(sv.sum()/np.sum(a*a))
    offset = y.mean(0) - scale*x.mean(0) @ q
    e = np.linalg.norm((a @ q)*scale-b) / np.linalg.norm(b)
    return dict(normalized_rms=float(e), scale=scale, orthogonal=q.tolist(),
                reflected=bool(np.linalg.det(q)<0), translation=offset.tolist(),
                rms_m=float(e*np.linalg.norm(b)/np.sqrt(len(x))))


def angles(x):
    d = np.diff(x, axis=0)
    heading = np.arctan2(d[:,2], d[:,0])
    turns = (np.diff(np.degrees(heading))+180) % 360 - 180
    d /= np.linalg.norm(d,axis=1,keepdims=True)
    bends = np.degrees(np.arccos(np.clip((d[1:]*d[:-1]).sum(1), -1, 1)))
    return turns, bends


def compare(x, y):
    dx, bx = angles(x)
    dy, by = angles(y)
    rms = lambda z: float(np.sqrt(np.mean(z*z)))
    return dict(**align(x, y), unsigned_turn_rms_deg=rms(abs(dx)-abs(dy)), bend_rms_deg=rms(bx-by))


def control(x):
    u, v = .92, -.4
    c, s = np.cos(u), np.sin(u)
    p, q = np.cos(v), np.sin(v)
    r = np.array([[c,s,0],[-s,c,0],[0,0,-1.]]) @ np.array([[1,0,0],[0,p,q],[0,-q,p]])
    y = 2.73*x@r+np.array([12., -3.1, 7.5])
    test = align(x,y)
    assert test['normalized_rms'] < 1e-12 and test['reflected']
    return dict(test='NEGATIVE CONTROL · synthetic transformed copy of A, excluded from solution set',
                transformation=dict(orthogonal=r.tolist(), scale=2.73, shift=[12.,-3.1,7.5]), **test)


def distances(x, y):
    """Many-to-many proposal screen. Explicit residuals above are authoritative."""
    def prepare(a):
        a = a-a.mean(-2,keepdims=True)
        return a/np.linalg.norm(a,axis=(-2,-1),keepdims=True)
    a,b = prepare(x), prepare(y)
    cross = a.swapaxes(-2,-1)@b
    s = np.linalg.svd(cross,compute_uv=False).sum(-1)
    return np.sqrt(np.maximum(0., 1.-s*s))
