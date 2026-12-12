import * as T from 'three'
import { Foundry, glow } from '../../src/gallery/studio'
import { type Machine, geometry, incident } from '../../src/physics/model'
import { Drawing } from './drawing'
import { Motion } from './clock'
import { Trace, polish } from './finish'
import a from '../layouts/A.json'
import b from '../layouts/B.json'
import c from '../layouts/C.json'
import edit from './edit.json'
import plans from './cameras.json'

type Format='wide'|'vertical'
interface Plan {az:number,tilt:number,span:number,focus:number[][]}
type Projection = {u:number,v:number,d:number}
const {cutFrame:cut,releaseFrame:release,fps,teaserInFrame,frames}=edit
const v3=(p:readonly number[])=>new T.Vector3(p[0],p[1],p[2])
const lerp=(x:number,y:number,f:number)=>x+(y-x)*f
function ease(x:number){
  const t=Math.min(1,Math.max(0,x))
  return t*t*t*(10-15*t+6*t*t)
}
function ramp(i:number,t:number,length:number) {return ease((i-t)/length)}
const shutter=(n:number)=>n<cut?(teaserInFrame+n)/fps:Math.max(0,(n-release)/fps)

function directions(az:number,pitch:number){
  const a=az*Math.PI/180,b=pitch*Math.PI/180
  const right=new T.Vector3(Math.cos(a),0,-Math.sin(a))
  const eye=new T.Vector3(Math.sin(a)*Math.cos(b),Math.sin(b),Math.cos(a)*Math.cos(b))
  const up=new T.Vector3().crossVectors(eye,right)
  return {right,eye,up}
}

// A large matte cyclorama. The three pools are continuous studio light
// gradients. The brass and cup have their own material grain.
function field(){
  const mat=new T.ShaderMaterial({
    uniforms:{aspect:{value:1},warm:{value:0},overview:{value:0}},
    depthTest:false,depthWrite:false,toneMapped:false,
    vertexShader:`varying vec2 q; void main(){q=uv;gl_Position=vec4(position.xy,1.,1.);}`,
    fragmentShader:`
      varying vec2 q;
      uniform float aspect,warm,overview;
      float blob(vec2 v){return exp(-dot(v,v));}
      void main(){
        vec2 p=(q-.5);
        float key=blob((p-vec2(.105,.23))*vec2(2.25,1.68));
        float fall=blob((p+vec2(.18,.13))*vec2(3.2,1.7));
        float beam=blob(vec2((p.x-.32*p.y+.095)*4.,(p.y-.28)*1.4));
        float bronze=blob((p+vec2(-.09,.10))*vec2(2.27,2.8));
        float vignette=1.-.34*smoothstep(.22,.69,length(p));
        vec3 rgb=vec3(7.,9.,13.)+vec3(10.,11.,13.)*key+vec3(4.,4.1,4.3)*fall;
        rgb+=vec3(6.7,5.7,4.8)*beam*(1.-.5*overview)+warm*bronze*vec3(13.,7.,1.5);
        rgb*=vignette;
        gl_FragColor=vec4(rgb/255.,1.);
      }`
  })
  const mesh=new T.Mesh(new T.PlaneGeometry(2,2),mat)
  mesh.frustumCulled=false
  mesh.renderOrder=-200
  return mesh
}

class Instrument {
  readonly scene=new T.Scene()
  readonly camera=new T.OrthographicCamera()
  readonly motion:Motion
  private plates:ReturnType<Foundry['bar']>[]
  private aura:ReturnType<typeof glow>
  private silver:ReturnType<typeof glow>
  private halo:ReturnType<typeof glow>
  private streak:ReturnType<typeof glow>
  private drawing:Drawing
  private trail:Trace
  private ball:ReturnType<Foundry['ball']>
  private wall=field()
  private cup:T.Group
  private shadow:T.Mesh<T.PlaneGeometry,T.MeshBasicMaterial>
  private flashes:ReturnType<typeof glow>[]
  private card:T.Mesh<T.PlaneGeometry,T.MeshBasicMaterial>
  constructor(readonly m:Machine, readonly foundry:Foundry){
    this.motion=new Motion(m)
    this.drawing=new Drawing(this.motion)
    this.scene.add(this.drawing.line)
    this.scene.add(this.wall)
    this.plates=m.bars.map(b=>{
      const mesh=foundry.bar(b)
      mesh.position.copy(v3(b.center))
      mesh.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(v3(b.along),v3(b.across),v3(b.normal)))
      mesh.material.uniforms.fog.value=0
      this.scene.add(mesh)
      return mesh
    })
    this.cup=foundry.cup(m.cup)
    polish(this.cup)
    this.cup.position.copy(v3(m.cup.floor))
    this.ball=foundry.ball()
    // Small bright reflection card for legibility. The actual sphere,
    // silhouette and depth buffer use the physical 15 mm radius throughout.
    this.ball.material.fragmentShader=this.ball.material.fragmentShader.replace(
      'color+=vec3(.027,.031,.036)',
      'color+=vec3(.024,.033,.044)+vec3(.46,.58,.74)*pow(max(0.,dot(n,normalize(eye+vec3(-.14,.62,0.)))),8.)'
    )
    this.aura=glow(foundry.soft,0xb3ceff)
    this.silver=glow(foundry.glint,0xf6fbff)
    this.halo=glow(foundry.soft,0xffa351)
    this.streak=glow(foundry.glint,0xffdd95)
    this.flashes=this.plates.map(()=>glow(foundry.glint,0xffbd62))
    this.trail=new Trace(this.scene)
    this.shadow=new T.Mesh(new T.PlaneGeometry(1,1),new T.MeshBasicMaterial({map:foundry.soft,color:0x160c06,
      transparent:true,depthWrite:false,toneMapped:false}))
    this.card=this.shadow.clone()
    this.card.material=this.shadow.material.clone()
    this.card.rotation.x=-Math.PI/2
    this.scene.add(this.cup,this.shadow,this.card,this.ball,this.silver,this.aura,this.streak,this.halo,...this.flashes)
  }

  // Only light changes on a plate. Every physical pose is immutable.
  expose(n:number,i:number,plan:Plan,w:number,h:number,study=false):Projection {
    const t=shutter(n), overview=n>=cut&&n<release
    const {eye,up}=directions(plan.az,plan.tilt)
    const camera=this.camera
    const a=w/h
    const height=plan.span
    const narrow=a<.35
    const opacity=overview?ramp(n,123,39)*(1-ramp(n,narrow?243:218,narrow?35:40)):0
    this.drawing.show(study?.8:opacity,height,narrow)
    const focus=v3(plan.focus[i])
    camera.left=-.5*a*height
    camera.right=.5*a*height
    camera.top=.5*height
    camera.bottom=-.5*height
    camera.position.copy(focus).addScaledVector(eye,48.)
    camera.up.copy(up)
    camera.lookAt(focus)
    camera.near=1
    camera.far=80
    camera.updateProjectionMatrix()
    camera.updateMatrixWorld(true)
    const state=this.motion.state(t)
    this.ball.position.copy(v3(state.p))
    this.foundry.reflect(this.ball,this.plates,this.m.cup)
    const timeSinceLanding=t-this.motion.pad.t
    const zoomToGold=ease((t-13.74)/.86)
    this.wall.material.uniforms.warm.value=zoomToGold
    this.wall.material.uniforms.aspect.value=a
    this.wall.material.uniforms.overview.value=overview?1:0
    this.trail.expose(this.motion.trail(t,.32),eye,t,Math.min(.76,height*.39))
    const density=height/(a>1?640:1080)
    const readable=Math.max(1.,Math.min(4.0,density*470.))
    this.aura.position.copy(this.ball.position)
    this.aura.scale.setScalar(.142*readable)
    this.aura.material.opacity=.157*(1.-zoomToGold)*(.34+.66*ease((height-.25)/.86))
    this.silver.position.copy(this.ball.position).addScaledVector(eye,.0158)
    this.silver.scale.setScalar(.079*readable)
    this.silver.material.opacity=lerp(.018,.27,ease((density-.00075)/.002))
    if(height>4) this.silver.material.opacity=.78
    if(study){
      this.silver.scale.setScalar(narrow?.52:.38)
      this.silver.material.opacity=1.
      this.aura.material.opacity=.33
    }
    this.halo.visible=this.streak.visible=this.shadow.visible=false
    this.card.visible=timeSinceLanding>-.028
    if(this.card.visible){
      this.card.position.set(state.p[0],this.m.cup.floor[1]+.00015,state.p[2])
      this.card.scale.setScalar(.075)
      this.card.material.opacity=.94*ease((timeSinceLanding+.028)/.028)
    }
    let latest=-1
    for(let j=0;j<25;j++){
      const impact=this.motion.notes[j],plate=this.plates[j],flash=this.flashes[j]
      const age=t-impact.t
      const struck=age>=0&&age<.96&&!overview&&(n>=cut||impact.t>=teaserInFrame/fps)
      const heat=struck?Math.exp(-age/.135)*Math.min(1.22,.7+.2*Math.sqrt(incident(impact))):0
      if(struck) latest=j
      plate.material.uniforms.heat.value=heat*.58
      const depth=plate.position.distanceTo(this.ball.position)
      plate.material.uniforms.dim.value=overview?1.13:1.02-.3*ease((depth-1.)/3.)
      flash.visible=heat>.004
      if(flash.visible){
        flash.position.copy(v3(impact.point)).addScaledVector(eye,.014)
        flash.scale.set(.69,.39,1)
        flash.material.opacity=heat*.236
      }
      if(Math.abs(age)<.075){
        const b=this.m.bars[j]
        const local=plate.worldToLocal(this.ball.position.clone())
        const distance=local.z-b.thickness/2
        if(distance<.095&&Math.abs(local.y)<.031&&Math.abs(local.x)<b.length/2-.021){
          const f=(1-ease((distance-.015)/.08))*(1-ease((Math.abs(local.y)-.006)/.025))
          this.shadow.visible=true
          this.shadow.quaternion.copy(plate.quaternion)
          this.shadow.position.copy(this.ball.position).addScaledVector(v3(b.normal),-distance+.0002)
          this.shadow.scale.setScalar(.055+distance*.18)
          this.shadow.material.opacity=f*.61
        }
      }
    }
    if(latest!==-1){
      const hit=this.motion.notes[latest],age=t-hit.t
      const p=v3(hit.point).addScaledVector(eye,.022)
      this.halo.visible=this.streak.visible=true
      this.halo.position.copy(p)
      this.streak.position.copy(p)
      this.halo.scale.setScalar(.38)
      this.streak.scale.set(.64,.040,1)
      this.halo.material.opacity=.245*Math.exp(-age/.075)
      this.streak.material.opacity=.49*Math.exp(-age/.048)
    }
    const point=this.ball.position.clone().project(camera)
    return {u:(1+point.x)/2,v:(1-point.y)/2,d:h*.03/height}
  }
}

function rest(rigs:Instrument[],n:number,fmt:Format):Plan {
  const wide=fmt==='wide'
  const first=plans[fmt].take[0]
  const pull=ramp(n,cut+5,82)
  const move=wide?ramp(n,231,80):0
  const orbit=ramp(n,cut,225)
  const az=lerp(lerp(14.,46.,orbit),first.az,move)
  const tilt=lerp(lerp(31.,19.,orbit),first.tilt,move)
  const {right,up}=directions(az,tilt)
  const full=wide?13.:20.8
  const initial=wide?.213:.59
  const away=initial*Math.pow(full/initial,pull)
  const span=away*Math.pow(first.span/away,move)
  const focus=rigs.map((rig,i)=>{
    const m=rig.m
    const points=[m.release,...m.bars.map(b=>b.center),m.cup.floor].map(v3)
    const x=points.map(p=>p.dot(right))
    const y=points.map(p=>p.dot(up))
    const overview=right.clone().multiplyScalar((Math.min(...x)+Math.max(...x))*.5)
      .addScaledVector(up,(Math.min(...y)+Math.max(...y))*.5+full*(wide?.065:.055))
    const display=overview.clone().multiplyScalar(away/full*pull)
    const close=v3(first.focus[i])
    // Interpolate in screen space through the logarithmic dolly.
    return display.multiplyScalar(span/away*(1.-move)).addScaledVector(close,move*span/first.span).toArray()
  })
  return {az,tilt,span,focus}
}

function titleLayer(w:number,h:number,paint:(ctx:CanvasRenderingContext2D)=>void) {
  const src=document.createElement('canvas')
  src.width=w;src.height=h
  const ctx=src.getContext('2d')!
  ctx.textBaseline='middle'
  ctx.textAlign='center'
  paint(ctx)
  const tex=new T.CanvasTexture(src)
  tex.colorSpace=T.SRGBColorSpace
  tex.generateMipmaps=false
  tex.minFilter=T.LinearFilter
  const mat=new T.MeshBasicMaterial({map:tex,transparent:true,depthTest:false,depthWrite:false,toneMapped:false})
  const plane=new T.Mesh(new T.PlaneGeometry(2,2),mat)
  plane.frustumCulled=false
  return plane
}

export class Film {
  readonly gl:T.WebGLRenderer
  readonly w:number
  readonly h:number
  private rigs:Instrument[]
  private question:ReturnType<typeof titleLayer>
  private title:ReturnType<typeof titleLayer>
  private credit:ReturnType<typeof titleLayer>
  private typeCam=new T.OrthographicCamera(-1,1,1,-1,.1,10)
  private typeScene=new T.Scene()
  constructor(readonly fmt:Format,readonly scale=1,host:HTMLElement=document.body) {
    const wide=fmt==='wide'
    const w=this.w=scale*(wide?1920:1080),h=this.h=scale*(wide?1080:1920)
    const gl=this.gl=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true,powerPreference:'high-performance'})
    gl.outputColorSpace=T.SRGBColorSpace
    gl.toneMapping=T.ACESFilmicToneMapping
    gl.toneMappingExposure=1.12
    gl.autoClear=false
    gl.setSize(w,h)
    gl.setClearColor(0x080a0f)
    host.replaceChildren(gl.domElement)
    const factory=new Foundry()
    this.rigs=[a,b,c].map(data=>new Instrument(geometry(data),factory))
    const roman=(ctx:CanvasRenderingContext2D,size:number,italic=false)=>{
      ctx.fillStyle=italic?'#f3d3a2':'#f6f1e7'
      ctx.font=(italic?'italic ':'')+(size*scale)+'px Baskerville, Georgia, "Times New Roman", serif'
      ctx.letterSpacing=(-.017*size*scale)+'px'
      ctx.shadowColor='rgba(5,6,9,.56)'
      ctx.shadowBlur=20*scale
    }
    this.question=titleLayer(w,h,ctx=>{
      roman(ctx,wide?74:86)
      if(wide) ctx.fillText('Will they stay together?',w/2,114*scale)
      else {
        ctx.fillText('Will they stay',w/2,214*scale)
        roman(ctx,83,true)
        ctx.fillText('together?',w/2,303*scale)
      }
    })
    this.title=titleLayer(w,h,ctx=>{
      if(wide){
        const text='Three machines. ',tail='One song.'
        roman(ctx,99)
        const lead=ctx.measureText(text).width
        roman(ctx,99,true)
        const end=ctx.measureText(tail).width
        const x=(w-lead-end)/2
        ctx.textAlign='left'
        roman(ctx,99)
        ctx.fillText(text,x,263*scale)
        roman(ctx,99,true)
        ctx.fillText(tail,x+lead,263*scale)
      } else{
        roman(ctx,85)
        ctx.fillText('Three machines.',w/2,113*scale)
        roman(ctx,85,true)
        ctx.fillText('One song.',w/2,209*scale)
      }
    })
    this.credit=titleLayer(w,h,ctx=>{
      ctx.font=(scale*(wide?31:40))+'px "Helvetica Neue", Arial, sans-serif'
      ctx.letterSpacing=scale*1.2+'px'
      ctx.fillStyle='#c8c5bd'
      ctx.fillText('Physics simulation',w/2,(wide?944:1810)*scale)
    })
    this.typeCam.position.z=1
    this.typeScene.add(this.question,this.title,this.credit)
  }

  render(n:number,study=false) {
    if(!Number.isInteger(n)||n<0||n>=frames) throw Error('Invalid exposure index')
    const {gl,w,h,fmt}=this
    const still=n>=cut&&n<release
    const stacked=!study&&fmt==='vertical'&&(!still||n>=release-24)
    const frame=study?rest(this.rigs,180,fmt):n<cut?plans[fmt].teaser[n]:
      still&&!(fmt==='vertical'&&stacked)?rest(this.rigs,n,fmt):plans[fmt].take[Math.max(0,n-release)]
    gl.setScissorTest(false)
    gl.setViewport(0,0,w,h)
    gl.clear(true,true,true)
    gl.setScissorTest(true)
    const metrics=[]
    for(let i=0;i<3;i++){
      const rig=this.rigs[i]
      const width=stacked?w:w/3
      const height=stacked?h/3:h
      const x=stacked?0:i*width
      const y=stacked?(2-i)*height:0
      const probe=rig.expose(n,i,frame,width,height,study)
      metrics.push([x+probe.u*width,h-y-height+probe.v*height,probe.d])
      gl.setScissor(x,y,width,height)
      gl.setViewport(x,y,width,height)
      gl.render(rig.scene,rig.camera)
    }
    gl.setScissorTest(false)
    gl.setViewport(0,0,w,h)
    const title=(p:typeof this.title,opacity:number)=>{
      p.visible=opacity>0
      p.material.opacity=opacity
    }
    title(this.question,ramp(n,edit.questionIn,30)*(1-ramp(n,edit.questionOut-34,34)))
    title(this.title,ramp(n,edit.endIn,26))
    title(this.credit,ramp(n,edit.creditIn,24))
    if(!study)gl.render(this.typeScene,this.typeCam)
    return metrics
  }
  dispose(){
    this.gl.dispose()
    this.gl.forceContextLoss()
  }
  info(){
    return this.rigs.map(r=>({
      hits:r.motion.notes.map(h=>[h.bar,h.t]),pad:r.motion.pad.t,entry:r.motion.run.caught!.entryT,
      rest:r.motion.run.caught!.restT,position:r.motion.run.caught!.rest
    }))
  }
}

