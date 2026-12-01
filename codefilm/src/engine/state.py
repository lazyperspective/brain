"""state.py -- what a scene hands the renderer for one instant: every glyph's place and look, a camera, and a look.

GlyphState arrays are indexed by glyph id 0..N-1 (the material's particles, in codebase reading order).  Scenes build
them, blend them and hand them to render.frame().  Everything is plain numpy so states can be mixed glyph by glyph.
"""
from dataclasses import dataclass, field, replace
import numpy as np
from . import style as S


@dataclass
class Camera:
    """a pinhole camera in world pixels.  World: x right, y down, z away from the viewer; the editor page is z = 0
    and the editor camera (Camera.editor()) draws it 1:1.  `down` is a hint for the screen's down direction."""
    pos: np.ndarray
    target: np.ndarray
    down: np.ndarray = field(default_factory=lambda: np.array([0.0, 1.0, 0.0]))
    focal: float = S.CAM_D               # focal length in px: at distance `focal` one world px is one screen px
    focus: float = 0.0                   # focus distance along the view axis (0 = everything sharp)
    aperture: float = 0.0                # blur radius in px of a point at infinity when focused near (0 = no DOF)
    near: float = 40.0                   # glyphs closer than this vanish (they fade out from 2x near)
    shake: float = 0.0                   # reserved

    @staticmethod
    def editor():
        return Camera(np.array([S.W / 2, S.H / 2, -S.CAM_D]), np.array([S.W / 2, S.H / 2, 0.0]))

    def basis(self):
        f = np.asarray(self.target, float) - np.asarray(self.pos, float); f /= np.linalg.norm(f)
        r = np.cross(np.asarray(self.down, float), f); r /= np.linalg.norm(r)
        d = np.cross(f, r)
        return np.stack([r, d, f])        # rows: right, down, forward

    def project(self, P):
        """world (N,3) -> screen x, y and depth z (camera coordinates)"""
        R = self.basis(); Q = (np.asarray(P, np.float64) - np.asarray(self.pos, float)) @ R.T
        z = Q[:, 2]; zs = np.where(np.abs(z) < 1e-6, 1e-6, z)
        return S.W / 2 + self.focal * Q[:, 0] / zs, S.H / 2 + self.focal * Q[:, 1] / zs, z, Q

    def lerp(self, other, w):
        """blend two cameras (positions, targets, down vectors and lens), w in 0..1"""
        L = lambda a, b: (1 - w) * np.asarray(a, float) + w * np.asarray(b, float)
        return Camera(L(self.pos, other.pos), L(self.target, other.target), L(self.down, other.down),
                      float(L(self.focal, other.focal)), float(L(self.focus, other.focus)),
                      float(L(self.aperture, other.aperture)), float(L(self.near, other.near)))


@dataclass
class Look:
    """the frame's light: background, atmosphere, bloom and grade.  All colours display RGB 0..1."""
    bg_top: np.ndarray = field(default_factory=lambda: S.EDITOR_BG_TOP.copy())
    bg_bottom: np.ndarray = field(default_factory=lambda: S.EDITOR_BG_BOT.copy())
    bg_glow: tuple = None                # optional (x, y, radius, rgb): a soft light in the background, in screen px
    fog: np.ndarray = None               # atmospheric colour glyphs fade toward with depth (None = background colour)
    fog_density: float = 0.0             # per px of depth beyond fog_start
    fog_start: float = 1600.0
    bloom: float = 0.0                   # strength of the glow around bright glyphs
    bloom_threshold: float = 0.55        # luminance above which glyphs glow
    bloom_radius: float = 1.0            # 1 = default spread; 2 = twice as wide
    additive: float = 0.15               # 0 = glyphs occlude like paint, 1 = glyphs add like light
    occlusion: float = 4.0               # how strongly nearer glyphs win where glyphs overlap
    exposure: float = 1.0
    saturation: float = 1.0
    vignette: float = 0.0                # 0..1 darkening toward the corners
    tint: np.ndarray = None              # optional multiply on the final image

    def lerp(self, o, w):
        out = Look()
        for k in self.__dataclass_fields__:
            a, b = getattr(self, k), getattr(o, k)
            if a is None or b is None: setattr(out, k, a if w < 0.5 else b)
            elif k == "bg_glow": setattr(out, k, tuple(np.asarray(x) * (1 - w) + np.asarray(y) * w for x, y in zip(a, b)))
            else: setattr(out, k, (1 - w) * np.asarray(a, float) + w * np.asarray(b, float) if not np.isscalar(a)
                          else (1 - w) * a + w * b)
        return out


@dataclass
class GlyphState:
    """per-glyph arrays (length N) + camera + look.
    pos     (N,3) world position of the glyph's centre
    color   (N,3) display RGB 0..1
    bright  (N,)  emission multiplier (1 = the colour itself; >1 blooms)
    alpha   (N,)  opacity 0..1 (0 = not drawn)
    weight  (N,)  0 = ExtraLight, 1/3 = Regular, 5/6 = Bold, 1 = ExtraBold (continuous; dithered per glyph)
    scale   (N,)  em size relative to the editor's 11 px
    italic  (N,)  bool
    roll    (N,)  in-plane rotation in radians (billboards) or None
    u, v    (N,3) world unit vectors of the glyph's baseline and its down direction, or None for billboards facing
                  the camera.  Give them to lay text on surfaces: a page, a sphere, a ring, a facade.
    extra   optional dict of non-material glyphs (editor chrome: line numbers) with keys pos, cid, color, bright, alpha,
            weight, scale (see render.frame)
    rects   list of (corners (4,3) world, rgb, alpha) flat quads drawn behind the glyphs (current-line bar, caret)
    """
    pos: np.ndarray
    color: np.ndarray
    bright: np.ndarray
    alpha: np.ndarray
    weight: np.ndarray
    scale: np.ndarray
    italic: np.ndarray
    camera: Camera
    look: Look
    roll: np.ndarray = None
    u: np.ndarray = None
    v: np.ndarray = None
    extra: dict = None
    rects: list = None

    @property
    def n(self):
        return len(self.pos)

    def copy(self):
        c = lambda a: None if a is None else np.array(a, copy=True)
        return replace(self, pos=c(self.pos), color=c(self.color), bright=c(self.bright), alpha=c(self.alpha),
                       weight=c(self.weight), scale=c(self.scale), italic=c(self.italic), roll=c(self.roll), u=c(self.u),
                       v=c(self.v), camera=replace(self.camera), look=replace(self.look),
                       extra=None if self.extra is None else dict(self.extra), rects=None if self.rects is None else list(self.rects))


def blank(mat, camera=None, look=None):
    """every glyph at home in the editor, in its syntax colour, Regular weight"""
    n = mat.n
    return GlyphState(pos=mat.home.copy(), color=mat.syntax.copy(), bright=np.ones(n, np.float32), alpha=np.ones(n, np.float32),
                      weight=np.full(n, S.REGULAR, np.float32), scale=np.ones(n, np.float32), italic=mat.italic.copy(),
                      camera=camera or Camera.editor(), look=look or Look())


def mix(a, b, w, pos=None):
    """glyph-wise blend of two states.  w is a scalar or (N,) array in 0..1 (0 = a, 1 = b).  `pos` overrides the blended
    positions (use flights.* for paths that are more interesting than straight lines).  Camera and look blend by the
    mean of w unless they are identical objects."""
    w = np.asarray(w, np.float32); wv = w[..., None] if w.ndim else w
    L = lambda x, y: x * (1 - w) + y * w
    Lv = lambda x, y: x * (1 - wv) + y * wv
    rolla = a.roll if a.roll is not None else (np.zeros(a.n, np.float32) if b.roll is not None else None)
    rollb = b.roll if b.roll is not None else (np.zeros(b.n, np.float32) if a.roll is not None else None)
    u = v = None
    if a.u is not None or b.u is not None:                                 # blend orientations; billboards count as
        ua = a.u if a.u is not None else np.broadcast_to(a.camera.basis()[0], (a.n, 3))   # facing their own camera
        va = a.v if a.v is not None else np.broadcast_to(a.camera.basis()[1], (a.n, 3))
        ub = b.u if b.u is not None else np.broadcast_to(b.camera.basis()[0], (b.n, 3))
        vb = b.v if b.v is not None else np.broadcast_to(b.camera.basis()[1], (b.n, 3))
        u = _unit(Lv(ua, ub)); v = _unit(Lv(va, vb))
    wm = float(np.mean(w))
    cam = a.camera if a.camera is b.camera else a.camera.lerp(b.camera, wm)
    look = a.look if a.look is b.look else a.look.lerp(b.look, wm)
    return GlyphState(pos=Lv(a.pos, b.pos) if pos is None else pos, color=Lv(a.color, b.color), bright=L(a.bright, b.bright),
                      alpha=L(a.alpha, b.alpha), weight=L(a.weight, b.weight), scale=L(a.scale, b.scale),
                      italic=np.where(w < 0.5, a.italic, b.italic), camera=cam, look=look,
                      roll=None if rolla is None else L(rolla, rollb), u=u, v=v,
                      extra=a.extra if wm < 0.5 else b.extra, rects=a.rects if wm < 0.5 else b.rects)


def facing(st):
    """per glyph, how squarely it faces the camera: 1 = face on, 0 = edge on, negative = seen from behind (mirrored).
    Billboards always face the camera (1).  Use it to dim or hide the far side of a sphere or a turning page."""
    if st.u is None: return np.ones(st.n, np.float32)
    nrm = np.cross(np.asarray(st.u, np.float64), np.asarray(st.v, np.float64))   # points away from a reader
    view = np.asarray(st.pos, np.float64) - np.asarray(st.camera.pos, np.float64)
    view /= np.maximum(np.linalg.norm(view, axis=1, keepdims=True), 1e-9)
    return ((nrm * view).sum(1) / np.maximum(np.linalg.norm(nrm, axis=1), 1e-9)).astype(np.float32)


def _unit(x):
    n = np.linalg.norm(x, axis=-1, keepdims=True); return x / np.maximum(n, 1e-9)
