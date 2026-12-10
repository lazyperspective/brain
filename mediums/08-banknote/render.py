"""Render the 150-frame loop straight into ffmpeg (no PNG sequence on disk).

usage: python3 render.py                 -> out/clip.mp4 (+ out/still.png)
       python3 render.py sheet t1 t2 ...  -> work/sheet.png contact sheet
"""
import os, sys, time
if os.environ.get('MALLOC_MMAP_THRESHOLD_') is None:
    os.environ['MALLOC_MMAP_THRESHOLD_'] = '1048576'
    os.execv(sys.executable, [sys.executable] + sys.argv)
import subprocess
import numpy as np
from PIL import Image
from still import build_static
import frame as FR

NF = 150
STILL_FRAME = 120


def main():
    t0 = time.time()
    st = build_static()
    os.makedirs('out', exist_ok=True)
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', '1080x1920', '-r', '30', '-i', '-', '-an', '-c:v', 'libx264', '-preset', 'slow',
           '-crf', '18', '-tune', 'grain', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-threads', '1', 'out/clip.mp4']
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(NF):
        tf = time.time()
        img = FR.render(st, i / NF)
        ff.stdin.write(img.tobytes())
        if i == STILL_FRAME:
            Image.fromarray(img).save('out/still.png')
        print('frame %d/%d %.1fs (total %.0fs)' % (i + 1, NF, time.time() - tf, time.time() - t0), flush=True)
    ff.stdin.close()
    ff.wait()
    print('done in %.1f min' % ((time.time() - t0) / 60))


def sheet(taus):
    st = build_static()
    ims = []
    for t in taus:
        img = FR.render(st, t)
        Image.fromarray(img).save('work/f_%03d.png' % int(round(t * NF)))
        ims.append(Image.fromarray(img).resize((360, 640), Image.LANCZOS))
    W = 360 * len(ims)
    sh = Image.new('RGB', (W, 640))
    for k, im in enumerate(ims):
        sh.paste(im, (k * 360, 0))
    sh.save('work/sheet.png')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'sheet':
        sheet([float(x) for x in sys.argv[2:]])
    else:
        main()
