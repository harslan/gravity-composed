// Offline capture harness. No external requests, telemetry or recorded trajectory.
import {chromium} from 'playwright'
import {build} from 'esbuild'
import {readFileSync,writeFileSync,mkdirSync,renameSync} from 'node:fs'
import {once} from 'node:events'
import {resolve,dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
import {browserPath as findBrowser} from '../scripts/browser-path.mjs'
import {strict as assert} from 'node:assert'
import {spawn} from 'node:child_process'
process.chdir(dirname(fileURLToPath(import.meta.url)))
const json=file=>JSON.parse(readFileSync(file,'utf-8'))
const save=(name,data)=>writeFileSync(name,JSON.stringify(data,null,2)+'\n')
export const edit=json('film/edit.json')
export const browserPath=()=>findBrowser(chromium)
const renderArgs=process.platform==='darwin'?['--use-angle=metal','--ignore-gpu-blocklist','--enable-unsafe-swiftshader']:['--enable-unsafe-swiftshader']
export async function openBrowser(){
  return chromium.launch({headless:true,executablePath:browserPath(),args:renderArgs})
}

const preview=[0,17,19,26,43,52,71,77,130,180,232,289,317,338,362,430,510,537,565,660,700,742,763,787,820,867,934,971,1005,1067,1104,1135,1154,1162,1181,1260,1349]
const wideFile='Three-Machines-One-Song'
function encode(fmt,draft,pilot=false){
  const output=pilot?'evidence/review/test-'+fmt+'.mp4':'media/'+wideFile+'-'+fmt+'.mp4'
  const temp=output+'.part.mp4'
  const dims=fmt==='wide'?'1920:1080':'1080:1920'
  const resize='scale='+dims+':in_range=full:out_range=limited:out_color_matrix=bt709:flags=lanczos+accurate_rnd+full_chroma_int,format=yuv420p'
  const ff=spawn('ffmpeg',['-loglevel','error','-y','-f','image2pipe','-framerate',String(edit.fps),'-vcodec',draft?'mjpeg':'png',
    '-i','pipe:0','-i','media/mix.wav','-map','0:v','-map','1:a','-vf',resize,'-c:v','libx264','-preset','medium',
    '-threads','5','-crf',draft?'20':'14','-g','120','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709',
    '-color_range','tv','-profile:v','high','-level:v','4.2','-c:a','aac','-b:a','256k','-ar','48000',
    '-t',String((pilot?85:edit.frames)/edit.fps),'-metadata','title=Three machines. One song.','-metadata','comment=Physics simulation · One clock · 108 BPM','-movflags','+faststart',temp],
    {stdio:['pipe','ignore','inherit']})
  const done=once(ff,'close')
  return { async write(img){if(!ff.stdin.write(img)) await once(ff.stdin,'drain')},
    async finish(){ff.stdin.end(); const [code]=await done; assert.equal(code,0,'ffmpeg');renameSync(temp,output)},
    fail(){ff.stdin.destroy();ff.kill()} }
}
async function capture(){
  const [mode='preview',which='both',arg='1',...rest]=process.argv.slice(2)
  const scale=Number(arg)
  assert.ok(['preview','render','draft','bench','testfilm'].includes(mode))
  assert.ok(['wide','vertical','both'].includes(which))
  const exportFilm=mode==='render'||mode==='draft'||mode==='testfilm'
  const dir='evidence/review/'+(mode==='bench'?'bench':'draft')
  mkdirSync(dir,{recursive:true})
  const bundle=await build({entryPoints:['film/capture.ts'],platform:'browser',write:false,bundle:true,
    format:'iife',target:'es2022',legalComments:'none',logLevel:'error'})
  const browser=await openBrowser()
  const errors=[]
  try{
    for(const fmt of which==='both'?['wide','vertical']:[which]){
      const page=await browser.newPage()
      await page.route('**/*',route=>route.abort())
      page.on('console',msg=>{if(msg.type()==='error') errors.push(msg.text())})
      page.on('pageerror',e=>errors.push(e.message))
      await page.setContent('<!doctype html><meta charset=utf-8><title>Local optical bench</title><style>body{margin:0;background:#080a0f}</style><body></body>')
      await page.addScriptTag({content:bundle.outputFiles[0].text})
      const info=await page.evaluate(([f,s])=>window.init(f,s),[fmt,scale])
      console.log(fmt,scale,info.device)
      for(const [idx,key] of Array.from('ABC').entries()){
        const result=info.measurements[idx],claims=json('layouts/'+key+'.json')
        assert.equal(result.hits.length,25)
        for(const [j,[id,t]] of result.hits.entries()){
          assert.equal(id,j+1)
          assert.ok(Math.abs(t-claims.events[j].time_s)<2e-8)
        }
        assert.ok(Math.abs(result.rest-claims.catch.rest_state.time_s)<2e-7)
      }
      const ids=exportFilm?Array.from({length:mode==='testfilm'?85:edit.frames},(_,i)=>i):rest.length?rest.map(Number):preview
      const ff=exportFilm?encode(fmt,mode==='draft',mode==='testfilm'):null
      const start=performance.now(),positions=[]
      try{
        for(const [j,i] of ids.entries()){
          const frame=await page.evaluate(([n,fast])=>window.exposure(n,fast),[i,mode==='draft'])
          assert.deepEqual(errors,[])
          const buf=Buffer.from(frame.data,'base64')
          if(ff) await ff.write(buf)
          else writeFileSync(dir+'/'+fmt+'-'+i+'.png',buf)
          positions.push([i,...frame.p.map(point=>point.map(x=>x/scale))])
          if(j===0||(j+1)%60===0||j===ids.length-1) console.log(fmt,j+1+'/'+ids.length,
             ((performance.now()-start)/1000).toFixed(1)+' s', (1000*(j+1)/(performance.now()-start)).toFixed(2)+' fps')
        }
        assert.deepEqual(errors,[])
        if(ff)await ff.finish()
        save((exportFilm&&mode!=='testfilm'?'evidence/':dir+'/')+fmt+'-exposures.json',{...info,scale,errors,coordinates:"Frame index then [x, y, diameter] in final pixels, top left origin, in A/B/C order",positions})
      }catch(e){ff?.fail();throw e}
      await page.close()
    }
  }finally{await browser.close()}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  if(process.argv[2]==='review'){
    const {runChecks}=await import('./browser-review.mjs')
    await runChecks(openBrowser,...process.argv.slice(3))
  }else await capture()
}
