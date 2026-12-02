"""video.py -- frames straight into the encoder.  Worker processes (forked after the material, layout and atlas are
loaded, so they share them) render frames in parallel; the parent writes them to ffmpeg's stdin in order.  No image
sequence ever touches the disk."""
import os, subprocess, time, multiprocessing as mp
import numpy as np
from PIL import Image
from . import style as S

_FN = None


def _init(fn):
    global _FN
    _FN = fn
    try: os.nice(10)
    except OSError: pass


def _work(t):
    t0 = time.process_time(); w0 = time.perf_counter()
    img = _FN(t)
    return img.tobytes(), time.process_time() - t0, time.perf_counter() - w0


def frames(times, fn, workers=2, warm=None):
    """yield (image (H, W, 3) uint8, cpu seconds, wall seconds) for each time, in order"""
    if warm: warm()
    if workers <= 1:
        _init(fn)
        for t in times:
            b, c, w = _work(t); yield np.frombuffer(b, np.uint8).reshape(S.H, S.W, 3), c, w
        return
    ctx = mp.get_context("fork")
    with ctx.Pool(workers, initializer=_init, initargs=(fn,)) as pool:
        for b, c, w in pool.imap(_work, times, chunksize=1):
            yield np.frombuffer(b, np.uint8).reshape(S.H, S.W, 3), c, w


def encode(times, fn, path, workers=2, crf=18, preset="slow", audio=None, warm=None):
    """render `times` and write an H.264 mp4 (yuv420p, BT.709); optionally mux an audio file (AAC 320k)"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    cmd = ["nice", "-n", "10", "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (S.W, S.H),
           "-r", str(S.FPS), "-i", "-"]
    if audio: cmd += ["-i", audio, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "320k", "-shortest"]
    cmd += ["-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-threads", "2", "-movflags", "+faststart", path]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t_start, cpu, wall = time.time(), 0.0, 0.0
    for i, (img, c, w) in enumerate(frames(list(times), fn, workers, warm)):
        ff.stdin.write(img.tobytes()); cpu += c; wall += w
        if i % 10 == 0 or i == len(times) - 1:
            print("  frame %4d/%d  t=%6.3f  %.2f s cpu/frame  %.2f s wall/frame (per worker)" % (i + 1, len(times), times[i], cpu / (i + 1), wall / (i + 1)), flush=True)
    ff.stdin.close(); ff.wait()
    return dict(frames=len(times), wall=time.time() - t_start, cpu_per_frame=cpu / max(len(times), 1))


def strip(images, path, cols=5, width=216, labels=None):
    """a contact sheet of frames for review"""
    h = int(width * S.H / S.W); rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * width + (cols + 1) * 4, rows * h + (rows + 1) * 4), (24, 24, 28))
    for i, im in enumerate(images):
        sheet.paste(Image.fromarray(im).resize((width, h), Image.LANCZOS), (4 + (i % cols) * (width + 4), 4 + (i // cols) * (h + 4)))
    sheet.save(path)
