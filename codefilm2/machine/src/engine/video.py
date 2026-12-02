"""video.py -- frames straight into the encoder.  Four worker processes render frames in parallel (forked after the
material and atlas are loaded, so they share them); the parent writes them to ffmpeg's stdin in order.  No image
sequence ever touches the disk."""
import os, subprocess, time, multiprocessing as mp
import numpy as np
from PIL import Image
from . import style as S

_STATE_FN = None


def _init(fn):
    global _STATE_FN
    _STATE_FN = fn
    try: os.nice(5)
    except OSError: pass


def _work(t):
    from . import render, material, atlas
    m = material.load(); a = atlas.get(m.charset)
    t0 = time.perf_counter(); img = render.frame(_STATE_FN(t), m, a)
    return img.tobytes(), time.perf_counter() - t0


def _warm():
    from . import material, atlas
    m = material.load(); atlas.get(m.charset)


def frames(times, state_fn, workers=4):
    """yield (image (H, W, 3) uint8, seconds) for each time, in order"""
    _warm()
    if workers <= 1:
        _init(state_fn)
        for t in times:
            b, dt = _work(t); yield np.frombuffer(b, np.uint8).reshape(S.H, S.W, 3), dt
        return
    ctx = mp.get_context("fork")
    with ctx.Pool(workers, initializer=_init, initargs=(state_fn,)) as pool:
        for b, dt in pool.imap(_work, times, chunksize=1):
            yield np.frombuffer(b, np.uint8).reshape(S.H, S.W, 3), dt


def encode(times, state_fn, path, workers=4, crf=16, preset="slow", audio=None, log=True):
    """render `times` and write an H.264 mp4 (CRF 16, yuv420p); optionally mux an audio file (AAC 320k)"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    cmd = ["nice", "-n", "10", "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (S.W, S.H),
           "-r", str(S.FPS), "-i", "-"]
    if audio: cmd += ["-i", audio, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "320k", "-shortest"]
    cmd += ["-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", path]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t_start, cpu = time.time(), 0.0
    for i, (img, dt) in enumerate(frames(list(times), state_fn, workers)):
        ff.stdin.write(img.tobytes()); cpu += dt
        if log and (i % 15 == 0 or i == len(times) - 1):
            el = time.time() - t_start
            print("  frame %4d/%d  t=%6.3f  %.2f s/frame cpu  %.2f s/frame wall" % (i + 1, len(times), times[i], cpu / (i + 1), el / (i + 1)), flush=True)
    ff.stdin.close(); ff.wait()
    return dict(frames=len(times), wall=time.time() - t_start, cpu_per_frame=cpu / max(len(times), 1))


def still(t, state_fn, path):
    from . import render, material, atlas
    m = material.load(); a = atlas.get(m.charset)
    img = render.frame(state_fn(t), m, a); Image.fromarray(img).save(path); return img


def strip(images, path, cols=4, width=270):
    """a contact sheet of frames for review"""
    h = int(width * S.H / S.W); rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * width + (cols + 1) * 4, rows * h + (rows + 1) * 4), (40, 40, 40))
    for i, im in enumerate(images):
        sheet.paste(Image.fromarray(im).resize((width, h), Image.LANCZOS), (4 + (i % cols) * (width + 4), 4 + (i // cols) * (h + 4)))
    sheet.save(path)
