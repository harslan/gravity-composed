"""End the common camera move with the complete cup inside each panel."""
import numpy as np
from itertools import product
from camera_plan import (F, E, load, save, ease, basis, records, FOV, FPS)
from lens_path import rays,slabs,ring,disks


def screen_clearance(rs,az,tilt):
    view=basis(az,tilt)[:2]
    score=[]
    for fmt in FOV:
        wide=fmt=='wide'
        h=.87 if wide else .555
        a=FOV[fmt][0]/FOV[fmt][1]
        gaps=[]
        for m,r in enumerate(rs):
            center=np.array(r.m.cup.floor)
            center[1]+=.022
            center+=view[1]*h*(.088 if wide else .014+[.195,.025,-.114][m])
            for b in r.m.bars:
                x,y=np.abs(view@(np.array(b.center)-center))
                dx,dy=abs(view@np.array(b.axes).T)@np.array(b.half)
                gaps.append(max(x-dx-a*h/2,y-dy-h/2))
        score.append(float(min(gaps)))
    return score


def clearance(rs,t,yaw,tilt,probe):
    basis_set=np.array([basis(y,a) for y,a in zip(yaw,tilt)])
    test=np.array([rays(r.sample(t),slabs(r),basis_set,probe) for r in rs])
    return [int(np.sum(test[:,:,0]>0)),int(np.sum(test>0))]


def transition(t,item,opt):
    end=opt['yaw'][-1]
    base=opt['pitch'][-1]
    p=ease((t-item['start'])/(item['end']-item['start']))
    return end+p*(item['yaw']-end),base+p*(item['tilt']-base)


def survey():
    rs=records()
    opt=load(F/'optics.json')
    t=np.arange(round(13.15*FPS),round(14.5*FPS))/FPS
    cases=[]
    finals=[]
    for az,el in product(range(-78,23,2),[46,50,54,58]):
        gap=screen_clearance(rs,az,el)
        end=abs(az-opt['yaw'][-1])+abs(el-50)
        finals.append(dict(cost=end+max(0.,.035-min(gap))*2000,yaw=az,tilt=el,edge=gap))
        for a,b in [(13.15,13.89),(13.19,13.99),(13.23,14.05),(13.31,14.15),(13.38,14.08)]:
            case=dict(start=a,end=b,yaw=az,tilt=el,edge=gap)
            y,p=transition(t,case,opt)
            first=clearance(rs,t,y,p,ring(.01465,16))
            cost=first[0]*1.e5+first[1]*1.e3+end+max(0.,.015-min(gap))*85+abs(b-13.97)*24.
            cases.append(dict(cost=cost,frame_probes=first,**case))
    finals.sort(key=lambda c:c['cost'])
    cases.sort(key=lambda c:c['cost'])
    fine=[]
    for case in cases[:36]:
        t=np.arange(round(13.15*2400),round(14.55*2400))/2400.
        y,p=transition(t,case,opt)
        test=clearance(rs,t,y,p,disks())
        fine.append(dict(**case,dense_probes=test))
    selected=min(fine,key=lambda c:c['cost']+1.e6*c['dense_probes'][0]+1.e3*c['dense_probes'][1])
    end=min(finals,key=lambda c:c['cost']+abs(c['yaw']-selected['yaw'])*.86+abs(c['tilt']-selected['tilt'])*2.)
    out=dict(start_yaw=opt['yaw'][-1],count=len(cases),landing=selected,portrait_and_wide_end=end,
             comparisons=fine,top_ends=finals[:8])
    save(E/'landing-study.json',out)
    print(selected,end,flush=True)
    if any(selected['dense_probes']) or min(end['edge'])<0:
        raise ValueError('Recheck landing orientation')
    save(F/'landing.json',dict(landing=selected,end=end))


if __name__=='__main__':
    survey()
