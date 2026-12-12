import * as T from 'three'
import type { Bar } from '../physics/model'

// Local coordinates preserve the hairline grain as a bar is moved or tilted.
// An analytic strip-light reflection stretches across the brushed face. On a
// bevel the full normal is used for the narrow white and bronze rim highlights.
export function brassMaterial(bar: Bar, grain: T.Texture) {
  return new T.ShaderMaterial({
    uniforms: {
      shape: { value: new T.Vector3(bar.length, bar.width, bar.thickness) },
      brushed: { value: grain },
      heat: { value: 0 },
      dim: { value: 1 },
      fog: { value: 0.065 },
    },
    vertexShader: `
      varying vec3 vLocal, vN, vAxis, vEye, vNormal;
      void main(){
        vec4 mv=modelViewMatrix*vec4(position,1.);
        vLocal=position;
        vN=normal;
        vEye=-mv.xyz;
        vAxis=normalize(mat3(modelMatrix)*vec3(1.,0.,0.));
        vNormal=normalize(mat3(modelMatrix)*normal);
        gl_Position=projectionMatrix*mv;
      }
    `,
    fragmentShader: `
      uniform sampler2D brushed;
      uniform vec3 shape;
      uniform float heat, fog, dim;
      varying vec3 vLocal, vN, vAxis, vEye, vNormal;
      float lobe(float x,float w) { return exp(-x*x/(w*w)); }
      void main(){
        vec3 n=normalize(vNormal);
        vec3 v=normalize((vec4(vEye,0.)*viewMatrix).xyz);
        vec3 r=reflect(-v,n);
        vec3 uvw=vLocal/shape;
        float face=smoothstep(.58,.998,abs(normalize(vN).z));
        float t=clamp(dot(n,v),0.,1.);
        float a=dot(vAxis,r);
        float y=uvw.y;
        float x=uvw.x;
        vec2 uv=uvw.xy+.5;
        float grain=(texture2D(brushed,uv).r-.847)*.36;
        grain+=(texture2D(brushed,uv*vec2(1.94,.29)).g-.847)*.23;
        float center=.20*a+.11*n.x+.14*dot(r,vec3(.65,.7,-.31));
        float s=x-center+.09*y;
        float body=.43+.23*r.y+.06*r.x+.085*y+.30*lobe(s,.33);
        body+=.10*lobe(s-.03,.13)+.13*lobe(s+.52,.095);
        body+=.12*pow(1.-t,3.)+grain;
        vec3 top=mix(vec3(.25,.131,.054),vec3(1.,.771,.406),body);
        top+=vec3(.13,.163,.25)*lobe(s,.185)*(.9+.30*y);
        top+=vec3(.052,.054,.045)*lobe(y-.38,.14);
        float k=r.x*.43+r.y*.53+r.z*.54;
        float side=.30+.35*r.y+.20*r.x+.21*lobe(s,.26);
        vec3 edge=mix(vec3(.219,.104,.033),vec3(.90,.62,.267),side);
        edge+=vec3(.57,.56,.50)*lobe(k-.35,.18);
        edge+=vec3(.35,.33,.25)*lobe(k+.62,.18);
        edge+=vec3(.40,.36,.27)*pow(1.-t,4.);
        vec3 color=mix(edge,top,face);
        // Thin polished edge where the radius meets the brushed stock.
        float rim=min(.5-abs(uvw.y),(.5-abs(uvw.x))*shape.x/shape.y);
        color+=vec3(.23,.208,.158)*lobe(rim-.017,.011)*face;
        float glow=1.-exp(-heat);
        color=mix(color,vec3(1.,.808,.426),glow);
        color+=vec3(.39,.249,.129)*glow*(1.+lobe(s,.36));
        float fogAmount=1.-exp(-fog*fog*vEye.z*vEye.z);
        color=mix(color*dim,vec3(.032,.039,.059),fogAmount);
        gl_FragColor=vec4(pow(max(color,vec3(0.)),vec3(2.2)),1.);
        #include <colorspace_fragment>
      }
    `,
  })
}
