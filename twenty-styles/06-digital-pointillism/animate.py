"""Render the 150-frame clip, piping frames straight into ffmpeg."""
import subprocess, time, sys
import numpy as np
from PIL import Image
from scene import Scene
from dots import Pointillist

N = 150
KEEP = {0, 1, 37, 75, 112, 138, 149}
sc = Scene()
pt = Pointillist()
ff = subprocess.Popen([
    'ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '1080x1920',
    '-r', '30', '-i', '-', '-an', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18',
    '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-threads', '1', 'out/clip.mp4'],
    stdin=subprocess.PIPE)
t0 = time.time()
for f in range(N):
    ref, emi = sc.render(f / N)
    out, _ = pt.render(ref, emi)
    fr = (out * 255 + 0.5).astype(np.uint8)
    ff.stdin.write(fr.tobytes())
    if f in KEEP:
        Image.fromarray(fr).save(f'work/frame_{f:03d}.png')
    if f % 10 == 0:
        print(f'frame {f} {time.time() - t0:.0f}s', flush=True)
ff.stdin.close()
ff.wait()
print(f'done {time.time() - t0:.0f}s', flush=True)
