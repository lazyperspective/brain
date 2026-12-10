import sys, time
import numpy as np
from PIL import Image
import world
t = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0
out = sys.argv[2] if len(sys.argv) > 2 else 'work/still.png'
w = world.World()
t0 = time.time()
img = w.render(t, verbose=True)
print('render', time.time() - t0)
Image.fromarray(world.to8(img)).save(out)
