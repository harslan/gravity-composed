import edit from '../film/edit.json'
import report from '../evidence/audio.json'

export const duration = edit.frames / edit.fps
const soloGain = Math.SQRT1_2

// The files contain no leading encoder delay. Unpack the original signed
// 24-bit words at 48 kHz. Interleave the three solos in a single Web Audio
// buffer so a change of solo can only change amplitudes, never a start time.
function samples(track: string): Float32Array {
  const raw = atob(track.trim())
  const n = duration * edit.sampleRate
  if (raw.length !== 3*n || raw.length % 3) throw Error('Wrong length for a 24-bit voice')
  const values = new Float32Array(n)
  for(let i=0; i<n; i++) {
    const p=3*i
    const word=raw.charCodeAt(p) | raw.charCodeAt(p+1)<<8 | raw.charCodeAt(p+2)<<16
    values[i] = (word<<8)/2147483648
  }
  return values
}

export class Trio {
  private ctx?: AudioContext
  private data?: AudioBuffer
  private gains: GainNode[][]=[]
  private splitter?: ChannelSplitterNode
  private channels: Float32Array[]
  private source?: AudioBufferSourceNode
  private anchor=0
  private start=0
  private sequence=0
  private listenTo=-1

  constructor() {
    this.channels=Array.from(document.querySelectorAll<HTMLScriptElement>('script[data-pcm]'),el=>{
      const signal=samples(el.textContent!)
      el.remove()
      return signal
    })
    if(this.channels.length!==3) throw Error('Expected three stems')
  }

  private connect(){
    if(this.ctx) return this.ctx
    const ctx = this.ctx = new AudioContext({latencyHint:'interactive'})
    const data = this.data = ctx.createBuffer(3, this.channels[0].length, edit.sampleRate)
    this.channels.forEach((pcm,i)=>data.getChannelData(i).set(pcm))
    this.channels=[]
    const splitter = this.splitter = ctx.createChannelSplitter(3)
    const merger = ctx.createChannelMerger(2)
    this.gains = report.stereo_matrix.map((row,i)=>row.map((_,j)=>{
      const gain = ctx.createGain()
      splitter.connect(gain,i)
      gain.connect(merger,0,j)
      return gain
    }))
    merger.connect(ctx.destination)
    this.solo(this.listenTo,true)
    return ctx
  }

  solo(index: number, immediate=false) {
    this.listenTo=index
    if(!this.ctx) return
    const clock=this.ctx.currentTime
    this.gains.forEach((row,i)=>row.forEach((node,j)=>{
      const target=index<0?report.stereo_matrix[i][j]:(index===i?soloGain:0)
      node.gain.cancelScheduledValues(clock)
      if(immediate) node.gain.value=target
      else node.gain.setTargetAtTime(target,clock,.006)
    }))
  }

  get playing() {return !!this.source}
  get time() {
    if(!this.source||!this.ctx) return this.anchor
    return Math.min(duration,this.anchor+Math.max(0,this.ctx.currentTime-this.start))
  }

  pause(at=this.time) {
    this.sequence++
    if(this.source) {
      this.source.stop()
      this.source.disconnect()
      this.source=undefined
    }
    this.anchor=Math.max(0, Math.min(duration,at))
  }

  async play(at=this.anchor) {
    this.pause(at>=duration?0:at)
    const token=this.sequence
    const context=this.connect()
    await context.resume()
    if(token!==this.sequence) return
    this.start=context.currentTime+.025
    const src=this.source=context.createBufferSource()
    src.buffer=this.data!
    src.connect(this.splitter!)
    src.start(this.start,this.anchor)
  }
}
