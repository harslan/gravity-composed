"""Seeded, paired max-min search in horizontal chord space.

Run independently of the renderer. The archive contains proposals, never
measured outcomes. Only finalists.py can promote an independently replayed set.
"""
import argparse
import numpy as np
from design import A, s, S, PREF, check, load, save, utc
from propose import screen, ADJUST
from shapes import centers, distances

BASE=centers(s.simulate(A))
SEEDS=(49201,81233)
N=6500
GEN=20
SLOTS=112
NEW=.25
# Bounds for design requests, never applied during a physical flight.
LOW=np.array([.95,1.6,.39,.42,.44,.28,.32,.73,.4,.41,.37,.27,.29,.62,.37,.36,.37,.36,.26,.29,.68,.36,.34,.35,.38])
HIGH=np.array([1.81,2.68,1.6,1.65,1.58,1.07,1.39,1.76,1.58,1.58,1.65,1.11,1.46,1.69,1.7,1.62,1.66,1.55,1.09,1.34,1.7,1.6,1.7,1.55,.38])


def propose(family,rng,n):
    col=np.arange(25)[None,:]
    hs=PREF[None,:]*rng.uniform(.81,1.33,(n,1))*np.exp(rng.normal(0,.19,(n,25)))
    rad=np.deg2rad
    def sample(lo,hi):
        return rng.uniform(lo,hi,(n,1))
    if family=='B':
        a=sample(156,204)+sample(-9,9)*col
        for k in [6,12,19]:
            # Three switchbacks. Vary where each bend starts and how many
            # chords it takes. The opposite sweep may lie in another plane.
            change=col-k+rng.integers(-1,2,(n,1))
            leng=rng.integers(1,4,(n,1))
            turn=(180+sample(-36,36))*rng.choice([-1,1],size=(n,1))
            a+=turn*np.clip(.5+change/leng,0.,1.)
        a+=rng.normal(0,4,(n,25))
    else:
        direction=rng.choice([-1,1],size=(n,1))
        width=rng.integers(9,15,(n,1))
        finish=width+rng.integers(5,10,(n,1))
        delta=(np.where(col<width,sample(37,75),np.where(col<finish,sample(-7,7),
              sample(24,81)*rng.choice([-1,1],size=(n,1))))+rng.normal(0,6,(n,25)))*direction
        a=sample(-180,180)+np.cumsum(delta,axis=1)
        hs*=np.where((col>=width)&(col<finish),sample(1.,1.37),1.)
    return rad(a),np.clip(hs,LOW,HIGH)


def spawn(family,rng,n,elite,g):
    if not elite:
        return propose(family,rng,n)
    n_new=int(NEW*n)
    a,h=propose(family,rng,n_new)
    count=n-n_new
    indices=rng.integers(0,len(elite['angle']),count)
    ua=elite['angle'][indices]
    uh=elite['speed'][indices]
    z=rng.random((count,1))
    factor=(1.-.67*g)*np.where(z<.2,1.7,np.where(z<.6,.86,.34))
    part=np.arange(25)[None,:]
    block=abs(part-rng.integers(0,25,(count,1)))<rng.integers(1,12,(count,1))
    da=factor*(rng.normal(0,.12,(count,25))+rng.normal(0,.26,(count,1))*block)
    dh=factor*(rng.normal(0,.09,(count,25))+rng.normal(0,.14,(count,1))*block)
    return np.vstack((a,ua+da)),np.vstack((h,np.clip(uh+dh,LOW,HIGH)))


def morphology(key,x,angle):
    if key=='B':
        # A dominant run in each of the four phrases, alternating in X.
        swings=np.diff(x[:,[0,6,12,19,24],0],axis=1)*[-1.,1.,-1.,1.]
        return (swings.min(1)>1.10)&(np.ptp(x[:,:,0],axis=1)>2.56)&(swings.mean(1)>1.86)
    p=x[:,:25,::2]
    a=np.unwrap(angle,axis=1)
    turns=np.diff(a[:,:11],axis=1)
    wound=abs(turns.sum(1))>np.deg2rad(286)
    tight=np.maximum(np.ptp(p[:,:10,0],axis=1),np.ptp(p[:,:10,1],axis=1))<2.07
    crossing=np.linalg.norm(p[:,16:23,None,:]-p[:,None,9:15,:],axis=3).max((1,2))
    return wound & tight & (crossing>2.12)


def screen_family(family,rng,n,elite,g):
    a,h=spawn(family,rng,n,elite,g)
    x,st=screen(a,h)
    h+=st[:,0:1]*ADJUST
    valid=(st[:,9]==1.)
    shaped=valid & morphology(family,x,a)
    # Estimated rms position error (mm), largest temporal sigma (ms),
    # final sigma (ms). A measured 23.13, 2.83 and 2.45 on this proxy.
    sensitivity=np.maximum.reduce([st[:,6]/23.13,st[:,7]/2.83,st[:,8]/2.45])
    sane=shaped & (sensitivity<1.42) & (st[:,2]>.255) & (st[:,3]<4.08) & (x[:,:25,1].min(1)>-9.55)
    info=dict(draws=n,height=int((abs(st[:,1])<=2e-5).sum()),spatial=int(valid.sum()),
              family=int(shaped.sum()),stable=int(sane.sum()))
    if not np.any(sane):
        return info,elite
    take=np.flatnonzero(sane)
    batch=dict(angle=a[take],speed=h[take],points=x[take,:25],stats=st[take,:9],
               sensitivity=sensitivity[take],origin=take+int(round(g*(GEN-1)))*n)
    if elite:
        batch={k:np.concatenate([v,elite[k]]) for k,v in batch.items()}
    d=distances(batch['points'],BASE)
    # Small secondary penalties for sensitivity and footprint. Screen
    # priorities stay independent of camera, title or attack selection.
    stats=batch['stats']
    bulk=np.maximum(0.,stats[:,3]-3.45)+np.maximum(0.,.92-stats[:,5])
    penalty=.027*np.maximum(0,batch['sensitivity']-.65)+.045*bulk
    batch.update(d=d,penalty=penalty)
    best=np.argsort(-d+penalty,kind='stable')[:300]
    return info,{k:v[best] for k,v in batch.items()}


def choose(b,c):
    # True paired objective in predicted center space. No prior assumption
    # that a large distance to A implies a large distance between B and C.
    bc=distances(b['points'][:,None],c['points'][None,:])
    ab=b['d'][:,None]
    ac=c['d'][None,:]
    gap=np.minimum(np.minimum(ab,ac),bc)
    score=gap+.018*(ab+ac+bc)-b['penalty'][:,None]-c['penalty'][None,:]
    ranked=np.argsort(-score.ravel(),kind='stable')
    i,j=np.unravel_index(ranked[0],score.shape)
    def idx(mat):
        return np.argsort(-mat.max(1),kind='stable')[:SLOTS]
    triple=[float(k) for k in (ab[i,0],ac[0,j],bc[i,j])]
    detail=dict(pair_residuals=triple,min_pairwise=min(triple),objective=float(score[i,j]),
                best_raw_in_pool=float(gap.max()),indices=[int(b['origin'][i]),int(c['origin'][j])],
                winning_proxy=[b['stats'][i,6:].tolist(),c['stats'][j,6:].tolist()])
    return {k:v[idx(score)] for k,v in b.items()},{k:v[idx(score.T)] for k,v in c.items()},detail


def generate(dest,seeds,n,gens):
    global GEN
    GEN=gens
    check()
    rng=[np.random.default_rng(seed) for seed in seeds]
    out=dict(seeds=list(seeds),per_generation_per_family=n,generations=gens,
             note='Indices start at zero per family. Surrogate estimates only. See finalist replays for measurements.',
             rows=[])
    b=c=None
    print('Started',utc(),dest,flush=True)
    for step in range(gens):
        g=step/max(1,gens-1)
        bi,b=screen_family('B',rng[0],n,b,g)
        ci,c=screen_family('C',rng[1],n,c,g)
        if b is None or c is None:
            raise RuntimeError(f'No viable parent in first screen {bi} {ci}')
        b,c,pair=choose(b,c)
        row=dict(generation=step+1,B=bi,C=ci,**pair)
        out['rows'].append(row)
        save(dest/'iterations.json',out)
        print(step+1,bi['stable'],ci['stable'],np.round(pair['pair_residuals'],4),round(pair['objective'],4),flush=True)
    # Compact reproducible archive of promising schedules.
    for key,pop in [('B',b),('C',c)]:
        save(dest/(key+'-proposals.json'),[dict(index=int(i),bearings_rad=a.tolist(),speed_request_m_s=h.tolist(),
            proxy=st.tolist()) for i,a,h,st in zip(pop['origin'],pop['angle'],pop['speed'],pop['stats'])])
    print('Finished',utc(),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--run',default='paired')
    p.add_argument('--seeds',nargs=2,type=int,default=SEEDS)
    p.add_argument('--draws',type=int,default=N)
    p.add_argument('--generations',type=int,default=GEN)
    o=p.parse_args()
    generate(S/o.run,o.seeds,o.draws,o.generations)
