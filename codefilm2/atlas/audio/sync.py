#!/usr/bin/env python3
"""sync.py -- read the picture's own clock: every event the score must hit, taken from the scenes' code, not guessed.

  python audio/sync.py      -> plan/sync.json

The scenes are deterministic functions of t, so their key moments are constants or can be computed: when the rain's
lines hit the water, when the whale's snout passes through the bait ball, the horse's footfalls, the stones' fall,
each firework's launch and burst, and each row of the editor landing in the return.  score.py reads sync.json.
"""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); PROJ = os.path.dirname(HERE); sys.path.insert(0, PROJ)


def events():
    from src import timeline as TL, boundaries as B
    from src.scenes import deep, menagerie as MN, menagerie_rig as RG, abstraction as AB, cathedral as CA, return_ as RT
    m = B.mat(); ev = {}
    # ---- the deep ---------------------------------------------------------------------------------------------------
    c = deep.cast(); hit = c["tau"] + c["fall"]
    key = m.file.astype(np.int64) * 100000 + m.line; _, first = np.unique(key, return_index=True)
    lh = np.sort(hit[first]); lh = lh[(lh > 2.5) & (lh < 4.5)]
    ev["rain_hits"] = [round(float(x), 4) for x in lh]                       # one per line of code reaching the water
    ev["rain_peak"] = round(float(np.median(lh)), 3)
    ts = np.arange(5.5, 7.6, 0.005); bc = deep.bait_center()
    d = np.linalg.norm(deep.snout(ts) - bc[None], axis=1)
    ev["lunge"] = round(float(ts[np.argmin(d)]), 3)                          # the snout through the bait ball
    ev["whale_calls"] = list(deep.CALLS)
    ev["manta"] = 5.5
    ev["eye_in"], ev["eye_out"] = deep.EYE_IN, deep.EYE_OUT
    ev["breach"] = round(float(deep.T_BREACH), 3)                            # the snout breaks the surface
    ev["splash"] = 9.85
    # ---- the menagerie ------------------------------------------------------------------------------------------------
    ev["morphs"] = [dict(t=b, name=n, flight=MN.FLIGHT) for b, n in zip(MN.BEATS, MN.NAMES)]
    hooves = []
    for leg, off in RG.GALLOP.items():                                       # footfalls: stance starts at phase 0
        for k in range(-1, 4):
            tf = 11.5 - 0.13 + (off + k) / RG.GALLOP_F
            if 11.5 <= tf < MN.BEATS[1] - MN.FLIGHT: hooves.append((round(tf, 4), leg))
    ev["hooves"] = sorted(hooves)
    ev["stag_head_up"] = RG.HEAD_UP
    # ---- abstraction ----------------------------------------------------------------------------------------------------
    ev["drop"] = AB.DROP; ev["wind"] = list(AB.WIND); ev["evert"] = AB.EVERT; ev["unroll"] = list(AB.UNROLL)
    ev["roll"] = list(AB.ROLL); ev["fold"] = list(AB.FOLD); ev["dive"] = list(AB.DIVE)
    # ---- the cathedral --------------------------------------------------------------------------------------------------
    ev["organ_bars"] = [TL.bar_time(n) for n in range(12, 19)]
    ev["trace"] = CA.T_TRACE
    ev["projected_whale"] = [26.45, 27.5]
    ev["stones_fall"] = [CA.T_STONES, CA.T_STONES + 0.32 + 0.42]
    ev["stones_rebuild"] = [29.0, 29.0 + 0.32 + 0.4]
    ev["glass"] = CA.T_GLASS; ev["xray"] = CA.T_XRAY; ev["climb"] = CA.T_CLIMB; ev["finale"] = CA.T_FINALE
    ev["fireworks"] = [dict(launch=round(b[0] - 0.5, 3), burst=b[0], radius=b[3]) for b in CA.BURSTS]
    # ---- the return -------------------------------------------------------------------------------------------------------
    P = RT._plan(); ln = P["ln"]
    rows = {}
    for l in np.unique(ln[m.viewport]):
        r = int(P["rowl"][l]); n = int((ln == l).sum())
        if r >= 0: rows[r] = (round(float(P["t_land"][l]), 4), n)
    ev["return_rows"] = [dict(row=r, t=v[0], glyphs=v[1]) for r, v in sorted(rows.items())]
    other = sorted(set(round(float(P["t_land"][l]), 3) for l in np.unique(ln[~m.viewport])))
    ev["return_offscreen"] = other
    ev["return_peel"] = [round(float(P["t_dep"].min()), 3), round(float(P["t_dep"].max()), 3)]
    ev["return_caret"] = round(float(P["t_land"][P["last"]]), 3) if P["last"] >= 0 else None
    return ev


if __name__ == "__main__":
    ev = events()
    json.dump(ev, open(os.path.join(PROJ, "plan", "sync.json"), "w"), indent=1)
    for k, v in ev.items():
        s = json.dumps(v); print("%-18s %s" % (k, s[:150] + ("..." if len(s) > 150 else "")))
