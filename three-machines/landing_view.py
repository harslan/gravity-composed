"""Reproduce the landing shot adjustment using a sight-line survey."""
from camera_plan import records,basis,ease,check_view,tilt,TAKE,N,FPS,np,save,E


def study():
    rs=records()
    t=np.arange(N-TAKE)/FPS
    t=t[t>13.16]
    o=check_view(rs,t,40,tilt(t,True))
    original=[dict(machine='ABC'[k],t_s=float(t[i]),obstruction=int(a[i,0]))
              for k,a in enumerate(o) for i in np.flatnonzero(a[:,0])]
    candidates=[]
    for a in range(0,91,10):
        for start in [13.15,13.25,13.4,13.5,13.61]:
            for end in [13.9,14.05,14.18,14.35,14.5]:
                w=ease((t-start)/(end-start))
                b=tilt(np.minimum(t,13.16),True)*(1.-w)+w*50.
                u=40.+(a-40.)*w
                rays=check_view(rs,t,u,b)
                score=(rays>0).sum()+np.max((rays>0).sum(2))*12+abs(a-40)+5/(end-start)
                candidates.append(dict(score=float(score),final_yaw=a,start=start,end=end,
                                       blocked_probes=int(np.sum(rays>0))))
    ranked=sorted(candidates,key=lambda r:r['score'])
    save(E/'cup-sightlines.json',dict(first=original,views_tested=len(ranked),top_five=ranked[:5]))
    print(original,ranked[0])


if __name__=='__main__':
    study()
