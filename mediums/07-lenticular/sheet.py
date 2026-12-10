import sys, os, numpy as np
os.environ.setdefault('NUMBA_NUM_THREADS', '1')
import render as R
from PIL import Image
frames = [int(a) for a in sys.argv[2].split(',')]
views, grime, table = R.load()
ims = []
for f in frames:
    im = R.render_frame(f, views, grime, table)
    im8 = Image.fromarray((im * 255 + 0.5).astype(np.uint8))
    if f in (40, 75):
        im8.save(os.path.join(R.WORK, f'{sys.argv[1]}_f{f:03d}.png'))
    ims.append(im8.resize((270, 480)))
cols = 8
rows = (len(ims) + cols - 1) // cols
o = Image.new('RGB', (cols * 275, rows * 485), 'white')
for i, im in enumerate(ims):
    o.paste(im, ((i % cols) * 275, (i // cols) * 485))
o.save(os.path.join(R.WORK, f'{sys.argv[1]}_sheet.png'))
