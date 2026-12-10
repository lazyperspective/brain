"""Render one full-size still from the scene tones: python3 render_still.py out.png [mix]"""
import sys, time
import numpy as np
from PIL import Image
import render as R

t0 = time.time()
sc = np.load('work/scene.npz')
mix = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
light = sc['face'] * (1 - mix) + sc['mount'] * mix
L = R.lightness_to_L(R.to_pins(light))
L = np.clip(L + R.LJIT * 0.35, 0, None)
lin = R.shade(L)
img = R.film(lin, 0)
Image.fromarray(img).save(sys.argv[1])
print('render', time.time() - t0)
