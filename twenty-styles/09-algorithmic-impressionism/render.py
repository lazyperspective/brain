"""Render the 150-frame loop straight into ffmpeg (single process)."""
import subprocess, time, sys
import numpy as np
from PIL import Image
import world

NF = 150
keep = {0, 20, 40, 60, 75, 90, 110, 130, 149}
w = world.World()
cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '1080x1920',
       '-r', '30', '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p',
       '-movflags', '+faststart', '-an', '-threads', '1', 'out/clip.mp4']
ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
t0 = time.time()
for f in range(NF):
    img = world.to8(w.render(f / NF))
    ff.stdin.write(img.tobytes())
    if f in keep:
        Image.fromarray(img).save(f'work/f{f:03d}.png')
    if f == 75:
        Image.fromarray(img).save('out/still.png')
    if f % 10 == 0:
        print(f, f'{time.time() - t0:.0f}s', flush=True)
ff.stdin.close()
ff.wait()
# seam check: frame 150 should equal frame 0
a = world.to8(w.render(1.0)).astype(int)
b = np.asarray(Image.open('work/f000.png')).astype(int)
print('seam max diff', np.abs(a - b).max(), 'total', f'{time.time() - t0:.0f}s')
