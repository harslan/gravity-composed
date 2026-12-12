import * as T from 'three'
import type { Motion } from './clock'

// A still study of the complete simulation for the pre-release question.
// No animated marker, no event triggers and no link back into the dynamics.
// All three drawings share one fade. The live take never contains these lines.
export class Drawing {
  readonly line: T.Mesh<T.BufferGeometry,T.ShaderMaterial>

  constructor(motion: Motion) {
    const end = motion.run.caught!.restT
    const times = Array.from({length: Math.ceil(end*120)}, (_,i)=>i/120)
    times.push(...motion.run.hits.map(h=>h.t),end)
    const points = [...new Set(times)].sort((a,b)=>a-b).map(t=>new T.Vector3(...motion.state(t).p))
    const centers = [], differences = [], sides = [], faces = []
    for (let k=0; k<points.length; k++) {
      const p=points[k]
      const tangent = (points[k+1]??p).clone().sub(points[k-1]??p).normalize()
      for (const side of [-1,1]) {
        centers.push(...p.toArray())
        differences.push(...tangent.toArray())
        sides.push(side)
      }
      const a=k*2
      if(k>0)faces.push(a-2,a-1,a,a-1,a+1,a)
    }
    const geo = new T.BufferGeometry()
    geo.setAttribute('position',new T.Float32BufferAttribute(centers,3))
    geo.setAttribute('direction',new T.Float32BufferAttribute(differences,3))
    geo.setAttribute('side',new T.Float32BufferAttribute(sides,1))
    geo.setIndex(faces)
    const pen=new T.ShaderMaterial({
      uniforms:{opacity:{value:0},halfWidth:{value:0}},
      transparent:true,depthWrite:false,side:T.DoubleSide,toneMapped:false,
      vertexShader:`
        attribute vec3 direction;
        attribute float side;
        uniform float halfWidth;
        varying float edge;
        void main(){
          vec3 d=mat3(modelViewMatrix)*direction;
          vec4 p=modelViewMatrix*vec4(position,1.);
          p.xy+=vec2(-d.y,d.x)*halfWidth*side/max(length(d.xy),.000001);
          edge=side;
          gl_Position=projectionMatrix*p;
        }`,
      fragmentShader:`
        varying float edge;
        uniform float opacity;
        void main(){
          float a=(1.-smoothstep(.10,1.,abs(edge)))*opacity;
          gl_FragColor=vec4(.65,.74,.84,a);
        }`
    })
    pen.forceSinglePass=true
    this.line=new T.Mesh(geo,pen)
    this.line.frustumCulled=false
  }

  show(amount:number, span:number, narrow:boolean) {
    this.line.visible=amount>0
    this.line.material.uniforms.opacity.value=amount*(narrow?.75:.49)
    this.line.material.uniforms.halfWidth.value=span*(narrow?.00133:.00131)
  }
}
