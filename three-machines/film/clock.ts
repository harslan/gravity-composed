import { type Vec, O } from '../../src/physics/math'
import { type Hit, type Machine, DT } from '../../src/physics/model'
import { Drop } from '../../src/physics/drop'
import { rk4 } from '../../src/physics/dynamics'
import { inspectRun } from '../../src/physics/audit'

interface Step { t:number, p:Vec, v:Vec }
export interface FlightPoint {t:number,p:Vec}

// Reconstruct from initial conditions and 26 fixed solids on page load.
// Keep each physical substep, including the exact fractional contacts.
// A random access exposure advances an RK4 residual of at most 0.5 ms.
// No event exported with the layout and no camera target drives the marble.
export class Motion {
  private steps:Step[]=[]
  readonly run: Drop
  readonly notes:Hit[]=[]
  readonly pad:Hit
  constructor(m:Machine) {
    let drop:Drop | undefined
    const contact=(h:Hit)=>{
      const sample=this.steps.at(-1)!
      if (sample.t!==h.t) throw Error('Contact state not retained')
      sample.v=h.vout
    }
    drop=new Drop(m,{
      onSample:(t,p)=>this.steps.push({t,p,v:drop?.v ?? O}),
      onStrike:(h)=>{contact(h);this.notes.push(h)},
      onLand:contact
    })
    this.run=drop.finish()
    inspectRun(m,this.run)
    this.pad=this.run.hits.at(-1)!
  }
  state(t:number):Step {
    if(t>=this.pad.t) return {t,...this.run.rollAt(t)}
    if(t<=0) return this.steps[0]
    let l=0,h=this.steps.length
    while(h-l>1){
      const i=(l+h)>>1
      if(this.steps[i].t<=t) l=i
      else h=i
    }
    const from=this.steps[l]
    const residual=t-from.t
    if(residual===0) return from
    if(residual>DT+2e-14) throw Error('Missed a live step')
    const [p,v]=rk4(from.p,from.v,Math.min(residual,DT))
    return {p,v,t}
  }
  trail(t:number,period:number): FlightPoint[] {
    const begin=Math.max(0,t-period)
    const times=[t,begin]
    for (let k=1;k<=78;k++){
      const d=t-k*period/78
      if(d>begin) times.push(d)
    }
    for (const h of this.run.hits) if(h.t>begin&&h.t<t) times.push(h.t)
    return times.sort((a,b)=>a-b).map(x=>this.state(x))
  }
}
