"""Détection du shiny : la petite étoile jaune à côté du symbole de sexe, en haut de la page RÉSUMÉ d'un Pokémon.

Elle n'apparaît QUE sur la page Résumé (pas sur la page Stats / IV). On vérifie donc d'abord que la page Résumé est bien
affichée (mot « RÉSUMÉ » en haut à droite) : sans cela, le résultat est « inconnu » et jamais « pas shiny »
(on ne conclut jamais à tort qu'un Pokémon n'est pas shiny pour ensuite le relâcher).

Images de référence dans ./templates (masques) : iv_shiny.png (l'étoile) et iv_resume.png (le mot RÉSUMÉ).
Elles sont cherchées à toutes les tailles de fenêtre.
"""
import os
import time

import cv2
import numpy as np

from .config import *      # noqa: F401,F403
from .ui import print      # noqa: A004
from .winio import grab_native
from . import layout, testreport

SHINY_STAR_CONF = 0.75      # confiance pour reconnaître l'étoile (shiny : 0.90 et plus ; sans étoile : moins de 0.5)
SHINY_PAGE_CONF = 0.70      # confiance pour reconnaître la page Résumé
_SCALES = tuple(round(0.36 + 0.04 * i, 2) for i in range(38))
_scale_hint = None
_cache = {}


def _template(name: str):
    path = os.path.join(TEMPLATES_DIR, name)
    if not os.path.exists(path):
        raise SystemExit(f"Image manquante dans ./templates : {name} (fournie avec le bot).")
    mtime = os.path.getmtime(path)
    hit = _cache.get(name)
    if hit is None or hit[0] != mtime:
        hit = _cache[name] = (mtime, cv2.imread(path, cv2.IMREAD_GRAYSCALE))
    return hit[1]


def _yellow(rgb: np.ndarray) -> np.ndarray:
    """Pixels jaunes de l'étoile."""
    r, g, b = [rgb[..., i].astype(np.int16) for i in range(3)]
    return ((r > 150) & (g > 110) & (b < 140) & (r - b > 70) & (g * 10 > r * 6)).astype(np.uint8) * 255


def _light(rgb: np.ndarray) -> np.ndarray:
    """Pixels bleu clair du mot RÉSUMÉ."""
    r, g, b = [rgb[..., i].astype(np.int16) for i in range(3)]
    return ((r > 100) & (g > 115) & (b > 150) & (b - r > 18)).astype(np.uint8) * 255


def _crop(rgb: np.ndarray, region, panel=None):
    """Zone de la page Résumé (fractions de la page de référence), placée grâce au cadre retrouvé (panel) ; sans cadre : page centrée (layout.Panel.legacy)."""
    return (panel or layout.Panel.legacy(rgb.shape)).crop(rgb, region)[0]


# Page Résumé : coin haut-gauche (px) du mot « RÉSUMÉ » sur la page de référence 2358 x 1343 (à l'échelle 1.0 du modèle). Le mot est aligné à droite du cadre,
# sur la même ligne que « STATS » de la page IV (mesuré sur la page IV : bord droit ~2016 px, ligne centrale ~212 px).
RESUME_REF = (2016.0 - 127.0, 212.0 - 20.0)
_PAGE_REGION = (0.0, 0.0, 1.0, 0.30)          # où l'on cherche le mot « RÉSUMÉ » : TOUTE la largeur (la page peut être décalée selon le format de la fenêtre)
_STAR_REGION = (0.10, 0.07, 0.50, 0.20)      # où l'on cherche l'étoile (fractions de la page de référence, relatives au cadre retrouvé)
# ---- Étoile : reconnue par sa FORME (remplissage jaune + contour noir), pas par la seule couleur -----------------------------------------------------
# Avant : masque « jaune » trop large. Sur un Pokémon dont la barre du nom est vert citron (Insecte : Cizayox...), la barre entière passait dans le masque,
# l'étoile s'y noyait (score 0.63 pour 0.75 demandé) et un VRAI shiny était pris pour un Pokémon normal. Maintenant : carte à 3 niveaux
# (255 = jaune de l'étoile, 0 = contour sombre, 128 = le reste) comparée au modèle iv_shiny_map.png avec un MASQUE (iv_shiny_mask.png) qui ne regarde que
# la silhouette de l'étoile : la couleur de la barre derrière n'a plus aucune importance (testé sur barres jaunes, vertes, bleues, sombres).
_STAR_SCALES = tuple(round(0.50 + 0.05 * i, 2) for i in range(19))      # 0.50 .. 1.40 : l'étoile n'a pas la même taille selon la fenêtre (ex. 0.80 sur ta VM)


def _label_map(rgb: np.ndarray) -> np.ndarray:
    r, g, b = [rgb[..., i].astype(np.int16) for i in range(3)]
    yel = (r > 200) & (g > 150) & (b < 130) & (r - b > 110) & (g * 100 < r * 92) & (g * 100 > r * 62)
    dark = rgb.max(axis=2) < 70
    m = np.full(rgb.shape[:2], 128, np.uint8)
    m[yel] = 255
    m[dark] = 0
    return m


def star_match(crop_rgb: np.ndarray, scales=_STAR_SCALES):
    """(score, échelle, (x, y, w, h) dans `crop_rgb`) de la meilleure étoile jaune à contour noir de cette zone ; (0, 1, None) si rien."""
    tm, tk = _template("iv_shiny_map.png"), _template("iv_shiny_mask.png")
    m = _label_map(crop_rgb)
    best = (0.0, 1.0, None)
    for sc in scales:
        t = cv2.resize(tm, None, fx=sc, fy=sc, interpolation=cv2.INTER_NEAREST)
        k = cv2.resize(tk, None, fx=sc, fy=sc, interpolation=cv2.INTER_NEAREST)
        if t.shape[0] < 8 or t.shape[0] >= m.shape[0] or t.shape[1] >= m.shape[1]:
            continue
        res = np.nan_to_num(cv2.matchTemplate(m, t, cv2.TM_CCOEFF_NORMED, mask=k), nan=0.0, posinf=0.0, neginf=0.0)
        _, v, _, loc = cv2.minMaxLoc(res)
        if v > best[0]:
            best = (float(min(1.0, v)), float(sc), (int(loc[0]), int(loc[1]), int(t.shape[1]), int(t.shape[0])))
    return best


def name_zone(rgb: np.ndarray, res_xy, scale: float):
    """Zone où se trouvent l'icône de sexe et l'étoile : juste À DROITE DU NOM du Pokémon, sur la ligne du mot « RÉSUMÉ ».
    Avant : fractions fixes de la page. Or la page n'a pas les mêmes proportions selon la fenêtre (ta VM : page plus étroite, icônes à 0.8x), les zones tombaient à côté.
    Ici on part de la fin du nom (lettres blanches) : ça suit n'importe quel nom, n'importe quelle taille. Retourne (x0, y0, x1, y1) en pixels, ou None."""
    H, W = rgb.shape[:2]
    x, y = res_xy
    yc = y + 20.0 * scale
    half = max(24, int(0.045 * H))
    ya, yb = max(0, int(yc - half)), min(H, int(yc + half))
    x_hi = int(x - 0.01 * W)
    if x_hi < 80 or yb - ya < 10:
        return None
    band = rgb[ya:yb, :x_hi]
    white = band.min(axis=2) >= 225
    cols = np.where(white.sum(axis=0) >= max(4, int(0.004 * H)))[0]
    if cols.size == 0:
        return None
    x_r = int(cols.max())
    x0, x1 = x_r + 2, min(x_hi, x_r + int(0.14 * W))
    if x1 - x0 < 30:
        return None
    return (x0, ya, x1, yb)


_panel_memo = {"panel": None}


def page_panel(rgb: np.ndarray):
    """Cadre de la page Résumé retrouvé sur l'image (dernier connu, sinon page centrée). Sert au sexe, à l'étoile shiny..."""
    if _panel_memo["panel"] is not None and _panel_memo.get("shape") == rgb.shape[:2]:      # dernier cadre retrouvé, seulement si la fenêtre n'a pas changé de taille
        return _panel_memo["panel"]
    return layout.Panel.legacy(rgb.shape)


def read_page(rgb: np.ndarray) -> dict:
    """Analyse une capture : {"on_page": page Résumé reconnue, "shiny": étoile présente, "page": score, "star": score, "panel": cadre, "zone": zone nom/sexe/étoile, "star_box"}.
    Le mot « RÉSUMÉ » est cherché sur TOUTE la largeur et à toute taille ; l'étoile et le sexe sont ensuite cherchés juste après le nom."""
    global _scale_hint
    resume = _template("iv_resume.png")
    h, w = rgb.shape[:2]
    y1 = int(_PAGE_REGION[3] * h)
    mask = _light(rgb[:y1])
    score, scale, (x, y) = layout.find(mask, resume, hint=_scale_hint, conf=SHINY_PAGE_CONF)
    if score < SHINY_PAGE_CONF:
        return {"on_page": False, "shiny": False, "page": score, "star": 0.0, "scale": scale, "panel": layout.Panel.legacy(rgb.shape), "zone": None, "star_box": None}
    _scale_hint = scale
    panel = layout.Panel.from_anchor((x, y), scale, RESUME_REF, 1.0)
    _panel_memo["panel"], _panel_memo["shape"] = panel, rgb.shape[:2]
    zone = name_zone(rgb, (x, y), scale)
    if zone is None:                                  # nom illisible : ancienne zone, élargie
        zone = panel.box(rgb.shape, (0.08, 0.05, 0.52, 0.22))
    zx0, zy0, zx1, zy1 = zone
    sscore, sscale, sbox = star_match(np.ascontiguousarray(rgb[zy0:zy1, zx0:zx1]))
    star_box = None if sbox is None else (sbox[0] + zx0, sbox[1] + zy0, sbox[2], sbox[3])
    return {"on_page": True, "shiny": sscore >= SHINY_STAR_CONF, "page": score, "star": sscore, "scale": scale, "panel": panel,
            "zone": zone, "star_box": star_box, "star_scale": sscale}


def read_screen() -> dict:
    return read_page(np.array(grab_native().convert("RGB")))


def zones(rgb=None, info=None) -> list:
    """Cadres « où le bot cherche » (en fractions de l'image réelle, pour l'image annotée)."""
    shape = rgb.shape if rgb is not None else (1343, 2358, 3)
    H, W = shape[:2]
    out = [("mot RESUME", _PAGE_REGION, None)]
    z = (info or {}).get("zone")
    if z:
        out.append(("sexe + etoile shiny (apres le nom)", (z[0] / W, z[1] / H, z[2] / W, z[3] / H), None))
    return out


def hits(rgb: np.ndarray, info: dict) -> list:
    """Cadres (pixels) trouvés : le mot « RÉSUMÉ » et, si la page est reconnue, la meilleure position de l'étoile (avec son score)."""
    out = []
    scale = info.get("scale") or 1.0
    h = rgb.shape[0]
    sc, _s, box = testreport.match_box(_light(rgb[:int(_PAGE_REGION[3] * h)]), _template("iv_resume.png"), [scale])
    out.append((f"RESUME {sc:.2f}" + ("" if sc >= SHINY_PAGE_CONF else f" (<{SHINY_PAGE_CONF:.2f}: pas reconnu)"), box,
                testreport.GREEN if sc >= SHINY_PAGE_CONF else testreport.ORANGE))
    if info["on_page"] and info.get("star_box") is not None:
        yes = info["star"] >= SHINY_STAR_CONF
        out.append((f"etoile {info['star']:.2f} ({'SHINY' if yes else 'pas shiny'})", info["star_box"], testreport.GREEN if yes else testreport.ORANGE))
    return out


def check_now() -> None:
    """Utilitaire --shiny-now : à lancer quand la page RÉSUMÉ d'un Pokémon est affichée."""
    print("Analyse dans 3 secondes : affiche la page RÉSUMÉ d'un Pokémon (celle avec son nom, son sexe et son niveau).")
    time.sleep(3)
    rgb = np.array(grab_native().convert("RGB"))
    info = read_page(rgb)
    h = hits(rgb, info)
    if not info["on_page"]:
        print(f"Page Résumé non reconnue (confiance {info['page']:.2f}, seuil {SHINY_PAGE_CONF:.2f}). "
              "Vérifie que la page RÉSUMÉ est bien affichée en entier (pas la page Stats).")
        text = "Page Résumé NON reconnue : affiche la page RÉSUMÉ en entier ; le cadre jaune « mot RESUME » doit couvrir le mot en haut à droite"
        testreport.annotate(rgb, "shiny_now", zones(rgb, info), h, testreport.FAIL, text)
        testreport.verdict(testreport.FAIL, text)
        return
    print(f"Page Résumé reconnue (confiance {info['page']:.2f}).")
    print("SHINY : oui, étoile détectée !" if info["shiny"] else "Pas shiny (aucune étoile).",
          f"(score étoile {info['star']:.2f}, seuil {SHINY_STAR_CONF:.2f})")
    text = f"Page Résumé reconnue ; étoile shiny : {'OUI' if info['shiny'] else 'non'} (score {info['star']:.2f}, seuil {SHINY_STAR_CONF:.2f})"
    testreport.annotate(rgb, "shiny_now", zones(rgb, info), h, testreport.OK, text)
    testreport.verdict(testreport.OK, text)
