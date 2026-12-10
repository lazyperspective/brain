import time, sys, numpy as np
from PIL import Image
import frame as F
t = float(sys.argv[1]) if len(sys.argv)>1 else 1.8
fr = F.Frame()
t0=time.time(); img = fr.render(t); t1=time.time()
img = fr.render(t); print('render', time.time()-t1, 'first', t1-t0)
im = (np.clip(F.tonemap(img),0,1)**(1/1.0)*255).astype(np.uint8)
Image.fromarray(im).save(f'work/ref_{t:.2f}.png')
for nm,a in [('T',fr.T),('aG',fr.aG)]:
    Image.fromarray((np.clip(a,0,1)*255).astype(np.uint8)).save(f'work/dbg_{nm}.png')
