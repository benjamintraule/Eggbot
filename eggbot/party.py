"""Nombre d'oeufs dans l'équipe, lu SUR L'ÉCRAN (cadre « équipe » en haut à gauche du jeu : 1 icône par Pokémon / oeuf).

Le bot comptait jusque-là les oeufs de tête (+1 à chaque oeuf reçu, -1 à chaque éclosion). Au moindre oeuf raté, le compte était faux
et il continuait les allers-retours « dans le vide » en croyant avoir un oeuf à faire éclore. Ici on LIT le cadre : chaque oeuf est une
icône jaune pâle à taches vertes, que l'on repère par sa couleur et sa forme (sans image à capturer, quelle que soit la taille de la fenêtre).

Test sur une capture, sans le jeu :   python -m eggbot.party capture.png      (écrit aussi debug_party.png avec les oeufs encadrés)

Réglages dans config.py : PARTY_REGION, PARTY_EGG_SCALE_RANGE, EGG_COUNT_SCREEN.
"""
import sys
import time

import cv2
import numpy as np

try:
    from .config import *      # noqa: F401,F403
except ImportError:            # lancé hors du paquet (test)
    pass
try:
    from . import layout
except ImportError:            # pragma: no cover
    import layout

# zone de la fenêtre (fractions gauche, haut, droite, bas) où se trouve le cadre de l'équipe (6 icônes au maximum)
PARTY_REGION = globals().get("PARTY_REGION", (0.0, 0.02, 0.34, 0.20))
# taille d'un oeuf à l'écran par rapport à une fenêtre de 1343 px de haut (là où il fait 20 x 26 px) : on accepte de x0.5 à x2.2
PARTY_EGG_SCALE_RANGE = globals().get("PARTY_EGG_SCALE_RANGE", (0.5, 2.2))
_REF_H = 1343.0
_REF_EGG_W, _REF_EGG_H, _REF_EGG_AREA = 20.0, 26.0, 356.0


def _mask_egg(rgb: np.ndarray) -> np.ndarray:
    """Pixels « jaune pâle » du corps de l'oeuf (213,213,106) et de son reflet (246,246,172) : R ~ G, bleu nettement plus bas."""
    r, g, b = (rgb[:, :, i].astype(np.int16) for i in range(3))
    return ((r > 185) & (g > 185) & (b > 70) & (b < 200) & (np.abs(r - g) < 28) & ((r - b) > 45)).astype(np.uint8) * 255


def _green_spots(rgb: np.ndarray) -> np.ndarray:
    """Taches vertes de l'oeuf (156,205,74)."""
    r, g, b = (rgb[:, :, i].astype(np.int16) for i in range(3))
    return (g > r + 25) & (g > b + 70) & (g > 150)


def _hp_bar(rgb: np.ndarray, s: float) -> bool:
    """Petit rectangle presque noir (fond de la barre de PV du 1er Pokémon) : prouve que le cadre de l'équipe est bien affiché."""
    dark = (rgb.max(axis=2) < 16).astype(np.uint8) * 255
    n, _l, st, _c = cv2.connectedComponentsWithStats(dark)
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area >= 250 * s * s and w >= 2.0 * h and 1.5 * s * 8 <= h <= 30 * s:
            return True
    return False


def _bars(rgb: np.ndarray, s: float) -> list:
    """Centres (x, dans la zone) des fonds noirs de barre, un par emplacement d'équipe (Pokémon OU oeuf), alignés sur une même ligne.
    Sert à compter les Pokémon qui ne sont PAS des oeufs : emplacements - oeufs (les 6 barres ont la même taille et la même hauteur)."""
    dark = (rgb.max(axis=2) < 16).astype(np.uint8) * 255
    n, _l, st, cen = cv2.connectedComponentsWithStats(dark)
    cand = []
    for i in range(1, n):
        x, y, w, h, area = (int(v) for v in st[i])
        if area >= 250 * s * s and w >= 2.0 * h and 12 * s <= h <= 30 * s and area >= 0.6 * w * h:
            cand.append((y, x + w / 2.0, w, h))
    if not cand:
        return []
    best = []
    for y0, _cx, _w, _h in cand:                                       # la ligne (même y, même hauteur) qui a le plus de barres
        row = [c for c in cand if abs(c[0] - y0) <= 3 * s]
        if len(row) > len(best):
            best = row
    return sorted(c[1] for c in best)


def analyse(rgb: np.ndarray) -> dict:
    """rgb : image complète de la fenêtre du jeu (H x W x 3). Retourne {"eggs": n, "panel": bool, "boxes": [(x, y, w, h)]}
    ('panel' = on a bien reconnu le cadre de l'équipe : sinon le chiffre n'est pas fiable)."""
    H, W = rgb.shape[:2]
    # le cadre de l'équipe est collé en haut à gauche et sa taille suit la hauteur : la zone part du bord gauche, quelle que soit la largeur de la fenêtre
    ox, oy, x1, y1 = layout.box(rgb.shape, PARTY_REGION, "left")
    reg = np.ascontiguousarray(rgb[oy:y1, ox:x1])
    s = H / _REF_H
    k = max(3, int(round(5 * s)) | 1)
    mask = cv2.morphologyEx(_mask_egg(reg), cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))   # recolle les taches vertes au corps
    spots = _green_spots(reg)
    lo, hi = PARTY_EGG_SCALE_RANGE
    boxes = []
    n, _l, st, _c = cv2.connectedComponentsWithStats(mask)
    for i in range(1, n):
        x, y, w, h, area = (int(v) for v in st[i])
        if not (lo * _REF_EGG_H * s <= h <= hi * _REF_EGG_H * s and lo * _REF_EGG_W * s <= w <= hi * _REF_EGG_W * s):
            continue
        if not 1.05 <= h / max(1, w) <= 1.9:                          # un oeuf est plus haut que large
            continue
        if area < 0.5 * _REF_EGG_AREA * s * s * lo * lo:
            continue
        if spots[y:y + h, x:x + w].mean() < 0.03:                    # pas de taches vertes : ce n'est pas un oeuf (fleur, Pokémon jaune...)
            continue
        boxes.append((x + ox, y + oy, w, h))
    boxes.sort()
    bars = _bars(reg, s)
    others = None
    if bars:
        # un emplacement est un « oeuf » si une icône d'oeuf est juste au-dessus de sa barre ; tous les autres sont des Pokémon
        gap = float(np.median(np.diff(bars))) if len(bars) > 1 else 70 * s
        eggs_on_bar = sum(1 for cx in bars if any(abs((bx - ox + bw / 2.0) - cx) <= 0.5 * gap for bx, _by, bw, _bh in boxes))
        others = len(bars) - eggs_on_bar
    return {"eggs": len(boxes), "panel": bool(boxes) or bool(bars) or _hp_bar(reg, s), "boxes": boxes,
            "slots": len(bars), "others": others}


def read_eggs(img=None):
    """Une lecture : nombre d'oeufs, ou None si le cadre de l'équipe n'est pas visible (menu, combat, fondu...)."""
    if img is None:
        from .winio import grab_window
        img = grab_window()
    info = analyse(np.asarray(img.convert("RGB")))
    return info["eggs"] if info["panel"] else None


def read_state(img=None):
    """Une lecture : (oeufs, Pokémon non-oeufs) ou None si le cadre de l'équipe n'est pas visible. Pokémon non-oeufs = None si les barres ne sont pas lisibles."""
    if img is None:
        from .winio import grab_window
        img = grab_window()
    info = analyse(np.asarray(img.convert("RGB")))
    return (info["eggs"], info["others"]) if info["panel"] else None


def stable_state(samples: int = 3, gap: float = 0.10):
    """Comme stable_eggs mais retourne (oeufs, Pokémon non-oeufs) : None si une lecture est illisible ou si les lectures se contredisent."""
    vals = []
    for i in range(max(1, samples)):
        v = read_state()
        if v is None:
            return None
        vals.append(v)
        if i < samples - 1:
            time.sleep(gap)
    return vals[0] if len(set(vals)) == 1 else None


def stable_eggs(samples: int = 3, gap: float = 0.10):
    """Plusieurs lectures espacées : retourne le nombre d'oeufs seulement si TOUTES sont d'accord (sinon None = on ne touche à rien).
    Évite de se tromper pendant une animation, un fondu ou le dialogue du monsieur."""
    vals = []
    for i in range(max(1, samples)):
        v = read_eggs()
        if v is None:
            return None
        vals.append(v)
        if i < samples - 1:
            time.sleep(gap)
    return vals[0] if len(set(vals)) == 1 else None


if __name__ == "__main__":        # python -m eggbot.party capture.png
    from PIL import Image
    path = sys.argv[1] if len(sys.argv) > 1 else "capture.png"
    im = Image.open(path).convert("RGB")
    res = analyse(np.asarray(im))
    print(f"{path} : {res['eggs']} oeuf(s) dans l'équipe, {res['others']} Pokémon (hors oeufs), {res['slots']} emplacement(s), cadre reconnu : {res['panel']}")
    out = np.asarray(im).copy()
    for (x, y, w, h) in res["boxes"]:
        cv2.rectangle(out, (x - 3, y - 3), (x + w + 3, y + h + 3), (255, 0, 255), 2)
    Image.fromarray(out).save("debug_party.png")
