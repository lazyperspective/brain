"""state.py -- what a scene hands the renderer for one instant: every glyph's place and light, a camera, and a look.

ORIGIN's state is physical.  A glyph emits light (`emit`, scene-linear RGB radiance, unbounded), may absorb it
(`absorb`, the optical depth of a dust glyph's ink), and may be lit by its neighbours (`albedo`, how much of the light
around it the glyph scatters back toward the camera).  `prev` is where the glyph was half a frame ago: the renderer
smears each glyph along that path, so motion blur is true and per glyph.
"""
from dataclasses import dataclass, field, replace
import numpy as np
from . import style as S


@dataclass
class Camera:
    """a pinhole camera in world px.  World: x right, y down, z away.  `roll` turns the frame about the view axis.
    Depth of field: `focus` is the in-focus distance, `aperture` the circle-of-confusion radius in px of a point at
    infinity.  The bokeh is anamorphic: an upright oval."""
    pos: np.ndarray
    target: np.ndarray
    roll: float = 0.0
    focal: float = 1700.0
    focus: float = 0.0
    aperture: float = 0.0
    near: float = 30.0

    def basis(self):
        f = np.asarray(self.target, float) - np.asarray(self.pos, float); f /= np.linalg.norm(f)
        up = np.array([0.0, 1.0, 0.0]) if abs(f[1]) < 0.999 else np.array([0.0, 0.0, 1.0])
        r = np.cross(up, f); r /= np.linalg.norm(r); d = np.cross(f, r)
        c, s = np.cos(self.roll), np.sin(self.roll)
        return np.stack([c * r + s * d, c * d - s * r, f])               # rows: right, down, forward

    def project(self, P):
        """world (N,3) -> screen x, y and view depth z"""
        R = self.basis(); Q = (np.asarray(P, np.float64) - np.asarray(self.pos, float)) @ R.T
        z = Q[:, 2]; zs = np.where(np.abs(z) < 1e-6, 1e-6, z)
        f = self.focal * S.K
        return S.W / 2 + f * Q[:, 0] / zs, S.H / 2 + f * Q[:, 1] / zs, z


@dataclass
class Look:
    """the light of the frame: the medium the glyphs shine through, the lens they are seen with, and the grade"""
    exposure: float = 1.0
    haze: float = 0.0                       # ambient participating medium: how much glyph light scatters toward the lens
    haze_gas: float = 0.0                   # extra scattering where gas glyphs are dense (the nebula is its own haze)
    haze_color: np.ndarray = field(default_factory=lambda: np.array([1.0, 1.0, 1.0], np.float32))
    rays: float = 0.0                       # strength of the radial (god ray) scattering from the light sources
    ray_decay: float = 0.985                # per quarter-res px along a ray
    ray_occlusion: float = 0.06             # how strongly dust along a ray shadows it (per quarter-res px)
    ray_threshold: float = 4.0              # soft cap on the ray source (light buffer units)
    lights: list = field(default_factory=list)   # [(world position (3,), weight)] the sources rays stream from
    irradiance: float = 0.0                 # how strongly glyphs light each other (times each glyph's albedo)
    dust: float = 1.0                       # scale on dust absorption
    dust_body: float = 4.0                  # diffuse optical depth carried around each dust glyph's letters
    glare: float = 0.06                     # lens glare (bloom), energy-conserving fraction
    streak: float = 0.0                     # anamorphic streaks on hot glyphs
    streak_threshold: float = 4.0
    halation: float = 0.0                   # red-orange film glow around highlights
    halation_threshold: float = 1.0
    ca: float = 0.0                         # lateral chromatic aberration at the frame's edge, in px
    grain: float = 0.0                      # film grain amplitude
    vignette: float = 0.25
    sky: float = 0.0                        # unresolved starlight: far glyphs' light, blurred wide into a glow
    sky_tint: np.ndarray = field(default_factory=lambda: np.array([1.0, 1.0, 1.0], np.float32))
    max_em: float = 700.0                   # glyphs bigger than this on screen (px em) fade out: no giant letters
    saturation: float = 1.0
    lift: np.ndarray = field(default_factory=lambda: np.array([0.0012, 0.0016, 0.0030], np.float32))   # blue-black floor
    warm: float = 0.0                       # split-tone: warm highlights, teal shadows

    def lerp(self, o, w):
        out = replace(self)
        for k in self.__dataclass_fields__:
            a, b = getattr(self, k), getattr(o, k)
            if k == "lights": setattr(out, k, a if w < 0.5 else b)
            elif np.isscalar(a): setattr(out, k, (1 - w) * a + w * b)
            else: setattr(out, k, (1 - w) * np.asarray(a, np.float32) + w * np.asarray(b, np.float32))
        return out


@dataclass
class Frame:
    """per-glyph arrays (length N, or any subset the scene chooses to hand over) + camera + look.
    pos     (N,3) world position of the glyph's centre now; prev (N,3) half a frame earlier (the shutter)
    emit    (N,3) scene-linear radiance (colour * brightness; 0 = dark)
    absorb  (N,)  optical depth of the glyph's ink (dust); 0 for pure emitters
    albedo  (N,)  fraction of the surrounding glyph light the glyph sends back (lit gas and dust)
    weight  (N,)  0 = ExtraLight .. 1 = ExtraBold, dithered per glyph between the seven weights
    scale   (N,)  em size relative to 11 world px
    roll    (N,)  in-plane rotation (radians) or None
    cid, italic, hash: the characters themselves (from the material)
    """
    pos: np.ndarray
    prev: np.ndarray
    emit: np.ndarray
    absorb: np.ndarray
    albedo: np.ndarray
    weight: np.ndarray
    scale: np.ndarray
    roll: np.ndarray
    cid: np.ndarray
    italic: np.ndarray
    hash: np.ndarray
    camera: Camera
    prev_camera: Camera
    look: Look
    t: float = 0.0
    front: np.ndarray = None                 # (N,) bool: emitters never hidden by dust (a surface's own light)
    sky: np.ndarray = None                   # (N,) how much of each glyph's light also feeds the sky glow
    seed: int = None                         # grain seed (defaults to the frame index of t)
    u: np.ndarray = None                     # (N,3) for glyphs lying on a surface: baseline direction (NaN = billboard)
    v: np.ndarray = None                     # (N,3) their down direction
    ray: np.ndarray = None                   # (N,) how much of each glyph's light feeds the god rays
