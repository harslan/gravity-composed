"""Select a common optical axis. Only the camera can move here."""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from numba import njit
from lock import s,E,HERE,save,load
from diagrams import basis,records
from optics import slabs,blocked,disks

FPS=60
D=HERE/'film'


def line_score(rs,t,az,els):
    camera=np.array([basis(az,pitch) for pitch in els])
    cost=np.zeros((len(els),len(t)))
    counts=np.zeros_like(cost)
    for r in rs:
        hits=blocked(r.sample(t),slabs(r),camera,disks(.0125))
        n=(hits>0).sum(2)
        centers=hits[:,:,0]>0
        cost+=80*centers+10*np.maximum(n-3,0)**2+.5*n
        counts+=centers
    return cost,counts


def find_path(t,els,cost,prefer):
    # Block optimization with a small dolly acceleration cost. One node
    # every tenth second. Smooth, then test each individual exposure.
    ind=np.arange(0,len(t),6)
    dp=[]
    v=np.arange(-4,5)
    first=cost[:,0:3].sum(1)+.004*(prefer[0]-els)**2
    prev=np.repeat(first[:,None],len(v),axis=1)
    q=np.arange(len(els))[:,None]-v[None,:]
    bad=(q<0)|(q>=len(els))
    q=q.clip(0,len(els)-1)
    for k in ind[1:]:
        prior=prev[q]+.10*(v[:,None]-v[None,:])**2
        local=cost[:,k-3:k+3].sum(1)+.004*(prefer[k]-els)**2
        dp.append(np.argmin(prior,axis=2))
        prev=prior.min(2)+local[:,None]+.052*v[None,:]**2
        prev[bad]=1.e10
    x,d=np.unravel_index(np.argmin(prev),prev.shape)
    seq=[x]
    for step in reversed(dp):
        x,d=q[x,d],step[x,d]
        seq.append(x)
    return gaussian_filter1d(np.interp(np.arange(len(t)),ind,els[seq[::-1]]),4.6,mode='nearest')


@njit
def rays(positions,boxes,dirs,offsets):
    output=np.zeros((len(positions),len(offsets)),dtype=np.uint8)
    for j in range(len(positions)):
        output[j]=blocked(positions[j:j+1],boxes,dirs[j:j+1],offsets)[0,0]
    return output


def check_view(rs,t,az,pitch):
    directions=np.array([basis(a,p) for a,p in zip(np.broadcast_to(az,len(t)),pitch)])
    results=[rays(r.sample(t),slabs(r),directions,disks()) for r in rs]
    return np.array(results)


def optimize():
    rs=records()
    frames=np.arange(0,790)/FPS
    # No independent machine orbit. One azimuth, a slowly varying elevation.
    els=np.arange(-10.,35.,.75)
    candidates=[]
    for az in range(20,54,2):
        cost,count=line_score(rs,frames,az,els)
        for desired in [18,23,28]:
            prefer=np.full(len(frames),desired)
            prefer[frames>12.6]+=np.round(7*(frames[frames>12.6]-12.6)).astype(int)
            pitch=find_path(frames,els,cost,prefer)
            test=check_view(rs,frames,az,pitch)
            score=100*(test[:,:,0]>0).sum()+20*np.maximum((test>0).sum(2)-4,0).sum()+.35*(test>0).sum()
            score+=.0003*np.sum((pitch-21)**2)+.006*np.sum((np.diff(pitch)*FPS)**2)/FPS
            row=dict(az=az,mean=float(pitch.mean()),speed=float(np.max(abs(np.diff(pitch)))*FPS),
                     cost=float(score),center_blocks=int((test[:,:,0]>0).sum()),
                     max_probe_occlusion=int((test>0).sum(2).max()),pitch=pitch.tolist())
            candidates.append(row)
    ranked=sorted(candidates,key=lambda x:x['cost'])
    print('Top choices', [{k:v for k,v in r.items() if k!='pitch'} for r in ranked[:3]],flush=True)
    opt=ranked[0]
    test=check_view(rs,frames,opt['az'],opt['pitch'])
    for k,arr in zip('ABC',test):
        print(k,'blocked',[(f,round(float(frames[f]),3),int(np.max(arr[f]))) for f in np.flatnonzero(arr[:,0]>0)],flush=True)
    save(E/'sightline-study.json', [{k:v for k,v in r.items() if k!='pitch'} for r in ranked])
    save(D/'optics.json',opt)
    print('Elevation',np.round(np.array(opt['pitch'])[::15]).astype(int))


if __name__=='__main__':
    optimize()
