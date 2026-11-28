"""Lecture des barres d'IV sur une vraie capture (fenêtre 2358x1343) où le cadre n'est pas à la place calibrée : PV 2 était lu 0."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from eggbot import ivcheck  # noqa: E402

rgb = np.asarray(Image.open(os.path.join(os.path.dirname(__file__), "data", "iv_page_ectoplasma.png")).convert("RGB"))
vals = ivcheck.read_page(rgb)["values"]
ok = vals == [2, 30, 9, 16, 18, 18]
print(("OK    " if ok else "ECHEC ") + f"IV lus {vals} (jeu : 2, 30, 9, 16, 18, 18)")
ok2 = ivcheck._bar_x_range(rgb) == (626, 1110)
print(("OK    " if ok2 else "ECHEC ") + f"intérieur des barres {ivcheck._bar_x_range(rgb)} (attendu 626..1110)")
print("\nTOUT EST OK" if ok and ok2 else "\nECHEC")
sys.exit(0 if ok and ok2 else 1)
