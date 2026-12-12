// The offline renderer shares the single-machine instrument's modal code.
// Only actual onStrike callbacks create excitations. Geometry is the sole
// input to Drop. The exported contact claims are compared after it stops.
import { readFileSync, writeFileSync } from 'node:fs'
import { strict as assert } from 'node:assert'
import { modes } from '../../src/audio'
import { geometry, incident, checkLayout } from '../../src/physics/model'
import { Drop } from '../../src/physics/drop'
import { inspectRun } from '../../src/physics/audit'

const voices: Record<string,unknown> = {}
for (const name of ['A','B','C']) {
  const data = JSON.parse(readFileSync('layouts/'+name+'.json', 'utf8'))
  const m = geometry(data)
  checkLayout(m)
  const attacks: {bar:number, t:number, normalSpeed:number, partials:ReturnType<typeof modes>}[] = []
  const run = new Drop(m, {onStrike(h) {
    assert.equal(h.feature, 'playing_face')
    attacks.push({bar:h.bar,t:h.t,normalSpeed:incident(h),partials:modes(m.bars[h.bar-1],h)})
  }}).finish()
  inspectRun(m,run)
  assert.equal(attacks.length,25)
  const dt = Math.max(...run.hits.map((h,i)=>Math.abs(data.events[i].time_s-h.t)))
  const dp = Math.max(...run.hits.flatMap((h,i)=>h.p.map((v,k)=>Math.abs(data.events[i].marble_center[k]-v))))
  assert.ok(dt<2e-8 && dp<2e-7)
  voices[name]={attacks,rest:run.caught?.restT,maxTimeDifference_s:dt,maxComponentDifference_m:dp}
  console.log(name,attacks.length,'TypeScript collision excitations, max Δt vs Python',dt)
}
writeFileSync('evidence/excitations.json', JSON.stringify(voices,null,2)+'\n')
