import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter as gf
import frame as F
fr=F.Frame(); import sys; fr.render(float(sys.argv[1]))
bvis = fr.beam * (0.3 + fr.fogA)
print('beam pct', np.percentile(fr.beam,[50,90,99]), 'bvis', np.percentile(bvis,[50,90,99]))
b2 = np.clip((bvis - gf(bvis, 6)) * 5.0 + bvis * 0.6 - 0.05, 0, 0.55) * (1 - fr.aG)
print('b2', np.percentile(b2,[50,90,99]))
Image.fromarray((np.clip(np.concatenate([fr.beam/ fr.beam.max(), b2/0.55],1),0,1)*255).astype(np.uint8)).save('work/dbg.png')
