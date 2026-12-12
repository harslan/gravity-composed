import './style.css'
import { Editor } from './editor'
import { Gallery } from './gallery/gallery'
import { Director } from './director'
import { BASE } from './physics/model'
import { $, toast } from './interface'

function main() {
  if (
    !$.canvas.getContext('webgl2', { alpha: true, antialias: true, powerPreference: 'high-performance' })
  ) {
    toast('WEBGL2 IS REQUIRED TO VIEW THE SCULPTURE', true)
    return
  }
  const view = new Gallery($.canvas)
  const app = new Director(view)
  const editor = new Editor(app)
  view.prepare(app.guide.measure(BASE).hits[0])
  const resize = new ResizeObserver(() => view.resize())
  resize.observe($.root)
  let last = app.clock.now
  function loop() {
    const now = app.clock.now,
      dt = Math.max(0, now - last)
    last = now
    if (!app.clock.paused) {
      app.update(dt)
      app.render(dt)
      editor.update()
    }
    requestAnimationFrame(loop)
  }
  loop()
}

main()
