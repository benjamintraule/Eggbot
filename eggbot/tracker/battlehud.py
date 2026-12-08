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


def _similar(a, b, tol):
    return int(np.abs(a.astype(np.int16) - b.astype(np.int16)).max()) <= tol


def bars(rgb):
    """Barres de PV adverses : [(y, x0, x1, pct)] de haut en bas (y = milieu de la barre, en pixels).
    On part de la partie REMPLIE (vert / jaune / rouge, d'une seule couleur), puis on suit le fond SOMBRE de la barre à sa droite,
    quelle que soit sa couleur (vert-gris, bleu nuit... selon le style de cadre) : % = rempli / (rempli + fond).
    Contrôles de forme : bord sombre de chaque côté, épaisseur d'une barre (ni un trait, ni un pan de ciel vert), longue."""
    H, W = rgb.shape[:2]
    zone = rgb[: int(H * 0.45), : int(W * 0.5)]
    Z = zone.astype(np.int16)
    fill = _fill_mask(zone)
    dark = Z.max(axis=-1) <= 145                       # cadre, bordure, fond de barre : sombres
    gap = max(3, int(W * 0.004))                       # trous tolérés (graduations, pixels lissés)
    rows = []
    for y in range(zone.shape[0]):
        xs = np.flatnonzero(fill[y])
        if len(xs) < 2:
            continue
        cut = np.flatnonzero(np.diff(xs) > gap)
        for a, b in zip(np.r_[xs[0], xs[cut + 1]], np.r_[xs[cut], xs[-1]]):
            a, b = int(a), int(b)
            if b - a < max(2, W * 0.002):
                continue
            run = Z[y, a:b + 1][fill[y, a:b + 1]]
            med = np.median(run, axis=0)
            if (np.abs(run - med).max(axis=-1) <= 45).mean() < 0.7:
                continue                               # plusieurs couleurs : pas une barre
            if not dark[y, max(0, a - gap * 2):a].any():
                continue                               # pas de bord sombre à gauche
            ref_x = b + gap + 2
            end = b
            if ref_x < zone.shape[1] and not fill[y, ref_x] and dark[y, ref_x]:
                ref = Z[y, ref_x]                       # fond de la barre (partie vide)
                x, miss = b + 1, 0
                while x < zone.shape[1]:
                    if int(np.abs(Z[y, x] - ref).max()) <= 16:
                        end, miss = x, 0
                    elif miss < gap:
                        miss += 1
                    else:
                        break
                    x += 1
                if end - b < W * 0.012:                 # juste le bord de la barre : elle est PLEINE (pas de fond visible)
                    end = b
            if end == b and not dark[y, b + 1:b + 1 + gap * 2].any():
                continue                               # barre pleine : il faut un bord sombre à droite aussi
            if end - a < W * 0.12:
                continue                               # une barre de PV est longue
            rows.append((y, a, end, (b + 1 - a) / max(1, end + 1 - a)))
    out = []                                           # lignes voisines = une barre
    for y, x0, x1, p in rows:
        if out and y - out[-1]["y1"] <= 2 and abs(x0 - out[-1]["x0"]) <= W * 0.015:
            o = out[-1]
            o["y1"], o["ps"], o["x1"] = y, o["ps"] + [p], max(o["x1"], x1)
        else:
            out.append({"y0": y, "y1": y, "x0": x0, "x1": x1, "ps": [p]})
    res = []
    for o in out:
        th = o["y1"] - o["y0"] + 1
        if th < max(3, H * 0.006) or th > H * 0.035:   # un trait, ou un pan de décor : pas une barre
            continue
        # au-dessus et au-dessous d'une barre : son cadre, sombre (pas le ciel ni l'herbe)
        xa, xb = o["x0"], o["x1"] + 1
        reach = max(3, int(H * 0.012))                  # le haut et le bas de la barre peuvent être d'un vert plus sombre
        ok_up = any(dark[o["y0"] - t, xa:xb].mean() >= 0.6 for t in range(1, reach + 1) if o["y0"] - t >= 0)
        ok_dn = any(dark[o["y1"] + t, xa:xb].mean() >= 0.6 for t in range(1, reach + 1) if o["y1"] + t < zone.shape[0])
        if not (ok_up and ok_dn):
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
