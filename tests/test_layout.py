"""Formats de fenêtre quelconques : 4:3, 16:10, 21:9, 32:9, tailles de cadre différentes...   python tests/test_layout.py

On fabrique, à partir de vraies captures, ce que le jeu afficherait dans une fenêtre d'un autre format :
  - page IV : cadre central, soit à la même taille (recentré), soit rétréci / agrandi, avec un décor qui s'étend sur les côtés ;
  - HUD d'équipe : collé en haut à gauche, même taille quelle que soit la largeur de la fenêtre."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from eggbot import hudshiny, ivcheck, layout, party  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FAILS = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "ECHEC"), name, detail)
    if not ok:
        FAILS.append(name)


def reframe(img: np.ndarray, aspect: float, panel_scale: float = 1.0, pixel_scale: float = 1.0, shift: float = 0.0) -> np.ndarray:
    """Image du même jeu dans une fenêtre de format `aspect` : le contenu (échelle panel_scale) reste centré, le décor se prolonge sur les côtés."""
    h, w = img.shape[:2]
    H = h
    W = int(round(h * aspect))
    big = cv2.resize(img, None, fx=panel_scale, fy=panel_scale, interpolation=cv2.INTER_AREA if panel_scale < 1 else cv2.INTER_CUBIC)
    bh, bw = big.shape[:2]
    # fond : colonnes de bord étirées (le décor)
    out = np.zeros((H, W, 3), np.uint8)
    for x in range(W):
        out[:, x] = (big[:, 0] if x < (W - bw) // 2 else big[:, -1]).mean(axis=0) if False else out[:, x]
    left = np.repeat(big[:, :1], W, axis=1)
    out[:] = np.resize(left, (H, W, 3))[:H] if bh >= H else out
    ox, oy = (W - bw) // 2 + int(shift * H), (H - bh) // 2
    x0, y0 = max(0, ox), max(0, oy)
    sx0, sy0 = x0 - ox, y0 - oy
    ww, hh = min(W, ox + bw) - x0, min(H, oy + bh) - y0
    if ww > 0 and hh > 0:
        out[y0:y0 + hh, x0:x0 + ww] = big[sy0:sy0 + hh, sx0:sx0 + ww]
    if pixel_scale != 1.0:
        out = cv2.resize(out, None, fx=pixel_scale, fy=pixel_scale, interpolation=cv2.INTER_AREA if pixel_scale < 1 else cv2.INTER_CUBIC)
    return out


# ------------------------------------------------------------------ page IV
iv = np.asarray(Image.open(os.path.join(DATA, "iv_page_ectoplasma.png")).convert("RGB"))
WANT = [2, 30, 9, 16, 18, 18]
CASES = [("16:9 de référence", 2358 / 1343, 1.0, 1.0, 0.0),
         ("4:3", 4 / 3, 1.0, 1.0, 0.0), ("16:10", 1.6, 1.0, 1.0, 0.0), ("21:9", 21 / 9, 1.0, 1.0, 0.0), ("32:9", 32 / 9, 1.0, 1.0, 0.0),
         ("cadre rétréci à 85 % (4:3)", 4 / 3, 0.85, 1.0, 0.0), ("cadre agrandi à 115 % (21:9)", 21 / 9, 1.15, 1.0, 0.0),
         ("cadre décalé de 4 % (16:10)", 1.6, 1.0, 1.0, 0.04), ("1280x720", 16 / 9, 1.0, 0.54, 0.0), ("4K 21:9", 21 / 9, 1.0, 1.6, 0.0)]
for name, asp, ps, px, sh in CASES:
    img = reframe(iv, asp, ps, px, sh)
    ivcheck._scale_hint = None
    info = ivcheck.read_page(img)
    check(f"IV lus : {name}", info["on_page"] and info["values"] == WANT, f"{info['values']} (page {info['score']:.2f}) {info['panel']}")

# ------------------------------------------------------------------ ancres
for asp in (4 / 3, 16 / 9, 21 / 9, 32 / 9):
    h = 1000
    w = int(h * asp)
    shape = (h, w, 3)
    check(f"bord gauche reste à gauche ({asp:.2f})", layout.x_of(w, h, 0.0, "left") == 0 and abs(layout.x_of(w, h, 0.1, "left") - 0.1 * layout.ref_width(h)) < 1e-6)
    check(f"bord droit reste à droite ({asp:.2f})", abs(layout.x_of(w, h, 1.0, "right") - w) < 1e-6 and abs(layout.x_of(w, h, 0.9, "right") - (w - 0.1 * layout.ref_width(h))) < 1e-6)
    check(f"centre reste au centre ({asp:.2f})", abs(layout.x_of(w, h, 0.5, "center") - w / 2) < 1e-6)

# ------------------------------------------------------------------ HUD d'équipe (collé à gauche : même position quelle que soit la largeur)
ref = np.asarray(Image.open(os.path.join(DATA, "reference_frame.png")).convert("RGB"))
base_scan = hudshiny.scan(ref)
base_party = party.analyse(ref)
for name, asp in (("4:3", 4 / 3), ("21:9", 21 / 9), ("32:9", 32 / 9)):
    H, W = ref.shape[0], int(ref.shape[0] * asp)
    img = np.zeros((H, W, 3), np.uint8)
    img[:] = (30, 60, 40)
    if W >= ref.shape[1]:
        img[:, :ref.shape[1]] = ref           # le HUD reste collé à gauche ; le reste du décor s'étend à droite
    else:
        img[:] = ref[:, :W]
    s = hudshiny.scan(img)
    check(f"HUD shiny : emplacements lus ({name})", s["slots"] == base_scan["slots"], f"{s['slots']} / {base_scan['slots']}")
    p = party.analyse(img)
    check(f"équipe : cadre vu ({name})", p["panel"] == base_party["panel"] and p["slots"] == base_party["slots"], f"{p['slots']} / {base_party['slots']}")

# ------------------------------------------------------------------ boîte de dialogue : texte à gauche, flèche à droite, milieu sombre, boîte étirée sur toute la largeur
from eggbot import vision  # noqa: E402
oh = np.asarray(Image.open(os.path.join(DATA, "oh_frame.webp")).convert("RGB"))[17:]           # sans la barre de titre
oh = cv2.resize(oh, None, fx=1311 / oh.shape[0], fy=1311 / oh.shape[0], interpolation=cv2.INTER_CUBIC)     # repère de référence (hauteur 1311), comme le bot
tpl = cv2.imread(os.path.join(os.path.dirname(DATA), "..", "templates", "hatch_oh.png"), cv2.IMREAD_GRAYSCALE)
hh, ww = oh.shape[:2]
for name, extra in (("16:9", 0), ("21:9", int(hh * 21 / 9) - ww), ("32:9", int(hh * 32 / 9) - ww)):
    # la boîte s'étire : on répète une colonne du milieu de la boîte, le texte reste collé à gauche, la flèche / le bord à droite
    mid = oh[:, ww // 2:ww // 2 + 1]
    wide = np.concatenate([oh[:, :ww // 2], np.repeat(mid, extra, axis=1) if extra > 0 else mid[:, :0], oh[:, ww // 2:]], axis=1)
    g = cv2.cvtColor(wide, cv2.COLOR_RGB2GRAY)
    dark = float(np.mean(vision._dlg_dark_area(g) < 60))
    text = vision._dlg_text_area(g)
    sc = float(cv2.matchTemplate(text, tpl, cv2.TM_CCOEFF_NORMED).max()) if tpl is not None and text.shape[0] > tpl.shape[0] else 0.0
    check(f"dialogue : « Oh ? » vu dans la zone du texte ({name})", sc > 0.7, f"score {sc:.2f}")
    check(f"dialogue : boîte sombre reconnue au milieu ({name})", dark >= 0.80, f"{dark:.2f}")
    arrow = vision._dlg_arrow_area(g)
    check(f"dialogue : zone de la flèche collée au bord droit ({name})", arrow.shape[1] <= int(0.18 * layout.ref_width(hh)) + 1 and arrow.shape[1] > 0)

# ------------------------------------------------------------------ combat : le menu rouge est retrouvé quel que soit le bord auquel il est collé
from eggbot import grasshunt as GH, shinyhunt as SH  # noqa: E402
C_ = GH._cfg()
for anchor in ("right", "center", "left"):
    for name, asp in (("4:3", 4 / 3), ("21:9", 21 / 9)):
        GH._BATTLE["anchor"] = None
        SH._ANCHOR["a"] = None
        H_, W_ = 1000, int(1000 * asp)
        img = np.full((H_, W_, 3), 40, np.uint8)
        x0, y0, x1, y1 = layout.box(img.shape, C_["menu_region"], anchor)
        img[y0:y1, x0:x1] = (220, 30, 30)
        check(f"combat : menu ATTAQUE vu, collé à « {anchor} » ({name})", GH.battle_menu(img, C_) and GH.battle_anchor() == anchor)
        check(f"combat (chasse shiny) : menu vu, collé à « {anchor} » ({name})", SH.menu_ratio(img) >= 0.55 and SH._ANCHOR["a"] == anchor)
GH._BATTLE["anchor"] = None
img = np.full((1000, 2333, 3), 40, np.uint8)
check("combat : rien de rouge -> pas de menu", not GH.battle_menu(img, C_))

# ------------------------------------------------------------------ trajet jusqu'au monsieur : le monsieur doit rester dans l'image
from eggbot import vision as V  # noqa: E402
need = V.min_width_needed()
check("monsieur : largeur minimale calculée d'après les positions calibrées", 1500 < need < 2356, f"{need:.0f} px de référence -> format >= {need / 1311:.2f}:1")
for name, asp in (("4:3", 4 / 3), ("16:10", 1.6), ("16:9", 16 / 9), ("21:9", 21 / 9)):
    check(f"monsieur : visible à tous les points calibrés ({name}) : pas d'avertissement", V.narrow_window_warning(1311 * asp) is None)
check("monsieur : fenêtre carrée 1:1 -> avertissement", V.narrow_window_warning(1311.0) is not None)
# les positions calibrées, ramenées à chaque format, restent à la même distance du perso (centre de l'écran)
for name, asp in (("4:3", 4 / 3), ("21:9", 21 / 9), ("32:9", 32 / 9)):
    W = 1311 * asp
    shift = (W - 2356) / 2.0
    cx_ref, cx_new = 2356 / 2.0, W / 2.0
    ok = all(abs((v["x"] + shift - cx_new) - (v["x"] - cx_ref)) < 1e-6 for k, v in V.load_targets_raw().items() if "x" in v)
    check(f"positions calibrées : même écart au perso ({name})", ok)

print("\nTOUT EST OK" if not FAILS else f"\n{len(FAILS)} ECHEC(S) : {FAILS}")
sys.exit(1 if FAILS else 0)
