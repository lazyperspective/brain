import sys, os
sys.path.insert(0, '/home/user/brain/survey/10-narcissus')
from PIL import Image
import render
fis = [int(x) for x in sys.argv[2].split(',')]
ims = [Image.fromarray(render.frame(f)).resize((360, 450), Image.LANCZOS) for f in fis]
cols = min(len(ims), 4); rows = (len(ims) + cols - 1) // cols
sh = Image.new('RGB', (360 * cols, 450 * rows))
for i, im in enumerate(ims):
    sh.paste(im, ((i % cols) * 360, (i // cols) * 450))
sh.save(sys.argv[1])
