"""Le bot doit voir la même chose quelle que soit la taille de la fenêtre / de l'écran.   python tests/test_framing.py"""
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

# 1. l'image ramenée a toujours la hauteur de référence et le contenu d'origine
for name, cw, ch, fs, title, border in CASES:
    raw, box = simulate(cw, ch, fs, title, border)
    g = F.make_geometry(raw.size, box)
    out = F.normalize(raw, g)
    check(f"hauteur de référence : {name}", out.height == F.REF_WINDOW[1], f"{out.size}")
    oc = np.asarray(out)[31:31 + g.rh, 8:8 + g.rw].astype(int)
    rc = cv2.resize(CLIENT, (2356, 1311), interpolation=cv2.INTER_AREA).astype(int)
    common = min(g.rw, 2356) - 200                       # zone commune, centrée (les bords peuvent différer : décor étendu ou rogné)
    o0, r0 = (g.rw - common) // 2, (2356 - common) // 2
    err = float(np.abs(oc[:, o0:o0 + common] - rc[:, r0:r0 + common]).mean())
    check(f"contenu fidèle : {name}", err < 3.0, f"écart moyen {err:.2f}")
    roi = (900, 300, 400, 300)
    d = float(np.abs(np.asarray(F.normalize_roi(raw, g, roi)).astype(int) - np.asarray(out.crop((900, 300, 1300, 600))).astype(int)).mean())
    check(f"zone partielle identique : {name}", d < 3.5, f"écart {d:.2f}")

# 2. la fenêtre d'origine n'est pas touchée (aucune perte de vitesse ni de précision)
g = F.make_geometry(REF.size, (8, 31, 2356, 1311))
check("fenêtre de référence : identité", g.is_identity and F.normalize(REF, g) is REF)

# 3. un élément connu (Centre Pokémon) est retrouvé à l'échelle 1.0 sur TOUTES les tailles
for name, cw, ch, fs, title, border in CASES:
    raw, box = simulate(cw, ch, fs, title, border)
    gray = np.asarray(F.normalize(raw, F.make_geometry(raw.size, box)).convert("L"))
    res = dict((n, (s, sc)) for n, s, sc in scalecheck.analyse(gray))
    s, sc = res["pokecenter.png"]
    check(f"Centre Pokémon à l'échelle 1.0 : {name}", abs(s - 1.0) <= 0.06 and sc > 0.85, f"échelle {s} confiance {sc:.2f}")

# 3b. le personnage reste au centre : sur une fenêtre plus large, le Centre Pokémon se décale exactement de center_shift()
pc = cv2.imread(os.path.join(_mocks.ROOT, "templates", "pokecenter.png"), cv2.IMREAD_GRAYSCALE)


def where(gray):
    r = cv2.matchTemplate(gray, pc, cv2.TM_CCOEFF_NORMED)
    return cv2.minMaxLoc(r)[3][0]


x_ref = where(np.asarray(REF.convert("L")))
for name, cw, ch, fs, title, border in (("1920x1009", 1920, 1009, False, 31, 8), ("1920x1080 + large (21:9 simulé 2560x1080)", 2560, 1080, True, 0, 0)):
    raw, box = simulate(cw, ch, fs, title, border)
    g = F.make_geometry(raw.size, box)
    x_new = where(np.asarray(F.normalize(raw, g).convert("L")))
    shift = (g.rw - F.REF_CLIENT[0]) / 2
    check(f"décalage du centre prévu : {name}", abs((x_new - x_ref) - shift) <= 6, f"mesuré {x_new - x_ref}, prévu {shift:.0f}")

# 4. conversions de coordonnées (clics) : aller-retour exact
raw, box = simulate(1920, 1080, True)
g = F.make_geometry(raw.size, box)
x, y = F.frame_to_raw(g, 1186, 700)
bx, by = F.raw_to_frame(g, x, y)
check("conversion aller-retour", abs(bx - 1186) < 1e-6 and abs(by - 700) < 1e-6)
rx, ry = F.frac_to_raw(g, 0.5, 0.5)
ow, oh = g.out_size
exp = ((ow / 2 - 8) / g.scale, (oh / 2 - 31) / g.scale)          # les fractions du bot sont celles de la fenêtre entière (barre de titre comprise)
check("fraction de l'image -> point d'écran", abs(rx - exp[0]) < 1 and abs(ry - exp[1]) < 1, f"({rx:.0f},{ry:.0f})")
check("le milieu horizontal de l'image est le milieu de l'écran", abs(rx - 960) < 8)

# 5. géométrie incohérente : repli sur la capture entière, jamais d'exception
g = F.make_geometry((1000, 600), (5, 5, 5000, 5000))
check("boîte absurde -> capture entière", (g.cx, g.cy, g.cw, g.ch) == (0, 0, 1000, 600))
check("avertissement fenêtre minuscule", len(F.warnings(F.make_geometry((640, 360), None))) >= 1)
check("format ultra-large : plus d'avertissement (toutes les zones suivent le format, layout.py)", len(F.warnings(F.make_geometry((3440, 1440), None))) == 0)
import numpy as _np
g_ = _np.zeros((900, 1600), _np.uint8); g_[:, 160:1440] = 80
check("bandes noires latérales détectées", F.detect_bars(g_) == (160, 0, 1280, 900))
g_ = _np.zeros((1200, 1280), _np.uint8); g_[240:960, :] = 80
check("bandes noires haut / bas détectées", F.detect_bars(g_) == (0, 240, 1280, 720))
check("image sans bande : rien", F.detect_bars(_np.full((720, 1280), 80, _np.uint8)) is None)
check("image toute noire (fondu) : rien conclu", F.detect_bars(_np.zeros((720, 1280), _np.uint8)) is None)
check("pas d'avertissement en 16:9 correct", F.warnings(F.make_geometry((1920, 1080), None)) == [])

print("\n" + ("TOUT EST OK" if not FAILS else f"{len(FAILS)} ÉCHEC(S) : {FAILS}"))
sys.exit(1 if FAILS else 0)
