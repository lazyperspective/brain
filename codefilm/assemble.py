#!/usr/bin/env python3
"""assemble.py -- the finished film: out/source.mp4.

  python assemble.py              # render all 1,200 frames from the current source in one pass, mux the score (the
                                  # honest way: the film is its own source, so every frame must come from the same text)
  python assemble.py --concat     # join the scene segments in out/segments/ instead (fast, for review)
  python assemble.py --check      # verify an existing out/source.mp4: format, loudness, true peak, loop frame

Writes out/source.mp4 (1080x1350, 30 fps, H.264 CRF 16 yuv420p, AAC 320k).  Regenerates audio/score.wav and the plan
files if the score program is newer than its output.
"""
import argparse, os, sys, subprocess, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
from src import timeline as TL, source
from src.engine import style as S

SEG = os.path.join(HERE, "out", "segments")


def concat():
    names = [s[0] for s in TL.SCENES]
    missing = [n for n in names if not os.path.exists(os.path.join(SEG, n + ".mp4"))]
    if missing: sys.exit("missing segments: %s (render them with render.py --scene NAME)" % ", ".join(missing))
    lst = os.path.join(SEG, "concat.txt")
    open(lst, "w").write("".join("file '%s'\n" % os.path.join(SEG, n + ".mp4") for n in names))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", source.SILENT], check=True)
    source.mux(source.SILENT, source.score(), source.FILM)
    return source.FILM


def frame_at(path, k):
    """decode frame k of a video as an array"""
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vf", "select=eq(n\\,%d)" % k, "-vframes", "1",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(S.H, S.W, 3)


def check(path=source.FILM):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate,pix_fmt,bit_rate,nb_frames,sample_rate",
                        "-of", "json", path], capture_output=True, text=True)
    print(json.dumps(json.loads(p.stdout)["streams"], indent=1))
    print(source.check(path))
    a, b = frame_at(path, 0), frame_at(path, TL.NFRAMES - 1)
    print("loop: first vs last frame after H.264, max abs difference %d, mean %.4f (codec noise only: the rendered frames"
          " are identical, see render.py --seams)" % (np.abs(a.astype(int) - b).max(), np.abs(a.astype(int) - b).mean()))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--concat", action="store_true"); ap.add_argument("--check", action="store_true")
    ap.add_argument("--workers", type=int, default=4); ap.add_argument("--preset", default="slow")
    a = ap.parse_args()
    try: os.nice(5)
    except OSError: pass
    if a.check: return check()
    if a.concat: concat()
    else: source.run(workers=a.workers, preset=a.preset)
    check()


if __name__ == "__main__":
    main()
