"""Scout sight lines in the same coordinate system used by the two cameras."""
from pathlib import Path
from itertools import product
import numpy as np
from numba import njit
from diagrams import records, basis
from lock import s,E,L,load,save
from verify import csv_out


@njit
def blocked(positions,boxes,dirs,offsets):
    """Exact parallel rays from sampled positions to camera versus every finite box.

    Uses the sharp-cornered collision boxes, slightly more conservative than the
    small visual bevel. The cup and screen boundary are checked separately.
    """
    n=len(positions)
    result=np.zeros((len(dirs),n,len(offsets)),dtype=np.uint8)
    for j in range(len(dirs)):
        eye=dirs[j,2]
        for k in range(len(boxes)):
            box=boxes[k]
            v=np.empty(3)
            for c in range(3):
                v[c]=box[c+1,0]*eye[0]+box[c+1,1]*eye[1]+box[c+1,2]*eye[2]
            for i in range(n):
                dx,dy,dz=positions[i,0]-box[0,0],positions[i,1]-box[0,1],positions[i,2]-box[0,2]
                dep=eye[0]*dx+eye[1]*dy+eye[2]*dz
                if dep>.17 or (dx*dx+dy*dy+dz*dz-dep*dep)>.18**2:
                    continue
                for w in range(len(offsets)):
                    lo=.0
                    hi=100.
                    ox=dx+offsets[w,0]*dirs[j,0,0]+offsets[w,1]*dirs[j,1,0]
                    oy=dy+offsets[w,0]*dirs[j,0,1]+offsets[w,1]*dirs[j,1,1]
                    oz=dz+offsets[w,0]*dirs[j,0,2]+offsets[w,1]*dirs[j,1,2]
                    for c in range(3):
                        base=ox*box[c+1,0]+oy*box[c+1,1]+oz*box[c+1,2]
                        radius=box[4,c]
                        if abs(v[c])<1e-10:
                            if abs(base)>radius:
                                hi=-1.
                                break
                        else:
                            mid=-base/v[c]
                            width=radius/abs(v[c])
                            lo=max(lo,mid-width)
                            hi=min(hi,mid+width)
                            if hi<lo:
                                break
                    if hi>lo:
                        result[j,i,w]=k+1
    return result


def slabs(r):
    return np.array([[b.center,*b.axes,b.half] for b in r.m.bars])


def disks(radius=.012):
    return np.array([[0,0],*[[radius*np.cos(a),radius*np.sin(a)] for a in np.arange(8)*np.pi/4]])


def scout(rec,save_to):
    tt=np.arange(0,13.21,1./60)
    pairs=np.array(list(product(range(-180,180,3),[4,8,12,16,20,24,28,32,36,40,44])))
    axes=np.array([basis(*p) for p in pairs])
    stats=np.zeros((len(pairs),4))
    non=np.zeros(len(pairs))
    for r in rec:
        x=r.sample(tt)
        boxes=slabs(r)
        occ=blocked(x,boxes,axes,disks())
        stats[:,0]+=(occ[:,:,0]>0).sum(1)
        stats[:,1]+=(occ>0).sum((1,2))/9
        stats[:,2]+=((occ>0).sum(2)>=7).sum(1)
        stats[:,3]+=((occ>0).sum(2)>=9).sum(1)
        # Favor views where the horizontal chords project widely.
        points=np.array([h.p for h in r.run.hits if h.bar])
        non+=np.abs(np.diff(points,axis=0)@axes[:,0].T).sum(0)
    rows=[]
    for (a,b),f,d in zip(pairs,stats,non):
        rows.append(dict(yaw_deg=int(a),pitch_deg=int(b),centers=int(f[0]),equivalent_disks=float(f[1]),
            over_two_thirds=int(f[2]),all_nine=int(f[3]),horizontal_m=float(d)))
    rows=sorted(rows,key=lambda h:h['over_two_thirds']*3+h['centers']+h['equivalent_disks']-.8*h['horizontal_m'])
    csv_out(save_to/'scout.csv',rows)
    for pitch in [4,12,20,28,36,44]:
        print(next(r for r in rows if r['pitch_deg']==pitch))
    print('Common partial',[(r['yaw_deg'],r['pitch_deg'],r['centers']) for r in rows if -70<=r['yaw_deg']<=-25][:8])


if __name__=='__main__':
    import sys
    folder=Path(sys.argv[1]) if len(sys.argv)>1 else L
    scout(records(folder),folder if len(sys.argv)>1 else E)
