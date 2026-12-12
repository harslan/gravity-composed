import { Film } from '../film/stage'
import { Trio, duration } from './sound'
import edit from '../film/edit.json'
import { NOTES } from '../../src/physics/model'

const $ = <T extends HTMLElement = HTMLElement>(selector: string) => document.querySelector<T>(selector)!
const root = document.documentElement
const stage = $('#stage')
const scrub = $<HTMLInputElement>('#scrub')
const play = $<HTMLButtonElement>('#play')
const label = $('#current')
const fps = edit.fps
const portrait = matchMedia('(max-aspect-ratio:4/5)')

function makeFilm() {
  const format = portrait.matches?'vertical':'wide'
  root.dataset.format=format
  const width = format==='wide'?1920:1080
  const demand = innerWidth*devicePixelRatio/width
  const scale = demand>.78?1:demand>.55?.75:.5
  return new Film(format,scale,stage)
}

function player() {
  let film = makeFilm()
  const master = new Trio()
  const measured = film.info()
  const notes = measured[0].hits.map(([id,t],i)=>{
    const strike = edit.releaseFrame+Math.ceil(t*fps)
    if(!measured.every(v=>Math.ceil(v.hits[i][1]*fps)+edit.releaseFrame===strike))
      throw Error('Strikes on different exposures')
    return {id,t,frame:strike,pitch:NOTES[i].note}
  })
  const stop = Math.ceil(fps*Math.max(...measured.map(r=>r.rest)))+edit.releaseFrame
  const land = Math.ceil(fps*Math.max(...measured.map(r=>r.pad)))+edit.releaseFrame
  const marks = [0,edit.releaseFrame,...notes.map(h=>h.frame),land,stop,edit.frames-1]
  const scaleTicks = $('#ticks')
  for(const h of notes) {
    const tick=document.createElement('i')
    tick.style.left=h.frame*100/(edit.frames-1)+'%'
    scaleTicks.appendChild(tick)
  }
  const part = (n: number) => {
    if(n < edit.cutFrame) return 'Opening'
    if(n < edit.releaseFrame) return 'At rest'
    if(n >= stop) return 'Settled'
    if(n >= land) return 'On the pad'
    const event = notes.findLast(h=>h.frame<=n)
    return event?'Note '+event.id+' · '+event.pitch:'Release'
  }
  let shown=-1, study=false, ticker=0
  const frameAt = (t: number)=>Math.min(edit.frames-1,Math.floor(t*fps+1e-8))
  function paint(force=false) {
    const time=master.time
    const n=frameAt(time)
    const playing=master.playing && time<duration
    if(master.playing && !playing) master.pause(duration)
    if(force||shown!==n||time===duration) {
      film.render(n,study)
      shown=n
      scrub.value=String(n)
      const info=part(n)
      label.textContent=info
      root.dataset.frame=String(n)
      $('#now').textContent=time.toFixed(2).padStart(5,'0')
      scrub.setAttribute('aria-valuetext',info+', '+time.toFixed(3)+' seconds')
      root.style.setProperty('--played',(n*100/(edit.frames-1)).toFixed(4)+'%')
    }
    root.dataset.playing=String(playing)
    play.setAttribute('aria-label',playing?'Pause':'Play')
    play.title=playing?'Pause':'Play'
    if(playing) ticker=requestAnimationFrame(()=>paint())
  }

  const fail=(err: unknown)=>{
    $('#error').textContent=String(err)
    $('#error').hidden=false
  }
  const pause=(at?:number)=>{
    cancelAnimationFrame(ticker)
    master.pause(at)
    paint()
  }
  const begin=async (at?:number)=>{
    cancelAnimationFrame(ticker)
    await master.play(at)
    paint(true)
  }
  const toggle=()=>master.playing?pause():void begin().catch(fail)
  const seek=(frame: number)=>{
    const t=Math.min(edit.frames-1,Math.max(0,frame))/fps
    if(master.playing) void begin(t).catch(fail)
    else pause(t)
  }
  function jump(next: boolean) {
    const n=frameAt(master.time)
    seek(next?(marks.find(x=>x>n)??edit.frames-1):(marks.findLast(x=>x<n)??0))
  }
  let resume=false
  scrub.max=String(edit.frames-1)
  scrub.onpointerdown=()=>{
    resume=master.playing
    pause()
  }
  scrub.oninput=()=>pause(+scrub.value/fps)
  const finishSeek=()=>{
    if(resume) void begin().catch(fail)
    resume=false
  }
  window.addEventListener('pointerup',finishSeek)
  window.addEventListener('pointercancel',finishSeek)
  play.onclick=toggle
  stage.onclick=toggle
  $('#replay').onclick=()=>void begin(0).catch(fail)
  $('#release').onclick=()=>seek(edit.releaseFrame)
  $('#back').onclick=()=>jump(false)
  $('#next').onclick=()=>jump(true)
  const modes = Array.from(document.querySelectorAll<HTMLButtonElement>('[data-view]'))
  for(const button of modes) button.onclick=()=>{
    study=button.dataset.view==='study'
    for(const b of modes)b.setAttribute('aria-pressed',String(b===button))
    cancelAnimationFrame(ticker)
    paint(true)
  }
  const solos = Array.from(document.querySelectorAll<HTMLButtonElement>('[data-audio]'))
  for(const button of solos) button.onclick=()=>{
    master.solo(Number(button.dataset.audio))
    for(const b of solos)b.setAttribute('aria-pressed',String(b===button))
  }
  window.addEventListener('keydown',e=>{
    if(e.metaKey||e.ctrlKey||e.altKey)return
    if(e.code==='Space' && !(e.target instanceof HTMLButtonElement)) {
      e.preventDefault()
      toggle()
    } else if(e.code==='ArrowRight'||e.code==='ArrowLeft'){
      e.preventDefault()
      const forward=e.code==='ArrowRight'
      if(e.shiftKey)jump(forward)
      else pause(Math.min(edit.frames-1,Math.max(0,shown+(forward?1:-1)))/fps)
    }
  })
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden&&master.playing)pause()
  })
  // Rotation changes the framing only. Pause the one transport while
  // replacing the WebGL surface, retaining the precise audio position.
  portrait.addEventListener('change',()=>{
    const wasPlaying=master.playing
    pause()
    try {
      const old=film
      film=makeFilm()
      old.dispose()
      paint(true)
      if(wasPlaying&&!document.hidden) void begin().catch(fail)
    } catch(e) {fail(e)}
  })
  stage.addEventListener('webglcontextlost',()=>pause(),true)
  paint(true)
  $('#loading').hidden=true
  root.dataset.ready='true'
}

try {
  player()
} catch(e) {
  $('#loading').hidden=true
  $('#error').textContent='The local viewer needs WebGL 2. You can still play the MP4s in the media folder. '+String(e)
  $('#error').hidden=false
}
