import numpy as np, sys
from PIL import Image
import frame as F
t=float(sys.argv[1])
fr=F.Frame(); img=fr.render(t)
ref=F.tonemap(img)
R=fr.Tr*1.0; print('R max',R.max(), np.percentile(R,[50,90,99]))
a=(ref*255).astype(np.uint8)
b=(np.clip(R/R.max(),0,1)**0.5*255).astype(np.uint8); b=np.stack([b]*3,-1)
Image.fromarray(np.concatenate([a,b],1)).save('work/dbg.png')
