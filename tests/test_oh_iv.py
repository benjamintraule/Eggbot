"""« Oh ? » d'une éclosion et valeur des barres d'IV sur un autre PC (Parsec, couleurs plus ternes).   python tests/test_oh_iv.py

tests/data/oh_frame.webp    : capture réelle du nouveau PC, boîte « Oh ? » affichée.
tests/data/no_oh_frame.webp : capture réelle du nouveau PC, menu Équipe (aucun « Oh ? »).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from eggbot import config as C  # noqa: E402
from eggbot import ivcheck  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "ECHEC"), name, detail)
    if not ok:
        FAILS.append(name)


DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
TPL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")


def client_at_reference(name):
    """Capture ramenée comme le fait le bot (framing.py) : zone de jeu sans la barre de titre, mise à l'échelle d'après la HAUTEUR (1311 px)."""
    im = cv2.imread(os.path.join(DATA, name), cv2.IMREAD_GRAYSCALE)
    if im is None:                                           # opencv sans webp : on passe par Pillow
        from PIL import Image
        im = np.array(Image.open(os.path.join(DATA, name)).convert("L"))
    client = im[17:]                                         # barre de titre de Parsec
    s = 1311 / client.shape[0]
    return cv2.resize(client, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)


def score(img, tpl_name):
    tpl = cv2.imread(os.path.join(TPL, tpl_name), cv2.IMREAD_GRAYSCALE)
    return float(cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED).max())


# ---------- « Oh ? »
pos, neg = client_at_reference("oh_frame.webp"), client_at_reference("no_oh_frame.webp")
need = C.TEMPLATE_CONF.get(C.HATCH_TEMPLATE, C.CONFIDENCE)
check("template « Oh ? » configuré", C.HATCH_TEMPLATE == "hatch_oh.png" and os.path.exists(os.path.join(TPL, C.HATCH_TEMPLATE)))
s_pos, s_neg = score(pos, C.HATCH_TEMPLATE), score(neg, C.HATCH_TEMPLATE)
check("« Oh ? » vu sur la capture du nouveau PC", s_pos >= need, f"(score {s_pos:.2f}, seuil {need:.2f})")
check("pas de « Oh ? » sur le menu Équipe", s_neg < need - 0.2, f"(score {s_neg:.2f})")
s_old = score(pos, "hatch_text.png")
print(f"     (info) ancienne image de TOUTE la boîte : {s_old:.2f} pour un seuil de {C.CONFIDENCE:.2f} -> manquait l'éclosion : {'oui' if s_old < C.CONFIDENCE else 'non'}")
check("l'ancien template aurait raté l'éclosion (raison du changement)", s_old < C.CONFIDENCE)

# ---------- barres d'IV
H, W = 1311, 2356
top, bottom = C.IV_STAT_ROWS
from eggbot import layout  # noqa: E402
PAN = layout.Panel.legacy((H, W))          # la page est centrée et à l'échelle de la hauteur
x0, x1 = int(PAN.x(C.IV_BAR_X[0])), int(PAN.x(C.IV_BAR_X[1]))
wanted = [0, 6, 15, 24, 30, 12]


def page(fill, track=(45, 52, 66)):
    rgb = np.zeros((H, W, 3), np.uint8)
    rgb[:] = (20, 24, 32)
    for k, v in enumerate(wanted):
        y = int(PAN.y(top + (bottom - top) * (k + 0.5) / 6))
        rgb[y - 4:y + 5, x0:x1 + 1] = track
        rgb[y - 4:y + 5, x0:x0 + round((x1 - x0 + 1) * v / 31)] = fill
    return rgb


for label, fill in (("couleurs vives", (60, 200, 120)), ("couleurs ternes (compression vidéo)", (95, 125, 105)), ("très ternes", (110, 118, 128))):
    got = ivcheck._bar_values(page(fill), [False] * 6)
    check(f"barres d'IV lues : {label}", got == wanted, f"{got}")
got = ivcheck._bar_values(page((95, 125, 105)), [True, False, False, False, False, True])
check("« Parfait » = 31, les autres barres restent lues", got == [31, 6, 15, 24, 30, 31], f"{got}")
diag = []
ivcheck._bar_values(page((95, 125, 105)), [False] * 6, diag)
check("diagnostic fourni au test « Lecture des IV »", len(diag) == 6 and "piste vide" in diag[0])

print()
print("TOUT EST OK" if not FAILS else f"{len(FAILS)} échec(s) : {FAILS}")
sys.exit(1 if FAILS else 0)
