const { chromium } = require('playwright');
(async()=>{
 const b = await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
 const p = await b.newPage();
 await p.setContent('<canvas id=c width=1080 height=1350></canvas>');
 const r = await p.evaluate(()=>{const gl=document.getElementById('c').getContext('webgl2'); if(!gl) return 'no gl'; const d=gl.getExtension('WEBGL_debug_renderer_info'); return gl.getParameter(d.UNMASKED_RENDERER_WEBGL)+' '+gl.getParameter(gl.MAX_TEXTURE_SIZE)+' '+ !!gl.getExtension('EXT_color_buffer_float');});
 console.log(r); await b.close();
})();
