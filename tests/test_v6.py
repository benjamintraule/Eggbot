"""Corrections v6 : étoile sur barre verte, bandes noires prudentes, bandeau de debug, barres d'IV retrouvées.   python tests/test_v6.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa
import cv2, numpy as np
from eggbot import shiny, framing, testreport, ivcheck
from eggbot import config as C

FAILS = []
def check(name, ok, detail=""):
    print(("OK   " if ok else "ECHEC"), name, detail)
    if not ok: FAILS.append(name)

TPL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")
tm = cv2.imread(os.path.join(TPL, "iv_shiny_map.png"), 0)
star = np.zeros(tm.shape + (3,), np.uint8)
star[tm == 255] = (255, 208, 72); star[tm == 0] = (8, 8, 24)
for name, col in (("vert citron", (176, 206, 72)), ("jaune electrique", (248, 208, 48)), ("bleu", (60, 120, 230))):
    for sc in (1.0, 0.8):
        bg = np.zeros((90, 260, 3), np.uint8); bg[:] = col
        t = cv2.resize(star, None, fx=sc, fy=sc, interpolation=cv2.INTER_NEAREST)
        t[(cv2.resize(tm, None, fx=sc, fy=sc, interpolation=cv2.INTER_NEAREST) == 128)] = col
        bg[20:20 + t.shape[0], 100:100 + t.shape[1]] = t
        s_with, _, _ = shiny.star_match(bg)
        s_without, _, _ = shiny.star_match(np.zeros_like(bg) + np.array(col, np.uint8))
        check(f"etoile sur barre {name} x{sc}", s_with >= shiny.SHINY_STAR_CONF and s_without < 0.5, f"{s_with:.2f}/{s_without:.2f}")

# bandes noires : un decor asymetrique n'est PAS une bande ; une vraie bande symetrique l'est
g = np.full((600, 1000), 120, np.uint8); g[:, :300] = 0
check("decor noir d'un seul cote : pas de recadrage", framing.detect_bars(g, symmetric=True) is None)
g = np.full((600, 1000), 120, np.uint8); g[:, :150] = 0; g[:, -150:] = 0
check("vraie bande symetrique detectee", framing.detect_bars(g, symmetric=True) == (150, 0, 700, 600))

# bandeau au-dessus de la capture
C.DEBUG_DIR = os.path.join(os.environ["EGGBOT_DATA_DIR"], "dbg"); testreport.DEBUG_DIR = C.DEBUG_DIR
img = np.full((300, 400, 3), 77, np.uint8)
path = testreport.annotate(img, "t", [], [], testreport.OK, "test")
out = cv2.imread(path)
check("bandeau ajoute au-dessus (image plus haute, capture intacte)", out.shape[0] > 300 and (out[-300:] == 77).all() or (np.abs(out[-300:].astype(int) - 77) < 1).mean() > 0.99)

# barres d'IV retrouvees par leur forme
H, W = 1343, 2358
page = np.zeros((H, W, 3), np.uint8); page[:] = (20, 30, 50)
rows = [(403 + 52 * i, 419 + 52 * i) for i in range(6)]
for a, b in rows:
    for (x0, x1) in ((621, 965), (1241, 1509)):
        cv2.rectangle(page, (x0, a), (x1, b), (200, 205, 220), 4)
bars = ivcheck.locate_bars(page)
check("barres d'IV retrouvees", bars is not None and all(abs(r[0] - e[0]) <= 3 and abs(r[1] - e[1]) <= 3 for r, e in zip(bars["rows"], rows)) and abs(bars["x1"] - 960) <= 5, str(bars and (bars["x0"], bars["x1"])))
print("\nECHECS:", FAILS or "aucun"); sys.exit(1 if FAILS else 0)
