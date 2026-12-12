"""Refine one common elevation curve. Compare disk tests between exposures."""
import argparse
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from sightlines import (records, basis, slabs, disks, blocked, rays, D, E, save, load, FPS, find_path)
from lock import s

FRAMES = np.arange(790)/FPS


def ring(rad, n):
    return np.array([[0,0]] + [[rad*np.cos(a),rad*np.sin(a)] for a in np.arange(n)*(2*np.pi/n)])


def stats(rs, az, pitch, step=1, probe=None):
    if probe is None:
        probe=disks()
    t=np.arange((len(pitch)-1)*step+1)/(FPS*step)
    p=np.interp(t,FRAMES,pitch)
    dirs=np.array([basis(az,q) for q in p])
    tests=np.stack([rays(r.sample(t),slabs(r),dirs,probe) for r in rs])
    c=(tests>0).sum(2)
    return dict(total=int(c.sum()), affected=int((c>0).sum()), worst=int(c.max()),
                centers=int((tests[:,:,0]>0).sum()))


def curve_cost(p):
    return float((np.sum((p-20)**2)/len(p))**.5+.13*(np.mean((np.diff(p)*FPS)**2))**.5
                 +.027*np.max(abs(np.diff(p)))*FPS+.03*np.max(abs(np.diff(p,2)))*FPS)


def search(rs,base):
    az=base['az']
    target=np.array(base['pitch'])
    mids=np.arange(len(FRAMES)*3)/(FPS*3)
    els=np.arange(-16,33,.75)
    dirs=np.array([basis(az,el) for el in els])
    cost=np.zeros((len(els),len(mids)))
    for r in rs:
        q=blocked(r.sample(mids),slabs(r),dirs,ring(.012,12))
        cost+=100*(q[:,:,0]>0)+(q>0).sum(2)
    print('Lens search, original film', stats(rs,az,target), stats(rs,az,target,3),flush=True)
    shortlist=[]
    for smoothing in [1,3,5,7]:
        table=maximum_filter1d(cost,smoothing,axis=0).reshape(len(els),-1,3).max(-1)
        for weight in [1,4,12,50]:
            for want in [np.full(len(target),20.),np.full(len(target),17.),target]:
                preference=want.copy()
                preference[-19:]=target[-19:]
                p=find_path(FRAMES,els,table*weight,preference)
                speed=float(np.max(abs(np.diff(p)))*FPS)
                clear=stats(rs,az,p)
                rate=stats(rs,az,p,3)
                edge=stats(rs,az,p,1,ring(.01465,12))
                loss=curve_cost(p)+1000*(clear['centers']+rate['centers'])+5*clear['total']+.4*rate['total']+.08*edge['total']
                row=dict(cost=loss,speed=speed,az=az,mean=float(p.mean()),min=float(p.min()),
                      smoothing=smoothing,weight=weight,prefer=float(want[0]),frame_probes=clear,
                      between=rate,edge_probes=edge,pitch=p.tolist())
                shortlist.append(row)
    ranked=sorted(shortlist,key=lambda item:item['cost'])
    return ranked


def run(promote=False):
    rs=records()
    base=load(E/'review/first-cut/optics.json')
    ranked=search(rs,base)
    best=ranked[0]
    def outline(r):
        return {k:v for k,v in r.items() if k!='pitch'}
    for r in ranked[:3]:
        print(outline(r), flush=True)
    records_by_version={}
    for version,opt in [('first',base),('revised',best)]:
        records_by_version[version]=dict(frame=stats(rs,opt['az'],opt['pitch']),
          six_hundred_Hz=stats(rs,opt['az'],opt['pitch'],10),
          edge=stats(rs,opt['az'],opt['pitch'],1,ring(.01465,24)))
    save(E/'lens-study.json',dict(measured=records_by_version,attempts=list(map(outline,ranked)),winner=best))
    print(records_by_version,flush=True)
    if promote:
        assert not best['frame_probes']['centers'] and not best['between']['centers']
        save(D/'optics.json',best)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--promote',action='store_true')
    run(p.parse_args().promote)
