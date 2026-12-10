import sys, time, subprocess, os
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scene

def main():
    mode = sys.argv[1]
    t0 = time.time()
    S = scene.Scene()
    print('build %.1fs' % (time.time() - t0), flush=True)
    if mode == 'still':
        for a in sys.argv[2:]:
            fi = int(a)
            t = time.time()
            img = scene.render(S, fi)
            Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save('work/still_%03d.png' % fi)
            print('frame', fi, '%.1fs' % (time.time() - t), flush=True)
    elif mode == 'video':
        out = sys.argv[2]
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (scene.W, scene.H),
               '-r', '30', '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p',
               '-movflags', '+faststart', '-threads', '1', '-an', out]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for fi in range(scene.NFR):
            img = scene.render(S, fi)
            b = (img * 255 + 0.5).astype(np.uint8)
            p.stdin.write(b.tobytes())
            if fi in (0, 75, 120, 149):
                Image.fromarray(b).save('work/vframe_%03d.png' % fi)
            if fi % 10 == 0:
                print('frame', fi, '%.0fs' % (time.time() - t0), flush=True)
        p.stdin.close(); p.wait()
    print('total %.1fs' % (time.time() - t0))

main()
