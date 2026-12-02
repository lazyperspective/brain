"""scenes/editor.py -- 0.0 to 2.5 s, the hook.

A night editor full of this program.  In the pickup the caret types the last line, run(); Enter lands on the first
downbeat with a bell, the caret drops a line, and from the caret a ripple runs out across the page at 1700 px/s.
Every character it passes leaves the page: it flashes, goes ExtraLight, rises toward us and begins to turn, while the
camera cranes back until the page is a plain of code under a sky of floating characters.  That sky is B1, the state
scene A (the deep) begins from at 2.5 s; everything after Enter is boundaries.weightless(t), exactly.
"""
import numpy as np
from .. import boundaries as B

KEYS = [0.10, 0.17, 0.24, 0.33, 0.40]             # r u n ( ) -- slightly human, landing in the pickup before Enter


def typed_count(t):
    return int(np.searchsorted(KEYS, t, side="right"))


def state(t):
    if t < B.ENTER:                                     # the pickup: B0, with run() appearing key by key
        return B.home(t, typed=typed_count(t))
    return B.weightless(t)


def final_form(t):
    return B.weightless(t)
