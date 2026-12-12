"""Fast proposal screen. No outputs of this file are accepted as a flight or contact.

Every finalist is rebuilt by design.build, then tested by the parent simulator.
The reduced 2D prediction and first-order mounting model below only rank designs.
"""
import math
import numpy as np
from numba import njit
from design import s, START, DROP, PREF

DURATION=np.array(s.DUR)
G=s.G
K=s.DRAG
E=s.E
Y0=START[0][1]
V0=START[1][1]
# A single correction coordinate with support on several moderate-speed
# chords. Its signs follow the height changes for A under finite differences.
ADJUST=np.array([0.,0.,-.4,.8,-1.,.36,.12,-.3,-.4,.53,-.6,.29,-.1,
                 -.22,.50,-.68,.89,-1.,.5,.24,-.4,-.74,.9,-1.,0.])


@njit
def arc(speed, vertical, duration):
    # Midpoint drag using an analytic ballistic step and Simpson velocity
    # weights. Twelve panels suffice for ranking. Contact is never inferred here.
    n=12
    h=duration/n
    dx=dy=0.
    for _ in range(n):
        a=-K*math.sqrt(speed*speed+vertical*vertical)
        ux=speed+.5*h*a*speed
        uy=vertical+.5*h*(a*vertical-G)
        am=-K*math.sqrt(ux*ux+uy*uy)
        ax=am*ux
        ay=am*uy-G
        dx+=h*(speed+.5*h*ax)
        dy+=h*(vertical+.5*h*ay)
        speed+=h*ax
        vertical+=h*ay
    return dx,dy,speed,vertical


@njit
def predict(cosine,sine,nominal,f,x,vi,normal):
    px,pz,vx,vz=0.,0.,0.,0.
    py,vy=Y0,V0
    for i in range(25):
        x[i,0],x[i,1],x[i,2]=px,py,pz
        vi[i,0],vi[i,1],vi[i,2]=vx,vy,vz
        cx,cy,cz=.5*(1-E)*vx,.5*(1-E)*vy,.5*(1-E)*vz
        rad2=(.5*(1+E))**2*(vx*vx+vy*vy+vz*vz)
        cs,sn=cosine[i],sine[i]
        l=cx*cs+cz*sn
        vmax=l+math.sqrt(max(0.,.97**2*rad2-max(0.,cx*cx+cz*cz-l*l)))
        speed=min(nominal[i]+f*ADJUST[i],vmax)
        if speed<.22:
            return 1000.
        ux,uz=speed*cs,speed*sn
        dy=math.sqrt(max(0.,rad2-(ux-cx)**2-(uz-cz)**2))
        uy=cy+dy if vy<0 else cy-dy
        length=math.sqrt((ux-vx)**2+(uy-vy)**2+(uz-vz)**2)
        if length<1.45:
            return 1000.
        normal[i,0],normal[i,1],normal[i,2]=(ux-vx)/length,(uy-vy)/length,(uz-vz)/length
        dx,dy,vh,vy=arc(speed,uy,DURATION[i])
        px+=dx*cs
        py+=dy
        pz+=dx*sn
        vx,vz=vh*cs,vh*sn
    x[25,0],x[25,1],x[25,2]=px,py,pz
    vi[25,0],vi[25,1],vi[25,2]=vx,vy,vz
    return -py-DROP


@njit
def sensitivity(vi,normals):
    # Fixed-time first variations through a flight and collision. Neglect
    # drag in the Jacobian. Center errors and tangent-plane normal errors
    # are independent. This is a proxy, always followed by perturbed replays.
    posvar=.0001**2/3.
    tiltvar=(.01*math.pi/180.)**2/3.
    cov=np.zeros((6,6))
    for j in range(3):
        cov[j,j]=posvar
    f=np.empty((6,6))
    vnoise=np.empty((6,4))
    tmp=np.empty((6,6))
    max_sigma=max_time=0.
    for i in range(26):
        n=normals[i]
        v=vi[i]
        vn=n[0]*v[0]+n[1]*v[1]+n[2]*v[2]
        tz=posvar
        for a in range(3):
            for b in range(3):
                tz+=n[a]*cov[a,b]*n[b]
        sigma=math.sqrt(tz)/abs(vn)
        max_time=max(sigma,max_time)
        if i==25:
            return 1000*max_sigma,1000*max_time,1000*sigma
        # rms contact point displacement relative to the struck bar.
        d2=0.
        for a in range(3):
            d2+=cov[a,a]+posvar+v[a]**2*sigma**2
            for b in range(3):
                d2-=2.*v[a]*(cov[a,b]+(posvar if a==b else 0.))*n[b]/vn
        max_sigma=max(max_sigma,math.sqrt(max(d2,0.)))
        t=DURATION[i]
        # M=I-(1+e)nn'. Pre to post mapping at the same time instant.
        # dp'=M dp+(1+e)nn' dc
        # dv'=M dv+(Ma-a)dt-(1+e)(n v' + vn I)dn
        # dt=n'(dc-dp)/vn. Then free drift of duration t.
        for a in range(3):
            g=(1+E)*G*n[1]*n[a]/vn
            for b in range(3):
                m=(1. if a==b else 0.)-(1+E)*n[a]*n[b]
                f[a,b]=m-t*g*n[b]
                f[a,b+3]=t*m
                f[a+3,b]=-g*n[b]
                f[a+3,b+3]=m
                h=-(1+E)*(n[a]*(v[b]-vn*n[b])+vn*((1. if a==b else 0.)-n[a]*n[b]))
                vnoise[a,b]=t*h*math.sqrt(tiltvar)
                vnoise[a+3,b]=h*math.sqrt(tiltvar)
            vnoise[a,3]=((1+E)*n[a]+t*g)*math.sqrt(posvar)
            vnoise[a+3,3]=g*math.sqrt(posvar)
        for a in range(6):
            for b in range(6):
                val=0.
                for j in range(6):
                    val+=f[a,j]*cov[j,b]
                tmp[a,b]=val
        for a in range(6):
            for b in range(6):
                val=0.
                for j in range(6):
                    val+=tmp[a,j]*f[b,j]
                for j in range(4):
                    val+=vnoise[a,j]*vnoise[b,j]
                cov[a,b]=val
    return 0.,0.,0.


@njit
def screen(angles,speeds):
    count=len(angles)
    points=np.zeros((count,26,3))
    stats=np.zeros((count,10))
    vi=np.zeros((26,3))
    normal=np.zeros((26,3))
    normal[25,1]=1.
    for j in range(count):
        cosine,sine=np.cos(angles[j]),np.sin(angles[j])
        x=points[j]
        mag=speeds[j]
        f=0.
        gain=2.1
        err=predict(cosine,sine,mag,0.,x,vi,normal)
        for step in range(4):
            if abs(err)<1e-6 or abs(err)>1.2:
                break
            delta=-err/gain
            f+=delta
            prev=err
            err=predict(cosine,sine,mag,f,x,vi,normal)
            gain=(err-prev)/delta
            if gain<.2:
                break
        stats[j,0]=f
        stats[j,1]=err
        if abs(err)>.00002 or abs(f)>.4 or vi[25,1]>-4.2:
            continue
        mind=100.
        diameter=0.
        for i in range(26):
            for k in range(i):
                h2=(x[i,0]-x[k,0])**2+(x[i,2]-x[k,2])**2
                mind=min(mind,h2+(x[i,1]-x[k,1])**2)
                diameter=max(diameter,h2)
        dx=x[:,0].max()-x[:,0].min()
        dz=x[:,2].max()-x[:,2].min()
        stats[j,2:6]=(math.sqrt(mind),math.sqrt(diameter),dx,dz)
        if mind<.22**2 or max(dx,dz)>3.72 or diameter>4.35**2 or diameter<2.25**2 or x[:,1].min()<-9.62:
            continue
        bound=sensitivity(vi,normal)
        stats[j,6:9]=bound
        stats[j,9]=1.
    return points,stats
