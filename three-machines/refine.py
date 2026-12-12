"""Continuation from independently checked families with a return-pass screen."""
import argparse
import numpy as np
from numba import njit
from lock import s,S,check,load,save,utc
from shapes import distances
from propose import screen,DURATION,G,ADJUST
from search_designs import BASE, LOW,HIGH,morphology,choose

@njit
def returns(x, legacy=False):
    # Loose proximity estimate from constant-g chords through the proposed
    # endpoints. Only used as a filter before the exact finite-solid query.
    best=.35**2
    for i in range(25):
        T=DURATION[i]
        n=int(T/.017)+1
        for k in range(25):
            if min(x[i,1],x[i+1,1])-x[k,1]>.36:
                continue
            if max(x[i,1],x[i+1,1])+G*T*T/8.-x[k,1]<-.36:
                continue
            dx=x[i+1,0]-x[i,0]
            dz=x[i+1,2]-x[i,2]
            rx=x[i,0]-x[k,0]
            rz=x[i,2]-x[k,2]
            near=min(1.,max(0.,-(rx*dx+rz*dz)/(dx*dx+dz*dz)))
            if (rx+dx*near)**2+(rz+dz*near)**2>=best:
                continue
            for j in range(n+1):
                r=j/n
                if (i==k and r*T<.15) or (i+1==k and (1.-r)*T<.15):
                    continue
                y=x[i,1]+r*(x[i+1,1]-x[i,1])+.5*G*T*T*r*(1.-r)-x[k,1]
                # Retain the switch only to reproduce the archived rejected
                # population. The failed screen subtracted the height twice.
                if legacy:
                    y-=x[k,1]
                D=(rx+dx*r)**2+(rz+dz*r)**2+y*y
                best=min(best,D)
    return np.sqrt(best)


@njit
def gaps(arr,legacy=False):
    ret=np.empty(len(arr))
    for i in range(len(arr)):
        ret[i]=returns(arr[i],legacy)
    return ret


def seed(key,folders):
    pool=[]
    for folder in folders:
        pool.extend(load(S/folder/(key+'-proposals.json')))
        pool.append(load(S/folder/'checkpoint.json')['requests'][key])
    return np.array([r['bearings_rad'] for r in pool]),np.array([r['speed_request_m_s'] for r in pool])


def adapt(key,initial,parents,rng,step,N,total,legacy):
    alpha=step/(total-1)
    angles,speeds=initial
    refresh=N//6
    idx=rng.integers(0,len(angles),N if not parents else refresh)
    a,h=angles[idx],speeds[idx]
    if parents:
        rank=rng.integers(0,len(parents['angle']),N-refresh)
        a=np.vstack([a,parents['angle'][rank]])
        h=np.vstack([h,parents['speed'][rank]])
    strength=(1.-.82*alpha)*rng.choice([.18,.6,1.35],p=[.20,.5,.3],size=(N,1))
    block=abs(np.arange(25)-rng.integers(0,25,(N,1)))<=rng.integers(1,8,(N,1))
    a+=strength*(rng.normal(0,.103,(N,25))+rng.normal(0,.23,(N,1))*block)
    h=np.clip(h+strength*(rng.normal(0,.085,(N,25))+rng.normal(0,.118,(N,1))*block),LOW,HIGH)
    x,st=screen(a,h)
    h+=st[:,0:1]*ADJUST
    valid=(st[:,9]==1.)
    shaped=valid & morphology(key,x,a)
    score=np.maximum.reduce([st[:,6]/24.,st[:,7]/3.,st[:,8]/1.65])
    sane=shaped & (score<1.75) & (st[:,2]>.265) & (st[:,3]<3.95) & (x[:,:25,1].min(1)>-9.56)
    idx=np.flatnonzero(sane)
    gap=gaps(x[idx],legacy)
    keep=gap>.14
    info=dict(draws=N,spatial=int(valid.sum()),family=int(shaped.sum()),stable=int(sane.sum()),nearby_pass=int(keep.sum()))
    idx=idx[keep]
    x=x[idx]
    st=st[idx]
    a=a[idx]
    h=h[idx]
    score=score[idx]
    dx=np.ptp(x[:,:,0],axis=1)
    dz=np.ptp(x[:,:,2],axis=1)
    d=distances(x[:,:25],BASE)
    sensitivity=.066*np.maximum(0.,score-.91)+.038*np.maximum(0.,st[:,8]-1.55)
    size=.062*np.maximum(0.,st[:,3]-3.48)+.045*np.maximum(0.,1.3-np.minimum(dx,dz))
    margin=.33*np.maximum(0.,.192-gap[keep])
    if key=='B':
        swing=(np.diff(x[:,[0,6,12,19,24],0],axis=1)*[-1.,1.,-1.,1.]).min(1)
        character=.045*np.maximum(0.,1.76-swing)
    else:
        across=np.linalg.norm(x[:,19,::2]-x[:,12,::2],axis=1)
        character=.042*np.maximum(0.,2.42-across)
    penalty=sensitivity+size+margin+character
    batch=dict(angle=a,speed=h,points=x[:,:25],stats=st[:,:9],sensitivity=score,origin=idx+N*step,d=d,penalty=penalty)
    if parents:
        batch={k:np.concatenate([v,parents[k]]) for k,v in batch.items()}
    # Include high-scoring parents that may provide the best cross-pair.
    prev=0 if parents is None else len(parents['angle'])
    top=np.argsort(-d+penalty,kind='stable')[:240-prev]
    top=np.concatenate((top,np.arange(len(idx),len(idx)+prev)))
    if not len(top):
        raise RuntimeError(f'{key} had no parents, {info}')
    return info,{k:v[top] for k,v in batch.items()}


def evolve(dest,initial,seeds,n,gens,legacy=False):
    check()
    start=[seed(key,initial) for key in 'BC']
    rng=[np.random.default_rng(i) for i in seeds]
    out=dict(seeds=seeds,starting_archives=initial,per_generation_per_family=n,generations=gens,
             description='Proposal screen only. One cumulative index per family starting at zero.',rows=[])
    print('Starting',dest,utc(),flush=True)
    b=c=None
    for step in range(gens):
        bi,b=adapt('B',start[0],b,rng[0],step,n,gens,legacy)
        ci,c=adapt('C',start[1],c,rng[1],step,n,gens,legacy)
        b,c,detail=choose(b,c)
        out['rows'].append(dict(generation=step+1,B=bi,C=ci,**detail))
        save(dest/'iterations.json',out)
        print(step+1,bi['nearby_pass'],ci['nearby_pass'],np.round(detail['pair_residuals'],4),
              round(detail['objective'],4),np.round(np.array(detail['winning_proxy'])[:,2],2),flush=True)
    for key,pop in zip('BC',(b,c)):
        save(dest/(key+'-proposals.json'),[dict(index=int(i),bearings_rad=a.tolist(),speed_request_m_s=h.tolist(),
           proxy=st.tolist()) for i,a,h,st in zip(pop['origin'],pop['angle'],pop['speed'],pop['stats'])])
    print('Finished',utc(),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--run',default='clear')
    p.add_argument('--replay-old-screen',action='store_true',help='Reproduce rejected proposal archive only')
    p.add_argument('--initial',nargs='+',default=['paired','alternate'])
    p.add_argument('--seeds',nargs=2,type=int,default=[4619,3367])
    p.add_argument('--draws',type=int,default=6000)
    p.add_argument('--generations',type=int,default=45)
    options=p.parse_args()
    evolve(S/options.run,options.initial,options.seeds,options.draws,options.generations,options.replay_old_screen)
