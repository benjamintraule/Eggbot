"""Mise à l'échelle des captures : le bot travaille TOUJOURS dans un repère de référence, quelle que soit la taille de la fenêtre du jeu.

Pourquoi : les images « templates », les positions calibrées (targets.json), les tolérances en pixels, la taille d'une case... ont été mesurées sur
une fenêtre de jeu précise. Sur un autre écran (1920x1080, 4K, écran mis à l'échelle 150 %...) tout serait décalé. Plutôt que de convertir des
centaines de valeurs une à une, on convertit l'IMAGE : chaque capture est ramenée à la taille de référence avant d'être analysée.

Repère de référence (mesuré sur la fenêtre d'origine, 2372 x 1350 px) :

    +--------------------------- 2372 ---------------------------+
    | bordure invisible de Windows (7 px) + liseré (1 px) = 8 px  |
    |   +------------------- zone d'affichage ------------------+ |
    |   |  2356 x 1311 px  (origine (8, 31) : sous la barre     | |
    |   |  de titre de 31 px)                                    | |
    |   +--------------------------------------------------------+ |
    +-------------------------------------------------------------+  1350

La capture ramenée est donc une image « fenêtre de référence » : barre de titre et bordures remplacées par du noir, zone d'affichage mise à
l'échelle (uniforme, d'après la HAUTEUR) et posée à (8, 31). Toutes les coordonnées utilisées ailleurs dans le bot restent valables.
Si la zone d'affichage a un autre format que 16:9 (fenêtre étirée), l'image ramenée est plus large ou plus étroite que 2372 px, jamais déformée.

Ce module ne dépend ni de Windows ni de tkinter : il se teste partout (tests/test_framing.py).
"""
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np
from PIL import Image

try:
    import cv2
except Exception:                  # pragma: no cover - cv2 est toujours là en vrai
    cv2 = None

# ---- repère de référence (voir le schéma ci-dessus) ----
REF_WINDOW = (2372, 1350)          # taille de la capture de référence (fenêtre entière)
REF_ORIGIN = (8, 31)               # coin haut-gauche de la zone d'affichage dans cette capture
REF_CLIENT = (2356, 1311)          # taille de la zone d'affichage
REF_PAD = (REF_WINDOW[0] - REF_ORIGIN[0] - REF_CLIENT[0], REF_WINDOW[1] - REF_ORIGIN[1] - REF_CLIENT[1])   # (8, 8) : marge droite et basse
REF_ASPECT = REF_CLIENT[0] / REF_CLIENT[1]

_SAME_TOL = 0.0015                 # écart d'échelle sous lequel on ne rééchantillonne pas


@dataclass(frozen=True)
class Geometry:
    """Comment passer d'une capture BRUTE (fenêtre entière, bordures comprises) au repère de référence."""
    raw_w: int                     # taille de la capture brute
    raw_h: int
    cx: int                        # zone d'affichage dans la capture brute : coin haut-gauche...
    cy: int
    cw: int                        # ... et taille
    ch: int
    scale: float                   # pixels de référence par pixel brut (> 1 : on agrandit ; < 1 : on réduit)

    @property
    def rw(self) -> int:           # taille de la zone d'affichage une fois mise à l'échelle
        return max(1, int(round(self.cw * self.scale)))

    @property
    def rh(self) -> int:
        return max(1, int(round(self.ch * self.scale)))

    @property
    def out_size(self) -> Tuple[int, int]:
        """Taille de l'image ramenée (largeur, hauteur) : zone d'affichage + marges de référence."""
        return (REF_ORIGIN[0] + self.rw + REF_PAD[0], REF_ORIGIN[1] + self.rh + REF_PAD[1])

    @property
    def is_identity(self) -> bool:
        """Capture déjà au repère de référence : rien à faire (cas de la fenêtre d'origine, aucune perte de vitesse)."""
        return (abs(self.scale - 1.0) <= _SAME_TOL and (self.cx, self.cy) == REF_ORIGIN
                and (self.raw_w, self.raw_h) == self.out_size)

    @property
    def aspect(self) -> float:
        return self.cw / max(1, self.ch)


def make_geometry(raw_size, client_box=None, scale_fix: float = 1.0) -> Geometry:
    """raw_size = (largeur, hauteur) de la capture brute. client_box = (x, y, w, h) de la zone d'affichage DANS cette capture
    (None = toute l'image : jeu en plein écran sans bordure). L'échelle est choisie pour que la zone d'affichage ait la hauteur de référence."""
    rw, rh = int(raw_size[0]), int(raw_size[1])
    if client_box is None:
        client_box = (0, 0, rw, rh)
    cx, cy, cw, ch = (int(v) for v in client_box)
    # boîte incohérente (fenêtre réduite, valeurs hors capture) : on se rabat sur la capture entière
    if cw < 8 or ch < 8 or cx < 0 or cy < 0 or cx + cw > rw or cy + ch > rh:
        cx, cy, cw, ch = 0, 0, rw, rh
    fix = float(scale_fix) if scale_fix and scale_fix > 0 else 1.0
    return Geometry(rw, rh, cx, cy, cw, ch, (REF_CLIENT[1] / ch) * fix)


def _resize(arr: np.ndarray, size: Tuple[int, int], shrinking: bool) -> np.ndarray:
    w, h = size
    if cv2 is not None:
        return cv2.resize(arr, (w, h), interpolation=cv2.INTER_AREA if shrinking else cv2.INTER_CUBIC)
    img = Image.fromarray(arr).resize((w, h), Image.BOX if shrinking else Image.BICUBIC)       # pragma: no cover
    return np.asarray(img)


def normalize(raw: Image.Image, g: Geometry) -> Image.Image:
    """Capture brute -> image au repère de référence."""
    if g.is_identity:
        return raw
    rgb = np.asarray(raw.convert("RGB"))
    client = np.ascontiguousarray(rgb[g.cy:g.cy + g.ch, g.cx:g.cx + g.cw])
    scaled = client if abs(g.scale - 1.0) <= _SAME_TOL and (g.rw, g.rh) == (g.cw, g.ch) else _resize(client, (g.rw, g.rh), g.scale < 1.0)
    ow, oh = g.out_size
    out = np.zeros((oh, ow, 3), np.uint8)
    out[REF_ORIGIN[1]:REF_ORIGIN[1] + g.rh, REF_ORIGIN[0]:REF_ORIGIN[0] + g.rw] = scaled
    return Image.fromarray(out)


def native_size(g: Geometry) -> Tuple[int, int]:
    """Taille de l'image rendue par normalize_native() : la zone d'affichage en pixels RÉELS + les marges de référence ramenées à cette échelle."""
    ow, oh = g.out_size
    return (max(1, int(round(ow / g.scale))), max(1, int(round(oh / g.scale))))


def normalize_native(raw: Image.Image, g: Geometry) -> Image.Image:
    """Capture brute -> image NATIVE : la zone d'affichage est gardée en pixels réels (AUCUN rééchantillonnage : pas de flou, pas de calcul),
    posée dans un cadre noir dont les marges (barre de titre, bordures) sont les marges de référence divisées par l'échelle.
    Les proportions sont donc celles du repère de référence : toutes les zones données en FRACTION de l'image (IV_BAR_X, SHUNT_STAR_REGION...)
    restent valables telles quelles, sur n'importe quelle résolution. Seules les tailles en pixels (templates...) doivent suivre l'échelle,
    ce que font déjà les lectures qui cherchent à plusieurs échelles (IV, étoiles, « Parfait »)."""
    rgb = np.asarray(raw.convert("RGB"))
    client = np.ascontiguousarray(rgb[g.cy:g.cy + g.ch, g.cx:g.cx + g.cw])
    ow, oh = native_size(g)
    ox, oy = int(round(REF_ORIGIN[0] / g.scale)), int(round(REF_ORIGIN[1] / g.scale))
    out = np.zeros((max(oh, oy + g.ch), max(ow, ox + g.cw), 3), np.uint8)
    out[oy:oy + g.ch, ox:ox + g.cw] = client
    return Image.fromarray(out)


def normalize_roi(raw: Image.Image, g: Geometry, roi) -> Image.Image:
    """Comme normalize(), mais seulement pour la zone roi = (x, y, w, h) du repère de référence : beaucoup plus rapide quand la zone est
    petite (on ne met à l'échelle que ce petit morceau). Le résultat est identique à normalize(...).crop(roi)."""
    x, y, w, h = (int(v) for v in roi)
    ow, oh = g.out_size
    x, y = max(0, x), max(0, y)
    w, h = max(1, min(w, ow - x)), max(1, min(h, oh - y))
    if g.is_identity:
        return raw.crop((x, y, x + w, y + h))
    inside = (x >= REF_ORIGIN[0] and y >= REF_ORIGIN[1]
              and x + w <= REF_ORIGIN[0] + g.rw and y + h <= REF_ORIGIN[1] + g.rh)
    if not inside:                                      # la zone touche la barre de titre / les marges : on passe par l'image entière
        return normalize(raw, g).crop((x, y, x + w, y + h))
    s = g.scale
    fx0, fy0 = (x - REF_ORIGIN[0]) / s, (y - REF_ORIGIN[1]) / s            # même zone, en pixels de la zone d'affichage brute
    fx1, fy1 = (x + w - REF_ORIGIN[0]) / s, (y + h - REF_ORIGIN[1]) / s
    bx0, by0 = max(0, int(np.floor(fx0))), max(0, int(np.floor(fy0)))
    bx1, by1 = min(g.cw, int(np.ceil(fx1))), min(g.ch, int(np.ceil(fy1)))
    rgb = np.asarray(raw.convert("RGB"))
    part = np.ascontiguousarray(rgb[g.cy + by0:g.cy + by1, g.cx + bx0:g.cx + bx1])
    pw, ph = max(1, int(round((bx1 - bx0) * s))), max(1, int(round((by1 - by0) * s)))
    scaled = _resize(part, (pw, ph), s < 1.0)
    ox, oy = int(round((x - REF_ORIGIN[0]) - bx0 * s)), int(round((y - REF_ORIGIN[1]) - by0 * s))
    out = np.zeros((h, w, 3), np.uint8)
    sub = scaled[max(0, oy):oy + h, max(0, ox):ox + w]
    out[:sub.shape[0], :sub.shape[1]] = sub
    return Image.fromarray(out)


# ---------------------------------------------------------------- bandes noires (jeu qui garde son format dans une fenêtre / un écran d'un autre format)
def detect_bars(gray: np.ndarray, min_frac: float = 0.015, black: int = 9, symmetric: bool = False):
    """Zone réellement dessinée par le jeu dans une image (niveaux de gris) : (x, y, w, h), ou None s'il n'y a pas de bandes noires.
    Certains jeux gardent leur format (16:9) quand la fenêtre ou l'écran a un autre format et remplissent le reste de noir pur ; mesurer la
    hauteur de la fenêtre entière ferait alors croire à une image trop grande. Une bande ne compte qu'à partir de min_frac (1,5 %) de la largeur
    / hauteur, et seulement si le reste de l'image est bien du jeu (image entièrement noire : fondu, chargement -> None, on ne conclut rien)."""
    if gray.ndim != 2 or min(gray.shape) < 32:
        return None
    h, w = gray.shape
    if float(gray.mean()) < 6:
        return None
    rows = gray[:, ::4].max(axis=1) > black        # une ligne est « du jeu » si elle contient au moins un pixel non noir
    cols = gray[::4, :].max(axis=0) > black
    if not rows.any() or not cols.any():
        return None
    y0, y1 = int(np.argmax(rows)), int(h - np.argmax(rows[::-1]))
    x0, x1 = int(np.argmax(cols)), int(w - np.argmax(cols[::-1]))
    if symmetric:
        # Une vraie bande noire (fenêtre / écran d'un autre format que le jeu) est SYMÉTRIQUE : même épaisseur des deux côtés. Un décor qui laisse du noir
        # d'un seul côté (pièce plus petite que l'écran, intérieur, nuit...) n'est PAS une bande : le recadrer décalait toutes les zones de lecture.
        def _sym(a, b, size):
            if a < min_frac * size or b < min_frac * size:
                return False
            return abs(a - b) <= max(0.012 * size, 0.15 * max(a, b))
        if not _sym(x0, w - x1, w):
            x0, x1 = 0, w
        if not _sym(y0, h - y1, h):
            y0, y1 = 0, h
    if x0 < min_frac * w and (w - x1) < min_frac * w and y0 < min_frac * h and (h - y1) < min_frac * h:
        return None
    if x0 < min_frac * w:
        x0 = 0
    if (w - x1) < min_frac * w:
        x1 = w
    if y0 < min_frac * h:
        y0 = 0
    if (h - y1) < min_frac * h:
        y1 = h
    if x1 - x0 < 0.2 * w or y1 - y0 < 0.2 * h:
        return None
    return (x0, y0, x1 - x0, y1 - y0)


# ---------------------------------------------------------------- conversions de coordonnées
def frame_to_raw(g: Geometry, x: float, y: float) -> Tuple[float, float]:
    """Point (x, y) du repère de référence -> point de la capture BRUTE (origine = coin haut-gauche de la fenêtre).
    Sert pour les clics : position écran = coin haut-gauche de la fenêtre + ce point."""
    return (g.cx + (x - REF_ORIGIN[0]) / g.scale, g.cy + (y - REF_ORIGIN[1]) / g.scale)


def raw_to_frame(g: Geometry, x: float, y: float) -> Tuple[float, float]:
    return ((x - g.cx) * g.scale + REF_ORIGIN[0], (y - g.cy) * g.scale + REF_ORIGIN[1])


def frac_to_raw(g: Geometry, fx: float, fy: float) -> Tuple[float, float]:
    """Point donné en FRACTION de l'image ramenée (ex. le bouton FUITE : 0.696, 0.92) -> point de la capture brute."""
    ow, oh = g.out_size
    return frame_to_raw(g, fx * ow, fy * oh)


# ---------------------------------------------------------------- diagnostic lisible
def describe(g: Geometry) -> str:
    ow, oh = g.out_size
    return (f"zone d'affichage {g.cw}x{g.ch} px -> ramenée au repère de référence x{g.scale:.3f} ({ow}x{oh})"
            if not g.is_identity else f"zone d'affichage {g.cw}x{g.ch} px : taille de référence, aucune mise à l'échelle")


def warnings(g: Geometry, min_height: int = 540, aspect_tol: float = 0.10) -> list:
    """Remarques à afficher à l'utilisateur (liste vide = tout va bien)."""
    out = []
    if g.ch < min_height:
        out.append(f"La zone d'affichage du jeu ne fait que {g.ch} px de haut : les détections seront peu fiables. Agrandis la fenêtre "
                   f"(1280x720 minimum conseillé, 1920x1080 idéal).")
    # Le format de la fenêtre n'est plus un problème : chaque zone de lecture est rattachée au bon bord (eggbot/layout.py). Rien à signaler.
    return out
