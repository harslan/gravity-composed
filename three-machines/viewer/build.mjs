import { build } from 'esbuild'
import { readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { strict as assert } from 'node:assert'
process.chdir(fileURLToPath(new URL('../',import.meta.url)))
const get = path=>readFileSync(path,'utf8')
const edit = JSON.parse(get('film/edit.json'))
const samples = edit.sampleRate * edit.frames / edit.fps
const pcm = ['A','B','C'].map(name=>{
  const wav = readFileSync('media/stems/'+name+'.wav')
  assert.equal(wav.toString('ascii',8,12),'WAVE')
  assert.equal(wav.readUInt16LE(20),1)
  assert.equal(wav.readUInt16LE(22),1)
  assert.equal(wav.readUInt32LE(24),edit.sampleRate)
  assert.equal(wav.readUInt16LE(34),24)
  assert.equal(wav.toString('ascii',36,40),'data')
  const payload=wav.subarray(44)
  assert.equal(payload.length,3*samples)
  return '<script type="application/octet-stream" data-pcm="'+name+'">'+payload.toString('base64')+'</script>'
}).join('\n')
const js = await build({
  entryPoints:['viewer/player.ts'],bundle:true,minify:true,write:false,
  legalComments:'inline',platform:'browser',target:'es2022',format:'iife'
})
const threeLicense=readFileSync(new URL('../LICENSE',import.meta.resolve('three')),'utf8')
const html=get('viewer/template.html')
  .replace('</html>',()=>('<!--\n'+threeLicense+'-->\n</html>'))
  .replace('@@PCM@@',()=>pcm)
  .replace('@@JS@@',()=>js.outputFiles[0].text.replace(/<\/script/gi,'<\\/script'))
writeFileSync('viewer.html',html)
console.log('viewer.html', html.length,'characters. Three local 24-bit PCM channels x',samples,'samples.')
