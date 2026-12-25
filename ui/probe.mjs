// Temporary: which launch settings make Chromium draw with Mesa on CI, and how fast is each.
import { chromium } from '@playwright/test'

const gl = ['--use-angle=gl', '--ignore-gpu-blocklist']
const egl = ['--use-angle=gl-egl', '--ignore-gpu-blocklist']
const vk = ['--use-angle=vulkan', '--enable-features=Vulkan', '--ignore-gpu-blocklist']
for (const channel of [undefined, 'chromium'])
  for (const [name, args] of [['default', []], ['gl', gl], ['gl-egl', egl], ['vulkan', vk]]) {
    const label = `${channel ?? 'headless-shell'} ${name} ${process.env.DISPLAY ? 'with display' : 'no display'}`
    let browser
    try {
      browser = await chromium.launch({ channel, args })
      const page = await browser.newPage()
      const out = await page.evaluate(() => {
        const c = document.createElement('canvas')
        c.width = 800
        c.height = 600
        const g = c.getContext('webgl2')
        if (!g) return 'no WebGL'
        const info = g.getExtension('WEBGL_debug_renderer_info')
        const p = g.createProgram()
        for (const [type, src] of [
          [g.VERTEX_SHADER, '#version 300 es\nvoid main(){gl_Position=vec4(vec2(gl_VertexID&1,gl_VertexID>>1)*4.-1.,0,1);}'],
          [g.FRAGMENT_SHADER, '#version 300 es\nprecision highp float;out vec4 o;void main(){float v=gl_FragCoord.x;for(int i=0;i<64;i++)v=sin(v+float(i));o=vec4(v);}'],
        ]) {
          const s = g.createShader(type)
          g.shaderSource(s, src)
          g.compileShader(s)
          g.attachShader(p, s)
        }
        g.linkProgram(p)
        g.useProgram(p)
        const px = new Uint8Array(4)
        const start = performance.now()
        for (let i = 0; i < 20; i++) {
          g.drawArrays(g.TRIANGLES, 0, 3)
          g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, px)
        }
        return `${Math.round((performance.now() - start) / 20)} ms a frame, ${g.getParameter(info.UNMASKED_RENDERER_WEBGL)}`
      })
      console.log(`PROBE ${label}: ${out}`)
    } catch (e) {
      console.log(`PROBE ${label}: failed, ${String(e).split('\n')[0]}`)
    } finally {
      await browser?.close()
    }
  }
