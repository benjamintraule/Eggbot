"""Lecture de l'équipe à l'écran : oeufs + Pokémon non-oeufs (places réellement libres). Sans le jeu."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from eggbot import party  # noqa: E402

ok = True


def check(label, cond):
    global ok
    ok &= bool(cond)
    print(("OK    " if cond else "ECHEC ") + label)


ref = np.asarray(Image.open(os.path.join(os.path.dirname(__file__), "data", "reference_frame.png")).convert("RGB"))
r = party.analyse(ref)
check("capture de référence : 6 Pokémon, 0 oeuf", r["eggs"] == 0 and r["others"] == 6 and r["slots"] == 6)


def with_eggs(img, centres):
    sim = img.copy()
    y0 = int(.02 * img.shape[0]) + 60
    for cx in centres:
        sim[y0:y0 + 26, cx - 10:cx + 10] = (213, 213, 106)
        sim[y0 + 8:y0 + 16, cx - 5:cx + 2] = (156, 205, 74)
    return sim


r = party.analyse(with_eggs(ref, (350, 420)))
check("4 Pokémon + 2 oeufs : le bot compte 4 Pokémon (donc 2 places pour des oeufs, pas 5)", r["eggs"] == 2 and r["others"] == 4)
r = party.analyse(with_eggs(ref, (140, 210, 280, 350, 420)))
check("1 Pokémon + 5 oeufs", r["eggs"] == 5 and r["others"] == 1)
print("\nTOUT EST OK" if ok else "\nECHEC")
sys.exit(0 if ok else 1)
