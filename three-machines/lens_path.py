"""Search for a single, gently changing sight line shared by the ensemble.

This changes only the studio cameras. Use a denser check between frames than
the 60 fps film. The tests concern line of sight to the steel, not feasibility.
"""
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter1d, maximum_filter
from clear_lens import (FRAMES, ring, D, E, load, save, FPS, basis, records, rays, disks, slabs, blocked)
from itertools import product
import argparse

YAW = np.arange(-64.,224.,2)
TILT = np.arange(-20.,36.,2)
COUNT = 132
NODES = np.arange(COUNT)*.1


def price_table(rs):
    """Guard every center and evaluate the periphery on each exposure."""
    t = np.arange(0,COUNT*120)/1200
    axes = np.array([basis(a,e) for a,e in product(YAW,TILT)])
    out = np.zeros((COUNT,len(axes)))
    for k,r in enumerate(rs):
        p = r.sample(t)
        expanded=slabs(r)
        expanded[:,4]+=.003
        for j in range(0,len(axes),36):
            view=axes[j:j+36]
            hits=blocked(p,expanded,view,np.zeros((1,2)))[:,:,0]
            edge=blocked(p[::20],slabs(r),view,ring(.01465,12))
            penalty=10000.*(hits>0)
            penalty[:,::20]+=(edge>0).sum(-1)*3.
            for step in range(COUNT):
                a,b=max(0,120*step-88),120*step+89
                out[step,j:j+len(view)]+=penalty[:,a:b].sum(1)
        print('Sight lines', 'ABC'[k], len(axes), 'directions',flush=True)
    return out.reshape(COUNT,len(YAW),len(TILT))


@njit
def solve(cost, speed, accel):
    """Dynamic programming with explicit angular velocity and acceleration."""
    steps,w,h = cost.shape
    prev = np.full((w,h,9),1.e14)
    history = np.zeros((steps,w,h,9),dtype=np.uint8)
    prev[:,:,4] = cost[0]
    for k in range(1,steps):
        cur = np.full_like(prev,1.e14)
        for x in range(w):
            for y in range(h):
                for v in range(9):
                    vx,vy = v//3-1,v%3-1
                    x0,y0 = x-vx,y-vy
                    if x0<0 or x0>=w or y0<0 or y0>=h:
                        continue
                    best = 1.e14
                    for d in range(9):
                        a = (vx-(d//3-1))**2+(vy-(d%3-1))**2
                        score = accel*a+prev[x0,y0,d]
                        if score<best:
                            best = score
                            history[k,x,y,v] = d
                    cur[x,y,v] = best+speed*(vx**2+vy**2)+cost[k,x,y]
        prev = cur
    idx = np.argmin(prev[:,:,4])
    x,y,v = idx//h,idx%h,4
    path = np.empty((steps,2),dtype=np.int32)
    for k in range(steps-1,-1,-1):
        path[k,0],path[k,1] = x,y
        d = history[k,x,y,v]
        x,y = x-(v//3-1),y-(v%3-1)
        v=d
    return path


def curve(nodes,sigma):
    points = np.column_stack((YAW[nodes[:,0]],TILT[nodes[:,1]]))
    raw = np.stack([np.interp(FRAMES,NODES,v) for v in points.T],axis=-1)
    return gaussian_filter1d(raw,sigma,axis=0,mode='nearest')


def count(rs,q,rate=10,probes=None,details=False):
    if probes is None:
        probes = disks()
    t = np.arange((len(FRAMES)-1)*rate+1)/(rate*FPS)
    az,el = np.stack([np.interp(t,FRAMES,v) for v in q.T])
    a,b=np.radians(az),np.radians(el)
    ca,sa,cb,sb = np.cos(a),np.sin(a),np.cos(b),np.sin(b)
    view=np.array([[ca,np.zeros_like(sa),-sa],[-sa*sb,cb,-ca*sb],[sa*cb,sb,ca*cb]])
    dirs=np.ascontiguousarray(np.moveaxis(view,-1,0))
    marks = np.stack([rays(r.sample(t),slabs(r),dirs,probes) for r in rs])
    oc = marks > 0
    def measure(probe):
        return dict(center=int(probe[:,:,0].sum()), edge=int(probe.sum()), worst=int(probe.sum(2).max()),
                    affected=int(probe.any(2).sum()))
    stats = dict(frames=measure(oc[:,::rate]), dense=measure(oc))
    if details:
        stats.update(samples_per_s=rate*FPS,frames_affected=[
          dict(instrument='ABC'[int(j)],frame=int(i+318),bar=int(marks[j,i*rate].max()),
               blocked=int(oc[j,i*rate].sum())) for j,i in np.argwhere(oc[:,::rate].any(2))])
    return stats


def calculate(rs):
    price = price_table(rs)
    shared = ((YAW[:,None]-40.)/9)**2
    results = []
    cache=set()
    tables=[maximum_filter(price,size=(1,2*d+1,2*d+1)) for d in (0,1,2)]
    for preferred_yaw, dilate, weight, yawcost, want, speed in product([40.,155.],[0,1],[.42,3.],[.15,.65],[22],[1.5,5.]):
        shared = ((YAW[:,None]-preferred_yaw)/9)**2
        halo = tables[dilate]
        cost = halo*weight+shared*yawcost+((TILT[None,:]-want)/9)**2
        limits = shared + ((TILT[None,:]-22.)/9)**2
        cost[:3] += 280*limits
        cost[-3:] += 55*((TILT[None,:]-22.)/9)**2
        path = solve(cost,speed,speed*.94)
        if path.tobytes() in cache:
            continue
        cache.add(path.tobytes())
        for sig in (3.,6.5,9.):
            q=curve(path,sig)
            stats=count(rs,q,rate=20)
            normal=stats['frames']
            dense=stats['dense']
            velocity=np.linalg.norm(np.diff(q,axis=0),axis=-1)*60
            acceleration=np.linalg.norm(np.diff(q,n=2,axis=0),axis=-1)*3600
            drift=float(np.mean((q[:,0]-40)**2)**.5)
            cost=1e4*normal['center']+350*dense['center']+6*normal['edge']+.08*dense['edge']
            cost+=.4*drift+np.std(q[:,1])*.35+.34*np.mean(velocity)+.5*abs(20-np.mean(q[:,1]))+.025*np.max(acceleration)
            results.append(dict(cost=float(cost),**stats,mean_tilt_deg=float(np.mean(q[:,1])),
                  max_deg_s=float(velocity.max()),mean_deg_s=float(velocity.mean()),max_deg_s2=float(acceleration.max()),
                  yaw_rms=drift, params=[dilate,weight,yawcost,want,speed,sig,preferred_yaw], angles=q))
    return sorted(results,key=lambda s:s['cost'])


def compact(item):
    return {k:v for k,v in item.items() if k!='angles'}


def run(promote=False):
    rs=records()
    ranked=calculate(rs)
    print('Different paths',len(ranked),flush=True)
    for item in ranked[:4]:
        print(compact(item),flush=True)
    original=load(E/'review/first-cut/optics.json')
    old=np.stack((np.full(len(FRAMES),original['az']),original['pitch']),axis=-1)
    best=ranked[0]['angles']
    versions={}
    for key,curve in [('first',old),('selected',best)]:
        versions[key]=dict(disk=count(rs,curve,40,details=True),
                           edge=count(rs,curve,1,ring(.01465,24)))
    print(versions['selected'],flush=True)
    win=dict(**compact(ranked[0]),az=float(best[0,0]),yaw=best[:,0].tolist(),pitch=best[:,1].tolist())
    for pref in [40.,155.]:
        other=next(k for k in ranked if k['params'][-1]==pref)
        q=other['angles']
        save(E/('lens-'+str(int(pref))+'.json'),dict(**compact(other),az=float(q[0,0]),yaw=q[:,0].tolist(),pitch=q[:,1].tolist()))
    save(E/'joint-lens-study.json',dict(check=versions,variants=list(map(compact,ranked)),selected=win))
    if promote:
        assert versions['selected']['disk']['frames']['center']==0
        save(D/'optics.json',win)


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--promote',action='store_true')
    run(p.parse_args().promote)

