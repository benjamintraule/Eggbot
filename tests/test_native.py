"""Lecture NATIVE (sans redimensionnement) : IV, étoiles, HUD shiny doivent marcher à toutes les tailles.   python tests/test_native.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from eggbot import framing as F  # noqa: E402
from eggbot import hudshiny, ivcheck  # noqa: E402
import test_framing_cases as T  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "ECHEC"), name, detail)
    if not ok:
        FAILS.append(name)


TPL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")
page = cv2.imread(os.path.join(TPL, "iv_page.png"), cv2.IMREAD_GRAYSCALE)

for name, cw, ch, fs, title, border in T.CASES:
    raw, box = T.simulate(cw, ch, fs, title, border)
    g = F.make_geometry(raw.size, box)
    nat = F.normalize_native(raw, g)
    arr = np.asarray(nat)
    ox, oy = int(round(F.REF_ORIGIN[0] / g.scale)), int(round(F.REF_ORIGIN[1] / g.scale))
    # 1. aucun rééchantillonnage : les pixels de la zone de jeu sont ceux de la capture brute, à l'identique
    same = np.array_equal(arr[oy:oy + g.ch, ox:ox + g.cw], np.asarray(raw)[g.cy:g.cy + g.ch, g.cx:g.cx + g.cw])
    check(f"pixels intacts : {name}", same)
    # 2. mêmes proportions que le repère de référence : les zones en fraction restent valables
    ow, oh = g.out_size
    check(f"proportions de référence : {name}", abs(arr.shape[1] / arr.shape[0] - ow / oh) < 0.004, f"{arr.shape[1]}x{arr.shape[0]}")
    # 3. un modèle posé à une fraction donnée est retrouvé, à l'échelle 1/échelle (ce que cherchent déjà IV / étoiles)
    canvas = np.full(arr.shape[:2], 90, np.uint8)
    s = 1.0 / g.scale
    t = cv2.resize(page, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    fx, fy = 0.10, 0.20
    x, y = int(fx * canvas.shape[1]), int(fy * canvas.shape[0])
    canvas[y:y + t.shape[0], x:x + t.shape[1]] = t
    ivcheck._scale_hint = None
    sc, found = ivcheck._search(canvas, page, 0.7)
    check(f"modèle IV retrouvé sans redimensionner : {name}", sc > 0.8 and abs(found - s) <= 0.04, f"score {sc:.2f}, échelle {found:.2f} (attendue {s:.2f})")
    # 4. HUD shiny : même résultat sur la capture native et sur la capture ramenée
    old = hudshiny.scan(np.asarray(F.normalize(raw, g).convert("RGB")))
    new = hudshiny.scan(np.asarray(nat.convert("RGB")))
    check(f"HUD shiny identique natif / ramené : {name}", old["slots"] == new["slots"] and old["stars"] == new["stars"], f"{old} / {new}")

print("\nTOUT EST OK" if not FAILS else f"\n{len(FAILS)} ECHEC(S) : {FAILS}")
sys.exit(1 if FAILS else 0)
