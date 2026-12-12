import * as T from 'three'
import { brassMaterial } from './brass'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { type Bar, type Cup, R } from '../physics/model'
import { clamp } from '../physics/math'

export function rng(seed: number) {
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
    return seed / 4294967296
  }
}

// Linear HDR softboxes, black flags and a low bounce card, built locally.
// Sharp reflections on the sphere, broad grazing highlights on satin metal.
function studioReflection() {
  const w = 512,
    h = w / 2
  const data = new Uint16Array(w * h * 4)
  // azimuth, elevation, half width/height, feather, radiance, RGB tint
  const boxes = [
    [-1.49, 0.92, 0.87, 0.28, 0.045, 6.6, 1, 0.92, 0.79],
    [0.35, 1.15, 0.53, 0.18, 0.025, 4.4, 0.87, 0.92, 1],
    [2.48, 0.72, 0.63, 0.4, 0.021, 3.6, 1, 0.92, 0.78],
    [-2.7, 0.25, 0.045, 0.53, 0.012, 10.8, 0.84, 0.88, 1],
    [-2.44, 0.24, 0.02, 0.52, 0.006, 4.8, 1, 0.98, 0.95],
    [-0.5, 0.1, 0.06, 0.8, 0.018, 6.6, 0.81, 0.88, 1],
    [-0.33, 0.09, 0.016, 0.8, 0.004, 5.3, 0.81, 0.88, 1],
    [0.74, 0.23, 0.22, 0.5, 0.07, 1.9, 1, 0.89, 0.73],
    [1.53, 0.03, 0.04, 0.69, 0.011, 8.6, 1, 0.97, 0.91],
    [0.12, -0.55, 1, 0.047, 0.014, 2.4, 0.83, 0.9, 1],
    [1.96, -0.77, 0.81, 0.12, 0.047, 3.2, 1, 0.91, 0.8],
    [-1.77, -0.97, 0.79, 0.08, 0.028, 3.7, 1, 0.91, 0.8],
  ]
  const half = T.DataUtils.toHalfFloat
  for (let y = 0; y < h; y++) {
    const el = Math.PI * ((y + 0.5) / h - 0.5)
    for (let x = 0; x < w; x++) {
      const az = 2 * Math.PI * ((x + 0.5) / w - 0.5)
      const sky = 0.014 + 0.24 * Math.max(0, Math.sin(el)) ** 1.2 + 0.055 * Math.max(0, -Math.sin(el))
      let red = sky * 0.86,
        green = sky * 0.94,
        blue = sky * 1.07
      for (const b of boxes) {
        const da = Math.abs(az - b[0])
        const dx = (Math.min(da, Math.PI * 2 - da) - b[2]) / b[4]
        const dy = (Math.abs(el - b[1]) - b[3]) / b[4]
        const k = clamp(0.5 - Math.max(dx, dy) * 0.5, 0, 1)
        const f = k * k * (3 - 2 * k) * b[5]
        red += f * b[6]
        green += f * b[7]
        blue += f * b[8]
      }
      const i = (x + y * w) * 4
      data[i] = half(red)
      data[i + 1] = half(green)
      data[i + 2] = half(blue)
      data[i + 3] = half(1)
    }
  }
  const map = new T.DataTexture(data, w, h, T.RGBAFormat, T.HalfFloatType)
  map.wrapS = T.RepeatWrapping
  map.magFilter = map.minFilter = T.LinearFilter
  map.needsUpdate = true
  return map
}

// Sample the strip lights directly in world space. Avoiding an environment
// convolution pass keeps the same shader live for the entire performance.
const surface = `
  varying vec3 vWorld,vNormal;
  varying vec2 vUV;
  void main(){
    vec4 world=modelMatrix*vec4(position,1.);
    vWorld=world.xyz;
    vNormal=normalize(mat3(modelMatrix)*normal);
    vUV=uv;
    gl_Position=projectionMatrix*viewMatrix*world;
  }
`
const lightMap = `
  varying vec3 vWorld,vNormal;
  varying vec2 vUV;
  uniform sampler2D studio;
  vec3 radiance(vec3 dir) {
    vec2 uv=vec2(atan(dir.z,dir.x)*.15915494,asin(clamp(dir.y,-1.,1.))*.31830989)+.5;
    return texture2D(studio,uv).rgb;
  }
`
const finish = `
  gl_FragColor=vec4(color,1.);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
`

function chrome(studio: T.Texture) {
  const pack = () => Array.from({ length: 3 }, () => new T.Vector4())
  return new T.ShaderMaterial({
    uniforms: {
      studio: { value: studio },
      plates: { value: pack() },
      along: { value: pack() },
      across: { value: pack() },
      cup: { value: new T.Vector4() },
      depth: { value: 0 },
    },
    vertexShader: surface,
    fragmentShader:
      lightMap +
      `
      uniform vec4 plates[3],along[3],across[3],cup;
      uniform float depth;
      void main(){
        vec3 eye=normalize(cameraPosition-vWorld);
        vec3 n=normalize(vNormal),r=reflect(-eye,n);
        vec3 color=radiance(r)*vec3(.85,.92,1.);
        // Planar mirror images of the three nearest pieces of brass.
        float nearT=1.;
        for(int i=0;i<3;i++){
          vec3 axis=cross(along[i].xyz,across[i].xyz);
          vec3 from=plates[i].xyz-vWorld;
          float side=dot(from,axis),d=dot(r,axis);
          if(abs(d)<.00001) continue;
          float t=(side-sign(side)*plates[i].w)/d;
          vec3 at=t*r-from;
          if(t>.00001 && t<nearT && abs(dot(at,along[i].xyz))<along[i].w && abs(dot(at,across[i].xyz))<across[i].w) {
            nearT=t;
            color=vec3(.82,.46,.14)*(.6+.45*abs(d));
          }
        }
        vec3 q=vWorld-cup.xyz;
        if(length(q.xz)<cup.w && q.y<.32 && q.y>0.){
          float a=max(.00001,dot(r.xz,r.xz)),b=dot(q.xz,r.xz);
          float t=(-b+sqrt(b*b-a*(dot(q.xz,q.xz)-cup.w*cup.w)))/a;
          float height=q.y+t*r.y;
          if(height<depth) color=height<0.?vec3(.029,.018,.011):vec3(.93,.53,.16)*(.65+.38*sin(t*51.));
        }
        color+=vec3(.027,.031,.036)+.48*pow(1.-clamp(abs(dot(eye,n)),0.,1.),4.);
        ` +
      finish +
      `
      }
    `,
  })
}

function spunGold(studio: T.Texture, grain: T.Texture) {
  return new T.ShaderMaterial({
    uniforms: { studio: { value: studio }, brushed: { value: grain } },
    vertexShader: surface,
    fragmentShader:
      lightMap +
      `
      uniform sampler2D brushed;
      void main(){
        vec3 eye=normalize(cameraPosition-vWorld);
        vec3 n=normalize(vNormal);
        vec3 r=reflect(-eye,n);
        // Broad reflected strips and narrow polished highlights on the lip.
        float key=dot(r,normalize(vec3(-.94,-.52,.34)));
        float rimLight=dot(r,normalize(vec3(.72,-.63,.78)));
        float band=dot(r,normalize(vec3(.29,.06,-.92)));
        float strips=.55*pow(max(0.,key),11.)+.86*pow(max(0.,rimLight),22.);
        strips+=.34*pow(max(0.,band),13.)+.48*pow(abs(r.x*.38+r.z*.92),18.);
        float h=vUV.y;
        float lip=smoothstep(.43,.56,h)*(1.-smoothstep(.695,.84,h));
        float hair=texture2D(brushed,vUV*vec2(4.,4.)).r-.847;
        vec3 studioTint=clamp(radiance(r),vec3(0.),vec3(2.));
        float light=.19+.21*n.y+.18*max(0.,n.x*.58+n.z*.68)+strips;
        float edge=pow(1.-clamp(dot(n,eye),0.,1.),3.);
        vec3 color=vec3(1.18,.617,.159)*(light+hair*.53+lip*.71+edge*.26+studioTint*(.042+.16*lip));
        color*=1.-.64*smoothstep(.77,.912,h);
        color+=vec3(.15,.113,.070)*lip;
        ` +
      finish +
      `
      }
    `,
  })
}

function liner() {
  return new T.ShaderMaterial({
    vertexShader: surface,
    fragmentShader:
      `
      varying vec2 vUV;
      void main(){
        float d=length(vUV-.5)*2.;
        vec3 color=mix(vec3(.067,.042,.026),vec3(.012,.007,.004),smoothstep(.38,1.,d));
        vec2 px=gl_FragCoord.xy;
        color*=.89+.22*fract(52.982*fract(dot(px,vec2(.06711,.00583))));
        ` +
      finish +
      `
      }
    `,
  })
}

// Hairline grain with slight variations along each groove.
function brushTexture() {
  const w = 512,
    h = 256
  const random = rng(123)
  const data = new Uint8Array(w * h * 4)
  for (let y = 0; y < h; y++) {
    const streak = random() - 0.5
    let drift = 0
    for (let x = 0; x < w; x++) {
      drift = 0.974 * drift + 0.026 * (random() - 0.5)
      const v = streak + 0.28 * (random() - 0.5) + drift * 6
      const i = 4 * (y * w + x)
      data[i] = clamp(216 + v * 34, 0, 255)
      data[i + 1] = clamp(216 + v * 34, 0, 255)
      data[i + 2] = clamp(216 + v * 34, 0, 255)
      data[i + 3] = 255
    }
  }
  const tex = new T.DataTexture(data, w, h)
  tex.wrapS = tex.wrapT = T.RepeatWrapping
  tex.magFilter = T.LinearFilter
  tex.minFilter = T.LinearMipmapLinearFilter
  tex.generateMipmaps = true
  tex.anisotropy = 4
  tex.needsUpdate = true
  return tex
}

export function softTexture(focus = 1) {
  const n = 128,
    data = new Uint8Array(n * n * 4)
  for (let y = 0; y < n; y++)
    for (let x = 0; x < n; x++) {
      const r = Math.hypot(x + 0.5 - n / 2, y + 0.5 - n / 2) / (n / 2),
        i = (x + n * y) * 4
      data[i] = data[i + 1] = data[i + 2] = 255
      data[i + 3] = Math.round(255 * Math.max(0, 1 - r * r) ** focus)
    }
  const tex = new T.DataTexture(data, n, n)
  tex.magFilter = tex.minFilter = T.LinearFilter
  tex.needsUpdate = true
  return tex
}

export function glow(texture: T.Texture, color: number) {
  const sprite = new T.Sprite(
    new T.SpriteMaterial({
      map: texture,
      color,
      blending: T.AdditiveBlending,
      transparent: true,
      depthWrite: false,
      toneMapped: false,
      opacity: 0,
    })
  )
  return sprite
}

export class Foundry {
  private grain = brushTexture()
  private shapes = new Map<number, T.BufferGeometry>()
  readonly soft = softTexture(3.5)
  readonly glint = softTexture(6)
  private studio = studioReflection()
  private gold = spunGold(this.studio, this.grain)
  private pad = liner()
  bar(b: Bar) {
    if (!this.shapes.has(b.length)) {
      this.shapes.set(b.length, new RoundedBoxGeometry(b.length, b.width, b.thickness, 3, 0.00185))
    }
    const mesh = new T.Mesh(this.shapes.get(b.length)!, brassMaterial(b, this.grain))
    mesh.userData.id = b.id
    return mesh
  }
  ball() {
    return new T.Mesh(new T.SphereGeometry(R, 48, 32), chrome(this.studio))
  }
  reflect(ball: ReturnType<Foundry['ball']>, bars: T.Mesh[], c: Cup) {
    const u = ball.material.uniforms
    const closest = bars
      .slice()
      .sort(
        (a, b) => a.position.distanceToSquared(ball.position) - b.position.distanceToSquared(ball.position)
      )
    const axis = new T.Vector3()
    for (let i = 0; i < 3; i++) {
      const m = closest[i],
        b = (m.material as T.ShaderMaterial).uniforms.shape.value
      u.plates.value[i].set(...m.position.toArray(), b.z / 2)
      u.along.value[i].set(...axis.set(1, 0, 0).applyQuaternion(m.quaternion).toArray(), b.x / 2)
      u.across.value[i].set(...axis.set(0, 1, 0).applyQuaternion(m.quaternion).toArray(), b.y / 2)
    }
    u.cup.value.set(...c.floor, c.radius)
    u.depth.value = c.depth
  }
  cup(c: Cup) {
    const r = c.radius,
      w = c.wall,
      d = c.depth,
      a = c.base,
      fillet = 0.0024
    const group = new T.Group()
    const profile = [
      [0, -a],
      [r + w - 0.005, -a],
      [r + w - 0.002, -a + 0.0008],
      [r + w, -a + 0.004],
      [r + w, d - fillet],
      [r + w - 0.0005, d - fillet * 0.4],
      [r + w - fillet, d],
      [r + fillet, d],
      [r + 0.00055, d - 0.0008],
      [r, d - fillet],
      [r, 0],
    ].map(([x, y]) => new T.Vector2(x, y))
    const shell = new T.Mesh(new T.LatheGeometry(profile, 160), this.gold)
    // The liner is the only surface spanning the opening. Matching the
    // wall tessellation avoids both z-fighting and hairline gaps.
    const floor = new T.Mesh(new T.CircleGeometry(r, 160), this.pad)
    floor.rotation.x = -Math.PI / 2
    group.add(shell, floor)
    return group
  }
}
