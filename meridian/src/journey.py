"""journey.py -- the one camera of MERIDIAN: where it looks, how fast it flies, and where every world is on screen.

The camera never cuts.  Its orientation (yaw, pitch, roll) and its lens (focal length) are each a sum of smootherstep
transitions over film time, so every angle is C2 (smootherstep has zero first and second derivatives at both ends)
and never overshoots: no wobble, no hunting.  Every transition is listed in ORIENT with the reason for the move.
The angles return to their opening values before the last frame, so the loop is seamless.

Each world flies its own Path in its own coordinates (metres, or kilometres at the edge of space): a speed and a
heading, both sums of smootherstep transitions, integrated once on a fine grid and interpolated by a cubic spline,
so position, velocity and acceleration are continuous.  The glacier and the volcanic coast share one path and one
set of coordinates (the cave opens onto the beach), as do the film's last seconds and its first.

The film's frame k shows film time k/30, except the last frame, which shows the first frame's instant again: the
loop closes on a picture identical to frame 0.
"""
import functools
import numpy as np
from scipy.interpolate import CubicSpline
from .engine import style as S
from .engine.camera import Camera

FPS = S.FPS
NFRAMES = S.NFRAMES
LAST = (NFRAMES - 1) / FPS                        # the last frame is film time 0 again


def sss(x):
    x = np.clip(x, 0.0, 1.0); return x * x * x * (x * (6 * x - 15) + 10)


class Track:
    """base + sum of smootherstep steps: [(t0, t1, delta), ...]"""

    def __init__(self, base, steps):
        self.base, self.steps = float(base), [(float(a), float(b), float(d)) for a, b, d in steps]

    def __call__(self, t):
        v = self.base
        for a, b, d in self.steps:
            v = v + d * sss((np.asarray(t, np.float64) - a) / (b - a))
        return v

    def end(self):
        return self.base + sum(d for _, _, d in self.steps)


# ---- where the camera looks (film time).  Each step: (start, end, change) -- why
ORIENT = dict(
    yaw=Track(0.0, [
        (0.4, 2.0, 36.0),       # we turn to the frozen waterfall to read it (the macro)
        (2.3, 4.6, -30.0),      # and back toward the mouth as the sunrise floods the cave with gold
        (5.0, 7.0, -6.0),       # and straighten up to fly out of the mouth
        (9.3, 11.4, 34.0),      # over the surf, turning right toward the lava delta for the wave strike
        (12.4, 14.2, 8.0),      # following the steam plume up
        (15.6, 18.4, 26.0),     # the terraces: a slow pan along the hillside as the sun breaks through
        (18.6, 21.0, 12.0),     # banking out over the valley
        (22.4, 25.6, -22.0),    # the salt flat: turning to find the flamingos
        (26.2, 28.4, -18.0),    # and toward the sunset as they fly
        (28.8, 30.0, 12.0),     # the canyon's first curve
        (29.3, 30.3, 22.0),     # a glance right, at the line a beam writes on the wall (the macro)
        (30.7, 31.6, -22.0),    # and back along the slot
        (30.9, 32.6, -20.0),    # the second curve, the other way
        (32.6, 34.0, 18.0),     # the third, rushing
        (36.0, 38.6, -28.0),    # the kelp forest: drifting left between the stalks
        (38.8, 41.0, 40.0),     # following the whale shark as it glides past
        (44.0, 46.4, -24.0),    # the city: round the corner to the sign
        (46.6, 48.6, 20.0),     # into the gap between the two towers
        (52.0, 55.6, 16.0),     # the edge of space: panning along the limb to the dawn
        (56.2, 58.6, -74.0),    # and coming home: the turn back to the glacier's line
        ]),
    pitch=Track(0.0, [
        (2.2, 4.2, 7.0),        # up at the cathedral as the shaft of gold floods it
        (4.6, 6.6, -7.0),       # level again for the mouth
        (7.2, 8.6, -9.0),       # down onto the wave crest (the macro)
        (9.0, 10.6, 11.0),      # back up for the strike
        (12.6, 14.4, 12.0),     # up into the steam plume
        (14.4, 16.2, -26.0),    # down through the mist onto the terraces (macro on a hedge)
        (16.6, 18.6, 12.0),     # lift to see the hillside light up line by line
        (19.0, 21.0, -40.0),    # tipping down as the terraces flatten into a mirror
        (21.2, 23.8, 40.0),     # the salt flat: from the mirror up to the horizon, skimming
        (25.4, 27.4, 18.0),     # following the flamingos up
        (27.8, 29.4, -4.0),     # into the canyon
        (29.6, 31.4, 8.0),      # up at the beams
        (32.2, 35.2, 64.0),     # the rush: up through the opening into the blinding sky
        (35.0, 37.6, -78.0),    # the sky is water: the camera tips back down into the kelp forest
        (40.6, 43.0, 52.0),     # following the bubbles up
        (43.0, 45.6, -48.0),    # the bubbles are city lights: down to the street
        (46.6, 48.0, -26.0),    # the dive between the towers
        (48.0, 50.6, 64.0),     # and the climb, up into the clouds
        (50.8, 53.0, -50.0),    # above the clouds: level with the curve of the Earth
        (54.6, 56.6, 4.0),      # lifting a little as the dawn line races toward us
        (56.6, 58.4, -42.0),    # the descent into the dawn light, through the clouds
        (58.4, 59.95, 38.0),    # pulling out of the dive into the cave
        ]),
    roll=Track(0.0, [
        (9.3, 10.4, -4.0), (10.4, 11.6, 4.0),          # the bank of the turn to the lava
        (15.6, 17.0, -3.0), (17.0, 18.6, 3.0),
        (29.0, 30.0, -5.0), (30.0, 31.4, 10.0), (31.4, 32.8, -9.0), (32.8, 34.0, 4.0),   # the canyon's curves
        (38.8, 39.9, -4.0), (39.9, 41.0, 4.0),          # following the whale shark
        (46.6, 47.4, -6.0), (47.4, 48.6, 6.0),          # the dive
        (56.4, 57.4, 4.0), (57.4, 58.6, -4.0),
        ]),
    focal=Track(860.0, [
        (6.0, 7.6, 180.0),      # out of the cave: a longer lens for the coast
        (13.6, 15.0, 120.0),    # terraces: longer still
        (20.6, 21.8, -160.0),   # salt flat
        (27.4, 28.6, -230.0),   # canyon: wide, to hold both walls
        (34.6, 35.8, 120.0),    # kelp
        (42.6, 43.8, 20.0),     # city
        (50.6, 51.8, 100.0),    # space
        (57.0, 59.0, -150.0),   # home: the cave's lens
        ]),
)


def orientation(t):
    return tuple(float(ORIENT[k](t)) for k in ("yaw", "pitch", "roll", "focal"))


class Path:
    """a flight in a world's own coordinates: speed (units/s) and heading (yaw, pitch in degrees) over [t0, t1],
    passing through p_ref at t_ref"""

    def __init__(self, t0, t1, t_ref, p_ref, speed, hyaw, hpitch, hz=400):
        t = np.arange(t0, t1 + 1.0 / hz, 1.0 / hz)
        y, p = np.radians(hyaw(t)), np.radians(hpitch(t))
        v = speed(t)[:, None] * np.stack([np.sin(y) * np.cos(p), np.sin(p), np.cos(y) * np.cos(p)], -1)
        x = np.concatenate([np.zeros((1, 3)), np.cumsum(0.5 * (v[1:] + v[:-1]) / hz, axis=0)])
        x0 = np.array([np.interp(t_ref, t, x[:, k]) for k in range(3)])
        self.spline = CubicSpline(t, x - x0 + np.asarray(p_ref, np.float64)[None], axis=0)
        self.t0, self.t1 = t0, t1

    def __call__(self, t):
        return self.spline(np.clip(t, self.t0, self.t1))


def camera(path, t_local, t_film, focus=10.0, aperture=0.0, yaw_offset=0.0):
    yaw, pitch, roll, focal = orientation(t_film)
    return Camera(np.asarray(path(t_local), np.float64), yaw + yaw_offset, pitch, roll, focal, focus, aperture)
