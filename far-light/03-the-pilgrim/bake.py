"""Bake the statue G-buffer at 2x and cache it in work/."""
import time, numpy as np
from statue import bake
SC = 2
t0 = time.time()
g = bake(SC)
np.savez('work/gbuf.npz', t=g['t'], mat=g['mat'], p=g['p'].astype(np.float32), n=g['n'].astype(np.float32),
         ao=g['ao'], fl=g['fl'], rim=g['rim'])
print('baked in %.1fs' % (time.time() - t0))
