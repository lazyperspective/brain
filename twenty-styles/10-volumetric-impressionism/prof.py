import cProfile, pstats, os
os.environ['NUMBA_NUM_THREADS']='1'
import render
R=render.Renderer(); R.render(3.0)
cProfile.run('R.render(3.0)','work/prof.out')
p=pstats.Stats('work/prof.out'); p.sort_stats('cumtime').print_stats(18)
