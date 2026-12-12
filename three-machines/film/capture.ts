import { Film } from './stage'

type Format='wide'|'vertical'
let film:Film
Object.assign(window,{
  init:(format:Format,scale=1)=>{
    film?.dispose()
    film=new Film(format,scale)
    const ctx=film.gl.getContext()
    const ext=ctx.getExtension('WEBGL_debug_renderer_info')
    return {device:ext?ctx.getParameter(ext.UNMASKED_RENDERER_WEBGL):'WebGL',measurements:film.info()}
  },
  exposure:(n:number,jpeg=false)=>{
    const p=film.render(n)
    const gl=film.gl.getContext()
    if(gl.isContextLost()||gl.getError()!==gl.NO_ERROR) throw Error('WebGL exposure failed')
    const data=film.gl.domElement.toDataURL(jpeg?'image/jpeg':'image/png',.99)
    return {p,data:data.slice(data.indexOf(',')+1)}
  }
})
