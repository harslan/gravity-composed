"""Common orthographic convention for evidence, camera studies and the film."""
from pathlib import Path
from math import sin,cos,pi,radians
from itertools import combinations
from functools import lru_cache
from dataclasses import dataclass
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from lock import s,L,E,HERE,load,save,check
from clearance import trace
from shapes import centers,compare,align
from verify import csv_out

INK='#080b10'
FG='#eeeae0'
MUTED='#9fa7b3'
GOLD='#e5b974'
GRID='#262c33'
SILVER='#cadaeb'


@lru_cache(None)
def font(px,style='sans'):
    # Pillow looks up filenames in the platform's installed font directories.
    names={'sans':['HelveticaNeue.ttc','DejaVuSans.ttf'],
           'roman':['Georgia.ttf','DejaVuSerif.ttf'],
           'mono':['Menlo.ttc','DejaVuSansMono.ttf']}
    for name in names[style]:
        try:
            return ImageFont.truetype(name,px)
        except OSError:
            pass
    return ImageFont.load_default(size=px)


class Paper:
    def __init__(self,w,h,ss=2,bg=INK):
        self.ss=ss
        self.w=w
        self.h=h
        self.img=Image.new('RGB',(w*ss,h*ss),bg)
        self.ctx=ImageDraw.Draw(self.img)
    def label(self,x,y,text,size=21,fill=FG,kind='sans',anchor='lm'):
        self.ctx.text((self.ss*x,self.ss*y),text,fill=fill,font=font(round(size*self.ss),kind),anchor=anchor)
    def line(self,p,color=GRID,width=1):
        path=np.array(p)*self.ss
        self.ctx.line(path.ravel().tolist(),fill=color,width=max(1,round(width*self.ss)),joint='curve')
    def dot(self,p,r,fill,ring=None,w=1):
        x,y=p
        self.ctx.ellipse(tuple(i*self.ss for i in (x-r,y-r,x+r,y+r)),fill,outline=ring,width=round(self.ss*w))
    def write(self,path):
        self.img.resize((self.w,self.h),Image.Resampling.LANCZOS).save(path)


@dataclass
class Record:
    m:s.Machine
    run:s.Run
    t:np.ndarray
    p:np.ndarray

    def sample(self,times):
        # Interpolation here is only for scout plots. Film exposures integrate
        # the residual RK4 step on the live simulation state.
        return np.column_stack([np.interp(times,self.t,axis) for axis in self.p.T])


def records(folder=L):
    check()
    items=[]
    for k in 'ABC':
        m=s.parse_machine(load((L if k=='A' else folder)/(k+'.json')))
        items.append(Record(m,*trace(m)))
    return items


def basis(yaw,pitch):
    a,b=radians(yaw),radians(pitch)
    return np.array([[cos(a),0.,-sin(a)],[-sin(a)*sin(b),cos(b),-cos(a)*sin(b)],
                     [sin(a)*cos(b),sin(b),cos(a)*cos(b)]])


def metric(rec):
    # For each inter-attack flight, compare displacement vectors at the
    # same physical times after translating the departure of each to zero.
    # Exclude sub-roundoff endpoint differences by using the common overlap.
    rows=[]
    for i in range(24):
        lo=max(r.run.hits[i].t for r in rec)
        hi=min(r.run.hits[i+1].t for r in rec)
        tt=np.linspace(lo,hi,1025)
        d=np.stack([r.sample(tt)-r.run.hits[i].p for r in rec])
        delta=np.stack([d[a]-d[b] for a,b in combinations(range(3),2)])
        rms=np.sqrt(np.trapezoid((delta*delta).sum(2).mean(0),tt)/(hi-lo))
        rows.append(dict(after_note=i+1,before_note=i+2,from_s=lo,to_s=hi,
                         beats=s.TICKS[i]/4,rms_pair_displacement_m=float(rms),
                         **{k+'_'+axis+'_m':float(d[j,-1,a]) for j,k in enumerate('ABC')
                            for a,axis in enumerate('xyz')}))
    return rows


def paths(paper,r,axes,focus,scale,alpha=1.,bar=True):
    ax=axes[:2].T*np.array([1,-1])
    pts=r.p@ax
    center=(pts.max(0)+pts.min(0))/2
    if np.allclose(axes[1],s.Y):
        center[1]=4.8
    def proj(p):
        return (p@ax-center)*scale+focus
    stride=7 if scale>70 else 13
    sample=np.unique(np.r_[np.arange(0,len(pts),stride),np.searchsorted(r.t,[h.t for h in r.run.hits])])
    paper.line(proj(r.p[sample]),'#2a3641',max(2.,scale*.026))
    paper.line(proj(r.p[sample]),'#a4bacb',max(.9,scale*.011))
    for h in r.run.hits[:-1]:
        b=r.m.bars[h.bar-1]
        q=np.array(b.center)
        if bar:
            a=np.array(b.along)*b.length*.5
            paper.line(proj(np.stack([q-a,q+a])),GOLD,max(1.6,.033*scale))
        paper.dot(proj(np.array(h.p)),max(1.7,.031*scale),'#fff5e2',INK,.5)
    start=proj(np.array(r.m.release))
    end=proj(np.array(r.m.cup.floor))
    paper.dot(start,max(2.4,.048*scale),FG)
    if abs(axes[1,1])<.1:
        paper.dot(end,.138*scale,None,GOLD,2)
    else:
        paper.line([end+[-.132*scale,-.056*scale],end+[-.132*scale,.02*scale],end+[.132*scale,.02*scale],end+[.132*scale,-.056*scale]],GOLD,2)


def orthographic(rec,out):
    page=Paper(1650,1910)
    page.label(67,79,'Three machines. One song.',55,FG,'roman')
    page.label(1580,75,'SHARED SCALE    /    1 m',18,MUTED,'mono','rm')
    page.line([[1473,111],[1580,111]],GOLD,2.5)
    for x in [1473,1580]:
        page.line([[x,106],[x,116]],GOLD,2.5)
    page.label(69,145,'Measured centerlines in two orthographic views. All panels use 107 pixels per metre.',24,MUTED)
    page.line([[66,190],[1584,190]])
    for i,(r,name) in enumerate(zip(rec,['Original','Switchbacks','Coil and crossing'])):
        x=302+i*523
        page.label(x,238,'ABC'[i]+'    /    '+name,27,GOLD,'sans','mm')
        paths(page,r,basis(0.,0.),[x,829],107.)
        paths(page,r,basis(0.,90.),[x,1630],107.)
        if i<2:
            page.line([[x+261,226],[x+261,1377]])
            page.line([[x+261,1458],[x+261,1839]])
    page.label(67,288,'FRONT    +X RIGHT    +Y UP',16,MUTED,'mono')
    page.line([[66,1401],[1584,1401]])
    page.label(67,1430,'TOP    +X RIGHT    −Z UP',16,MUTED,'mono')
    page.line([[66,1842],[1584,1842]])
    page.label(67,1875,'White dots mark impacts. Gold marks show bar length axes and cups. Views are translated to fit each panel.',20,MUTED)
    page.write(out)


def contact_sheet(rec,out,pitch=24):
    page=Paper(1788,1252)
    page.label(52,57,'One camera direction for all three',39,FG,'roman')
    page.label(1737,57,f'ELEVATION  {pitch}°    /    ORTHOGRAPHIC',17,MUTED,'mono','rm')
    page.line([[52,101],[1737,101]])
    for i,yaw in enumerate([-60,-30,0,30,60,90,135,180]):
        cx=223.5+447*(i%4)
        cy=394+558*(i//4)
        if i%4:
            page.line([[cx-223.5,125],[cx-223.5,1219]])
        page.label(cx,cy-245,('+' if yaw>0 else '')+str(yaw)+'°',23,GOLD,'mono','mm')
        for j,r in enumerate(rec):
            mid=cx+(j-1)*145
            paths(page,r,basis(yaw,pitch),[mid,cy],35.6)
            page.label(mid,cy+211,'ABC'[j],16,MUTED,'mono','mm')
    page.line([[52,666],[1737,666]])
    page.write(out)


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('--folder',type=Path,default=L)
    cli.add_argument('--output',type=Path,default=E)
    o=cli.parse_args()
    rec=records(o.folder)
    o.output.mkdir(exist_ok=True,parents=True)
    turns=metric(rec)
    csv_out(o.output/'intervals.csv',turns)
    print('Most different', sorted(turns,key=lambda d:-d['rms_pair_displacement_m'])[:2])
    orthographic(rec,o.output/'front-top.png')
    contact_sheet(rec,o.output/'camera-sheet.png')
