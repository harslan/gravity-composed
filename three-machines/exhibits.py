"""Make a compact set of comparative exhibits from audited data and MP4s."""
import argparse
import csv
import subprocess
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from diagrams import Paper, font, FG, GOLD, SILVER, INK, MUTED, GRID
from lock import E, T, load, digest

REVIEW=E/'review'


def table(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def mounting():
    folder=E/'mounting'
    data=table(folder/'sensitivity.csv')
    paired=table(folder/'holdout.csv')
    stats=load(folder/'sensitivity.json')['results']
    names=['Both errors','Position only','Angle only','Both at one fifth','Both at one tenth']
    px=lambda v:360+v*78
    page=Paper(1660,1020)
    page.label(58,64,'How tightly do the attacks line up?',48,FG,'roman')
    page.label(60,125,'Each point is the largest spread across the 25 attacks in one passing trio. Smaller is closer.',24,MUTED)
    page.label(60,178,'MOUNTING LIMITS',17,GOLD,'mono')
    page.label(1365,178,'PASS',17,GOLD,'mono','mm')
    page.label(1528,178,'ALSO ≤ 1 ms',17,GOLD,'mono','mm')
    page.label(60,207,'Per axis',18,MUTED)
    page.label(1365,207,'of 128',18,MUTED,'sans','mm')
    page.label(1528,207,'of 128',18,MUTED,'sans','mm')
    page.line([[60,231],[1600,231]])
    for value in [0,1,2,4,6,8,10,12]:
        color=GOLD if value==1 else GRID
        page.line([[px(value),226],[px(value),842]],color,1.4)
        page.label(px(value),204,str(value)+' ms' if value in (1,12) else str(value),17,color if value==1 else MUTED,'mono','mm')
    for i,case in enumerate(stats):
        if i==0:
            selected=[r for r in paired if r['mm']=='0.1']
        else:
            selected=[r for r in data if r['condition']==case['case']]
        assert len(selected)==case['trials']
        values=np.array(sorted(float(r['max_note_spread_ms']) for r in selected if r['max_note_spread_ms']))
        assert len(values)==case['all_pass'] and int((values<=1.).sum())==case['within_1ms']
        y=291+i*122
        page.label(60,y-12,names[i],23,FG)
        descriptor=[]
        if case['mm']:
            descriptor.append(f"±{case['mm']:g} mm")
        if case['deg']:
            descriptor.append(f"±{case['deg']:g}°")
        page.label(60,y+21,'   '.join(descriptor),18,MUTED,'mono')
        page.label(1365,y,str(case['all_pass']),28,FG,'mono','mm')
        page.label(1528,y,str(case['within_1ms']),28,GOLD,'mono','mm')
        # Deterministic vertical staggering only. All x values are measured.
        for j,value in enumerate(values):
            yp=y+((j*17%37)-18)*1.7
            page.dot([px(value),yp],2.55,GOLD if value<=1. else SILVER)
        med=px(float(np.median(values)))
        page.line([[med,y-42],[med,y+42]],FG,2.5)
        page.line([[60,y+62],[1600,y+62]])
    page.label(60,883,'Vertical white ticks show medians among passing trios. Dots are staggered only vertically.',21,FG)
    page.label(60,924,'Same 128 draws in each row, seed 20261212. The first row is held out. All other rows reuse those draws.',20,MUTED)
    page.label(60,961,'Simulation only. The cup stays fixed. Release and bar centers can shift. Only bars can tilt. No repair.',20,MUTED)
    page.write(folder/'spread.png')


def decoded(fmt,indices,w,h,cols,path):
    source=T/('Three-Machines-One-Song-'+fmt+'.mp4')
    assert digest(source)==load(REVIEW/(fmt+'-delivery.json'))['sha256']
    choose='+'.join(f'eq(n,{i})' for i in indices)
    scale=f'scale={w}:{h}:in_color_matrix=bt709:flags=lanczos+accurate_rnd'
    filters=f"select='{choose}',{scale},tile={cols}x{len(indices)//cols}"
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(source),'-an','-vf',filters,
                    '-frames:v','1',str(path)],check=True)


def comparison():
    # Identical presentation indices in both versions. No grading or overlays.
    decoded('vertical',[562,563,762,763,995,996],375,667,3,REVIEW/'after/pickups.png')
    out=Image.new('RGB',(1630,1168),INK)
    d=ImageDraw.Draw(out)
    d.text((54,35),'From isolated bars to whole routes',font=font(47,'roman'),fill=FG)
    d.text((56,100),'FRAME 180    /    AT REST     ·     FRAME 14    /    OPENING STRIKE',font=font(18,'mono'),fill=MUTED)
    for j,(folder,title) in enumerate([('first-cut','First cut'),('after','Final cut')]):
        x=55+770*j
        d.text((x,154),title,font=font(24),fill=GOLD)
        for i,n in enumerate([180,14]):
            im=Image.open(REVIEW/folder/('wide-'+str(n)+'.png')).convert('RGB')
            out.paste(im.resize((750,422),Image.Resampling.LANCZOS),(x,202+i*440))
    d.text((55,1100),'The overview traces come from simulated flights. They fade before release. The final cut keeps more brass detail at impact.',
          font=font(21), fill=FG)
    out.save(REVIEW/'compare.png')
    # Vertical comparison at actual display width, with equal presentation times.
    out=Image.new('RGB',(1612,845),INK)
    d=ImageDraw.Draw(out)
    d.text((36,22),'Phone review at 375 pixels',font=font(38,'roman'),fill=FG)
    for i,(version,frame) in enumerate([('before',362),('after',362),('before',1349),('after',1349)]):
        x=28+393*i
        label=('First draft' if version=='before' else 'Final cut')+'   /   '+str(frame)
        d.text((x,90),label,font=font(18,'mono'),fill=GOLD)
        im=Image.open(REVIEW/version/('vertical-'+str(frame)+'.png'))
        assert im.width==375
        out.paste(im,(x,132))
    out.save(REVIEW/'phone-375.png')


def catches():
    meta=table(E/'catches.csv')
    # Bracket entry, show the first pad exposure, the roll and the resting shot.
    for fmt,w,h,cols in [('wide',640,360,2),('vertical',375,667,3)]:
        decoded(fmt,[1146,1153,1154,1162,1178,1349],w,h,cols,REVIEW/(fmt+'-landing.png'))
    assert all(r['contained']=='True' for r in meta)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--mounting-only',action='store_true')
    opts=parser.parse_args()
    mounting()
    if not opts.mounting_only:
        comparison()
        catches()

