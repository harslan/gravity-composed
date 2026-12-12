// Exercise local files in actual engines. No network or hosted player.
import { webkit } from 'playwright'
import { strict as assert } from 'node:assert'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { resolve, join } from 'node:path'
import { browserPath } from '../scripts/browser-path.mjs'
import { pathToFileURL } from 'node:url'
const dir = 'evidence/review'
const url = file => pathToFileURL(resolve(file)).href
const write = (name, result) => writeFileSync(join(dir,name+'.json'),JSON.stringify(result,null,2)+'\n')
const phone = {width:375,height:812}
const desktop = {width:1360,height:880}
const sha256 = path => createHash('sha256').update(readFileSync(path)).digest('hex')

async function localPage(browser, viewport) {
  const page = await browser.newPage({viewport,deviceScaleFactor:1})
  const errors = [], external = []
  await page.route(/^https?:/, async route => {
    external.push(route.request().url())
    await route.abort()
  })
  page.on('pageerror', e=>errors.push(e.message))
  page.on('console', message=>{if(message.type()==='error')errors.push(message.text())})
  return {page,errors,external,verify:()=>{
    assert.deepEqual(errors,[])
    assert.deepEqual(external,[])
  }}
}

async function lesson(browser, name) {
  const reports = []
  for(const [device, viewport] of Object.entries({desktop,phone})) {
    const {page,errors,external,verify} = await localPage(browser,viewport)
    await page.goto(url('classroom.html'))
    const result = page.locator('#outcome')
    const measure = () => page.evaluate(()=>({
      width:document.documentElement.scrollWidth,
      height:document.documentElement.scrollHeight,
      buttons:Array.from(document.querySelectorAll('button')).map(el=>el.clientHeight)
    }))
    const before = await measure()
    assert.equal(await result.isVisible(),false)
    assert.ok(before.width <= viewport.width)
    if(name==='chromium') {
      await page.screenshot({path:dir+'/vote-'+device+'.png',fullPage:true})
      if(device==='desktop') await page.pdf({path:'classroom.pdf',printBackground:true,preferCSSPageSize:true})
    }
    const votes = []
    for(const vote of ['Pass','Fail']) {
      const choice = page.getByRole('button',{name:vote,exact:true})
      await choice.click()
      await result.waitFor({state:'visible'})
      assert.equal(await choice.getAttribute('aria-pressed'),'true')
      assert.ok(/0[.]996\s+ms/.test(await result.innerText()))
      assert.equal(await page.locator('svg .key').first().isVisible(),true)
      const after = await measure()
      assert.ok(after.width<=viewport.width)
      votes.push({vote,after})
      if(name==='chromium'&&vote==='Fail')
        await page.screenshot({path:dir+'/classroom-'+device+'.png',fullPage:true})
      await page.getByRole('button',{name:'Reset'}).click()
      assert.equal(await result.isVisible(),false)
    }
    verify()
    reports.push({device,before,votes,errors,external,sha256:sha256('classroom.html')})
    await page.close()
  }
  console.log(name,'classroom OK')
  write('classroom-'+name,reports)
}

export async function runChecks(openBrowser, action, engine='chromium', ...args) {
  mkdirSync(dir,{recursive:true})
  const browser = engine==='webkit' ? await webkit.launch({executablePath:browserPath(webkit)}) : await openBrowser()
  try {
    if(action==='lesson') await lesson(browser, engine)
    else if(action==='playback') await playback(browser,engine,...args)
    else if(action==='viewer') await viewer(browser,engine,...args)
    else throw Error('Unknown local review '+action)
  } finally {
    await browser.close()
  }
}


async function playback(browser, engine, fmt='wide', mode='both', compareFile) {
  const wide = fmt==='wide'
  const native = compareFile==='native'
  const videoFile = (!native && compareFile) || 'media/Three-Machines-One-Song-'+fmt+'.mp4'
  assert.ok(existsSync(videoFile))
  const viewport = native ? (wide?{width:1920,height:1080}:{width:1080,height:1920}):
    (wide?{width:1280,height:720}:{width:375,height:667})
  const {page,errors,external,verify} = await localPage(browser,viewport)
  await page.goto(url('tests/player.html'))
  const codecs = await page.evaluate(()=>{
    const v = document.querySelector('video')
    return {avc:v.canPlayType('video/mp4; codecs="avc1.64002A"'),
      aac:v.canPlayType('audio/mp4; codecs="mp4a.40.2"'),ua:navigator.userAgent}
  })
  const out = {engine,fmt,codecs,viewport,passes:[],errors,external,sha256:sha256(videoFile)}
  const save = ()=>write('player-'+engine+'-'+fmt+(native?'-native':compareFile?'-control-'+out.sha256.slice(0,10):''),out)
  console.log(codecs)
  if(!codecs.avc||!codecs.aac) {
    out.skipped='Required codecs unavailable'
    save()
    await page.close()
    return
  }
  for(const muted of mode==='both'?[false,true]:[mode==='muted']) {
    await page.evaluate(({src, muted})=>{
      const v = document.querySelector('video')
      const start = document.querySelector('button')
      start.hidden = false
      v.muted = muted
      v.volume = .7
      window.summary = null
      const events = []
      const times = []
      const trace = []
      v.onloadedmetadata = ()=>events.push('metadata')
      v.onwaiting = ()=>events.push('waiting')
      v.onplaying = ()=>events.push('playing')
      v.ontimeupdate = ()=>{
        times.push(v.currentTime)
        if(trace.length && v.currentTime-trace.at(-1).time < 1) return
        const q = v.getVideoPlaybackQuality?.()
        trace.push({time:v.currentTime,frames:q?.totalVideoFrames,dropped:q?.droppedVideoFrames,
          readyState:v.readyState,visibility:document.visibilityState})
      }
      v.onerror = ()=>window.summary = {error:v.error?.message||v.error?.code||'Decode failure'}
      start.onclick = ()=>{
        start.hidden = true
        const t0 = performance.now()
        const quality = v.getVideoPlaybackQuality?.()
        let last = -1, callbacks = 0, presented = 0, skipped = 0, largestGap = 0, ticket
        const observe = (now, frame)=>{
          callbacks++
          presented = frame.presentedFrames
          const delta = last<0 ? 0 : Math.max(0,Math.round((frame.mediaTime-last)*60)-1)
          skipped+=delta
          largestGap = Math.max(largestGap,delta)
          last = frame.mediaTime
          ticket = v.requestVideoFrameCallback(observe)
        }
        if(v.requestVideoFrameCallback) ticket = v.requestVideoFrameCallback(observe)
        v.onended = ()=>{
          if(ticket!=null) v.cancelVideoFrameCallback(ticket)
          const q = v.getVideoPlaybackQuality?.()
          window.summary = {width:v.videoWidth,height:v.videoHeight,
            observations:{callbacks,presented,skipped,largestGap,last},
            muted:v.muted,volume:v.volume,rate:v.playbackRate,ended:v.ended,
            time:v.currentTime,duration:v.duration,elapsed_s:(performance.now()-t0)/1000,
            audioBytes:v.webkitAudioDecodedByteCount,videoBytes:v.webkitVideoDecodedByteCount,
            audioTracks:v.audioTracks?.length,events,trace,
            totalAtStart:quality?.totalVideoFrames,droppedAtStart:quality?.droppedVideoFrames,
            totalAtEnd:q?.totalVideoFrames,droppedAtEnd:q?.droppedVideoFrames,
            timeUpdates:times.length,monotone:times.every((x,i)=>i===0||x>=times[i-1]),
            totalFrames:q?q.totalVideoFrames-quality.totalVideoFrames:v.webkitDecodedFrameCount,
            droppedFrames:q?q.droppedVideoFrames-quality.droppedVideoFrames:v.webkitDroppedFrameCount}
        }
        v.play().catch(error=>window.summary={error:String(error)})
      }
      v.src=src
    },{src:url(videoFile), muted})
    await page.waitForFunction(()=>document.querySelector('video').readyState>=3||window.summary!==null,
      undefined,{polling:150,timeout:18000})
    await page.locator('button').click()
    await page.waitForFunction(()=>window.summary!==null,undefined,{polling:250,timeout:68000})
    const pass = await page.evaluate(()=>window.summary)
    console.log(engine,fmt,{...pass,trace:pass.trace?.length})
    out.passes.push(pass)
    save()
    assert.ok(!pass.error, String(pass.error))
    assert.ok(pass.ended && Math.abs(pass.time-22.5)<.025 && pass.rate===1)
    assert.ok(pass.muted===muted && pass.monotone)
    assert.equal(pass.width,wide?1920:1080)
    assert.equal(pass.height,wide?1080:1920)
    assert.ok(pass.timeUpdates>3)
  }
  verify()
  save()
  await page.close()
}

async function viewer(browser, engine, run='quick') {
  const all=[]
  for(const [name, size] of Object.entries({desktop,phone})) {
    const {page,errors,external,verify}=await localPage(browser,size)
    await page.addInitScript(()=>{
      const stats = window.tape={sources:[],frames:[],channels:[],online:[]}
      const start = AudioBufferSourceNode.prototype.start
      AudioBufferSourceNode.prototype.start = function(when,offset,...rest) {
        const buffer=this.buffer
        stats.sources.push({when,offset,channels:buffer.numberOfChannels,n:buffer.length,sampleRate:buffer.sampleRate})
        return start.call(this,when,offset,...rest)
      }
      const gain=AudioParam.prototype.setTargetAtTime
      AudioParam.prototype.setTargetAtTime=function(target,when,decay) {
        stats.channels.push([target,when,decay])
        return gain.call(this,target,when,decay)
      }
      document.addEventListener('DOMContentLoaded',()=>{
        new MutationObserver(()=>{
          stats.frames.push(Number(document.documentElement.dataset.frame))
        }).observe(document.documentElement,{attributeFilter:['data-frame']})
      })
    })
    await page.goto(url('viewer.html'),{waitUntil:'load',timeout:60000})
    const read = ()=>page.evaluate(()=>({
      state:document.documentElement.dataset.playing,
      frame:Number(document.documentElement.dataset.frame),
      view:document.querySelector('[data-view][aria-pressed=true]').dataset.view,
      solo:document.querySelector('[data-audio][aria-pressed=true]').dataset.audio,
      note:document.querySelector('#current').innerText,
      time:document.querySelector('#now').innerText,
      width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,
      stage:document.querySelector('#stage').getBoundingClientRect().toJSON(),
      error:document.getElementById('error').innerText
    }))
    const first=await read()
    console.log(engine,name,first)
    assert.equal(first.error,'')
    assert.equal(first.state,'false')
    assert.equal(first.frame,0)
    assert.ok(first.width<=size.width)
    assert.ok(first.height<=size.height+2)
    await page.screenshot({path:dir+'/viewer-'+name+'.png'})
    await page.locator('#next').click()
    assert.equal((await read()).frame,318)
    await page.locator('#next').click()
    const hit=await read()
    assert.equal(hit.frame,338)
    assert.ok(hit.note.includes('G4'))
    await page.keyboard.press('ArrowLeft')
    assert.equal((await read()).frame,337)
    await page.keyboard.press('ArrowRight')
    assert.equal((await read()).frame,338)
    const scrub = async frame=>page.locator('#scrub').evaluate((el,f)=>{
      el.value=String(f)
      el.dispatchEvent(new Event('input',{bubbles:true}))
    },frame)
    await scrub(660)
    await page.locator('[data-view=study]').click()
    assert.equal((await read()).frame,660)
    assert.equal((await read()).view,'study')
    await page.screenshot({path:dir+'/viewer-'+name+'-routes.png'})
    await page.locator('[data-view=film]').click()
    await page.locator('#back').click()
    assert.equal((await read()).frame,638)
    await page.locator('#play').click()
    await page.waitForFunction(()=>document.documentElement.dataset.playing==='true')
    const start = await read()
    for(const i of [0,1,2,-1]) {
      await page.locator('[data-audio="'+i+'"]').click()
      const state=await read()
      assert.equal(state.solo,String(i))
      assert.ok(state.frame>=start.frame)
    }
    const live=await page.evaluate(()=>window.tape)
    assert.equal(live.sources.length,1)
    assert.equal(live.sources[0].channels,3)
    assert.equal(live.sources[0].n,1080000)
    assert.equal(live.sources[0].sampleRate,48000)
    assert.equal(live.channels.length,24)
    for(let i=0;i<3;i++) {
      const row=live.channels.slice(i*6,i*6+6)
      assert.ok(row.every(([target],k)=>Math.abs(target-(Math.floor(k/2)===i?Math.SQRT1_2:0))<1.e-6))
    }
    await page.locator('#play').click()
    const paused=await read()
    assert.equal(paused.state,'false')
    assert.ok(paused.frame>start.frame)
    await page.waitForFunction(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true)))))
    assert.equal((await read()).frame,paused.frame)
    const rect=await page.locator('#scrub').boundingBox()
    await page.mouse.move(rect.x+rect.width*.4,rect.y+rect.height/2)
    await page.mouse.down()
    await page.mouse.move(rect.x+rect.width*.8,rect.y+rect.height/2,{steps:4})
    await page.mouse.up()
    const dragged=await read()
    assert.equal(dragged.state,'false')
    assert.ok(dragged.frame>1020&&dragged.frame<1160)
    await page.locator('#release').click()
    assert.equal((await read()).frame,318)
    if(name==='phone') {
      await page.setViewportSize({width:size.height,height:size.width})
      await page.waitForFunction(()=>document.documentElement.dataset.format==='wide')
      const rotated=await read()
      assert.equal(rotated.frame,318)
      assert.ok(rotated.stage.width>rotated.stage.height && rotated.width<=size.height)
      await page.setViewportSize(size)
      await page.waitForFunction(()=>document.documentElement.dataset.format==='vertical')
      const restored=await read()
      assert.equal(restored.frame,318)
      assert.ok(restored.stage.width<restored.stage.height && restored.width<=size.width)
    }
    await scrub(1178)
    await page.screenshot({path:dir+'/viewer-'+name+'-settled.png'})
    await page.evaluate(()=>window.tape.frames=[])
    await page.locator('#replay').click()
    await page.waitForFunction(()=>document.documentElement.dataset.playing==='true')
    assert.ok((await read()).frame<110)
    if(run==='full'){
      await page.waitForFunction(()=>document.documentElement.dataset.playing==='false',undefined,{timeout:55000})
      assert.equal((await read()).frame,1349)
    }else{
      await page.locator('#play').click()
      await scrub(1330)
      await page.locator('#play').click()
      await page.waitForFunction(()=>Number(document.documentElement.dataset.frame)===1349)
    }
    const end = await read()
    const audit=await page.evaluate(()=>({
      sources:window.tape.sources, monitoredFrames:window.tape.frames.length,
      backwards:window.tape.frames.filter((n,i,a)=>i>0&&a[i-1]>n).length
    }))
    assert.equal(audit.sources[1].offset,0)
    if(run==='full') {
      assert.equal(audit.backwards,0)
      assert.equal(end.time,'22.50')
    }
    verify()
    console.log(name,'viewer',audit)
    all.push({name,first,hit,start,paused,dragged,end,run,audit,errors,external,sha256:sha256('viewer.html')})
    write('viewer-'+engine,all)
    await page.close()
  }
}
