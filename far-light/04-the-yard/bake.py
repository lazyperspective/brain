"""Bake the static structure tones at 1x with edge supersampling; cache in work/bake.npz."""
import time, numpy as np
from scene import bake
t0 = time.time()
g = bake(1.0, sub=5)
np.savez('work/bake.npz', **g)
print('baked in %.1fs' % (time.time() - t0))
