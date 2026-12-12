import * as T from 'three'
import type { FlightPoint } from './clock'

// A spun shell under broad overhead strips. The same real lathed profile,
// joining fillets and finite liner disk as in the interactive foundry.
export function polish(cup:T.Group){
  const metal=(cup.children[0] as T.Mesh<T.LatheGeometry,T.ShaderMaterial>).material
  const pad=(cup.children[1] as T.Mesh<T.CircleGeometry,T.ShaderMaterial>).material
  if(metal.userData.finished)return
  metal.userData.finished=true
  metal.fragmentShader=`
    varying vec3 vWorld,vNormal;
    varying vec2 vUV;
    uniform sampler2D brushed;
    float strip(float x,float w){return exp(-x*x/(w*w));}
    void main(){
      vec3 n=normalize(vNormal);
      vec3 v=normalize(cameraPosition-vWorld);
      float facing=clamp(dot(n,v),0.,1.);
      float edge=pow(1.-facing,3.);
      float x=dot(n,vec3(.866025,0.,-.50));
      float h=vUV.y;
      float hair=texture2D(brushed,vUV*vec2(3.,8.)).g-.847;
      float glint=strip(x+.63,.19)+.22*strip(x+.58,.052)+.28*strip(x+.86,.028)
                 +.67*strip(x-.53,.265)+.94*strip(x-.87,.040);
      float shell=.22+.72*glint+.12*strip(x+.26,.17)+.16*sin(3.2*h)-.17*strip(x-.04,.18);
      shell+=.24*edge+.34*strip(h-.32,.055)+.15*strip(h-.368,.012);
      shell*=.58+.42*smoothstep(.22,.46,h);
      float interior=(.3+.32*glint)*(.38+.72*smoothstep(.0,.26,1.-h));
      float lum=mix(shell,interior,smoothstep(.64,.86,h));
      lum+=.36*hair;
      vec3 color=vec3(1.22,.64,.164)*max(.021,lum);
      color+=vec3(.35,.28,.22)*pow(max(glint,0.),3.)*.36;
      float lip=smoothstep(.02,.78,n.y);
      color=mix(color,vec3(1.78,1.12,.485)*(.66+.52*glint+.36*hair),lip);
      color+=vec3(.97,.77,.44)*strip(h-.63,.026);
      gl_FragColor=vec4(color,1.);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`
  pad.fragmentShader=`
    varying vec2 vUV;
    void main(){
      vec2 p=(vUV-.5)*2.;
      float d=length(p);
      vec3 col=mix(vec3(.021,.020,.021),vec3(.0028,.0024,.002),smoothstep(.33,1.,d));
      float hair=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711,.00583))));
      col*=.85+.29*hair;
      col+=vec3(.024,.011,.002)*exp(-49.*(d-.83)*(d-.83))*(.5+.34*p.x);
      gl_FragColor=vec4(col,1.);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`
}

// Expose only past motion. A length limit prevents a fast fall from
// turning into a solid line across an entire frame. At a bounce the ribbon
// goes exactly through the contact state added by the integrator.
class Layer {
  private buffer=new Float32Array(96*6)
  private light=new Float32Array(96*8)
  private geometry=new T.BufferGeometry()
  readonly mesh:T.Mesh
  constructor(scene:T.Scene,private width:number, private opacity:number){
    this.geometry.setAttribute('position',new T.BufferAttribute(this.buffer,3).setUsage(T.DynamicDrawUsage))
    this.geometry.setAttribute('color',new T.BufferAttribute(this.light,4).setUsage(T.DynamicDrawUsage))
    const index=[]
    for(let j=0;j<95;j++) index.push(2*j,2*j+1,2*j+2,2*j+2,2*j+1,2*j+3)
    this.geometry.setIndex(index)
    const mat=new T.MeshBasicMaterial({vertexColors:true,side:T.DoubleSide,depthWrite:false,transparent:true,
      toneMapped:false,blending:T.AdditiveBlending})
    mat.forceSinglePass=true
    this.mesh=new T.Mesh(this.geometry,mat)
    this.mesh.frustumCulled=false
    scene.add(this.mesh)
  }
  draw(p:T.Vector3[],v:T.Vector3[],alpha:number[]){
    let k=0
    for(let j=0;j<p.length;j++){
      const f=alpha[j]
      for(const side of [-1,1]){
        const q=p[j].clone().addScaledVector(v[j],side*this.width*Math.sqrt(f))
        q.toArray(this.buffer,3*k)
        this.light.set([.81+.17*(1-f),.54+.34*f,.28+.72*f,f*this.opacity],4*k)
        k++
      }
    }
    this.geometry.attributes.position.needsUpdate=true
    this.geometry.attributes.color.needsUpdate=true
    this.geometry.setDrawRange(0,Math.max(0,p.length-1)*6)
  }
}

export class Trace {
  private layers:Layer[]
  constructor(scene:T.Scene){
    this.layers=[[.00225,.95],[.0054,.24],[.010,.08],[.017,.036]].map(([w,a])=>new Layer(scene,w,a))
  }
  expose(rows:FlightPoint[],eye:T.Vector3,t:number,limit:number){
    const p=rows.map(r=>new T.Vector3(...r.p))
    const v=p.map((q,j)=>new T.Vector3().subVectors(p[j+1]??q,p[j-1]??q).cross(eye).normalize())
    const alpha=[]
    let distance=0
    for(let j=p.length-1;j>=0;j--){
      distance+=p[j].distanceTo(p[j+1]??p[j])
      const u=Math.min(1.,Math.max((t-rows[j].t)/.32,distance/limit))
      alpha[j]=Math.pow(1-u,1.14)
    }
    for(const layer of this.layers)layer.draw(p,v,alpha)
  }
}
