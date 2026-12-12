"""A single clock, cameras only. No marble state is ever saved for rendering."""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from lock import s,E,HERE,L,save,load
from diagrams import basis,records
from sightlines import check_view

F=HERE/'film'
EDIT=load(F/'edit.json')
AZ=load(F/'optics.json')['az']
FPS=EDIT['fps']
TAKE=EDIT['releaseFrame']
FIRST=EDIT['teaserInFrame']
CUT=EDIT['cutFrame']
N=EDIT['frames']
FOV={'wide':(640,1080),'vertical':(1080,640)}


def ease(x):
    x=np.clip(x,0.,1.)
    return x*x*x*(10.-15.*x+6.*x*x)


def smooth(p,seconds,axis=1):
    return gaussian_filter1d(p,FPS*seconds,axis=axis,mode='nearest')


def tilt(t,original=False):
    opt=load(F/'optics.json')
    b=np.interp(t,np.arange(len(opt['pitch']))/FPS,opt['pitch'])
    p=ease((t-13.16)/1.33) if original else ease((t-13.15)/.75)
    if not original:
        b=np.interp(np.minimum(t,13.15),np.arange(len(opt["pitch"]))/FPS,opt["pitch"])
    return b*(1-p)+50.*p


def envelope(required,base,pad=.45):
    # Smallest smooth upper envelope under a camera zoom speed limit.
    a=np.log(np.maximum(required,base))
    duration=np.arange(len(a))/FPS
    b=np.max(a[None,:]-.98*np.abs(duration[None,:]-duration[:,None]),axis=1)
    for _ in range(3):
        b=smooth(b,pad/2,axis=0)
        b+=np.maximum(0.,a-b)
    c=smooth(b,.112,axis=0)
    return np.exp(c+np.maximum(0.,np.max(a-c)))


def shot(rs,fmt,teaser=False):
    width,height=FOV[fmt]
    ratio=width/height
    wide=fmt=='wide'
    t=np.arange(FIRST,FIRST+CUT)/FPS if teaser else np.arange(N-TAKE)/FPS
    optics=load(F/'optics.json')
    heading=np.asarray(optics.get('yaw',np.full(len(optics['pitch']),AZ)))
    az=np.interp(t,np.arange(len(heading))/FPS,heading)
    b=np.interp(t,np.arange(len(optics['pitch']))/FPS,optics['pitch'])
    if not teaser:
        directions=load(F/'landing.json')
        landing=directions['landing']
        end=directions['end']
        land=ease((t-landing['start'])/(landing['end']-landing['start']))
        finish=ease((t-14.319)/1.12)
        az=az*(1.-land)+land*landing['yaw']+(end['yaw']-landing['yaw'])*finish
        b=b*(1.-land)+land*landing['tilt']+(end['tilt']-landing['tilt'])*finish
    if teaser:
        from introduction import path
        az,b=path(t,optics,load(F/'opening.json'))
    # The teaser is a closer view of the same seconds. Focus begins midair.
    axes=np.stack([basis(a,p) for a,p in zip(az,b)])
    ball=np.stack([r.sample(t) for r in rs])
    if teaser:
        pad=70
        free=np.stack([r.sample((np.arange(-pad,len(t)+pad)+FIRST)/FPS) for r in rs])
        focus=smooth(free,.52)[:,pad:-pad]
        # Start above the low bar. The frame should show the approach and
        # enough room to read the reversal before the two pickup notes.
        focus+=((axes[:,0,:][None,:,:]*np.einsum("kti,ti->kt",ball-focus,axes[:,0])[:,:,None])
                *.18)
        focus[:,:,1]=smooth(free.mean(0)[:,1],.156 if wide else .110,axis=0)[None,pad:-pad]
        focus[:,:,1]-=(.32 if wide else .23)*(1.-ease((t-t[0])/.26))
    else:
        # Foresee the rapid drop from the mean of all three depths. Y is
        # shared. Slow lateral translations follow the distinct footprints.
        focus=smooth(ball,.695 if wide else .865)
        focus[:,:,1]=smooth(ball.mean(0)[:,1],.211 if wide else .115,axis=0)
        # End on true, separate cup coordinates, bringing the camera above
        # the rim for the real, friction-limited roll. No ball repositioning.
        target=np.array([r.m.cup.floor for r in rs])[:,None,:].copy()
        target[:,:,1]+=.022
        close=ease((t-13.77)/.86)[None,:,None]
        focus=focus*(1.-close)+target*close
    delta=ball-focus
    project=lambda p:np.einsum('kti,tci->ktc',p,axes)
    p=project(delta)
    # Keep a common vertical move. Reduce spare headroom symmetrically
    # when perspective puts one instrument higher than the other two.
    if not wide:
        balance=(p[:,:,1].max(0)+p[:,:,1].min(0))*.5
        move=smooth(balance,.13,axis=0)
        focus+=axes[:,1,:][None,:,:]*move[None,:,None]
        p=project(ball-focus)
    if teaser:
        # Compose from the actual seventh playing face. Start centered
        # between each incoming sphere and the first visible attack.
        hit=np.stack([r.run.hits[6].p for r in rs])[:,None,:]
        y7=np.einsum('kti,ti->kt',ball-hit,axes[:,1])
        center=.285+.02*wide
        correction=center+(p[:,:,1]-y7)
        w=1.-ease((t-3.60)/.235)
        focus+=axes[:,1,:][None,:,:]*(correction*w)[:,:,None]
        right_dist=np.einsum('kti,ti->kt',hit-focus,axes[:,0])
        focus+=axes[:,0,:][None,:,:]*(right_dist*w)[:,:,None]
        p=project(ball-focus)
    ramp=np.zeros_like(t) if teaser else ease((t-13.97)/1.34)
    # Bound the projected sphere plus a length-axis margin for the impact.
    nx=(abs(p[:,:,0]).max(0)+.125)*2.0/ratio/.89
    ny=(abs(p[:,:,1]).max(0)+.083)*2.0/.866
    minimum=(1.945 if wide else 1.13) if not teaser else (1.64 if wide else 1.05)
    if not teaser:
        minimum=minimum*(1.-.14*ease((1.1-t)/1.1))
    span=envelope(np.maximum(nx,ny),minimum)
    span=span*(1-ramp)+(.87 if wide else .555)*ramp
    upshift=(.088 if wide else .014)*span*ramp
    focus+=axes[:,1,:][None,:,:]*upshift[None,:,None]
    if not wide:
        # Bring the three bowls nearer each other only after the last
        # roll has stopped, leaving a distinct title and credit area.
        spread=ease((t-14.32)/1.16)
        for k,offset in enumerate([.195,.025,-.114]):
            focus[k]+=axes[:,1,:]*(span*offset*spread)[:,None]
    actual=project(ball-focus)
    xy=actual[:,:,:2]*np.array([1/ratio,1])[None,None,:]/span[None,:,None]
    gap=np.min(.5-abs(xy),axis=(0,1))
    assert np.min(gap)>.028,(fmt,gap)
    occluded=check_view(rs,t,az,b)
    assert not np.any(occluded[:,:,0])
    frames=[dict(az=float(a),tilt=float(el),span=float(w),focus=focus[:,j,:].tolist()) for j,(a,el,w) in enumerate(zip(az,b,span))]
    proof=dict(min_margin_fraction=gap.tolist(),min_diameter_pixels=float(2*s.R*height/span.max()),
               median_diameter_pixels=float(2*s.R*height/np.median(span)),min_height_m=float(span.min()),
               max_height_m=float(span.max()),hidden_centers=int(np.sum(occluded[:,:,0]>0)),
               largest_blocked_count_of_9=int((occluded>0).sum(2).max()))
    return frames,proof


def plan():
    rs=records()
    out={}
    evidence={}
    for fmt in FOV:
        out[fmt],evidence[fmt]={},{}
        for tag in ('teaser','take'):
            path,metrics=shot(rs,fmt,tag=='teaser')
            out[fmt][tag]=path
            evidence[fmt][tag]=metrics
            print(fmt,tag,metrics,flush=True)
    save(F/'cameras.json',out)
    save(E/'camera-metrics.json',evidence)


if __name__=='__main__':
    plan()
