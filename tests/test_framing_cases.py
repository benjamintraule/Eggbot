"""Cas et simulation partagés (extraits de test_framing.py)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from eggbot import framing as F  # noqa: E402
from eggbot import scalecheck  # noqa: E402

REF = Image.open(os.path.join(_mocks.ROOT, "tests", "data", "reference_frame.png")).convert("RGB")
CLIENT = np.asarray(REF)[31:31 + 1311, 8:8 + 2356]
FAILS = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "ECHEC"), name, detail)
    if not ok:
        FAILS.append(name)


def simulate(cw, ch, fullscreen, title=31, border=8):
    """Capture brute d'une fenêtre dont la zone d'affichage fait cw x ch (le même jeu, rendu à cette taille)."""
    # le jeu est rendu à l'échelle de la HAUTEUR ; si la fenêtre est plus large / plus étroite, on voit plus / moins de décor sur les côtés,
    # le personnage restant au centre (jamais d'image étirée)
    k = ch / 1311
    sw = int(round(2356 * k))
    c = cv2.resize(CLIENT, (sw, ch), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    if cw > sw:
        left = (cw - sw) // 2
        c = cv2.copyMakeBorder(c, 0, 0, left, cw - sw - left, cv2.BORDER_REPLICATE)
    elif cw < sw:
        left = (sw - cw) // 2
        c = c[:, left:left + cw]
    if fullscreen:
        return Image.fromarray(c), (0, 0, cw, ch)
    raw = np.full((ch + title + border, cw + 2 * border, 3), (210, 50, 90), np.uint8)
    raw[title:title + ch, border:border + cw] = c
    return Image.fromarray(raw), (border, title, cw, ch)


CASES = [("1280x720 fenêtré", 1280, 720, False, 31, 8), ("1920x1080 plein écran", 1920, 1080, True, 0, 0),
         ("1920x1080 fenêtre maximisée (1009)", 1920, 1009, False, 31, 8), ("2560x1440 plein écran", 2560, 1440, True, 0, 0),
         ("1920x1080 à 150 % (barre de titre 46)", 1920, 1000, False, 46, 12), ("4K plein écran", 3840, 2160, True, 0, 0),
         ("1366x768 portable", 1366, 768, True, 0, 0)]

