"""Render the 150-frame loop straight into ffmpeg. Datamosh feedback is primed with the last
20 frames of the loop first, so frame 0 follows frame 149 seamlessly."""
import os, subprocess, sys, time
import numpy as np
import frame as Fm

HERE = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(HERE, "out", "clip.mp4")
t0 = time.time()
p = Fm.Painter()
for f in range(130, 150):
    p.paint(f)
cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (Fm.W, Fm.H),
       "-r", "30", "-i", "-", "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
       "-threads", "1", "-movflags", "+faststart", out]
ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
for f in range(150):
    img = Fm.finish(p.paint(f), f)
    ff.stdin.write(img.tobytes())
    if f in (0, 75):
        from PIL import Image
        Image.fromarray(img).save(os.path.join(HERE, "work", "anim_%03d.png" % f))
    if f % 10 == 0:
        print(f, round(time.time() - t0, 1), flush=True)
ff.stdin.close()
ff.wait()
print("total", round(time.time() - t0, 1))
