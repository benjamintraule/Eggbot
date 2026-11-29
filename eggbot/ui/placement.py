"""Où placer le HUD : toujours DANS l'écran, accroché à la zone de jeu, quelle que soit la résolution.

Avant : la position était mémorisée en PIXELS par rapport au coin de la fenêtre du jeu (ex. « 1957 px à droite »). Sur un autre écran, ou si la fenêtre
était plus petite, le HUD se retrouvait hors de l'écran ou hors de la fenêtre : invisible. Maintenant :
  - la position est mémorisée en FRACTION de la zone de jeu (« à 83 % de la largeur, 4 % de la hauteur ») : elle suit la fenêtre à toute taille ;
  - le HUD est toujours replacé dans le bureau visible (écran où il se trouve, barre des tâches exclue), même après un changement de résolution
    ou le débranchement d'un deuxième écran ;
  - sans position mémorisée : coin de la zone de jeu (haut-droite par défaut), à l'intérieur de l'image, sous la barre de titre.

Les fonctions « pures » (clamp_to_area, default_position, rel_from_pos, pos_from_rel, ensure_visible) ne dépendent de rien : testables partout
(tests/test_placement.py). Les aides Windows (work_areas, client_rect_of) utilisent ctypes et se replient proprement ailleurs.
"""
import sys
from typing import List, Optional, Sequence, Tuple

Rect = Tuple[int, int, int, int]      # (gauche, haut, droite, bas)


# ---------------------------------------------------------------- fonctions pures
def overlap_area(a: Rect, b: Rect) -> int:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def pick_area(rect: Rect, areas: Sequence[Rect]) -> Rect:
    """Écran (zone de travail) qui contient le plus du rectangle ; à défaut, le plus proche de son centre."""
    best = max(areas, key=lambda a: overlap_area(rect, a))
    if overlap_area(rect, best) > 0:
        return best
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2

    def dist(a: Rect) -> float:
        dx = max(a[0] - cx, 0, cx - a[2])
        dy = max(a[1] - cy, 0, cy - a[3])
        return dx * dx + dy * dy
    return min(areas, key=dist)


def clamp_to_area(x: float, y: float, w: float, h: float, area: Rect, margin: float = 0) -> Tuple[int, int]:
    """Ramène le rectangle (x, y, w, h) entièrement dans `area` (s'il est plus grand que la zone : coin haut-gauche de la zone)."""
    left, top, right, bottom = area[0] + margin, area[1] + margin, area[2] - margin, area[3] - margin
    x = min(x, right - w)
    y = min(y, bottom - h)
    x = max(x, left)
    y = max(y, top)
    return int(round(x)), int(round(y))


def ensure_visible(x: float, y: float, w: float, h: float, areas: Sequence[Rect], margin: float = 4) -> Tuple[int, int]:
    """Position corrigée pour que le HUD soit entièrement visible sur l'écran où il se trouve (ou sur le plus proche)."""
    if not areas:
        return int(round(x)), int(round(y))
    area = pick_area((int(x), int(y), int(x + w), int(y + h)), areas)
    return clamp_to_area(x, y, w, h, area, margin)


def is_fully_visible(x: float, y: float, w: float, h: float, areas: Sequence[Rect], min_fraction: float = 0.98) -> bool:
    if not areas:
        return True
    total = sum(overlap_area((int(x), int(y), int(x + w), int(y + h)), a) for a in areas)
    return total >= min_fraction * w * h


def default_position(anchor: Rect, w: float, h: float, corner: str = "top-right", margin: float = 14, y_offset: float = 14) -> Tuple[int, int]:
    """Coin de la zone d'ancrage (zone de jeu) où le HUD apparaît par défaut, À L'INTÉRIEUR de cette zone."""
    left, top, right, bottom = anchor
    x = right - w - margin if "right" in corner else left + margin
    y = bottom - h - y_offset if "bottom" in corner else top + y_offset
    return int(round(x)), int(round(y))


def rel_from_pos(x: float, y: float, anchor: Rect) -> Tuple[float, float]:
    """Position du HUD (coin haut-gauche) -> fraction de la zone d'ancrage."""
    aw, ah = max(1, anchor[2] - anchor[0]), max(1, anchor[3] - anchor[1])
    return (x - anchor[0]) / aw, (y - anchor[1]) / ah


def pos_from_rel(rel: Sequence[float], anchor: Rect) -> Tuple[int, int]:
    aw, ah = max(1, anchor[2] - anchor[0]), max(1, anchor[3] - anchor[1])
    return int(round(anchor[0] + rel[0] * aw)), int(round(anchor[1] + rel[1] * ah))


def clean_rel(rel) -> Optional[Tuple[float, float]]:
    """Valide une position relative lue dans un fichier (None si absurde : on retombe sur la position par défaut)."""
    try:
        fx, fy = float(rel[0]), float(rel[1])
    except (TypeError, ValueError, IndexError, KeyError):
        return None
    if not (-0.5 <= fx <= 1.5 and -0.5 <= fy <= 1.5):
        return None
    return fx, fy


def legacy_offset_to_rel(offset, window: Rect, hud_w: float, hud_h: float) -> Optional[Tuple[float, float]]:
    """Ancien format : décalage en PIXELS depuis le coin de la fenêtre du jeu. Gardé seulement si le HUD tombait bien DANS la fenêtre actuelle
    (même écran qu'avant) ; sinon on l'abandonne : c'est précisément ce qui le rendait invisible sur un autre écran."""
    try:
        ox, oy = int(offset[0]), int(offset[1])
    except (TypeError, ValueError, IndexError):
        return None
    x, y = window[0] + ox, window[1] + oy
    if x < window[0] or y < window[1] or x + hud_w > window[2] or y + hud_h > window[3]:
        return None
    return rel_from_pos(x, y, window)


def clamp_scale(value: float) -> float:
    return max(0.75, min(3.0, float(value)))


def auto_scale(dpi_factor: float) -> float:
    """Taille automatique du HUD : suit la mise à l'échelle de Windows (125 % -> 1.25), bornée à 0.75 .. 3.0."""
    return clamp_scale(dpi_factor or 1.0)


# ---------------------------------------------------------------- aides Windows (ctypes)
def _win32() -> bool:
    return sys.platform == "win32"


def work_areas(default: Rect = (0, 0, 1920, 1080)) -> List[Rect]:
    """Zones de travail (écran moins barre des tâches) de TOUS les moniteurs."""
    if not _win32():
        return [default]
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        out: List[Rect] = []

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        cb_type = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

        def cb(hmon, _hdc, _rect, _lp):
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                r = mi.rcWork
                out.append((r.left, r.top, r.right, r.bottom))
            return 1

        user32.EnumDisplayMonitors(None, None, cb_type(cb), 0)
        return out or [default]
    except Exception:
        return [default]


def client_rect_of(hwnd: int) -> Optional[Rect]:
    """Zone d'affichage d'une fenêtre (sans barre de titre ni bordures), en coordonnées écran. None si illisible."""
    if not _win32() or not hwnd:
        return None
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        rc = wintypes.RECT()
        if not user32.GetClientRect(wintypes.HWND(hwnd), ctypes.byref(rc)):
            return None
        pt = wintypes.POINT(0, 0)
        if not user32.ClientToScreen(wintypes.HWND(hwnd), ctypes.byref(pt)):
            return None
        w, h = rc.right - rc.left, rc.bottom - rc.top
        if w < 50 or h < 50:
            return None
        return (pt.x, pt.y, pt.x + w, pt.y + h)
    except Exception:
        return None
