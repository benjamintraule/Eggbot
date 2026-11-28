"""Les tests du HUD donnent un VERDICT clair et une image annotée.   python tests/test_reports.py"""
import contextlib
import glob
import io
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from unittest import mock  # noqa: E402

from eggbot import config as C  # noqa: E402
from eggbot import hudshiny, ivcheck, scalecheck, shiny, shinyhunt, vision  # noqa: E402

FAILS = []
TPL = os.path.join(_mocks.ROOT, "templates")
DATA = os.path.join(_mocks.ROOT, "tests", "data")


def check(name, ok, detail=""):
    print(("OK   " if ok else "ECHEC"), name, detail)
    if not ok:
        FAILS.append(name)


def run(fn, *, grab=None, patches=()):
    """Lance un test du HUD sans attendre ; renvoie (dernière ligne écrite, nombre d'images annotées créées)."""
    before = set(glob.glob(os.path.join(C.DEBUG_DIR, "*.png")))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), mock.patch("time.sleep", lambda *_: None):
        stack = contextlib.ExitStack()
        for p in patches:
            stack.enter_context(p)
        with stack:
            fn()
    lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
    new = set(glob.glob(os.path.join(C.DEBUG_DIR, "*.png"))) - before
    return lines[-1], sorted(new)


def blank(w=1933, h=1112):
    return np.full((h, w, 3), 40, np.uint8)


# ---- IV : écran vide -> ECHEC ; page synthétique (titre + « Parfait ») -> OK
last, imgs = run(ivcheck.check_now, patches=[mock.patch.object(ivcheck, "_grab", lambda: blank())])
check("IV : écran sans page -> [ECHEC]", last.startswith("[ECHEC]"), last[:70])
check("IV : image annotée créée", len(imgs) == 1 and os.path.getsize(imgs[0]) > 1000)

frame = blank()
H, W = frame.shape[:2]
page = cv2.imread(os.path.join(TPL, "iv_page.png"), cv2.IMREAD_GRAYSCALE)
x, y = int(C.IV_PAGE_REGION[0] * W) + 30, int(C.IV_PAGE_REGION[1] * H) + 30
t = cv2.resize(page, None, fx=0.8, fy=0.8, interpolation=cv2.INTER_AREA)
frame[y:y + t.shape[0], x:x + t.shape[1]] = t[..., None]
last, imgs = run(ivcheck.check_now, patches=[mock.patch.object(ivcheck, "_grab", lambda: frame)])
check("IV : page reconnue -> pas d'[ECHEC]", not last.startswith("[ECHEC]"), last[:90])
img = cv2.imread(imgs[0])
check("IV : image annotée = bandeau + cadres (couleurs vive présentes)", img is not None and img.shape[:2] in (frame.shape[:2], (1343, 2358)) and (img[..., 1] > 200).any())      # page IV : image annotée = la page ramenée à la taille de référence

# ---- Page Résumé / HUD shiny / combat / Oh ? : écran vide -> ECHEC avec image
for label, fn, patches in [
    ("Résumé", shiny.check_now, [mock.patch.object(shiny, "grab_native", lambda: Image.fromarray(blank()))]),
    ("HUD shiny", hudshiny.check_now, [mock.patch.object(hudshiny, "grab_native", lambda: Image.fromarray(blank()))]),
    ("Combat", shinyhunt.check_now, [mock.patch.object(ivcheck, "_grab", lambda: blank())]),
    ("Sexe", ivcheck.gender_now, [mock.patch.object(ivcheck, "_grab", lambda: blank())]),
]:
    last, imgs = run(fn, patches=patches)
    check(f"{label} : écran vide -> [ECHEC] + image", last.startswith("[ECHEC]") and len(imgs) == 1, last[:70])

# ---- « Oh ? » : vraie capture -> [OK] ; capture sans la boîte -> [ECHEC]
def ref_frame(name):
    im = np.array(Image.open(os.path.join(DATA, name)).convert("RGB"))[17:]
    s = 1311 / im.shape[0]
    return Image.fromarray(cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC))


for name, want in (("oh_frame.webp", "[OK]"), ("no_oh_frame.webp", "[ECHEC]")):
    img = ref_frame(name)
    last, imgs = run(vision.hatch_now, patches=[mock.patch.object(vision, "grab_window", lambda i=img: i)])
    check(f"Oh ? : {name} -> {want} + image", last.startswith(want) and len(imgs) == 1, last[:70])

# ---- Échelle : écran vide -> [ECHEC]
last, imgs = run(scalecheck.run, patches=[mock.patch.object(scalecheck, "grab_window", lambda: Image.fromarray(blank())),
                                          mock.patch.object(scalecheck, "current_geometry", lambda: __import__("eggbot.framing", fromlist=["x"]).make_geometry((1933, 1112)))])
check("Échelle : rien reconnu -> [ECHEC]", last.startswith("[ECHEC]"), last[:70])

print("\nTOUT EST OK" if not FAILS else f"\n{len(FAILS)} ECHEC(S) : {FAILS}")
sys.exit(1 if FAILS else 0)
