"""Écran de combat : PV (en %) et statut des Pokémon SAUVAGES, lus sur l'image (comme l'étoile shiny), pour les chances de capture.

Le journal du jeu ne donne ni les PV ni le statut : on les lit dans les cadres adverses, en haut à gauche de l'écran de combat.
  - Barre de PV : bordée de la couleur du cadre ; remplie de vert / jaune / rouge, le reste (et les petits traits de graduation)
    de la couleur du fond de barre. % = longueur remplie / longueur totale (graduations comprises).
  - Statut : petit badge (bord noir, fond uni, lettres blanches : « SOM », « PAR », « PSN », « BRL », « GEL ») sur la ligne du nom.
    Gris = sommeil, bleu clair = gel (×2) ; jaune, violet, orange / rouge = paralysie, poison, brûlure (×1,5).
Tout est mesuré en proportion de l'image : n'importe quelle taille ou format de fenêtre. Ne dépend pas de tkinter.
"""
import numpy as np

FRAME = (40, 48, 64)                 # bord de la barre
TRACK = (80, 104, 88)                # fond de barre (et graduations)
BADGE_EDGE = (8, 8, 12)              # bord noir des badges


def _near(img, col, tol):
    return (np.abs(img.astype(np.int16) - np.array(col, np.int16)).max(axis=-1) <= tol)


def _fill_mask(img):
    """Pixels de PV : vert, jaune ou rouge vifs (saturés et clairs)."""
    r, g, b = (img[..., k].astype(np.int16) for k in range(3))
    mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) >= 90
    green = (g >= 170) & (r <= 90) & (b <= 170)
    yellow = (r >= 200) & (g >= 160) & (b <= 110)
    red = (r >= 200) & (g <= 110) & (b <= 110)
    return sat & (green | yellow | red)


def bars(rgb):
    """Barres de PV adverses : [(y, x0, x1, pct)] de haut en bas (y = milieu de la barre, en pixels)."""
    H, W = rgb.shape[:2]
    zone = rgb[: int(H * 0.45), : int(W * 0.5)]
    fill = _fill_mask(zone)
    track = _near(zone, TRACK, 20)
    frame = _near(zone, FRAME, 18)
    inside = fill | track
    rows = []
    min_len = W * 0.12
    gap = max(3, int(W * 0.004))                       # trous tolérés (graduations floues quand l'image est agrandie)
    near = max(6, int(W * 0.004))
    for y in range(zone.shape[0]):
        row_in, row_fr = inside[y], frame[y]
        xs = np.flatnonzero(row_in)
        if len(xs) < min_len:
            continue
        # la plus longue suite de pixels « barre », tolérant 2 px de trou
        gaps = np.flatnonzero(np.diff(xs) > gap)
        starts = np.r_[xs[0], xs[gaps + 1]]
        ends = np.r_[xs[gaps], xs[-1]]
        k = int(np.argmax(ends - starts))
        x0, x1 = int(starts[k]), int(ends[k])
        if x1 - x0 < min_len:
            continue
        if not (row_fr[max(0, x0 - near):x0].any() and row_fr[x1 + 1:x1 + 1 + near].any()):
            continue                                   # pas bordée par le cadre : pas une barre de PV
        f = np.flatnonzero(fill[y, x0:x1 + 1])
        last = (x0 + int(f[-1]) + 1) if len(f) else x0
        if len(f) and f.size < 0.5 * (last - x0):       # bout rempli trop « troué » : pas une barre
            continue
        rows.append((y, x0, x1, (last - x0) / max(1, x1 + 1 - x0)))
    out = []                                           # lignes voisines = une barre
    for y, x0, x1, p in rows:
        if out and y - out[-1]["y1"] <= 2 and abs(x0 - out[-1]["x0"]) <= W * 0.01:
            o = out[-1]
            o["y1"], o["ps"] = y, o["ps"] + [p]
        else:
            out.append({"y0": y, "y1": y, "x0": x0, "x1": x1, "ps": [p]})
    res = []
    for o in out:
        if o["y1"] - o["y0"] + 1 < max(3, H * 0.006):   # trop fin : un trait, pas une barre
            continue
        ps = sorted(o["ps"])
        res.append(((o["y0"] + o["y1"]) // 2, o["x0"], o["x1"], ps[len(ps) // 2]))
    return res


def _status(rgb, y_bar, x0, x1):
    """Badge de statut sur la ligne du nom au-dessus de la barre : "sleep" (×2) / "para" (×1,5) / None.
    Un badge = une tache d'UNE couleur unie (ni blanche ni noire), de la taille d'un badge, avec des lettres blanches dedans."""
    import cv2
    H, W = rgb.shape[:2]
    ya, yb = max(0, int(y_bar - H * 0.09)), max(0, int(y_bar - H * 0.01))
    xa, xb = max(0, int(x0 - W * 0.09)), min(W, int(x1 + W * 0.01))
    band = rgb[ya:yb, xa:xb]
    if band.size == 0:
        return None
    q = (band.astype(np.int16) // 20).astype(np.int32)
    key = (q[..., 0] << 10) | (q[..., 1] << 5) | q[..., 2]
    white = band.min(axis=-1) >= 230
    vals, cnt = np.unique(key, return_counts=True)
    bh, bw = band.shape[:2]
    for v, n in zip(vals, cnt):
        if n < W * H * 0.00012:                      # trop peu de pixels pour un badge
            continue
        col = np.array([(v >> 10) & 31, (v >> 5) & 31, v & 31]) * 20 + 10
        if col.min() >= 225 or col.max() <= 50:       # blanc (lettres) ou noir (bords)
            continue
        m = (key == v).astype(np.uint8)
        k, _lab, stats, _c = cv2.connectedComponentsWithStats(m, connectivity=8)
        for i in range(1, k):
            x, y, w, h, area = stats[i]
            if not (W * 0.022 <= w <= W * 0.06 and H * 0.018 <= h <= H * 0.06):
                continue
            if area < 0.30 * w * h:
                continue
            if white[y:y + h, x:x + w].mean() < 0.04:   # pas de lettres blanches : pas un badge (ex. « N. » jaune)
                continue
            r, g, b = (int(c) for c in col)
            if max(r, g, b) - min(r, g, b) < 40:
                return "sleep"                           # gris : SOM
            if b >= r and b >= g * 0.9 and g >= 140:
                return "sleep"                           # bleu clair : GEL (même bonus ×2)
            return "para"                                # jaune / violet / rouge : PAR / PSN / BRL (×1,5)
    return None


def read(rgb):
    """[{"y": milieu de la barre, "hp": 0..100, "status": "sleep" / "para" / "none"}] des Pokémon sauvages, de haut en bas."""
    out = []
    for y, x0, x1, p in bars(rgb):
        st = _status(rgb, y, x0, x1)
        out.append({"y": y, "x0": x0, "x1": x1, "hp": round(p * 100), "status": st or "none"})
    return out


def pick(foes, star_y=None):
    """Le cadre du shiny : celui juste sous l'étoile (étoile sur la ligne du nom), sinon le seul cadre ; None si on ne sait pas."""
    if not foes:
        return None
    if star_y is not None:
        below = [f for f in foes if f["y"] >= star_y - 5]
        if below:
            return min(below, key=lambda f: f["y"] - star_y)
    return foes[0] if len(foes) == 1 else None
