import * as T from 'three'
import { type Machine } from '../physics/model'
import { simulate, type Drop } from '../physics/drop'
import { v3 } from './camera'

// Silent inspection of the unedited geometry. Only this faint idle guide
// and the material rotation pivots use the probe. Every performance starts
// a separate Drop at rest with no way to consult the preview.
export class Guide {
  private line = new T.Line(
    new T.BufferGeometry(),
    new T.LineDashedMaterial({
      color: 0xe4c597,
      transparent: true,
      opacity: 0,
      dashSize: 0.0045,
      gapSize: 0.0085,
      toneMapped: false,
      depthWrite: false,
    })
  )
  private run?: Drop
  private machine?: Machine
  private target = 0
  constructor(scene: T.Scene) {
    scene.add(this.line)
  }
  measure(m: Machine) {
    if (this.run && m === this.machine) return this.run
    this.machine = m
    const points: T.Vector3[] = []
    let index = 0
    this.run = simulate(m, {
      onSample: (_, p) => {
        if (index++ % 8 === 0) points.push(v3(p))
      },
      onStrike: (h) => points.push(v3(h.p)),
    })
    this.line.geometry.dispose()
    this.line.geometry = new T.BufferGeometry().setFromPoints(points)
    this.line.computeLineDistances()
    return this.run
  }
  show(active: boolean) {
    this.target = active ? 1 : 0
  }
  hide() {
    this.target = 0
    this.line.material.opacity = 0
    this.line.visible = false
  }
  update(dt: number, height: number) {
    const scale = Math.max(1, height / 3.6)
    const mat = this.line.material
    mat.scale = 1 / scale
    mat.opacity += (this.target * (scale > 1 ? 0.36 : 0.38) - mat.opacity) * (1 - Math.exp(-dt * 11))
    this.line.visible = mat.opacity > 0.005
  }
}
