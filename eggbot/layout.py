"""Mise en page « tous formats » : où se trouve un élément de l'interface quand la fenêtre n'est PAS en 16:9.

Toutes les zones de lecture du bot (IV, shiny, équipe, dialogues, combat...) ont été mesurées en FRACTIONS d'une capture 16:9. Or un jeu qui
change de format ne déplace pas tout pareil :
  - ce qui est collé à un bord (équipe en haut à gauche, texte des dialogues, boutons en bas à droite) reste à la même distance de CE bord,
    exprimée en fraction de la HAUTEUR : le bord gauche reste à gauche, le bord droit à droite ;
  - ce qui est au milieu (pages Résumé / IV, décor autour du perso) reste centré.
Une fraction de la LARGEUR ne veut donc plus rien dire dès que le format change. Ici, chaque zone est rattachée à une ANCRE ("left", "center", "right")
et convertie en pixels avec la largeur de RÉFÉRENCE (hauteur x format 16:9), jamais avec la largeur réelle.

Pour les pages Résumé / IV (un grand cadre central qui peut aussi changer de taille), on ne suppose rien : on retrouve le cadre sur l'image grâce à un mot connu
(« IV ET EV », « RÉSUMÉ »), à n'importe quelle position et taille, puis toutes les zones de la page sont placées par rapport à ce mot (classe Panel).

Ce module ne dépend ni de Windows ni de tkinter : il se teste partout (tests/test_layout.py).
"""
from typing import Optional, Tuple

import cv2
import numpy as np

from . import framing

REF_ASPECT = framing.REF_WINDOW[0] / framing.REF_WINDOW[1]       # 2372 / 1350 : format de l'image de référence (fenêtre entière)
# Image sur laquelle les fractions des pages Résumé / IV ont été mesurées (fenêtre 2358 x 1343)
PAGE_W0, PAGE_H0 = 2358.0, 1343.0
ANCHORS = ("left", "center", "right")


def ref_width(h: float) -> float:
    """Largeur qu'aurait une image de hauteur h au format de référence."""
    return float(h) * REF_ASPECT


def x_of(width: int, height: int, fx: float, anchor: str = "center") -> float:
    """Abscisse (px) d'une fraction fx de la largeur de RÉFÉRENCE, rattachée à une ancre."""
    wr = ref_width(height)
    if anchor == "left":
        return fx * wr
    if anchor == "right":
        return width - (1.0 - fx) * wr
    return width / 2.0 + (fx - 0.5) * wr


def box(shape, region, anchor: str = "center") -> Tuple[int, int, int, int]:
    """Zone (gauche, haut, droite, bas) en fractions de l'image de référence -> (x0, y0, x1, y1) en pixels de CETTE image, bornée à l'image."""
    h, w = shape[:2]
    x0, x1 = x_of(w, h, region[0], anchor), x_of(w, h, region[2], anchor)
    x0, x1 = int(round(max(0, min(x0, x1)))), int(round(min(w, max(x0, x1))))
    y0, y1 = int(max(0, region[1] * h)), int(min(h, region[3] * h))
    return x0, y0, max(x0, x1), max(y0, y1)


def crop(arr: np.ndarray, region, anchor: str = "center"):
    """(morceau de l'image, x0, y0) pour une zone ancrée."""
    x0, y0, x1, y1 = box(arr.shape, region, anchor)
    return arr[y0:y1, x0:x1], x0, y0


def point(shape, fx: float, fy: float, anchor: str = "center") -> Tuple[float, float]:
    h, w = shape[:2]
    return x_of(w, h, fx, anchor), fy * h


def to_fraction(shape, x: float, y: float) -> Tuple[float, float]:
    """Pixel -> fraction de l'image (largeur, hauteur) : sert aux clics (frac_to_screen)."""
    h, w = shape[:2]
    return x / max(1, w), y / max(1, h)


def frac_box(shape, region, anchor: str = "center"):
    """Comme box() mais rendu en fractions de la VRAIE image (pour dessiner les zones sur une capture annotée)."""
    h, w = shape[:2]
    x0, y0, x1, y1 = box(shape, region, anchor)
    return x0 / w, y0 / h, x1 / w, y1 / h


# ------------------------------------------------------------------ pages centrales : Panel
class Panel:
    """Passage « fractions de la page de référence (2358 x 1343) » -> pixels de l'image actuelle : x = ox + fx * 2358 * k ; y = oy + fy * 1343 * k.
    k = taille du cadre par rapport à la référence, (ox, oy) = son décalage. Construit à partir d'un mot retrouvé (voir from_anchor) ou, faute de mieux,
    depuis le format de l'image (legacy)."""

    def __init__(self, k: float, ox: float, oy: float, found: bool = False):
        self.k, self.ox, self.oy, self.found = float(k), float(ox), float(oy), found

    @classmethod
    def legacy(cls, shape) -> "Panel":
        """Hypothèse par défaut : page centrée, à l'échelle de la hauteur."""
        h, w = shape[:2]
        k = h / PAGE_H0
        return cls(k, w / 2.0 - 0.5 * PAGE_W0 * k, 0.0)

    @classmethod
    def from_anchor(cls, found_xy, scale: float, ref_xy, ref_scale: float = 1.0) -> "Panel":
        """found_xy = coin haut-gauche (px) du mot retrouvé à l'échelle `scale` ; ref_xy = son coin dans la page de référence (px, à l'échelle ref_scale)."""
        k = scale / ref_scale
        return cls(k, found_xy[0] - ref_xy[0] * k, found_xy[1] - ref_xy[1] * k, True)

    def canonical(self, rgb: np.ndarray) -> np.ndarray:
        """La page ramenée au repère de référence (2358 x 1343, cadre à l'échelle 1, en haut à gauche) : toutes les zones en fractions y retombent
        exactement, quelle que soit la taille réelle (720p, 4K...) ou la position du cadre. Lire les barres sur cette image évite tout calcul d'échelle."""
        W0, H0 = int(PAGE_W0), int(PAGE_H0)
        if abs(self.k - 1.0) < 0.004 and abs(self.ox) < 1 and abs(self.oy) < 1 and rgb.shape[:2] == (H0, W0):
            return rgb
        k = self.k
        scaled = cv2.resize(rgb, None, fx=1.0 / k, fy=1.0 / k, interpolation=cv2.INTER_AREA if k > 1.0 else cv2.INTER_CUBIC)
        out = np.zeros((H0, W0, 3), np.uint8)
        ox, oy = int(round(self.ox / k)), int(round(self.oy / k))          # position du coin du cadre dans l'image remise à l'échelle
        sx0, sy0 = max(0, ox), max(0, oy)                                    # zone de l'image mise à l'échelle qui entre dans le cadre de référence
        dx0, dy0 = sx0 - ox, sy0 - oy
        ww, hh = min(scaled.shape[1] - sx0, W0 - dx0), min(scaled.shape[0] - sy0, H0 - dy0)
        if ww > 0 and hh > 0:
            out[dy0:dy0 + hh, dx0:dx0 + ww] = scaled[sy0:sy0 + hh, sx0:sx0 + ww]
        return out

    def x(self, fx: float) -> float:
        return self.ox + fx * PAGE_W0 * self.k

    def y(self, fy: float) -> float:
        return self.oy + fy * PAGE_H0 * self.k

    @property
    def width(self) -> float:
        return PAGE_W0 * self.k

    @property
    def height(self) -> float:
        return PAGE_H0 * self.k

    def box(self, shape, region) -> Tuple[int, int, int, int]:
        h, w = shape[:2]
        x0, x1 = sorted((self.x(region[0]), self.x(region[2])))
        y0, y1 = sorted((self.y(region[1]), self.y(region[3])))
        return (int(round(max(0, min(w, x0)))), int(round(max(0, min(h, y0)))),
                int(round(max(0, min(w, x1)))), int(round(max(0, min(h, y1)))))

    def crop(self, arr: np.ndarray, region):
        x0, y0, x1, y1 = self.box(arr.shape, region)
        return arr[y0:y1, x0:x1], x0, y0

    def frac_box(self, shape, region):
        h, w = shape[:2]
        x0, y0, x1, y1 = self.box(shape, region)
        return x0 / w, y0 / h, x1 / w, y1 / h

    def __repr__(self):
        return f"Panel(k={self.k:.3f}, ox={self.ox:.0f}, oy={self.oy:.0f}, {'retrouvé' if self.found else 'supposé'})"


# ------------------------------------------------------------------ recherche d'un modèle à toute position et toute taille
def scale_grid(lo: float = 0.30, hi: float = 2.40, step: float = 0.04):
    out, s = [], lo
    while s <= hi + 1e-9:
        out.append(round(s, 3))
        s += step
    return out


def _resized(tpl: np.ndarray, s: float) -> np.ndarray:
    return cv2.resize(tpl, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)


def _match(img: np.ndarray, tpl: np.ndarray, s: float):
    t = _resized(tpl, s)
    if t.shape[0] < 6 or t.shape[1] < 6 or t.shape[0] >= img.shape[0] or t.shape[1] >= img.shape[1]:
        return -1.0, (0, 0)
    r = np.nan_to_num(cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED))
    _, sc, _, loc = cv2.minMaxLoc(r)
    return float(sc), (int(loc[0]), int(loc[1]))


def find(img: np.ndarray, tpl: np.ndarray, scales=None, hint: Optional[float] = None, conf: float = 0.7, down: float = 0.5):
    """(score, échelle, (x, y) coin haut-gauche) du meilleur emplacement de `tpl` dans `img` (niveaux de gris ou masque), à toute position et taille.
    Avec `hint` (échelle trouvée la fois d'avant) on essaie d'abord autour ; sinon recherche grossière sur image réduite (rapide) puis fine en pleine résolution."""
    best = (-1.0, 1.0, (0, 0))
    if hint is not None:
        for s in (round(hint + 0.02 * k, 3) for k in range(-3, 4)):
            sc, loc = _match(img, tpl, s)
            if sc > best[0]:
                best = (sc, s, loc)
        if best[0] >= conf:
            return best
    grid = scales or scale_grid()
    small = cv2.resize(img, None, fx=down, fy=down, interpolation=cv2.INTER_AREA) if down != 1.0 else img
    coarse = (-1.0, 1.0)
    for s in grid:
        sc, _ = _match(small, tpl, s * down)
        if sc > coarse[0]:
            coarse = (sc, s)
    if coarse[0] < 0.25:
        return best if best[0] >= 0 else (coarse[0], coarse[1], (0, 0))
    for s in (round(coarse[1] + 0.01 * k, 3) for k in range(-4, 5)):
        sc, loc = _match(img, tpl, s)
        if sc > best[0]:
            best = (sc, s, loc)
    return best


# ------------------------------------------------------------------ ancre apprise (écran « qui s'ancre à gauche, au centre ou à droite »)
_ANCHOR_MEMO = {}


def pick_anchor(key: str, size, scorer, anchors=("right", "center", "left"), good: float = 0.0):
    """Choisit l'ancre d'un élément d'interface dont on ne connaît pas le comportement : essaie chaque ancre, garde celle dont `scorer(anchor)`
    est la plus haute (>= good), et s'en souvient pour cette taille de fenêtre. Retourne (ancre, score) ; (None, -1) si aucune ne convient."""
    memo = _ANCHOR_MEMO.get((key, tuple(size)))
    if memo is not None:
        sc = scorer(memo)
        if sc >= good:
            return memo, sc
    best, best_s = None, -1.0
    for a in anchors:
        sc = scorer(a)
        if sc > best_s:
            best, best_s = a, sc
    if best is not None and best_s >= good:
        _ANCHOR_MEMO[(key, tuple(size))] = best
        return best, best_s
    return None, best_s


def forget_anchors() -> None:
    _ANCHOR_MEMO.clear()
