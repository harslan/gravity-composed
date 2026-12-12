"""A separate screen-space audit from the solved solids and camera settings.

Dense sight lines here use linear interpolation of the sub-0.5-ms scout trace.
The renderer takes fractional RK4 steps. Discrete visibility checks complement
the decoded pixel tests. They do not enter the dynamical verification.
"""
import numpy as np
from lens_path import ring, slabs, rays
from camera_plan import F, FOV, FIRST, FPS, basis, E, save, load, records


def axes(az,tilt):
    a,b=np.radians(az),np.radians(tilt)
    ca,sa,cb,sb=np.cos(a),np.sin(a),np.cos(b),np.sin(b)
    frame=np.array([[ca,np.zeros_like(sa),-sa],[-sa*sb,cb,-ca*sb],[sa*cb,sb,ca*cb]])
    return np.ascontiguousarray(np.moveaxis(frame,-1,0))


def cup_rays(pos,dirs,cup):
    # Check intersections with the silhouette of the entire cylinder, including
    # the wall. Rays from inside must pass through the open top within its rim.
    origin=pos-np.asarray(cup.floor)
    d=dirs[:,2]
    up=d[:,1]
    horiz=d[:,::2]
    u=origin[:,::2]
    a=np.sum(horiz*horiz,1)
    b=np.sum(u*horiz,1)
    c=np.sum(u*u,1)-cup.outer**2
    disc=b*b-a*c
    root=np.sqrt(np.maximum(0,disc))
    near=(-b-root)/a
    far=(-b+root)/a
    vf=np.where(abs(up)>1e-12,up,1.e-12)
    top=(cup.depth-origin[:,1])/vf
    bottom=(-cup.base-origin[:,1])/vf
    exit_radius=np.linalg.norm(u+top[:,None]*horiz,axis=1)
    inside=(origin[:,1]<=cup.depth)&(origin[:,1]>=0.)&(np.linalg.norm(u,axis=1)<cup.radius)
    through=(up>0)&(exit_radius<cup.radius)&inside
    intersects=(disc>0)&(np.maximum(np.maximum(near,0.),np.minimum(top,bottom))<np.minimum(far,np.maximum(top,bottom)))
    return int(np.sum(intersects&~through))


def audit(data,model,section):
    details={}
    start=FIRST if section=='teaser' else 0
    nodes=np.arange(len(data))
    for rate in (1,40):
        ix=np.arange((len(data)-1)*rate+1)/rate
        t=(start+ix)/FPS
        az,tilt=[np.interp(ix,nodes,[row[k] for row in data]) for k in ('az','tilt')]
        dirs=axes(az,tilt)
        tests=[]
        probes=ring(.01465,24) if rate==1 else ring(.012,8)
        for name,r in zip('ABC',model):
            p=r.sample(t)
            hits=rays(p,slabs(r),dirs,probes)>0
            center=int(hits[:,0].sum())
            cup=cup_rays(p,dirs,r.m.cup)
            margin=int((rays(p,slabs(r)+np.array([[0.]*3]*4+[[.0015]*3]),dirs,probes[:1])>0).sum())
            tests.append(dict(name=name,positions=len(t),blocked_center_rays=center,
                              centers_within_inflated_boxes=margin,blocked_cup_rays=cup,
                              blocked_peripheral_rays=int(hits[:,1:].sum()),
                              worst_in_one_image=int(hits[:,1:].sum(1).max())))
        details[str(rate*FPS)+'Hz']=tests
    return details


def verify():
    plans=load(F/'cameras.json')
    rs=records()
    report={}
    for section in ['teaser','take']:
        reference=plans['wide'][section]
        for fmt in FOV:
            for a,b in zip(reference,plans[fmt][section],strict=True):
                assert a['az']==b['az'] and a['tilt']==b['tilt']
        data=audit(reference,rs,section)
        report[section]=data
        print(section,data,flush=True)
    save(E/'projected-sightlines.json',dict(
        convention='Camera angles are shared between all machines and formats. '
        'At 60 fps use a center ray and 24 at radius 14.65 mm. '
        'At 2400 Hz use a center ray and eight at 12 mm with linear interpolation '
        'of adjacent angles. Cup test concerns center rays. The padded-ray study '
        'enlarges each half extent of every bar by 1.5 mm for a separate margin check.',
        study=report))
    for section in report.values():
        for group in section.values():
            for item in group:
                assert item['blocked_center_rays']==item['blocked_cup_rays']==0
        for item in section['60Hz']:
            assert item['blocked_peripheral_rays']==0


if __name__=='__main__':
    verify()
