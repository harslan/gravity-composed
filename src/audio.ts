import { type Hit, type Bar, incident, pitch } from './physics/model'
import { clamp, sub, dot } from './physics/math'

// Free-free flexural modes. The off-centre term couples more of the second
// and fourth modes near an end. Ring times and radiation gains are artistic.
const roots = [
  4.730040744862704, 7.853204624095838, 10.99560783800167, 14.13716549125746, 17.27875965739948,
]
const ratios = roots.map((x) => (x / roots[0]) ** 2)
const decay = [0.367, 0.153, 0.081, 0.042, 0.02]

export function modes(bar: Bar, h: Hit) {
  const fundamental = pitch(bar)
  const speed = incident(h)
  const brightness = clamp((speed - 0.8) / 7.6, 0, 1)
  const level = 0.184 * clamp(Math.sqrt(speed / 3), 0.38, 1.58)
  const offset = Math.abs(dot(sub(h.point, bar.center), bar.along) / bar.length)
  const radiation = [1, 0.086 + 0.19 * offset, 0.072, 0.033 + 0.07 * offset, 0.012]
  return ratios.map((ratio, i) => ({
    hz: fundamental * ratio,
    amplitude: level * radiation[i] * (i === 0 ? 1 : 0.63 + brightness * 1.13),
    tau: decay[i] * (440 / fundamental) ** 0.35,
  }))
}

function noise(ctx: BaseAudioContext, seconds: number, channels: number) {
  const buffer = ctx.createBuffer(channels, Math.ceil(ctx.sampleRate * seconds), ctx.sampleRate)
  let s = 104729
  for (let c = 0; c < channels; c++) {
    const data = buffer.getChannelData(c)
    for (let i = 0; i < data.length; i++) {
      s = (Math.imul(1664525, s) + 1013904223) >>> 0
      data[i] = (s / 0x80000000 - 1) * Math.exp((-8 * i) / data.length)
    }
  }
  return buffer
}

class Instrument {
  private tap: AudioBuffer
  private dry: GainNode
  constructor(
    private ctx: AudioContext,
    destination: AudioNode
  ) {
    this.tap = noise(ctx, 0.022, 1)
    this.dry = ctx.createGain()
    this.dry.gain.value = 0.97
    this.dry.connect(destination)
    const room = ctx.createConvolver()
    room.buffer = noise(ctx, 1.02, 2)
    const wet = ctx.createGain()
    wet.gain.value = 0.155
    this.dry.connect(room).connect(wet).connect(destination)
  }

  // Called synchronously from the CCD branch. Only the measured time of
  // impact is mapped onto the audio clock. No score or target time is read.
  strike(hit: Hit, bar: Bar, at: number) {
    if (hit.feature !== 'playing_face') return
    const ctx = this.ctx,
      t = Math.max(ctx.currentTime, at)
    const pan = ctx.createStereoPanner()
    pan.pan.value = 0.29 * Math.tanh(hit.p[0] - 0.35)
    pan.connect(this.dry)
    const partials = modes(bar, hit)
    for (const [i, partial] of partials.entries()) {
      if (partial.hz >= ctx.sampleRate * 0.475) continue
      const tone = ctx.createOscillator(),
        env = ctx.createGain()
      const { amplitude: level, tau } = partial
      const attack = i === 0 ? 0.0016 : 0.00072
      tone.frequency.value = partial.hz
      env.gain.setValueAtTime(0, t)
      env.gain.linearRampToValueAtTime(level, t + attack)
      env.gain.exponentialRampToValueAtTime(level * Math.exp(-8), t + attack + tau * 8)
      env.gain.linearRampToValueAtTime(0, t + attack + tau * 8 + 0.002)
      tone.connect(env).connect(pan)
      tone.onended = () => {
        tone.disconnect()
        env.disconnect()
        if (i === 0) pan.disconnect()
      }
      tone.start(t)
      tone.stop(t + tau * 8 + 0.006)
    }
    const tap = ctx.createBufferSource(),
      shape = ctx.createBiquadFilter(),
      level = ctx.createGain()
    tap.buffer = this.tap
    shape.type = 'bandpass'
    shape.frequency.value = 2400 + clamp(incident(hit), 0, 9) * 470
    shape.Q.value = 0.73
    level.gain.value = partials[0].amplitude * (0.26 + 0.026 * incident(hit))
    tap.connect(shape).connect(level).connect(pan)
    tap.onended = () => {
      tap.disconnect()
      shape.disconnect()
      level.disconnect()
    }
    tap.start(t)
  }

  release() {
    const t = this.ctx.currentTime
    this.dry.gain.cancelScheduledValues(t)
    this.dry.gain.setTargetAtTime(0, t, 0.008)
  }
}

export class AudioEngine {
  private ctx?: AudioContext
  private volume?: GainNode
  private current?: Instrument
  muted = false
  unavailable = false

  unlock() {
    if (this.unavailable) return
    try {
      if (!this.ctx) {
        const ctx = new AudioContext({ latencyHint: 'interactive' })
        this.ctx = ctx
        this.volume = ctx.createGain()
        this.volume.gain.value = this.muted ? 0 : 1
        this.volume.connect(ctx.destination)
      }
      if (this.ctx.state === 'suspended')
        void this.ctx.resume().catch(() => {
          this.unavailable = true
        })
    } catch {
      this.unavailable = true
    }
  }
  toggle() {
    this.unlock()
    this.muted = !this.muted
    if (this.ctx && this.volume)
      this.volume.gain.setTargetAtTime(this.muted ? 0 : 1, this.ctx.currentTime, 0.009)
    return this.muted
  }
  get time() {
    return this.ctx?.currentTime ?? 0
  }
  pause() {
    if (this.ctx?.state === 'running') void this.ctx.suspend()
  }
  resume() {
    if (this.ctx?.state === 'suspended') void this.ctx.resume()
  }
  silence() {
    this.current?.release()
    this.current = undefined
  }
  begin() {
    this.silence()
    if (this.ctx && this.volume) this.current = new Instrument(this.ctx, this.volume)
  }
  impact(hit: Hit, bar: Bar, at: number) {
    this.current?.strike(hit, bar, at)
  }
}
