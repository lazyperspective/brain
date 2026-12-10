import sys, time, numpy as np
from PIL import Image
import render
R = render.Renderer()
ims = []
for t in [float(x) for x in sys.argv[1:]]:
    t0 = time.time(); im = R.render(t); print(t, round(time.time() - t0, 2), flush=True)
    ims.append(Image.fromarray(im).resize((360, 640)))
w = Image.new('RGB', (360 * len(ims), 640))
for k, im in enumerate(ims): w.paste(im, (360 * k, 0))
w.save('work/sheet.png')
