"""Auto-diagnostic : la capture fonctionne-t-elle et le jeu reçoit-il les touches en arrière-plan ?"""
import time

import numpy as np

from .config import *      # noqa: F401,F403
from .ui import print      # noqa: A004
from .vision import capture_health
from . import testreport
from .winio import grab_window, hold


def _frame():
    return np.array(grab_window().convert("L")).astype(np.int16)


def run() -> None:
    ok, msg = capture_health()
    print(("OK : " if ok else "PROBLÈME : ") + msg)
    if not ok:
        testreport.verdict(testreport.FAIL, "Capture inutilisable : " + msg)
        return
    print("Test des touches dans 3 s : place ton personnage dans un endroit dégagé (il fera un pas à gauche puis à droite).")
    time.sleep(3)
    a = _frame()
    time.sleep(0.3)
    b = _frame()
    noise = float(np.abs(a - b).mean())
    best = 0.0
    for key, back in (("left", "right"), ("right", "left")):
        before = _frame()
        hold(KEYS[key], 0.35)
        time.sleep(0.2)
        best = max(best, float(np.abs(_frame() - before).mean()))
        hold(KEYS[back], 0.35)
        time.sleep(0.2)
    print(f"Variation de l'image : {best:.2f} (bruit de fond {noise:.2f})")
    if best > noise * 3 + 1.0:
        testreport.verdict(testreport.OK, "Capture correcte et le jeu reçoit bien les touches" + (" en arrière-plan." if BACKGROUND_MODE else "."))
    else:
        testreport.verdict(testreport.FAIL, "Le personnage n'a pas bougé. Si BACKGROUND_MODE = true, le jeu ignore sans doute les touches "
              "envoyées en arrière-plan : mets BACKGROUND_MODE = false (le jeu doit alors rester au premier plan). "
              "Vérifie aussi que le perso n'était pas bloqué par un mur.")
