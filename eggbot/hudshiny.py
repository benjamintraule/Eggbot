"""Breed shiny express : détection du shiny SANS ouvrir les menus, en regardant l'équipe affichée en haut à gauche du jeu.

Chaque Pokémon shiny de l'équipe a une petite étoile jaune au-dessus de son icône ; les autres n'en ont pas.
Principe : on capture la fenêtre du jeu, on cherche dans la bande du HUD les taches de la couleur exacte de l'étoile
(taille et forme carrée vérifiées), et on compte les emplacements d'équipe grâce aux barres de PV vertes (preuve que le HUD est bien visible).
Tout est en coordonnées relatives : ça marche à n'importe quelle taille de fenêtre.

Test : python egg_bot.py --hud-shiny-now   (équipe visible en haut à gauche, sur la carte)
"""
import os
import time

import cv2
import numpy as np

from .config import *      # noqa: F401,F403
from .logger import log
from .winio import check_stop, grab_native
from . import layout, testreport

# Réglages relus à chaque appel (HUD_SHINY_SKIP_SLOTS / _SAMPLES / _INTERVAL : modifiables à chaud depuis le HUD).
# Valeurs mesurées sur une capture 2358x1343 (modifiables dans config.py : HUD_SHINY_*)
_STAR_RGB = np.array(globals().get("HUD_SHINY_STAR_RGB", (255, 208, 72)))
_STAR_TOL = int(globals().get("HUD_SHINY_COLOR_TOL", 14))
_STAR_REGION = globals().get("HUD_SHINY_STAR_REGION", (0.006, 0.030, 0.235, 0.075))   # (gauche, haut, droite, bas) en fraction de la fenêtre
_BAR_REGION = globals().get("HUD_SHINY_BAR_REGION", (0.006, 0.085, 0.235, 0.108))     # barres de PV vertes sous chaque icône
_STAR_AREA = 525 / (2358 * 2358)        # surface d'une étoile, en fraction de la surface (largeur²) de la fenêtre


def _crop(rgb, region):
    """Le HUD de l'équipe est collé en HAUT À GAUCHE et sa taille suit la HAUTEUR de la fenêtre : la zone part du bord gauche, quelle que soit la largeur (layout.py)."""
    sub, x0, y0 = layout.crop(rgb, region, "left")
    return sub, x0, y0


def _wr(rgb) -> float:
    """Largeur de référence (px) d'une image de cette hauteur : les écarts du HUD (emplacements, taille d'une étoile) se mesurent avec elle, pas avec la largeur réelle."""
    return layout.ref_width(rgb.shape[0])


def _slots(rgb) -> list:
    """Centres (x en pixels) des emplacements d'équipe, d'après les barres de PV vertes."""
    w = _wr(rgb)
    c, x_off, _ = _crop(rgb, _BAR_REGION)
    ci = c.astype(np.int16)
    m = (ci[..., 1] > 170) & (ci[..., 0] < 130) & (ci[..., 2] < 150)
    cols = np.nonzero(m.sum(0) > 0)[0]
    if cols.size == 0:
        return []
    gap = 0.012 * w
    groups, start, prev = [], cols[0], cols[0]
    for x in cols[1:]:
        if x - prev > gap:
            groups.append((start, prev))
            start = x
        prev = x
    groups.append((start, prev))
    return [x_off + (a + b) / 2 for a, b in groups]


def _stars(rgb) -> list:
    """Centres (x en pixels) des étoiles jaunes trouvées dans la bande du HUD."""
    h = rgb.shape[0]
    w = _wr(rgb)
    c, x_off, _ = _crop(rgb, _STAR_REGION)
    m = (np.abs(c.astype(np.int16) - _STAR_RGB).max(axis=2) <= _STAR_TOL).astype(np.uint8)
    n, _lab, stats, cent = cv2.connectedComponentsWithStats(m, connectivity=8)
    need = 0.4 * _STAR_AREA * w * w
    out = []
    for i in range(1, n):
        bw, bh, area = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT], stats[i, cv2.CC_STAT_AREA]
        if area >= need and 0.7 <= bw / max(bh, 1) <= 1.4:
            out.append(x_off + float(cent[i][0]))
    return out


def scan(rgb: np.ndarray) -> dict:
    """Une capture -> {"slots": nb d'emplacements vus (barres de PV vertes), "stars": [numéros d'emplacement (0 = le premier) avec une étoile]}.
    Le numéro d'emplacement se déduit de la position de l'étoile (emplacements espacés régulièrement), pas du nombre de barres vertes."""
    w = _wr(rgb)
    slots, stars = _slots(rgb), _stars(rgb)
    # Numéro d'emplacement : d'après les barres de PV vues (la taille du HUD n'est pas proportionnelle à la fenêtre : écart de ~3,0 % de la largeur sur une
    # capture, ~3,5 % sur une autre, donc l'ancienne formule fixe décalait les numéros : étoile de l'emplacement 5 annoncée « 6 »).
    # L'étoile est un peu à GAUCHE du centre de la barre (~0,2 écart d'emplacement).
    if len(slots) >= 2:
        gap = float(np.median(np.diff(sorted(slots))))
        first = min(slots)
        grid = [first + k * gap for k in range(6)]
        idx = {min(range(6), key=lambda k: abs(sx + 0.2 * gap - grid[k])) for sx in stars}
    else:
        idx = {max(0, int(round((sx - 0.0248 * w) / (0.0348 * w)))) for sx in stars}
    return {"slots": len(slots), "stars": sorted(i for i in idx if i >= int(HUD_SHINY_SKIP_SLOTS)), "n_stars": len(stars)}


def check(count: int = None) -> dict:
    """Plusieurs captures espacées ; retourne {"shinies": [...], "slots": n, "error": str|None, "results": [], "jackpots": []}.
    Le nombre de Pokémon dans l'équipe est libre (de 1 à 6) : `count` n'est pas exigé. error n'est renseigné que si le HUD de l'équipe
    n'est pas du tout visible (aucun emplacement reconnu et aucune étoile) : le bot ne doit alors PAS reset."""
    shinies, slots = set(), 0
    samples = max(1, int(HUD_SHINY_SAMPLES))
    for k in range(samples):
        check_stop()
        info = scan(np.array(grab_native().convert("RGB")))
        slots = max(slots, info["slots"])
        shinies.update(info["stars"])
        if shinies:
            break                                    # étoile vue : inutile d'attendre
        if k < samples - 1:
            time.sleep(float(HUD_SHINY_INTERVAL))
    err = None
    if not shinies and slots < 1:
        err = "HUD de l'équipe introuvable en haut à gauche (aucun emplacement reconnu ; voir ./debug/hud_shiny.png avec --hud-shiny-now)"
    log(f"HUD shiny : emplacements={slots}, étoiles aux emplacements {sorted(s + 1 for s in shinies)}")
    return {"shinies": sorted(shinies), "slots": slots, "error": err, "results": [], "jackpots": []}


def debug_hits(rgb: np.ndarray) -> list:
    """Cadres (pixels) de ce que la lecture a trouvé : un cadre par emplacement d'équipe (barre de PV verte) et un par étoile jaune."""
    h = rgb.shape[0]
    w = _wr(rgb)
    out = []
    by0, by1 = int(_BAR_REGION[1] * h), int(_BAR_REGION[3] * h)
    for k, cx in enumerate(_slots(rgb)):
        half = int(0.012 * w)
        out.append((f"emplacement {k + 1}", (int(cx) - half, by0, 2 * half, by1 - by0), testreport.CYAN))
    c, x_off, y_off = _crop(rgb, _STAR_REGION)
    m = (np.abs(c.astype(np.int16) - _STAR_RGB).max(axis=2) <= _STAR_TOL).astype(np.uint8)
    n, _lab, stats, _cent = cv2.connectedComponentsWithStats(m, connectivity=8)
    need = 0.4 * _STAR_AREA * w * w
    for i in range(1, n):
        bw, bh, area = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT], stats[i, cv2.CC_STAT_AREA]
        if area >= need and 0.7 <= bw / max(bh, 1) <= 1.4:
            out.append(("ETOILE", (x_off + int(stats[i, cv2.CC_STAT_LEFT]), y_off + int(stats[i, cv2.CC_STAT_TOP]), int(bw), int(bh)), testreport.GREEN))
    return out


def check_now() -> None:
    print("Mesure dans 3 secondes : jeu visible, équipe affichée en haut à gauche...")
    time.sleep(3)
    img = grab_native().convert("RGB")
    rgb = np.array(img)
    h, w = rgb.shape[:2]
    info = scan(rgb)
    print(f"Capture : {w}x{h}")
    for tol in (14, 30, 50):
        c, _x, _y = _crop(rgb, _STAR_REGION)
        n = int((np.abs(c.astype(np.int16) - _STAR_RGB).max(axis=2) <= tol).sum())
        print(f"  pixels « couleur d'étoile » (tolérance {tol}) dans la bande du HUD : {n}")
    stars = [i + 1 for i in info["stars"]]
    print(f"Emplacements vus : {info['slots']} | étoiles reconnues : {info['n_stars']} | emplacements avec étoile : {stars or 'aucun'}")
    zones = [("barres de PV (equipe)", layout.frac_box(rgb.shape, _BAR_REGION, "left"), None), ("bande des etoiles", layout.frac_box(rgb.shape, _STAR_REGION, "left"), None)]
    hits = debug_hits(rgb)
    if info["slots"] < 1 and not info["stars"]:
        text = "HUD de l'équipe NON vu : mets l'équipe visible en haut à gauche (sur la carte) ; les cadres jaunes doivent couvrir les barres de PV"
        state = testreport.FAIL
    else:
        text = f"HUD de l'équipe vu : {info['slots']} emplacement(s) ; " + (f"ETOILE shiny à l'emplacement {stars}" if stars else "aucune étoile shiny")
        state = testreport.OK
    testreport.annotate(rgb, "hud_shiny", zones, hits, state, text)
    testreport.verdict(state, text)
