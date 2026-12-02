"""Contrôle des IV après un lot d'éclosions.

Principe : le bot tape o, Droite, E, E (IV_OPEN_SEQUENCE) pour arriver sur la 1re page du résumé du premier Pokémon, y lit le
SEXE (icône bleue = mâle, rouge = femelle), appuie sur Droite pour la page Stats (« IV ET EV »), repère quelles stats affichent
« Parfait » (= IV 31), puis Bas pour le Pokémon suivant (Gauche / lecture du sexe / Droite si IV_GENDER_ALL), jusqu'au dernier.
SHINY : sur cette même 1re page, la petite étoile jaune à côté du sexe est lue sur la MÊME capture que le sexe (aucune touche
ni pause de plus, même attente adaptative `_press`). Si IV_CHECK_SHINY est actif, on revient sur cette page pour chaque Pokémon.
Il appuie enfin 4 fois sur Retour pour refermer les menus. Tout s'affiche dans le bloc « IV DES POKÉMON » du HUD.
Seul « Parfait » (31) est reconnu : les autres stats s'affichent simplement avec un point.

Deux images de référence sont nécessaires dans ./templates (fournies) :
    iv_parfait.png : le mot « Parfait » (masque jaune)         iv_page.png : le titre « IV ET EV » (page reconnue ou non)
Elles sont cherchées à toutes les tailles de fenêtre, donc elles restent valables si tu redimensionnes le jeu.
"""
import os
import time

import cv2
import numpy as np

from .config import *      # noqa: F401,F403
from .logger import bump, log, notify
from .ui import print, ui_set      # noqa: A004
from .vision import save_debug
from .winio import check_stop, grab_native, grab_window, key_press
from . import layout, shiny, testreport

IV_CHECK_SHINY = globals().get("IV_CHECK_SHINY", True)     # config.py : IV_CHECK_SHINY = False pour ne pas lire l'étoile shiny

_SCALES = tuple(round(0.36 + 0.04 * i, 2) for i in range(38))     # 0.36 ... 1.84
_scale_hint = None                                                  # dernière échelle trouvée (accélère les lectures suivantes)
_tpl_cache = {}


def _template(name: str):
    path = os.path.join(TEMPLATES_DIR, name)
    if not os.path.exists(path):
        return None
    mtime = os.path.getmtime(path)
    hit = _tpl_cache.get(name)
    if hit is None or hit[0] != mtime:
        hit = _tpl_cache[name] = (mtime, cv2.imread(path, cv2.IMREAD_GRAYSCALE))
    return hit[1]


def _yellow_mask(rgb: np.ndarray) -> np.ndarray:
    """Pixels du texte jaune/orangé (mention « Parfait »), même un peu assombris par un changement d'échelle."""
    r, g, b = [rgb[..., i].astype(np.int16) for i in range(3)]
    return ((r > 105) & (r - b > 45) & (g * 10 > r * 6) & (g > 70)).astype(np.uint8) * 255


def _resized(tpl: np.ndarray, s: float) -> np.ndarray:
    return cv2.resize(tpl, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)


def _scores(image: np.ndarray, tpl: np.ndarray, scales):
    """(meilleur score, échelle) du template dans l'image, pour les échelles données."""
    best = (-1.0, 1.0)
    for s in scales:
        t = _resized(tpl, s)
        if t.shape[0] >= image.shape[0] or t.shape[1] >= image.shape[1]:
            continue
        sc = float(np.nan_to_num(cv2.matchTemplate(image, t, cv2.TM_CCOEFF_NORMED)).max())
        if sc > best[0]:
            best = (sc, s)
    return best


def _search(image: np.ndarray, tpl: np.ndarray, conf: float):
    """Cherche à l'échelle précédente (± 2 pas) puis, si besoin, sur toute la grille d'échelles."""
    if _scale_hint is not None:
        near = [round(_scale_hint + 0.04 * k, 2) for k in (-2, -1, 0, 1, 2)]
        best = _scores(image, tpl, near)
        if best[0] >= conf:
            return best
    return _scores(image, tpl, _SCALES)


def _crop(rgb: np.ndarray, region, anchor: str = "center", panel=None):
    """Morceau de l'image pour une zone en fractions de l'image de RÉFÉRENCE. `anchor` : bord auquel la zone est collée ("left", "center", "right") ;
    `panel` : cadre central retrouvé sur l'image (pages Résumé / IV), prioritaire sur l'ancre. Voir layout.py."""
    if panel is not None:
        return panel.crop(rgb, region)[0]
    return layout.crop(rgb, region, anchor)[0]


# Page « IV ET EV » : position (px) du coin haut-gauche du titre sur la page de référence 2358 x 1343, à l'échelle 1.0 du modèle iv_page.png
IV_TITLE_REF = (408.0, 290.0)
_panel_cache = {"panel": None}


def find_panel(rgb: np.ndarray):
    """(score, Panel) : retrouve le cadre de la page IV à n'importe quelle position / taille grâce au titre « IV ET EV » ; la recherche couvre toute la largeur."""
    global _scale_hint
    anchor = _template("iv_page.png")
    h, w = rgb.shape[:2]
    y0, y1 = int(0.0 * h), int(0.62 * h)
    gray = cv2.cvtColor(rgb[y0:y1], cv2.COLOR_RGB2GRAY)
    sc, s, (x, y) = layout.find(gray, anchor, hint=_scale_hint, conf=IV_PAGE_CONF)
    if sc < IV_PAGE_CONF:
        return sc, layout.Panel.legacy(rgb.shape), s
    pan = layout.Panel.from_anchor((x, y + y0), s, IV_TITLE_REF, 1.0)
    _panel_cache["panel"] = pan
    return sc, pan, s


def _stat_band(y_abs: float, h_total: int, panel=None) -> int:
    top, bottom = IV_STAT_ROWS
    if panel is None:
        panel = layout.Panel.legacy((h_total, 1))
    band = (panel.y(bottom) - panel.y(top)) / 6
    return max(0, min(5, int((y_abs - panel.y(top)) / band)))


def locate_bars(rgb: np.ndarray):
    """Retrouve les 6 barres d'IV PAR LEUR FORME (cadres clairs), sans supposer où elles sont sur la page.
    Retourne {"x0", "x1" (intérieur des barres d'IV), "rows": [(haut, bas) x 6], "ev_x0"} en pixels de `rgb`, ou None.
    Pourquoi : sur ta VM la page a d'autres proportions (barres plus étroites, lignes plus serrées) : les fractions fixes IV_STAT_ROWS / IV_BAR_X
    tombaient à côté et les IV lus étaient faux (27 lu 21, 8 lu 20...). Les lignes (y) viennent de la colonne EV (cadres propres, même hauteur), la
    largeur des barres d'IV de leur bord droit commun."""
    try:
        H, W = rgb.shape[:2]
        mx, mn = rgb.max(axis=2).astype(np.int16), rgb.min(axis=2).astype(np.int16)
        m = ((mn >= 140) & (mx - mn <= 50)).astype(np.uint8) * 255
        m[: int(0.18 * H)] = 0
        k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(25, int(0.04 * W)), 1))
        lines = cv2.morphologyEx(m, cv2.MORPH_OPEN, k)
        n, _l, st, _c = cv2.connectedComponentsWithStats(lines)
        L = [(int(st[i, 0]), int(st[i, 1]), int(st[i, 2]), int(st[i, 3])) for i in range(1, n)
             if st[i, 2] >= 0.07 * W and st[i, 3] <= max(8, 0.013 * H)]
        groups = []                                           # cadres alignés : même bord droit (+-5 px)
        for x, y, w, h in sorted(L, key=lambda t: t[0] + t[2]):
            for g in groups:
                if abs(g["r"] - (x + w)) <= 5:
                    g["l"].append((x, y, w, h))
                    break
            else:
                groups.append({"r": x + w, "l": [(x, y, w, h)]})
        groups = [g for g in groups if len(g["l"]) >= 8]
        if len(groups) < 2:
            return None
        groups.sort(key=lambda g: g["r"])
        iv, ev = groups[0], groups[-1]                        # IV à gauche, EV à droite
        ys = sorted(t[1] for t in ev["l"])
        ys = [y for i, y in enumerate(ys) if i == 0 or y - ys[i - 1] > 2]
        if len(ys) < 12:
            return None
        ys = ys[:12]
        rows = [(ys[2 * i], ys[2 * i + 1]) for i in range(6)]
        if any(not 0.004 * H <= b - a <= 0.03 * H for a, b in rows):
            return None
        th = int(np.median([t[3] for t in iv["l"]]))
        xs = sorted(t[0] for t in iv["l"])
        left = xs[0] if len(xs) < 3 else min(x for x in xs if sum(abs(x - y) <= 3 for y in xs) >= 2)
        x0, x1 = left + max(2, th), iv["r"] - max(2, th) - 1
        if not 0.06 * W <= x1 - x0 <= 0.40 * W:
            return None
        ev_x0 = min(t[0] for t in ev["l"])
        return {"x0": x0, "x1": x1, "rows": rows, "ev_x0": ev_x0}
    except Exception:
        return None


def _bar_x_range(rgb: np.ndarray, panel=None) -> tuple:
    """(x0, x1) = début et fin de l'INTÉRIEUR des barres d'IV, mesurés sur l'image : les 6 barres ont le même cadre clair (gris-bleu), donc ses deux
    bords verticaux sont les colonnes « claires et peu colorées » présentes à la même place dans (presque) toutes les lignes de stats.
    Avant, la position venait de IV_BAR_X (fraction fixe mesurée sur UNE fenêtre) : selon la forme de la fenêtre le cadre n'est pas au même endroit,
    le début de la barre était coupé (PV 2 lu 0, 18 lu 16). Si le cadre n'est pas trouvé, on retombe sur IV_BAR_X."""
    H_img, W_img = rgb.shape[:2]
    if panel is None:
        panel = layout.Panel.legacy(rgb.shape)
    # tailles ci-dessous : « w » = largeur de la page (px), « h » = sa hauteur (px) ; elles suivent la taille réelle du cadre, pas celle de la fenêtre
    w, h = panel.width, panel.height
    fallback = (int(panel.x(IV_BAR_X[0])), int(panel.x(IV_BAR_X[1])))
    try:
        top, bottom = IV_STAT_ROWS
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        lo, hi = max(0, int(panel.x(0.15))), min(W_img, int(panel.x(0.65)))
        if hi - lo < 20:
            return fallback
        band_h = (bottom - top) * h / 6.0
        need = max(12, int(0.011 * h))                      # hauteur minimale d'un bord VERTICAL (px) : plus que l'épaisseur des bords haut + bas du cadre
        votes = np.zeros(hi - lo, dtype=np.int32)
        votes_h = np.zeros(hi - lo, dtype=np.int32)          # colonnes où le cadre a ses bords HAUT et BAS (au moins ~6 px clairs)
        for k in range(6):
            ya, yb = int(panel.y(top) + band_h * k), int(panel.y(top) + band_h * (k + 1))
            ya, yb = max(0, ya), min(H_img, yb)
            if yb <= ya:
                return fallback
            m = (hsv[ya:yb, lo:hi, 1] <= 55) & (hsv[ya:yb, lo:hi, 2] >= 130)
            votes += (m.sum(axis=0) >= need).astype(np.int32)
            votes_h += (m.sum(axis=0) >= 6).astype(np.int32)
        cols = votes >= 5
        runs, start = [], None
        for i, c in enumerate(list(cols) + [False]):
            if c and start is None:
                start = i
            elif not c and start is not None:
                if i - start >= 2:
                    runs.append((start + lo, i - 1 + lo))
                start = None
        if not runs:
            return fallback
        max_edge = max(4, int(0.008 * w))                  # un bord du cadre est un trait fin (~5 px sur 2358)
        edges = [r for r in runs if r[1] - r[0] + 1 <= max_edge]

        def framed(a, b) -> bool:                           # entre les deux bords, le cadre (bords haut / bas) doit courir sans interruption
            seg = votes_h[a[1] + 1 - lo:b[0] - lo]
            return seg.size > 0 and float((seg >= 5).mean()) >= 0.97
        pair = next(((a, b) for a in edges for b in edges
                     if 0.12 * w <= b[0] - a[1] <= 0.32 * w and framed(a, b)), None)
        if pair is None:
            return fallback
        left, right = pair
        x0, x1 = left[1] + 1, right[0] - 1
        if not 0.10 * w <= x1 - x0 <= 0.32 * w:
            return fallback
        return x0, x1
    except Exception:
        return fallback


IV_BAR_DIST = globals().get("IV_BAR_DIST", 70)       # écart de couleur (somme R+V+B) avec la piste VIDE à partir duquel une colonne compte comme « remplie »


def _bar_values(rgb: np.ndarray, perfect: list, info: list = None, panel=None, bars=None) -> list:
    """Valeur exacte de chaque IV (0-31) d'après la longueur de sa barre colorée. « Parfait » (template) vaut toujours 31.

    Une colonne est « remplie » si elle est assez saturée et lumineuse (réglage d'origine) OU si sa couleur s'écarte nettement de la piste VIDE.
    La couleur de la piste vide est lue sur le bord droit de la barre de la même ligne : elle s'adapte donc toute seule à un autre PC / une
    autre compression vidéo (Parsec...) où les couleurs sortent plus ternes et où seuls les seuils de saturation ne suffisaient plus
    (tous les IV autres que 31 ressortaient à 0).  `info` (liste facultative) reçoit, par stat, un petit diagnostic pour le test « Lecture des IV »."""
    h_total, w_total = rgb.shape[:2]
    if panel is None:
        panel = layout.Panel.legacy(rgb.shape)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    top, bottom = IV_STAT_ROWS
    x0, x1 = (bars["x0"], bars["x1"]) if bars else _bar_x_range(rgb, panel)
    width = max(1, x1 - x0 + 1)
    tail = max(2, width // 25)                                                      # ~4 % du bord droit : piste vide quand l'IV < 31
    inset = max(1, width // 80)                                                     # on s'écarte un peu du bord : le liseré du cadre déborde quand l'image est rééchantillonnée
    out = []
    for k in range(6):
        if perfect[k]:
            out.append(31)
            if info is not None:
                info.append("parfait")
            continue
        y = int(panel.y(top + (bottom - top) * (k + 0.5) / 6))
        if bars:
            y = (bars["rows"][k][0] + bars["rows"][k][1]) // 2
        # La barre fait ~12 px de haut : au lieu de se fier à UNE ligne de pixels (un décalage de 5 px la ratait), on cherche, dans une
        # fenêtre autour de la ligne attendue, la ligne de pixels la plus « remplie » (colorée) et on mesure dessus.
        half = max(3, int((bottom - top) * panel.height / 6 * 0.4))
        if bars:
            half = max(3, int((bars["rows"][k][1] - bars["rows"][k][0]) * 0.45))
        y = max(0, min(h_total - 1, y))
        wa, wb = max(0, y - half), min(h_total, y + half + 1)
        win = hsv[wa:wb, x0:x1 + 1]
        rowscore = ((win[..., 1] >= 70) & (win[..., 2] >= 110)).sum(axis=1)
        if len(rowscore) and rowscore.max() >= 2:
            # la barre = la série de lignes colorées la plus ÉPAISSE (~12 px) : les liserés du cadre sont fins (2-3 px) mais colorés sur toute la longueur,
            # ils battaient une petite barre (IV 2 ou 9) dès que l'image était un peu floue (fenêtre 720p, compression vidéo)
            good = rowscore >= 2
            best_run, run_start = (0, 0), None
            for i_, g_ in enumerate(list(good) + [False]):
                if g_ and run_start is None:
                    run_start = i_
                elif not g_ and run_start is not None:
                    if i_ - run_start > best_run[1] - best_run[0]:
                        best_run = (run_start, i_)
                    run_start = None
            if best_run[1] - best_run[0] >= 6:
                y = wa + (best_run[0] + best_run[1] - 1) // 2
        ya, yb = max(0, y - 1), y + 2
        row_hsv = hsv[ya:yb, x0:x1 + 1]
        colored = (row_hsv[..., 1] >= 70) & (row_hsv[..., 2] >= 110)
        px = rgb[ya:yb, x0:x1 + 1].astype(np.int16)
        track = np.median(px[:, -(tail + inset):-inset].reshape(-1, 3), axis=0)
        track_is_colored = bool(colored[:, -(tail + inset):-inset].mean() >= 0.5)                   # barre pleine jusqu'au bout : pas de piste visible à comparer
        diff = np.abs(px - track).sum(axis=2) >= IV_BAR_DIST
        by_color = (colored.sum(axis=0) >= 2)
        by_diff = (diff.sum(axis=0) >= 2) if not track_is_colored else np.zeros_like(by_color)
        filled = by_color | by_diff
        n, gap = 0, 0
        for f in filled:                                                           # remplissage continu depuis la gauche
            if f:
                n += gap + 1
                gap = 0
            else:
                gap += 1
                if gap > 3:
                    break
        val = max(0, min(30, int(round(31 * n / width))))
        out.append(val)
        if info is not None:
            n_old = int(by_color.sum())
            info.append(f"{val} (remplissage {n}/{width}px, par couleur seule {n_old}px, piste vide RVB {tuple(int(c) for c in track)})")
    return out


def read_page(rgb: np.ndarray) -> dict:
    """Analyse la page Stats : {"on_page", "perfect" (nombre de « Parfait »), "stats" (6 booléens PV..Vitesse), "scale", "score", "panel"}.
    Le cadre de la page est d'abord RETROUVÉ sur l'image (titre « IV ET EV », toute la largeur) : la page peut être décalée / d'une autre taille
    selon le format de la fenêtre, toutes les zones sont placées par rapport à ce titre."""
    global _scale_hint
    anchor, parfait = _template("iv_page.png"), _template("iv_parfait.png")
    if anchor is None or parfait is None:
        raise SystemExit("Images manquantes dans ./templates : iv_page.png et iv_parfait.png (fournies avec le bot).")
    score, panel, scale = find_panel(rgb)
    none6 = [False] * 6
    if score < IV_PAGE_CONF:
        return {"on_page": False, "perfect": 0, "stats": none6, "values": [None] * 6, "scale": scale, "score": score, "panel": panel}
    _scale_hint = scale
    canon, cp = panel.canonical(rgb), layout.Panel(1.0, 0.0, 0.0, True)      # tout ce qui suit se lit sur la page ramenée à la taille de référence
    bars = locate_bars(canon)                                        # barres retrouvées par leur forme (sinon : anciennes fractions fixes)
    if bars:
        Hc, Wc = canon.shape[:2]
        px0 = bars["x1"] + 3
        px1 = max(px0 + 20, min(bars["ev_x0"] - 3, bars["x1"] + int(0.25 * Wc), Wc))
        py0, py1 = max(0, bars["rows"][0][0] - 8), min(Hc, bars["rows"][5][1] + 8)
        pbox = (px0, py0, px1, py1)
    else:
        px0, py0, px1, py1 = cp.box(canon.shape, IV_PARFAIT_REGION)
        pbox = (px0, py0, px1, py1)
    mask = _yellow_mask(np.ascontiguousarray(canon[py0:py1, px0:px1]))
    pscore, pscale, _pl = layout.find(mask, parfait, hint=1.0, conf=IV_MATCH_CONF)
    base = {"on_page": True, "scale": scale, "score": score, "panel": panel, "canon": canon, "bars": bars, "parfait_box": pbox}
    if pscore < IV_MATCH_CONF:
        return {**base, "perfect": 0, "stats": none6, "values": _bar_values(canon, none6, panel=cp, bars=bars)}
    t = _resized(parfait, pscale)
    res = np.nan_to_num(cv2.matchTemplate(mask, t, cv2.TM_CCOEFF_NORMED))
    rows = []
    ys, xs = np.where(res >= IV_MATCH_CONF)
    for y, x in sorted(zip(ys, xs), key=lambda p: -res[p[0], p[1]]):
        if all(abs(y - ry) > t.shape[0] * 0.7 for ry in rows):          # une mention par ligne de stat
            rows.append(y)
    stats = [False] * 6
    for y in rows:
        yy = py0 + y + t.shape[0] / 2
        if bars:
            k = min(range(6), key=lambda i: abs(yy - (bars["rows"][i][0] + bars["rows"][i][1]) / 2))
        else:
            k = _stat_band(yy, canon.shape[0], cp)
        stats[k] = True
    return {**base, "perfect": min(6, len(rows)), "stats": stats, "values": _bar_values(canon, stats, panel=cp, bars=bars)}


_gender_origin = (0, 0)
_gender_box = None          # (x, y, w, h) de l'icône retenue dans le cadre IV_GENDER_REGION (pour l'image annotée des tests)
_pick_box = None


def _gender_pick(masks: dict, shape, close: bool = False):
    """Plus grosse tache en forme d'icône parmi les masques {"M": ..., "F": ...}. `close` recolle une icône morcelée (bords anti-aliasés)."""
    global _pick_box
    best, best_area, _pick_box = None, 0, None
    max_area = 0.10 * shape[0] * shape[1]
    kernel = np.ones((3, 3), np.uint8)
    for name, m in masks.items():
        m = m.astype(np.uint8)
        if close:
            m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, kernel)
        n, _, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        for k in range(1, n):
            w, hh, area = st[k, cv2.CC_STAT_WIDTH], st[k, cv2.CC_STAT_HEIGHT], st[k, cv2.CC_STAT_AREA]
            if IV_GENDER_MIN_AREA <= area <= max_area and 0.6 <= hh / max(1, w) <= 2.2 and area > best_area:
                best, best_area = name, int(area)
                _pick_box = (int(st[k, cv2.CC_STAT_LEFT]), int(st[k, cv2.CC_STAT_TOP]), int(w), int(hh))
    return best


_gender_real_box = None     # (x, y, w, h) de l'icône retenue, en pixels de la capture RÉELLE (pour les images annotées)


def _gender_passes(crop: np.ndarray):
    """3 passes de lecture du sexe sur une zone (RGB) : (« M » / « F » / None, cadre de l'icône dans la zone)."""
    global _pick_box
    hsv = cv2.cvtColor(crop, cv2.COLOR_RGB2HSV)
    h, s_, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    bright = (s_ >= 110) & (v >= 170)
    # F : rose / rouge. La teinte s'arrête à 3 (et non 8) : le bandeau ORANGE du nom (teinte ~7) passait dans le masque, se collait à l'icône ♀
    # rose et formait une énorme tache rejetée (taille / forme) -> « sexe ? » sur les femelles.
    masks = {"M": bright & (h >= 96) & (h <= 118),                 # bleu (le bandeau violet du nom est à ~123 : exclu)
             "F": bright & ((h >= 155) | (h <= 3))}                # rose / rouge (pas l'orange)
    g = _gender_pick(masks, hsv.shape)
    if g is not None:
        return g, _pick_box
    # 2e passe, plus tolérante ; on retire aussi tout ce qui a la couleur du fond du cadre (bandeau), sinon l'icône s'y fond.
    c16 = crop.astype(np.int16)
    bg = np.median(c16.reshape(-1, 3), axis=0)
    not_bg = np.abs(c16 - bg).sum(axis=2) > 60
    loose = {"M": not_bg & (s_ >= 70) & (v >= 140) & (h >= 92) & (h <= 120),
             "F": not_bg & (s_ >= 55) & (v >= 150) & ((h >= 148) | (h <= 3))}
    g = _gender_pick(loose, hsv.shape, close=True)
    if g is not None:
        return g, _pick_box
    # 3e passe : bandeau du nom de la MÊME teinte que l'icône (ex. bandeau bleu des Pokémon Eau : fond 96,168,250 / icône 64,152,248
    # + ombre marine 16,40,104). Les seuils absolus ne séparent plus rien ; on cherche donc ce qui est PLUS SATURÉ que le fond du cadre
    # (remplissage de l'icône) ou nettement plus sombre (son ombre), et on classe par teinte.
    bg_s = float(np.median(s_))
    bg_v = float(np.median(v))
    ink = (s_ >= bg_s + 20) | ((v <= bg_v - 60) & (s_ >= 120))
    ink = ink & not_bg & (v >= 60)
    g = _gender_pick({"M": ink & (h >= 92) & (h <= 125),
                      "F": ink & ((h >= 148) | (h <= 3))}, hsv.shape, close=True)
    return g, (_pick_box if g is not None else None)


def read_gender(rgb: np.ndarray, panel=None, zone=None) -> str:
    """Sexe lu sur la 1re page du résumé : "M" (icône bleue), "F" (icône rouge/rose) ou None (rien de net).
    L'icône est cherchée dans la zone « juste après le nom » (shiny.name_zone : suit le nom et la taille de la page, quelle que soit la fenêtre) ;
    si cette zone est introuvable, on retombe sur l'ancienne zone fixe IV_GENDER_REGION (page ramenée à la taille de référence)."""
    global _gender_box, _gender_origin, _gender_real_box
    _gender_box, _gender_real_box = None, None
    if zone is None:
        try:
            si = shiny.read_page(rgb)
            zone = si["zone"] if si["on_page"] else None
            panel = panel or (si["panel"] if si["on_page"] else None)
        except SystemExit:
            raise
        except Exception:
            zone = None
    if zone is not None:
        x0, y0, x1, y1 = zone
        g, box = _gender_passes(np.ascontiguousarray(rgb[y0:y1, x0:x1]))
        if g is not None:
            _gender_box, _gender_origin = box, (x0, y0)
            _gender_real_box = (box[0] + x0, box[1] + y0, box[2], box[3])
            return g
    # repli : ancienne zone fixe sur la page ramenée à la taille de référence
    panel0 = panel or shiny.page_panel(rgb)
    canon = panel0.canonical(rgb)
    cp = layout.Panel(1.0, 0.0, 0.0, True)
    ox, oy = cp.box(canon.shape, IV_GENDER_REGION)[:2]
    g, box = _gender_passes(np.ascontiguousarray(_crop(canon, IV_GENDER_REGION, panel=cp)))
    if g is not None:
        _gender_box, _gender_origin = box, (ox, oy)
        _gender_real_box = (int(panel0.ox + (box[0] + ox) * panel0.k), int(panel0.oy + (box[1] + oy) * panel0.k), int(box[2] * panel0.k), int(box[3] * panel0.k))
    return g


def _gender_debug(rgb: np.ndarray, num: int) -> None:
    """Sexe non reconnu : enregistre la capture (cadre de lecture dessiné) et affiche les couleurs vues dans le cadre, pour régler les seuils."""
    try:
        panel = shiny.page_panel(rgb)
        hsv = cv2.cvtColor(_crop(rgb, IV_GENDER_REGION, panel=panel), cv2.COLOR_RGB2HSV).reshape(-1, 3)
        col = hsv[(hsv[:, 1] >= 55) & (hsv[:, 2] >= 120)]
        if len(col):
            hh, ss, vv = (int(np.median(col[:, i])) for i in range(3))
            print(f"  [sexe ?] Pokémon {num} : {len(col)} px colorés dans le cadre, teinte médiane H={hh} S={ss} V={vv} (bleu ~96-118, rose/rouge >=155 ou <=8)")
        else:
            print(f"  [sexe ?] Pokémon {num} : aucun pixel coloré dans le cadre IV_GENDER_REGION (cadre mal placé ou page pas affichée ?)")
        _annotated(rgb, f"sexe_inconnu_p{num}", [("sexe", panel.frac_box(rgb.shape, IV_GENDER_REGION), (255, 0, 255))])
    except Exception as e:
        print("  [sexe ?] diagnostic impossible :", e)


def _grab() -> np.ndarray:
    return np.array(grab_native().convert("RGB"))


def read_screen() -> dict:
    return read_page(_grab())


def _read_with_retry() -> dict:
    """Lit la page IV ; réessaie quelques fois si le titre n'est pas encore affiché (transition d'écran)."""
    info = read_screen()
    for _ in range(3):
        if info["on_page"]:
            break
        time.sleep(0.45)
        check_stop()
        info = read_screen()
    return info


def _watch() -> np.ndarray:
    """Petite zone de l'écran (niveaux de gris) surveillée pour détecter qu'une page a changé / ne bouge plus."""
    img = np.array(grab_native().convert("L"))
    panel = shiny.page_panel(img)
    sub = panel.crop(img, IV_STATS_WATCH)[0]
    if sub.size == 0:
        sub = img
    return cv2.resize(sub, (160, 90), interpolation=cv2.INTER_AREA).astype(np.int16)


def _press(key: str, delay: float = None) -> None:
    """Appuie sur une touche puis attend le STRICT nécessaire : que l'écran change, puis qu'il se stabilise
    (au lieu d'une pause fixe). `delay` n'est plus utilisé (gardé pour compatibilité)."""
    check_stop()
    before = _watch()
    t0 = time.perf_counter()
    key_press(key)
    time.sleep(IV_MIN_WAIT)
    prev, changed, stable = before, False, 0
    while True:
        check_stop()
        cur = _watch()
        elapsed = time.perf_counter() - t0
        if not changed:
            if float(np.abs(cur - before).mean()) >= IV_CHANGE_THRESH:
                changed = True
            elif elapsed >= IV_NOCHANGE_WAIT:
                return                                  # rien n'a changé (2 Pokémon identiques) : on lit quand même
        else:
            stable = stable + 1 if float(np.abs(cur - prev).mean()) <= IV_STABLE_THRESH else 0
            if stable >= 2:                              # 2 captures consécutives identiques : l'animation est finie
                return
        prev = cur
        if elapsed >= IV_MAX_WAIT:
            return
        time.sleep(0.02)


def _open_summary() -> None:
    """Séquence d'ouverture (o, Droite, E, E) : on arrive sur la 1re page du résumé du premier Pokémon.
    Option « Pokémon avec Vol » (onglet OPTIONS) : « Résumé » n'est plus la 1re entrée du menu du Pokémon (Vol passe devant),
    donc on ajoute un Bas avant le dernier E : o, Droite, E, Bas, E."""
    seq = list(IV_OPEN_SEQUENCE)
    if RUNTIME.get("fly_menu", False):
        seq = seq[:-1] + [IV_NEXT_KEY] + seq[-1:]
    for key in seq:
        _press(key)


def _close_summary() -> None:
    """Referme les menus (IV_CLOSE_SEQUENCE : Retour x3 puis Échap) et rend la main sur la carte."""
    for key in IV_CLOSE_SEQUENCE:
        if str(key).lower() in ("esc", "escape"):     # Échap rouvrirait le menu du jeu : jamais envoyé
            continue
        _press(key)
    time.sleep(0.3)


def _push(rows: list, **kw) -> None:
    ui_set(ivs=[{"g": r["g"], "s": list(r["s"]), "n": r["n"], "sh": r.get("sh")} for r in rows], **kw)


NAMES = ("PV", "Atq", "Déf", "A.Sp", "D.Sp", "Vit")


def run_after_batch(count: int = None, force: bool = False, close: bool = True, shiny_only: bool = False, strict_shiny: bool = True,
                    stats_only: bool = False) -> dict:
    """Lit sexe + IV de `count` Pokémon, referme les menus. Retourne {"results", "genders", "jackpots", "message", "error"}
    ou None si le contrôle est désactivé (IV_CHECK_ENABLED) et qu'on ne force pas (bouton Check IV)."""
    count = count or IV_CHECK_COUNT or EGGS_PER_BATCH
    if not (IV_CHECK_ENABLED or force):
        return None
    check_shiny = (IV_CHECK_SHINY or shiny_only) and not stats_only     # shiny_only (Breed shiny express) : on lit UNIQUEMENT l'étoile, jamais la page Stats
    # stats_only (Breed express rapide) : ni sexe ni étoile (l'étoile a déjà été lue sur la carte) -> on reste sur la page Stats et on fait
    # seulement Bas d'un Pokémon à l'autre, sans aller-retour Gauche / Droite par la 1re page du résumé.
    rows = [{"g": None, "s": [None] * 6, "n": None, "sh": None} for _ in range(count)]
    ui_set(state="run", title="Contrôle des IV", label="Pokémon vérifiés", value=0, total=count,
           phase=None, p_total=None, mirror=True, show_count=True, steps_per_egg=1,
           action="Ouverture du résumé du premier Pokémon...")
    _push(rows, iv_head=("lecture en cours...", "run"))
    print(f"\n=== Contrôle des IV ({count} Pokémon) ===")
    log(f"Contrôle des IV : {count} Pokémon")
    _open_summary()

    results, genders, shiny_list, error = [], [], [], None
    values_list = []                  # 6 valeurs d'IV (0-31) de chaque Pokémon lu : sert aux règles « stats obligatoires » (targets.py)
    for i in range(count):
        check_stop()
        # --- 1re page du résumé : sexe + shiny, lus sur la MÊME capture (pour le 1er Pokémon on y est déjà ; pour les suivants
        #     on revient d'une page). Le shiny ne coûte donc aucune touche de plus que le sexe.
        visit = (not stats_only) and (check_shiny or (IV_READ_GENDER and (i == 0 or IV_GENDER_ALL)))
        g, sh = None, None
        if visit:
            if i > 0 and not shiny_only:             # shiny_only : on ne quitte jamais la 1re page, rien à « revenir »
                _press(IV_BACK_KEY)
            rgb = _grab()
            if check_shiny:
                sinfo = shiny.read_page(rgb)
                for _ in range(6 if not strict_shiny else 3):        # la page peut finir de s'afficher (Check IV : on insiste plus longtemps)
                    if sinfo["on_page"]:
                        break
                    time.sleep(0.3)
                    check_stop()
                    rgb = _grab()
                    sinfo = shiny.read_page(rgb)
                sh = sinfo["shiny"] if sinfo["on_page"] else None    # None = page non reconnue : JAMAIS « pas shiny » par défaut
            if IV_READ_GENDER and not shiny_only:
                g = read_gender(rgb)
                for _ in range(2):                                   # icône pas encore dessinée / lue de travers : on re-capture la même page
                    if g is not None:
                        break
                    time.sleep(0.3)
                    check_stop()
                    rgb = _grab()
                    g = read_gender(rgb)
                if g is None:
                    _gender_debug(rgb, i + 1)
        rows[i]["g"], rows[i]["sh"] = g, sh
        genders.append(g)
        shiny_list.append(sh)
        _push(rows)
        if sh:
            print(f"  Pokémon {i + 1} (emplacement {IV_FIRST_SLOT + i}) : ★ SHINY ★")
            log(f"SHINY : Pokémon {i + 1} (emplacement {IV_FIRST_SLOT + i})")
            bump("shinies")
            notify("jackpot")
        if check_shiny and sh is None:
            save_debug("iv_resume")
            if strict_shiny or shiny_only:                   # modes d'élevage : un shiny non vérifié ne doit jamais passer pour « pas shiny »
                error = f"page Résumé non reconnue au Pokémon {i + 1} (shiny non vérifié)"
                break
            print(f"  [shiny ?] Pokémon {i + 1} : page Résumé non reconnue, shiny non vérifié ; on continue avec les IV (voir ./debug/iv_resume_*.png)")
            log(f"Check IV : Pokémon {i + 1} : page Résumé non reconnue, on continue")
        if shiny_only:                               # pas de page Stats : on passe directement au Pokémon suivant (Bas)
            ui_set(value=i + 1, action=f"Pokémon {i + 1}/{count} : " + ("SHINY" if sh else "pas shiny"))
            if i < count - 1:
                _press(IV_NEXT_KEY)
            continue
        if visit or i == 0:
            _press(IV_STATS_KEY)
        # --- IV : page Stats
        info = _read_with_retry()
        if not info["on_page"]:
            error = f"page IV non reconnue au Pokémon {i + 1}"
            save_debug("iv_page")
            _push(rows)
            break
        n = info["perfect"]
        results.append(n)
        values_list.append(list(info["values"]))
        rows[i]["s"], rows[i]["n"] = info["values"], n
        slot = IV_FIRST_SLOT + i
        sexe = {"M": "mâle", "F": "femelle"}.get(g, "sexe ?")
        found = " ".join(f"{NAMES[k]}={v}" for k, v in enumerate(info["values"]))
        print(f"  Pokémon {i + 1} (emplacement {slot}) : {sexe} · {n} stat(s) à 31 [{found}]" + ("   <<< 6 IV !!!" if n == 6 else ""))
        log(f"IV Pokémon {i + 1} (emplacement {slot}) : {sexe}, {n} x 31 ({found})")
        _push(rows)
        ui_set(value=i + 1, action=f"Pokémon {i + 1}/{count} : {n} stat(s) à 31")
        if n == 6:
            bump("jackpots")
            if not sh:
                notify("jackpot")
        if i < count - 1:
            _press(IV_NEXT_KEY)

    if close:                 # close=False : l'appelant referme lui-même (Breed express)
        _close_summary()      # Retour x3 + Échap : on sort des menus, même si la lecture a été interrompue
    jackpots = [i + 1 for i, n in enumerate(results) if n == 6]
    shinies = [i + 1 for i, s in enumerate(shiny_list) if s]
    best = max(results) if results else 0

    def slots_of(idx) -> str:
        return ", ".join(str(IV_FIRST_SLOT + k - 1) for k in sorted(set(idx)))

    if jackpots or shinies:
        label = " + ".join(x for x in ("6 IV" if jackpots else "", "SHINY" if shinies else "") if x)
        parts = []
        if jackpots:
            parts.append(f"6 IV TROUVÉ ! (emplacement {slots_of(jackpots)})")
        if shinies:
            parts.append(f"SHINY TROUVÉ ! (emplacement {slots_of(shinies)})")
        message = " ".join(parts) + " "
        if error:
            message += f"(lecture interrompue : {error}) "
        head = (f"{label} TROUVÉ ! Emplacement {slots_of(jackpots + shinies)}", "gold")
    elif shiny_only and not error:
        message = "Aucun shiny. "
        head = ("pas de shiny", "none")
    elif error:
        message = f"Contrôle des IV interrompu : {error}. "
        head = (f"lecture impossible ({len(results)}/{count})", "error")
    else:
        message = f"Aucun 6 IV (meilleur : {best} stat(s) à 31)" + (", aucun shiny. " if IV_CHECK_SHINY else ". ")
        head = (f"aucun 6 IV · meilleur {best}×31" + (" · pas de shiny" if IV_CHECK_SHINY else ""), "none")
    _push(rows, iv_head=head)
    ui_set(action=message.strip())
    print(message)
    log(message)
    return {"results": results, "values": values_list, "genders": genders, "jackpots": jackpots, "shinies": shinies, "shiny": shiny_list,
            "message": message, "error": error}


def _annotated(rgb: np.ndarray, name: str, boxes) -> None:
    """Enregistre la capture avec les zones de recherche dessinées (./debug/), pour ajuster les réglages."""
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        img = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        h, w = img.shape[:2]
        for label, (x0, y0, x1, y1), col in boxes:
            cv2.rectangle(img, (int(x0 * w), int(y0 * h)), (int(x1 * w), int(y1 * h)), col, 2)
            cv2.putText(img, label, (int(x0 * w) + 4, int(y0 * h) + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, 2)
        path = os.path.join(DEBUG_DIR, time.strftime(f"{name}_%Y%m%d_%H%M%S.png"))
        cv2.imwrite(path, img)
        print(f"Image annotée : {path}")
    except Exception as e:
        print("Image annotée impossible :", e)


def iv_hits(rgb: np.ndarray, info: dict) -> list:
    """Cadres (pixels) de ce que la lecture des IV a trouvé : titre « IV ET EV », mots « Parfait », longueur mesurée de chaque barre."""
    h, w = rgb.shape[:2]
    hits = []
    anchor, parfait = _template("iv_page.png"), _template("iv_parfait.png")
    panel = info.get("panel") or layout.Panel.legacy(rgb.shape)
    oy = 0
    gray = cv2.cvtColor(rgb[:int(0.62 * h)], cv2.COLOR_RGB2GRAY)
    sc, _s, box = testreport.match_box(gray, anchor, [info["scale"]] if info.get("scale") else _SCALES)
    good = sc >= IV_PAGE_CONF
    hits.append((f"titre {sc:.2f}" + ("" if good else f" (<{IV_PAGE_CONF:.2f}: pas reconnu)"), testreport.offset(box, 0, oy), testreport.GREEN if good else testreport.ORANGE))
    if not info["on_page"]:
        return hits
    bars = info.get("bars")
    pb = info.get("parfait_box") or panel.box(rgb.shape, IV_PARFAIT_REGION)
    px, py = pb[0], pb[1]
    mask = _yellow_mask(np.ascontiguousarray(rgb[pb[1]:pb[3], pb[0]:pb[2]]))
    pscore, pscale, _pl = layout.find(mask, parfait, hint=panel.k, conf=IV_MATCH_CONF)
    if pscore >= IV_MATCH_CONF:
        t = _resized(parfait, pscale)
        res = np.nan_to_num(cv2.matchTemplate(mask, t, cv2.TM_CCOEFF_NORMED))
        rows = []
        ys, xs = np.where(res >= IV_MATCH_CONF)
        for y, x in sorted(zip(ys, xs), key=lambda p_: -res[p_[0], p_[1]]):
            if all(abs(y - ry) > t.shape[0] * 0.7 for ry, _rx in rows):
                rows.append((y, x))
        for y, x in rows:
            hits.append((f"Parfait {float(res[y, x]):.2f}", (x + px, y + py, t.shape[1], t.shape[0]), testreport.GREEN))
    top, bottom = IV_STAT_ROWS
    x0, x1 = (bars["x0"], bars["x1"]) if bars else _bar_x_range(rgb, panel)
    if bars:
        for (ya, yb) in bars["rows"]:
            hits.append(("", (x0 - 3, ya, x1 - x0 + 6, yb - ya + 4), (255, 0, 255)))      # cadre magenta = barre retrouvée par sa forme
    for k, v in enumerate(info["values"]):
        if v is None:
            continue
        yc = (bars["rows"][k][0] + bars["rows"][k][1]) // 2 if bars else int(panel.y(top + (bottom - top) * (k + 0.5) / 6))
        n = max(2, int(round((x1 - x0) * v / 31.0)))
        hits.append((f"{NAMES[k]} {v}", (x0, yc - 3, n, 6), testreport.CYAN))
    return hits


def check_now() -> None:
    """--iv-now : analyse l'écran actuel (page Stats « IV ET EV » affichée)."""
    print("Analyse dans 3 secondes : affiche la page Stats (IV ET EV) d'un Pokémon.")
    time.sleep(3)
    rgb = _grab()
    info = read_page(rgb)
    top, bottom = IV_STAT_ROWS
    if info.get("canon") is not None:
        rgb = info["canon"]                          # image annotée = la page ramenée à la taille de référence (les cadres tombent juste)
        info = {**info, "panel": layout.Panel(1.0, 0.0, 0.0, True), "scale": 1.0}
    panel = info.get("panel") or layout.Panel.legacy(rgb.shape)
    Hh, Ww = rgb.shape[:2]
    zones = [("titre IV ET EV", (0.0, 0.0, 1.0, 0.62), None)]
    pb = info.get("parfait_box")
    if pb:
        zones.append(("mots Parfait", (pb[0] / Ww, pb[1] / Hh, pb[2] / Ww, pb[3] / Hh), None))
    if not info.get("bars"):
        bx0, bx1 = IV_BAR_X
        zones += [(f"barre {NAMES[k]} (zone fixe : barres non retrouvees)", panel.frac_box(rgb.shape, (bx0, top + (bottom - top) * (k + 0.4) / 6, bx1, top + (bottom - top) * (k + 0.6) / 6)), None) for k in range(6)]
    hits = iv_hits(rgb, info)
    if not info["on_page"]:
        print(f"Page IV non reconnue (confiance {info['score']:.2f}, seuil {IV_PAGE_CONF:.2f}). Vérifie que la page « IV ET EV » est bien affichée en entier.")
        headline = f"Page IV NON reconnue (confiance {info['score']:.2f} < {IV_PAGE_CONF:.2f})"
        testreport.annotate(rgb, "iv_now", zones, hits, testreport.FAIL, headline)
        testreport.verdict(testreport.FAIL, "Page IV non reconnue : affiche « IV ET EV » en entier, puis regarde ./debug/iv_now_*.png (le cadre jaune « titre » doit couvrir le titre).")
        return
    print(f"Page IV reconnue (échelle {info['scale']:.2f}, confiance {info['score']:.2f}).")
    print(f"Stats à 31 (« Parfait ») : {info['perfect']}/6" + ("   -> 6 IV !" if info["perfect"] == 6 else ""))
    print("IV par stat : " + "  ".join(f"{NAMES[k]}={v}" for k, v in enumerate(info["values"])))
    diag = []
    _bar_values(rgb, info["stats"], diag, panel, bars=info.get("bars"))
    for k, d_ in enumerate(diag):
        print(f"  {NAMES[k]} : {d_}")
    read_any = info["perfect"] > 0 or any((v or 0) > 0 for v in info["values"])
    if read_any:
        state, text = testreport.OK, f"Page IV reconnue, {info['perfect']}/6 « Parfait », valeurs lues : " + " ".join(f"{NAMES[k]}={v}" for k, v in enumerate(info["values"]))
    else:
        state, text = testreport.WARN, ("Page reconnue mais AUCUNE barre lue (toutes à 0) : regarde les traits bleus de ./debug/iv_now_*.png, "
                                        "ils doivent partir de la barre ; sinon ajuste IV_BAR_X / IV_STAT_ROWS.")
    testreport.annotate(rgb, "iv_now", zones, hits, state, text)
    testreport.verdict(state, text)


def gender_now() -> None:
    """--gender-now : lit le sexe sur la 1re page du résumé d'un Pokémon."""
    print("Analyse dans 3 secondes : affiche la 1re page du résumé d'un Pokémon (avec l'icône du sexe).")
    time.sleep(3)
    rgb = _grab()
    sinfo = shiny.read_page(rgb)
    g = read_gender(rgb, sinfo["panel"] if sinfo["on_page"] else None, sinfo.get("zone"))
    zones = shiny.zones(rgb, sinfo)
    hits = shiny.hits(rgb, sinfo)
    if _gender_real_box is not None:
        hits.append((f"sexe {g}", _gender_real_box, testreport.GREEN))
    sexe = {"M": "Mâle (bleu)", "F": "Femelle (rouge)"}.get(g)
    print(sexe or "Sexe non reconnu : ajuste IV_GENDER_REGION (le cadre doit entourer l'icône ♂/♀).")
    if sinfo["on_page"]:
        print("SHINY : oui, étoile détectée !" if sinfo["shiny"] else "Pas shiny (aucune étoile).", f"(score {sinfo['star']:.2f})")
    else:
        print(f"Shiny : page Résumé non reconnue (confiance {sinfo['page']:.2f}).")
    if g and sinfo["on_page"]:
        state, text = testreport.OK, f"Sexe lu : {sexe} ; page Résumé reconnue ; étoile shiny : {'OUI' if sinfo['shiny'] else 'non'}"
    elif g or sinfo["on_page"]:
        state = testreport.WARN
        text = ("Sexe lu mais page Résumé NON reconnue (shiny non vérifiable)" if g else "Page Résumé reconnue mais sexe NON reconnu : ajuste IV_GENDER_REGION")
    else:
        state, text = testreport.FAIL, "Ni le sexe ni la page Résumé ne sont reconnus : affiche la 1re page du résumé d'un Pokémon, en entier"
    testreport.annotate(rgb, "gender_now", zones, hits, state, text)
    testreport.verdict(state, text)
