"""Render slitscan.mp4: 0.4 s of normal footage, then the time displacement sweeps in."""
import subprocess, sys, os
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scene import Renderer, W, H

FPS, N = 30, 90
HERE = os.path.dirname(os.path.abspath(__file__))
DT_MAX = 5.5      # seconds of source time spread across the frame width at full effect
EXPO_MAX = 0.30   # per-slit exposure at full effect (light trails)
STILL = 84

def smoother(x):
    x = np.clip(x, 0, 1)
    return x * x * x * (x * (6 * x - 15) + 10)

def schedule(t):
    a = smoother((t - 0.4) / 1.6)
    return a * DT_MAX / W, 1 / 60 + a * (EXPO_MAX - 1 / 60)

def main():
    r = Renderer()
    ff = subprocess.Popen(
        ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-crf', '16',
         '-preset', 'slow', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
         os.path.join(HERE, 'slitscan.mp4')], stdin=subprocess.PIPE)
    for i in range(N):
        t = i / FPS
        k, e = schedule(t)
        im = r.frame(t, k, e)
        ff.stdin.write(im.tobytes())
        if i == STILL:
            Image.fromarray(im).save(os.path.join(HERE, 'slitscan.png'))
        print(i, flush=True)
    ff.stdin.close(); ff.wait()

if __name__ == '__main__':
    main()
