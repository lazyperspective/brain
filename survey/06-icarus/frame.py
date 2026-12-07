"""One full frame: cached G-buffer -> dithered composite -> HUD."""
import numpy as np
import rig, compose, hud


def make(t, gb, info=None):
    if info is None:
        _, _, info = rig.build(t)
    st = hud.story(t)
    base, aux = compose.compose(t, gb, info, st)
    return hud.draw(base, t, info), base
