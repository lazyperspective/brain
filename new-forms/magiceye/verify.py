"""Decode the ENCODED magiceye.mp4 back into depth, to prove the whale is in there.

Writes decoded.png (decoded depth of three frames, top row; ground-truth depth below)
and prints accuracy + temporal-coherence numbers.
"""
import subprocess, sys, os
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stereo import decode
from whale import render_depth, W, H

HERE = os.path.dirname(os.path.abspath(__file__))

def read_frames(path):
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', path, '-f', 'rawvideo',
                          '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)

def main():
    fr = read_frames(os.path.join(HERE, 'magiceye.mp4'))
    print('frames', len(fr))
    # temporal coherence: per-frame mean absolute change, whole frame vs. far-from-object rows
    diffs = np.abs(fr[1:].astype(np.int16) - fr[:-1].astype(np.int16)).mean(axis=(1, 2, 3))
    print('mean |frame-to-frame| change (0-255): mean %.2f, max %.2f' % (diffs.mean(), diffs.max()))
    idx = [10, 45, 80]
    dec_row, gt_row = [], []
    for i in idx:
        img = fr[i].astype(np.float32) / 255.0
        Dd, v = decode(img)
        gt = render_depth(i / 30.0)
        Dd = np.where(v, Dd, 0)
        e = np.abs(Dd - gt)[v]
        obj = (gt > 0.05) & v
        print(f'frame {i}: median |err| {np.median(e):.4f}  within 0.05: {(e < 0.05).mean() * 100:.1f}%  '
              f'object px within 0.05: {(np.abs(Dd - gt)[obj] < 0.05).mean() * 100:.1f}%  '
              f'corr {np.corrcoef(Dd[v], gt[v])[0, 1]:.3f}')
        dec_row.append(Dd); gt_row.append(gt)
        if i == 45:
            full = (np.clip(Dd, 0, 1) * 255).astype(np.uint8)
            Image.fromarray(full).save(os.path.join(HERE, 'decoded_frame45.png'))
    pad = np.ones((H, 12), np.float32)
    top = np.concatenate(sum([[d, pad] for d in dec_row], [])[:-1], 1)
    bot = np.concatenate(sum([[g, pad] for g in gt_row], [])[:-1], 1)
    sheet = np.concatenate([top, np.ones((12, top.shape[1]), np.float32), bot], 0)
    sheet = (np.clip(sheet, 0, 1) * 255).astype(np.uint8)
    im = Image.fromarray(sheet)
    im = im.resize((im.width // 2, im.height // 2), Image.LANCZOS)
    im.save(os.path.join(HERE, 'decoded.png'))

if __name__ == '__main__':
    main()
