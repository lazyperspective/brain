import numpy as np, sys
from PIL import Image
import frame as F
fr = F.Frame()
ims=[]
for t in [0.0, 1.2, 2.0, 2.8, 3.6, 5.0]:
    fr.render(t)
    ims.append((np.clip(1-np.exp(-fr.D*2.6),0,1)*255).astype(np.uint8)[60:620, 30:520])
Image.fromarray(np.concatenate(ims,1)).save('work/sil.png')
