"""Render magiceye.mp4 (autostereogram movie) + depth_preview.mp4 + magiceye.png."""
import subprocess, sys, os
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from texture import make_texture, lin_to_srgb
from whale import render_depth, W, H
from stereo import Stereogram, P

FPS, N = 30, 90
HERE = os.path.dirname(os.path.abspath(__file__))
KEY = 45

def ffmpeg(path):
    return subprocess.Popen(
        ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-crf', '16',
         '-preset', 'slow', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', path],
        stdin=subprocess.PIPE)

def main():
    tex, SX = make_texture(P)
    st = Stereogram(tex, SX)
    # very soft vignette: low-frequency only, so it does not disturb fusion
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rr = ((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.75)) ** 2
    vig = (1.0 - 0.28 * rr)[..., None].astype(np.float32)
    main_ff = ffmpeg(os.path.join(HERE, 'magiceye.mp4'))
    depth_ff = ffmpeg(os.path.join(HERE, 'depth_preview.mp4'))
    for i in range(N):
        t = i / FPS
        D = render_depth(t)
        img = st.render(D) * vig
        rgb = (lin_to_srgb(img) * 255 + 0.5).astype(np.uint8)
        main_ff.stdin.write(rgb.tobytes())
        g = (np.clip(D, 0, 1) ** 0.9 * 255 + 0.5).astype(np.uint8)
        depth_ff.stdin.write(np.repeat(g[..., None], 3, 2).tobytes())
        if i == KEY:
            Image.fromarray(rgb).save(os.path.join(HERE, 'magiceye.png'))
            np.save('/tmp/claude-0/-home-user-brain/f1f7475c-3827-5141-bc67-2671553b043a/scratchpad/me/key_depth.npy', D)
        print(i, flush=True)
    for f in (main_ff, depth_ff):
        f.stdin.close(); f.wait()

if __name__ == '__main__':
    main()
