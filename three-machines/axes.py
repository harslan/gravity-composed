"""Choose the in-plane bar length direction from predicted arrival uncertainty.

The 2D ellipse uses fixed-time perturbations in a tangent plane. At centered
nominal hits, a rotation around the normal leaves the contact point and impulse
unchanged. Every resulting finite solid must still clear every other flight.
"""
import argparse
from dataclasses import replace
from math import sqrt
import numpy as np
from lock import s, S, L, save, load, check, utc


def orient(m):
    run=s.simulate(m)
    s.inspect_run(m,run)
    I=np.eye(3)
    pos_var=.0001**2/3.
    tilt_var=np.deg2rad(.01)**2/3.
    cov=np.diag([pos_var]*3+[0.]*3)
    bars=[]
    rows=[]
    for i,h in enumerate(run.hits[:-1]):
        b=m.bars[i]
        n=np.array(h.n)
        v=np.array(h.vin)
        u=np.array(h.vout)
        vn=n@v
        proj=np.outer(n,n)
        tangent=I-proj
        # The actual contact time changes with offset along the normal.
        # Relative displacement on the finite playing face.
        relative=I-np.outer(v,n)/vn
        plane=np.array(b.axes[:2])
        C=plane@relative@(cov[:3,:3]+I*pos_var)@relative.T@plane.T
        eigen,axes=np.linalg.eigh(C)
        lengths=np.sqrt(np.maximum(0.,eigen))
        x,y=axes[:,1]
        alpha=(np.arctan2(y,x)+np.pi/2)%np.pi-np.pi/2
        # Retain the original orientation if the extra margin is immaterial.
        std_y=np.sqrt(C[1,1])
        if std_y<.0035 or std_y-lengths[0]<.0008:
            alpha=0.
        alpha=float(alpha)
        bars.append(replace(b,along=s.rotate(b.along,b.normal,alpha),across=s.rotate(b.across,b.normal,alpha)))
        rows.append(dict(bar=i+1,twist_rad=alpha,initial_width_sigma_mm=1000*std_y,
                         final_width_sigma_mm=1000*lengths[0] if alpha!=0 else 1000*std_y,
                         ellipse_mm=(1000*lengths).tolist()))
        M=I-(1+s.E)*proj
        acc=lambda w: -s.G*I[1]-s.DRAG*np.linalg.norm(w)*w
        J=np.outer(M@acc(v)-acc(u),n)/vn
        D=-(1+s.E)*(np.outer(n,v)+vn*I)@tangent
        F=np.block([[M,0*I],[-J,M]])
        noise=np.block([[I-M,0*I],[J,D]])
        cov=F@cov@F.T+noise@np.diag([pos_var]*3+[tilt_var]*3)@noise.T
        # Exact variational transfer for the drag ODE on each observed flight,
        # evaluated by centered derivatives of the same 0.5 ms RK4 map.
        duration=run.hits[i+1].t-h.t
        grads=[]
        delta=1e-5
        for d in I:
            plus=s.fly(s.O,tuple(u+delta*d),duration)
            minus=s.fly(s.O,tuple(u-delta*d),duration)
            grads.append(((np.array(plus)-np.array(minus))/(2*delta)).ravel())
        M=np.eye(6)
        M[:,3:]=np.array(grads).T
        cov=M@cov@M.T
    return replace(m,bars=tuple(bars)),rows


def test(folder,output):
    check()
    cp=load(folder/'checkpoint.json')
    for key in 'BC':
        m=s.parse_machine(load(folder/(key+'.json')))
        result,rows=orient(m)
        measured=s.simulate(result)
        agreement=s.compare_runs(s.simulate(m),measured)
        run,report=s.verify(result)
        sol=s.solution_data(result,run,report)
        s.check_claims(sol,result,run,report)
        save(output/(key+'.json'),sol)
        cp['requests'][key]['twist_rad']=[r['twist_rad'] for r in rows]
        save(output/(key+'-axes.json'),dict(agreement=agreement,axes=rows))
        print(key,'moved',sum(r['twist_rad']!=0 for r in rows),'bars, sigma mm',
              *(max(r[k] for r in rows) for k in ['initial_width_sigma_mm','final_width_sigma_mm']),
              'min SAT',report['min_bar_separating_gap_m'],utc(),flush=True)
    save(output/'checkpoint.json',cp)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--input',default='paired')
    p.add_argument('--output',default='aligned')
    opts=p.parse_args()
    test(S/opts.input,S/opts.output)
