"""Mode « Chasse shiny herbes ».

Boucle : le bot marche UNIQUEMENT dans les herbes à étincelles (le nuage de petites croix « + » jaune pâle) : à chaque pas, la case de
destination doit être dans la zone couverte par les étincelles, sinon il ne bouge pas dans cette direction -> une rencontre démarre (le HUD de l'équipe disparaît, le gros bouton rouge ATTAQUE apparaît)
-> il cherche l'étoile jaune à côté du nom des Pokémon adverses (en haut à gauche)
     * étoile = SHINY : le bot s'arrête, le combat reste ouvert, tu reprends la main ;
     * pas d'étoile : il clique sur FUITE, attend le retour sur la carte et repart dans les herbes brillantes.
Dans le doute (combat non reconnu, fuite sans effet, herbes introuvables) le bot s'arrête, il ne fait jamais d'action au hasard.

Test (sans rien envoyer au jeu) : python egg_bot.py --grass-now        -> écrit ./debug/grass_now.png (ce que le bot voit)
Test des pas :                    python egg_bot.py --grass-step-test  -> fait 1 pas dans chaque direction et dit si le perso a bougé
Réglages : GRASS_* dans config.py (ou config.json).
Détection (v3) : les croix sont reconnues SANS dépendre de leur couleur (jaune le jour, blanc-bleuté la nuit). Chaque croix est rangée dans sa case du MONDE
(cases de 112 x 89 px, perspective comprise) ; le bot suit sa position en cases ENTIÈRES (pas de dérive en pixels) et n'entre JAMAIS dans une case qui n'a pas
été vue avec au moins GRASS_CELL_MIN_CROSSES croix. Case inconnue ou cachée par le perso = interdite.
"""
import os
import random
import time

import cv2
import numpy as np

from . import layout
from .config import *      # noqa: F401,F403
from .logger import log, notify
from .ui import print, ui_set      # noqa: A004
from .vision import save_debug
from .winio import check_stop, frac_to_screen, frame_size, game_window, grab_window, hold, key_press
from . import hudshiny, legend


def _g(name, default):
    return globals().get(name, default)


# ---------------------------------------------------------------- réglages (valeurs par défaut ; modifiables dans config.py)
def _cfg() -> dict:
    return dict(
        tap=_g("GRASS_TAP", 0.06), step_wait=_g("GRASS_STEP_WAIT", 0.30), start_delay=_g("GRASS_START_DELAY", 3.0),
        max_enc=_g("GRASS_MAX_ENCOUNTERS", 20000), player=_g("GRASS_PLAYER_POS", (0.50, 0.51)),
        roi=_g("GRASS_ROI", (0.04, 0.10, 0.83, 0.97)), ignore=_g("GRASS_IGNORE_BOXES", ((0.0, 0.0, 0.10, 0.20), (0.58, 0.93, 1.0, 1.0))),
        vmin=_g("GRASS_SPARKLE_VMIN", 175), rg_max=_g("GRASS_SPARKLE_RG_MAX", 30), sat_max=_g("GRASS_SPARKLE_SAT_MAX", 45), blue_max=_g("GRASS_SPARKLE_BLUE_MAX", 40), contrast=_g("GRASS_SPARKLE_CONTRAST", 50), lost_limit=_g("GRASS_LOST_LIMIT", 12),
        flee_xy=_g("GRASS_FLEE_BUTTON", (0.696, 0.92)), flee_methods=tuple(_g("GRASS_FLEE_METHODS", ("post", "real"))),
        flee_keys=list(_g("GRASS_FLEE_KEYS", [])), flee_timeout=_g("GRASS_FLEE_TIMEOUT", 15.0), dismiss_every=_g("GRASS_DISMISS_EVERY", 1.0),
        star_samples=_g("GRASS_STAR_SAMPLES", 3), star_region=_g("SHUNT_STAR_REGION", (0.0, 0.03, 0.46, 0.32)),
        menu_region=_g("SHUNT_MENU_REGION", (0.45, 0.77, 0.88, 0.83)), menu_min=_g("SHUNT_MENU_MIN", 0.35),
        battle_timeout=_g("SHUNT_BATTLE_TIMEOUT", 15.0), poll=_g("SHUNT_POLL", 0.15),
        nongreen=_g("GRASS_NONGREEN_MAX", 8), pale=_g("GRASS_PALE_SAT_MAX", 148), cyan=_g("GRASS_CYAN_MAX", 45), grass_min=_g("GRASS_ON_GRASS_MIN", 0.20),
        cross_min=_g("GRASS_CELL_MIN_CROSSES", 2), sprite=_g("GRASS_SPRITE_BOX", (-0.95, 0.65, -2.1, 0.3)),
        tile_w=_g("GRASS_TILE_W", 112.0), tile_h=_g("GRASS_TILE_H", 89.0), persp=_g("GRASS_PERSPECTIVE", 0.0003),
        tile_ref_h=_g("HAPPINESS_TILE_REF_H", 1343.0), cross_off=_g("GRASS_CROSS_OFFSET", (0.0, 0.10)),
        burst=_g("GRASS_BURST", 1), burst_gap=_g("GRASS_BURST_GAP", 0.08), approach_max=_g("GRASS_APPROACH_MAX", 6), approach_dist=_g("GRASS_APPROACH_DIST", 5), forget_after=_g("GRASS_FORGET_AFTER", 4), gpoll=_g("GRASS_POLL", 0.05), settle_max=_g("GRASS_SETTLE_MAX", 0.30), mask_water=_g("GRASS_MASK_WATER", True), star_gap=_g("GRASS_STAR_GAP", 0.10), star_window=_g("GRASS_STAR_WINDOW", 0.60), profile=_g("GRASS_PROFILE", True),
        fast=_g("GRASS_FAST_STEPS", True), adapt=_g("GRASS_ADAPT_WAIT", True), wait_min=_g("GRASS_STEP_WAIT_MIN", 0.10), wait_max=_g("GRASS_STEP_WAIT_MAX", 0.40),
        ov_every=_g("GRASS_OVERWORLD_EVERY", 3), up_down_bias=_g("GRASS_VERTICAL_BIAS", 0.45), keep_dir=_g("GRASS_KEEP_DIRECTION", 0.45))


_DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
_STAR_RGB = np.array((255, 208, 72))        # couleur exacte de l'étoile shiny (même que dans le HUD de l'équipe)


def _wait(seconds: float) -> None:
    global _REUSE
    if seconds >= 0.2:
        _REUSE = None                                                # trop d'eau a coulé : on refait une vraie capture
    end = time.perf_counter() + max(0.0, seconds)
    while True:
        check_stop()
        left = end - time.perf_counter()
        if left <= 0:
            return
        time.sleep(min(0.05, left))


_PROF = {}                                                           # chronomètre : phase -> [nombre, secondes]  (affiché toutes les 25 rencontres, voir GRASS_PROFILE)
_REUSE = None                                                        # dernière image prise après un pas : réutilisée au tour suivant au lieu d'une nouvelle capture


_UI_LAST = [0.0]


def _ui_action(text: str) -> None:
    """Message d'action du HUD, au plus toutes les 0,4 s (un envoi au HUD à CHAQUE pas pouvait coûter du temps)."""
    now = time.perf_counter()
    if now - _UI_LAST[0] >= 0.4:
        _UI_LAST[0] = now
        ui_set(action=text)
        _prof("hud", now)


def _prof(name: str, t0: float) -> None:
    v = _PROF.setdefault(name, [0, 0.0])
    v[0] += 1
    v[1] += time.perf_counter() - t0


def _grab() -> np.ndarray:
    t0 = time.perf_counter()
    img = np.array(grab_window().convert("RGB"))
    _prof("capture", t0)
    return img


def _profile_report(n: int, enc_since: int) -> None:
    """Une ligne de bilan toutes les 25 rencontres : où passe le temps (par rencontre, en secondes)."""
    if not _PROF or enc_since <= 0:
        return
    g = lambda k: _PROF.get(k, [0, 0.0])
    steps, tstep = g("pas")
    cap_n, cap_t = g("capture")
    obs_n, obs_t = g("detection")
    per = lambda k: g(k)[1] / enc_since
    k_n, k_t = g("pas_touche")
    w_n, w_t = g("pas_attente")
    m_n, m_t = g("pas_compare")
    ms = lambda n, t: t / max(1, n) * 1000
    ind_n = g("pas_indecis")[0]
    print(f"  [détail d'un pas] touche {ms(k_n, k_t):.0f} ms (demandé {_cfg()['tap'] * 1000:.0f}) + attente {ms(w_n, w_t):.0f} ms (demandé {_cfg()['step_wait'] * 1000:.0f}) "
          f"+ capture {cap_t / max(1, cap_n) * 1000:.0f} ms + comparaison {ms(m_n, m_t):.0f} ms + détection {obs_t / max(1, obs_n) * 1000:.0f} ms | pas « indécis » : {ind_n}/{max(1, steps)} dont {g('pas_croix')[0]} tranchés par les croix et {g('pas_delai_max')[0]} arrêtés par le délai max")
    t_n, t_t = g("tour")
    print(f"  [tour complet] {ms(t_n, t_t):.0f} ms/pas, dont : config {ms(g('b_cfg')[0], g('b_cfg')[1]):.0f} + vérif écran (menu/équipe) {ms(g('b_ecran')[0], g('b_ecran')[1]):.0f} "
          f"+ choix {ms(g('b_choix')[0], g('b_choix')[1]):.0f} + HUD {g('hud')[1] / max(1, t_n) * 1000:.0f} ms/pas (détection et pas : voir ci-dessus)")
    print(f"  [chrono, moyenne sur {enc_since} rencontres] marche {per('pas') + per('detection'):.1f}s ({steps / enc_since:.1f} pas : "
          f"{(tstep + obs_t) / max(1, steps) * 1000:.0f} ms/pas dont détection {obs_t / max(1, obs_n) * 1000:.0f} ms, capture {cap_t / max(1, cap_n) * 1000:.0f} ms/image)"
          f" | intro combat {per('intro'):.1f}s | étoile {per('etoile'):.1f}s | fuite {per('fuite'):.1f}s | retour carte {per('retour'):.1f}s")
    _PROF.clear()


def _crop(rgb, region, anchor: str = "center"):
    """Zone en fractions de l'image de référence, collée à un bord ("left", "right") ou centrée : voir layout.py."""
    return layout.crop(rgb, region, anchor)


# Interface du combat : le nom adverse (étoile shiny) est collé en HAUT À GAUCHE ; le menu ATTAQUE / FUITE est en bas, collé au bord DROIT ou centré selon le jeu :
# le bot essaie les trois ancres au premier combat et retient celle qui montre le gros bouton rouge (layout.pick_anchor), puis l'utilise pour la fuite aussi.
_BATTLE = {"anchor": None}
_LEARN_SHARE = 0.55


def _menu_share_at(rgb, region, anchor) -> float:
    crop, _x, _y = layout.crop(rgb, region, anchor)
    if crop.size == 0:
        return 0.0
    hsv = cv2.cvtColor(crop, cv2.COLOR_RGB2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return float(((s >= 110) & (v >= 120) & ((h <= 10) | (h >= 165))).mean())


def battle_anchor(rgb=None, c=None) -> str:
    """Bord auquel est collé le menu de combat : celui appris (ou forcé par UI_BATTLE_ANCHOR dans config.json), sinon "right" en attendant de le voir."""
    forced = _g("UI_BATTLE_ANCHOR", None)
    if forced in layout.ANCHORS:
        return forced
    return _BATTLE["anchor"] or "right"


def forget_battle_anchor() -> None:
    _BATTLE["anchor"] = None


_IGNORE_ANCHORS = ("left", "right")      # GRASS_IGNORE_BOXES : équipe en haut à gauche, boutons SAC / POKÉMON / MENU / AMIS en bas à droite


# ---------------------------------------------------------------- combat : menu, étoile
def menu_share(rgb, c=None) -> float:
    """Part de rouge dans la zone du gros bouton ATTAQUE / FIGHT (~0.8 en combat, 0 sur la carte)."""
    c = c or _cfg()
    forced = _g("UI_BATTLE_ANCHOR", None)
    if _BATTLE["anchor"] is None and forced not in layout.ANCHORS:
        shares = {a: _menu_share_at(rgb, c["menu_region"], a) for a in ("right", "center", "left")}
        best = max(shares, key=shares.get)
        if shares[best] >= _LEARN_SHARE:                  # gros bouton rouge vu : on sait où est collé le menu de combat sur CETTE fenêtre
            _BATTLE["anchor"] = best
            return shares[best]
    return _menu_share_at(rgb, c["menu_region"], battle_anchor())


def battle_menu(rgb, c=None) -> bool:
    c = c or _cfg()
    return menu_share(rgb, c) >= c["menu_min"]


def overworld(rgb) -> bool:
    """Sur la carte : l'équipe est affichée en haut à gauche (barres de PV)."""
    return hudshiny.scan(rgb)["slots"] >= 1


def battle_stars(rgb, c=None) -> list:
    """Étoiles shiny (taches carrées de la couleur exacte de l'étoile) à côté des noms adverses : liste de (x, y, largeur) en pixels."""
    c = c or _cfg()
    crop, x0, y0 = _crop(rgb, c["star_region"], "left")
    w = layout.ref_width(rgb.shape[0])
    m = (np.abs(crop.astype(np.int16) - _STAR_RGB).max(axis=2) <= 30).astype(np.uint8)
    n, _lab, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
    out = []
    for i in range(1, n):
        bw, bh, area = int(st[i, cv2.CC_STAT_WIDTH]), int(st[i, cv2.CC_STAT_HEIGHT]), int(st[i, cv2.CC_STAT_AREA])
        if not (0.0085 * w <= bw <= 0.016 * w and 0.75 <= bw / max(bh, 1) <= 1.40):
            continue                                  # taille d'étoile, forme à peu près carrée (largeur/hauteur 0,75 à 1,40 : l'étoile réduite et lissée devient un peu plus large que haute ; les lettres « N. », « Lv. » sont plus étroites)
        if not (0.30 <= area / float(bw * bh) <= 0.75):
            continue
        out.append((x0 + float(cen[i][0]), y0 + float(cen[i][1]), bw))
    return out


# ---------------------------------------------------------------- herbes à étincelles (v3 : carte de cases en coordonnées MONDE)
class Geo:
    """Géométrie des cases à l'écran. Mesurée sur tes captures : une case fait ~112 px de large et ~89 px de haut (PAS un carré de 95 px),
    et la hauteur grandit vers le bas de l'écran (perspective : 81 px en haut, 100 px en bas)."""

    def __init__(self, c, w, h):
        k = h / float(c["tile_ref_h"])
        self.w, self.h = w, h
        self.tw, self.th = c["tile_w"] * k, c["tile_h"] * k
        self.pk = c["persp"] / k                                       # variation relative de la hauteur de case par pixel
        self.px, self.py = layout.x_of(w, h, c["player"][0], "center"), c["player"][1] * h      # centre de la case du perso (la caméra est centrée sur lui)
        self.ox, self.oy = c["cross_off"][0] * self.tw, c["cross_off"][1] * self.th    # décalage des croix par rapport au centre de leur case
        s = c["sprite"]
        self.sprite = (self.px + s[0] * self.tw, self.px + s[1] * self.tw, self.py + s[2] * self.th, self.py + s[3] * self.th)
        x0, y0, x1, y1 = c["roi"]
        self.roi = (max(0.0, layout.x_of(w, h, x0, "center")), y0 * h, min(float(w), layout.x_of(w, h, x1, "center")), y1 * h)
        self.tile = (self.tw * self.th) ** 0.5                         # taille « moyenne » pour les filtres de forme

    def u(self, r: float) -> float:
        """Décalage vertical (px) entre le centre de la case du perso et celui de la case située r lignes plus bas."""
        a = 1.0 + self.pk * self.th
        return r * self.th if abs(self.pk) < 1e-9 else (a ** r - 1.0) / self.pk

    def row(self, u: float) -> float:
        a = 1.0 + self.pk * self.th
        if abs(self.pk) < 1e-9 or 1.0 + self.pk * u <= 0.05:
            return u / self.th
        return float(np.log(1.0 + self.pk * u) / np.log(a))

    def pitch(self, r: int) -> float:
        return self.u(r + 0.5) - self.u(r - 0.5)

    def centre(self, tx: int, ty: int):
        return self.px + tx * self.tw, self.py + self.u(ty)

    def locate(self, x: float, y: float):
        """Case (tx, ty) relative au perso + position de la croix dans sa case (fractions, -0.5..0.5)."""
        tx = int(round((x - self.ox - self.px) / self.tw))
        ty = int(round(self.row(y - self.oy - self.py)))
        cx, cy = self.centre(tx, ty)
        return (tx, ty), ((x - self.ox - cx) / self.tw, (y - self.oy - cy) / self.pitch(ty))

    def visible(self, tx: int, ty: int) -> bool:
        """La case est-elle entièrement lisible (ni cachée par le sprite du perso, ni hors de la zone de jeu) ? Sinon, absence de croix = aucune information."""
        cx, cy = self.centre(tx, ty)
        hx, hy = 0.3 * self.tw, 0.3 * self.pitch(ty)
        sx0, sx1, sy0, sy1 = self.sprite
        if cx + hx > sx0 and cx - hx < sx1 and cy + hy > sy0 and cy - hy < sy1:
            return False
        rx0, ry0, rx1, ry1 = self.roi
        return cx - hx >= rx0 and cx + hx <= rx1 and cy - hy >= ry0 and cy + hy <= ry1


class TileMap:
    """Croix vues, par case du MONDE (coordonnées entières). Le perso avance toujours d'une case EXACTE à la fois : on suit sa position en cases entières
    (aucune dérive en pixels, contrairement à l'ancienne mémoire) et chaque croix reste rattachée à sa case, même quand le perso la cache ensuite."""

    def __init__(self):
        self.t = {}
        self.empty = set()                                          # cases entièrement visibles où l'on n'a vu AUCUNE croix
        self.confirmed = set()                                      # cases où le bot est entré volontairement (donc reconnues étincelantes avant le pas)
        self.miss = {}                                              # case -> nb d'observations consécutives où elle était bien visible SANS croix (le nuage a bougé : on l'oublie)

    def add(self, tile, f, radius: float = 0.30) -> None:
        lst = self.t.setdefault(tile, [])
        for g in lst:
            if (g[0] - f[0]) ** 2 + (g[1] - f[1]) ** 2 <= radius * radius:
                return                                              # même croix revue (ou fragment de la même croix)
        lst.append(f)

    def score(self, tile) -> int:
        return len(self.t.get(tile, ()))

    def sparkled(self, need: int) -> list:
        return [t for t, lst in self.t.items() if len(lst) >= need]


def sparkle_mask(rgb, c=None) -> np.ndarray:
    """Pixels des VRAIES croix d'étincelles (v5). Une croix = un « + » de 34 à 48 px, creux (~30 % de remplissage), pâle (blanc / jaune pâle le jour, jaune-orangé au crépuscule,
    blanc-bleuté et semi-transparent la nuit, jaune vif à plein éclat). Ce qui la distingue de tout le reste :
      1. COULEUR : CLAIRE et PEU SATURÉE (écart max-min <= GRASS_SPARKLE_SAT_MAX % du max), rouge ~ vert, pas plus bleue que GRASS_SPARKLE_BLUE_MAX : écarte l'herbe, le perso, les routes colorées ;
      2. CONTRASTE : nettement plus claire que son voisinage (GRASS_SPARKLE_CONTRAST) : écarte les zones de brume pâle, les fleurs, les reflets ;
      3. FORME : une barre horizontale ET une barre verticale qui se croisent au centre ; 4. TAILLE : 0,2 à 0,75 case ; 5. entourée d'herbe.
    Deux analyses sont faites puis réunies : sur les pixels bruts (croix serrées les unes contre les autres) et sur les pixels « recollés » (croix qui s'estompent, coupées en morceaux)."""
    c = c or _cfg()
    h, w = rgb.shape[:2]
    geo = Geo(c, w, h)
    tile = geo.tile
    x0, y0, x1, y1 = (int(v) for v in geo.roi)
    x0, x1 = max(x0, int(geo.px - 6.5 * geo.tw)), min(x1, int(geo.px + 6.5 * geo.tw))      # seules les cases à ±5 colonnes / ±5 rangées du perso servent :
    y0, y1 = max(y0, int(geo.py - 5.5 * geo.th)), min(y1, int(geo.py + 5.0 * geo.th))      # inutile d'analyser tout l'écran (2x plus rapide)
    sub = np.ascontiguousarray(rgb[y0:y1, x0:x1])
    R, G, B = (sub[..., i].astype(np.int16) for i in range(3))
    vmin = int(c["vmin"])
    V = np.maximum(R, np.maximum(G, B))
    S = V - np.minimum(R, np.minimum(G, B))                          # écart max-min : petit = pâle / blanchâtre, grand = couleur vive (herbe, perso bleu, route orangée)
    M = (V >= vmin) & (S * 100 <= int(c["sat_max"]) * V) & (R - G <= int(c["rg_max"])) & (G - R <= 25) & (B - R <= int(c["blue_max"]))
    for i_b, box_ in enumerate(c["ignore"]):                        # interface du jeu (équipe à gauche, boutons à droite) : jamais de croix ici
        ax0, ay0, ax1, ay1 = layout.box((h, w), box_, _IGNORE_ANCHORS[i_b] if i_b < len(_IGNORE_ANCHORS) else "center")
        M[max(0, ay0 - y0):max(0, ay1 - y0), max(0, ax0 - x0):max(0, ax1 - x0)] = False
    M = M.astype(np.uint8)
    out = np.zeros((h, w), np.uint8)
    if not M.any():
        return out
    gdom = G - np.maximum(R, B)
    kk = max(5, int(1.2 * tile))
    on_grass = cv2.boxFilter((gdom >= 8).astype(np.float32), -1, (kk, kk)) >= c["grass_min"]
    k = max(3, int(0.07 * tile)) | 1
    closed = cv2.morphologyEx(M, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))   # recolle les morceaux d'une croix qui s'estompe
    lo, hi = 0.20 * tile, 0.75 * tile
    margin = max(4, int(0.10 * tile))
    Hh, Ww = M.shape
    kept = np.zeros_like(M, dtype=bool)

    def analyse(Mx: np.ndarray) -> None:
        n, lab, st, _cen = cv2.connectedComponentsWithStats(Mx, connectivity=8)
        for i in range(1, n):
            bx, by, bw, bh, area = (int(st[i, q]) for q in (cv2.CC_STAT_LEFT, cv2.CC_STAT_TOP, cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT, cv2.CC_STAT_AREA))
            if not (lo <= bw <= hi and lo <= bh <= hi) or area < 0.02 * tile * tile:
                continue
            comp = (lab[by:by + bh, bx:bx + bw] == i)
            if not on_grass[by + bh // 2, bx + bw // 2]:
                continue
            fill = area / float(bw * bh)
            if not (0.12 <= fill <= 0.50):                          # une croix est CREUSE (~30 %) ; une pierre de muret, une tache, un reflet sont pleins (> 60 %)
                continue
            ya, yb, xa, xb = max(0, by - margin), min(Hh, by + bh + margin), max(0, bx - margin), min(Ww, bx + bw + margin)
            ring = (M[ya:yb, xa:xb] == 0)
            if ring.sum() > 20 and float(np.median(V[by:by + bh, bx:bx + bw][comp])) - float(np.median(V[ya:yb, xa:xb][ring])) < c["contrast"]:
                continue                                            # pas nettement plus claire que son voisinage : brume pâle, fleur, reflet
            if area <= 0.046 * tile * tile:                         # croix isolée : on exige aussi la forme en « + » (deux barres qui se croisent) ; plus gros = deux croix collées
                band = max(2, int(0.07 * tile))
                cy, cx = bh // 2, bw // 2
                row = comp[max(0, cy - band):cy + band + 1].sum(axis=1).max()
                col = comp[:, max(0, cx - band):cx + band + 1].sum(axis=0).max()
                if row < 0.65 * bw or col < 0.65 * bh:
                    continue
            kept[by:by + bh, bx:bx + bw] |= comp

    analyse(M)
    analyse(closed)
    return _paste(out, (kept & (M > 0)).astype(np.uint8), x0, y0)


def _paste(out, m, x0, y0):
    out[y0:y0 + m.shape[0], x0:x0 + m.shape[1]] = m
    return out


def sparkle_points(mask, geo: Geo) -> np.ndarray:
    """Centres des croix (x, y en pixels), UN point par croix : les fragments d'une même croix (bras fins coupés) sont fusionnés (rayon 0,3 case)."""
    sx0, sx1, sy0, sy1 = geo.sprite
    mask = mask.copy()
    mask[max(0, int(sy0)):max(0, int(sy1)), max(0, int(sx0)):max(0, int(sx1))] = 0     # sprite du perso : aucune croix lue ici
    if not mask.any():
        return np.zeros((0, 2), np.float32)
    n, lab, st, cen = cv2.connectedComponentsWithStats(mask, connectivity=8)
    pts = []
    ref = float(np.median(st[1:, cv2.CC_STAT_AREA])) if n > 1 else 0.0
    for i in range(1, n):
        if ref and st[i, cv2.CC_STAT_AREA] > 1.6 * ref:                # deux croix collées par leurs bras : on les sépare (k-means à 2 centres)
            yy, xx = np.nonzero(lab == i)
            data = np.float32(np.stack([xx, yy], axis=1))
            _c, _l, centers = cv2.kmeans(data, 2, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5), 3, cv2.KMEANS_PP_CENTERS)
            pts.extend(centers)
        else:
            pts.append(cen[i])
    pts = np.array(pts, np.float32).reshape(-1, 2)
    r2 = (0.25 * geo.tile) ** 2
    merged, used = [], np.zeros(len(pts), bool)
    for i in range(len(pts)):
        if used[i]:
            continue
        near = (~used) & (((pts - pts[i]) ** 2).sum(axis=1) <= r2)
        used |= near
        merged.append(pts[near].mean(axis=0))
    return np.array(merged, np.float32)


_PTS_CACHE = []                                                      # [(image, croix)] : une capture n'est analysée qu'une fois


def _cross_pts(rgb, c, geo=None):
    for img, pts in _PTS_CACHE:
        if img is rgb:
            return pts
    if geo is None:
        h, w = rgb.shape[:2]
        geo = Geo(c, w, h)
    pts = sparkle_points(sparkle_mask(rgb, c), geo)
    _PTS_CACHE.append((rgb, pts))
    del _PTS_CACHE[:-3]
    return pts


def observe(first, c, tm: TileMap, pos, frames=None, gap=None):
    """Lit `frames` captures d'affilée (les croix clignotent : une seule capture n'en montre qu'une partie) et range chaque croix dans sa case du MONDE.
    Renvoie (dernière capture, {case relative : nb de croix vues CE tour-ci}, Geo, tous les points)."""
    frames = max(1, int(frames if frames is not None else c["burst"]))
    gap = c["burst_gap"] if gap is None else gap
    cur, allpts, rgb = TileMap(), [], first
    geo = None
    for i in range(frames):
        if i > 0:
            _wait(gap)
            rgb = _grab()
        h, w = rgb.shape[:2]
        geo = Geo(c, w, h)
        pts = _cross_pts(rgb, c, geo)
        for x, y in pts:
            rel, f = geo.locate(float(x), float(y))
            tm.add((pos[0] + rel[0], pos[1] + rel[1]), f)
            cur.add(rel, f)
        allpts.append(pts)
    counts = {t: len(v) for t, v in cur.t.items()}
    forget = int(c["forget_after"])
    for ty in range(-4, 5):                                          # le nuage d'étincelles SE DÉPLACE : une case bien visible, sans croix, plusieurs observations de suite, n'est plus étincelante
        for tx in range(-5, 6):
            wt = (pos[0] + tx, pos[1] + ty)
            if counts.get((tx, ty), 0) > 0:
                tm.miss.pop(wt, None)
            elif geo.visible(tx, ty) and (tm.score(wt) > 0 or wt in tm.confirmed):
                tm.miss[wt] = tm.miss.get(wt, 0) + frames
                if tm.miss[wt] >= forget:
                    tm.t.pop(wt, None)
                    tm.confirmed.discard(wt)
                    tm.miss.pop(wt, None)
    for ty in range(-4, 5):                                          # cases bien visibles sans aucune croix sur toute la rafale : marquées « vides »
        for tx in range(-5, 6):
            wt = (pos[0] + tx, pos[1] + ty)
            if counts.get((tx, ty), 0) == 0 and tm.score(wt) == 0 and geo.visible(tx, ty):
                tm.empty.add(wt)
            elif counts.get((tx, ty), 0) > 0:
                tm.empty.discard(wt)
    return rgb, counts, geo, (np.concatenate(allpts) if allpts else np.zeros((0, 2)))


# ---------------------------------------------------------------- déplacements
def _roi_small(rgb, geo: Geo, s: int = 4):
    x0, y0, x1, y1 = (int(v) for v in geo.roi)
    g = cv2.cvtColor(np.ascontiguousarray(rgb[y0:y1, x0:x1]), cv2.COLOR_RGB2GRAY)
    return cv2.resize(g, ((x1 - x0) // s, (y1 - y0) // s), interpolation=cv2.INTER_AREA).astype(np.float32), (x0, y0)


_WATER_CACHE = []                                                    # [(image, masque)] : chaque capture sert à 2 comparaisons (comme « après » puis comme « avant »)


def _water_small(rgb, geo: Geo, s: int = 4):
    for img, m in _WATER_CACHE:
        if img is rgb:
            return m
    m = _water_small_calc(rgb, geo, s)
    _WATER_CACHE.append((rgb, m))
    del _WATER_CACHE[:-4]
    return m


def _water_small_calc(rgb, geo: Geo, s: int = 4):
    """Masque (à l'échelle réduite) des pixels d'EAU : bleu nettement dominant. L'eau est animée en permanence (vagues, reflets) : sans masque, elle
    fausse la comparaison avant/après (« rien n'a bougé » n'est plus reconnu, le pas est jugé indécis). Calculé sur l'image DÉJÀ réduite (rapide)."""
    x0, y0, x1, y1 = (int(v) for v in geo.roi)
    small = cv2.resize(np.ascontiguousarray(rgb[y0:y1, x0:x1]), ((x1 - x0) // s, (y1 - y0) // s), interpolation=cv2.INTER_AREA).astype(np.int16)
    Rr, Gg, Bb = small[..., 0], small[..., 1], small[..., 2]
    m = ((Bb > Rr + 40) & (Bb > Gg + 25) & (Bb > 110)).astype(np.uint8)
    return cv2.dilate(m, np.ones((3, 3), np.uint8)) > 0                                  # +1 px : le bord des vagues bouge aussi


def _moved(before, after, direction: str, c, c0_out=None):
    """Le perso a-t-il avancé d'UNE case ? On compare `après` à `avant` décalé d'une case dans le sens attendu (le décor défile à l'opposé du pas)
    et à `avant` non décalé. True = a avancé, False = bloqué, None = indécis (écran quasi uniforme, animation...)."""
    h, w = before.shape[:2]
    geo = Geo(c, w, h)
    s = 4
    A, (x0, y0) = _roi_small(before, geo, s)
    B, _ = _roi_small(after, geo, s)
    W = np.ones_like(A)
    sx0, sx1, sy0, sy1 = geo.sprite                                   # on ignore le perso (immobile à l'écran) et ses abords
    W[max(0, int((sy0 - 0.3 * geo.th - y0) / s)):max(0, int((sy1 + 0.3 * geo.th - y0) / s)),
      max(0, int((sx0 - 0.3 * geo.tw - x0) / s)):max(0, int((sx1 + 0.3 * geo.tw - x0) / s))] = 0.0
    if c["mask_water"]:
        water = _water_small(before, geo, s) | _water_small(after, geo, s)
        keep = W.copy(); keep[water] = 0.0
        if water.mean() < 0.60 and keep.mean() > 0.25 * W.mean():     # garde-fou : scène très bleue (nuit...) ou presque tout masqué -> on n'applique pas
            W = keep
    H, Wd = A.shape

    def cost(u, v) -> float:                                          # B[y, x] ~ A[y + v, x + u]
        ys0, ys1, xs0, xs1 = max(0, -v), min(H, H - v), max(0, -u), min(Wd, Wd - u)
        if ys1 - ys0 < 20 or xs1 - xs0 < 20:
            return 1e9
        wgt = W[ys0:ys1, xs0:xs1] * W[ys0 + v:ys1 + v, xs0 + u:xs1 + u]
        d = np.abs(B[ys0:ys1, xs0:xs1] - A[ys0 + v:ys1 + v, xs0 + u:xs1 + u])
        return float((d * wgt).sum() / max(float(wgt.sum()), 1.0))

    c0 = cost(0, 0)
    if c0_out is not None:
        c0_out.append(c0)
    if c0 < 1.5:
        return False                                                  # images quasi identiques : rien n'a bougé
    dx, dy = _DIRS[direction]
    ex, ey = dx * geo.tw / s, dy * geo.pitch(0) / s
    best, k_best = 1e9, 0
    for k in (-3, -2, -1, 0, 1, 2, 3):                                # petite recherche autour du décalage attendu (perspective, arrondis)
        u, v = int(round(ex + (k * 2 if dx else 0))), int(round(ey + (k * 2 if dy else 0)))
        cst = cost(u, v)
        if cst < best:
            best, k_best = cst, k
    if c0_out is not None:
        c0_out.append(best)                                           # [c0, best] : « best » ~ 0 = le décor est EXACTEMENT à sa place d'arrivée (pas terminé)
    if c0_out is not None:
        c0_out.append(k_best)                                         # [c0, best, k] : |k| <= 1 = le décor est (presque) arrivé à sa place finale
    if best < 0.7 * c0:
        return True
    if c0 < 0.7 * best:
        return False
    return None


def _moved_by_points(pb, pa, direction: str, geo: Geo):
    """Vérifie un pas avec les CROIX d'étincelles (ancrées dans le monde) : si le perso a avancé d'une case, chaque croix se retrouve décalée d'une case
    à l'écran. Marche même quand l'image entière est trompeuse (brume / filtre qui ne défile pas avec le décor, eau...).
    True = avancé, False = bloqué (croix aux mêmes endroits), None = indécis (trop peu de croix, ou défilement en cours : à mi-chemin elles ne
    correspondent ni à l'avant ni à l'après)."""
    if pb is None or pa is None or len(pb) < 2 or len(pa) < 2:
        return None
    dx, dy = _DIRS[direction]
    sh = np.array([-dx * geo.tw, -dy * geo.pitch(0)], float)           # le décor défile à l'opposé du pas
    tx, ty = 0.16 * geo.tw, 0.16 * geo.th
    pb, pa = np.asarray(pb, float), np.asarray(pa, float)

    def n_match(shift) -> int:
        d = np.abs(pa[None, :, :] - (pb[:, None, :] + shift))
        return int(((d[..., 0] <= tx) & (d[..., 1] <= ty)).any(axis=1).sum())

    n_move, n_still = n_match(sh), n_match(np.zeros(2))
    if n_move >= 2 and n_move >= 3 * max(1, n_still):
        return True
    if n_still >= 2 and n_still >= 3 * max(1, n_move):
        return False
    # Nuage de ~2 x 2 cases : les croix sont espacées d'une case, donc décalées d'une case elles retombent en partie sur d'autres croix (7 sur 16 « fausses » mesurées
    # sur une image strictement identique) et la règle ×3 ci-dessus ne concluait jamais -> pas « indécis » -> attente pour rien. Ici on regarde la PART de croix qui concordent.
    nb = float(len(pb))
    if n_still >= 2 and n_still >= 0.75 * nb and n_still >= 2 * n_move:
        return False
    if n_move >= 2 and n_move >= 0.60 * nb and n_move >= 2 * n_still:
        return True
    return None


def _still(a, b, c) -> bool:
    """Deux captures successives quasi identiques = le perso et le décor sont arrêtés (animation du pas terminée)."""
    out = []
    _moved(a, b, "up", c, out)
    return bool(out) and out[0] < 1.5


def _step(direction: str, c, before=None, pts_before=None):
    """Un pas ; True = avancé d'une case, False = bloqué, None = indécis. Si une rencontre démarre pendant le pas, le pas est compté comme réussi
    (la rencontre ne se déclenche qu'à l'arrivée sur la case d'herbe). `before` = image déjà prise juste avant (évite une capture) ;
    l'image prise après le pas est gardée pour le tour suivant (évite encore une capture).
    Vérification du pas : 1) par les CROIX (ancrées dans le monde : insensibles à la brume / au filtre / à l'eau) dès qu'on en voyait au moins 3 avant le pas ;
    2) sinon par comparaison d'images. Si la 1re lecture est indécise (perso en plein défilement), on re-capture toutes les ~30 ms jusqu'à une
    réponse nette (plutôt qu'une attente fixe de 0,25 s)."""
    global _REUSE
    t0 = time.perf_counter()
    _REUSE = None
    if before is None:
        before = _grab()
    use_cross = pts_before is not None and len(pts_before) >= 3
    t_k = time.perf_counter()
    hold(KEYS[direction], c["tap"])
    _prof("pas_touche", t_k)
    t_w = time.perf_counter()
    _wait(c["step_wait"])
    _prof("pas_attente", t_w)

    def verdict(img):
        """(résultat, fiable) pour cette capture. fiable = le pas est terminé, inutile de re-capturer."""
        t_m = time.perf_counter()
        if use_cross:
            r_x = _moved_by_points(pts_before, _cross_pts(img, c), direction, Geo(c, img.shape[1], img.shape[0]))
            if r_x is not None:
                _prof("pas_croix", t_m)                           # compté : pas tranchés grâce aux croix
                return r_x, True
        info = []
        r_i = _moved(before, img, direction, c, info)
        _prof("pas_compare", t_m)
        if r_i is False and use_cross:
            return None, False                                     # les images disent « bloqué » mais les croix n'ont pas tranché : méfiance (filtre fixe, défilement en cours)
        if r_i is None:
            return None, False
        ok = ((r_i is False and info[0] < 1.5)                    # rien n'a bougé du tout
              or (r_i is True and len(info) > 2 and abs(info[2]) <= 1)   # décor arrivé à moins de ~8 px de sa place finale
              or (r_i is True and len(info) > 1 and info[1] < 1.5))      # décor pile à sa place d'arrivée
        return r_i, ok

    after = _grab()
    if battle_menu(after, c):
        _prof("pas", t0)
        return True
    res, sure = verdict(after)
    if res is None:
        _prof("pas_indecis", time.perf_counter())
        t_end = time.perf_counter() + c["settle_max"]
        prev = after
        while True:
            _wait(0.03)
            after = _grab()
            if battle_menu(after, c):
                _prof("pas", t0)
                return True
            res, sure = verdict(after)
            if res is not None and (sure or _still(prev, after, c)):
                break
            prev = after
            if time.perf_counter() >= t_end:
                _prof("pas_delai_max", time.perf_counter())      # compté : si c'est fréquent, l'écran n'est jamais « immobile » (brume, eau animée...)
                break
    if res is not None:
        _REUSE = after
    _prof("pas", t0)
    return res


_ADAPT = {"wait": None, "hist": []}                                  # attente adaptative après un pas : monte si le pas n'est souvent pas fini à la lecture, descend s'il l'est toujours


def _eff_wait(c) -> float:
    if not c["adapt"]:
        return c["step_wait"]
    if _ADAPT["wait"] is None:
        _ADAPT["wait"] = min(max(c["step_wait"], c["wait_min"]), c["wait_max"])
    return _ADAPT["wait"]


def _adapt_note(c, late: bool) -> None:
    """late = la 1re lecture après l'attente tombait en plein défilement (il a fallu recapturer)."""
    if not c["adapt"]:
        return
    h = _ADAPT["hist"]
    h.append(1 if late else 0)
    if len(h) >= 20:
        rate = sum(h) / float(len(h))
        w = _eff_wait(c)
        if rate > 0.25:
            _ADAPT["wait"] = min(c["wait_max"], w + 0.02)
        elif rate == 0.0 and len(h) >= 40:
            _ADAPT["wait"] = max(c["wait_min"], w - 0.01)
        if rate > 0.25 or len(h) >= 40:
            h.clear()


def _step_fast(direction: str, c, before, pts_before):
    """Pas RAPIDE, sans comparaison d'images (le filtre brumeux fixe de la zone la rendait presque toujours « indécise » : on attendait pour rien jusqu'à 0,3 s).
    1) appui, attente `_eff_wait` (qui s'adapte toute seule) ; 2) UNE capture ; combat ? -> réussi ;
    3) verdict par les CROIX (ancrées dans le monde, insensibles à la brume) : avancé / bloqué ;
    4) croix pas concluantes (pas assez de croix, ou défilement pas fini) : on recapture toutes les ~30 ms jusqu'à ce que deux images successives soient identiques (`_still`,
       immunisé contre la brume car elle est identique d'une image à l'autre), puis nouveau verdict.
    Renvoie (True avancé | False bloqué | None non vérifiable, capture) : None = on SUPPOSE avancé (le tour suivant re-vérifie avec les croix, voir run())."""
    global _REUSE
    t0 = time.perf_counter()
    _REUSE = None
    use_cross = pts_before is not None and len(pts_before) >= 3
    t_k = time.perf_counter()
    hold(KEYS[direction], c["tap"])
    _prof("pas_touche", t_k)
    t_w = time.perf_counter()
    _wait(_eff_wait(c))
    _prof("pas_attente", t_w)
    after = _grab()
    if battle_menu(after, c):
        _prof("pas", t0)
        return True, after
    geo = Geo(c, after.shape[1], after.shape[0])
    res = _moved_by_points(pts_before, _cross_pts(after, c, geo), direction, geo) if use_cross else None
    if res is not None:
        _adapt_note(c, False)
        _prof("pas_croix", t_w)
        _REUSE = after
        _prof("pas", t0)
        return res, after
    _adapt_note(c, True)
    _prof("pas_indecis", time.perf_counter())
    t_end = time.perf_counter() + c["settle_max"]
    prev = after
    while time.perf_counter() < t_end:
        _wait(0.03)
        after = _grab()
        if battle_menu(after, c):
            _prof("pas", t0)
            return True, after
        if _still(prev, after, c):
            break
        prev = after
    else:
        _prof("pas_delai_max", time.perf_counter())
    if use_cross:
        res = _moved_by_points(pts_before, _cross_pts(after, c, geo), direction, geo)
    _REUSE = after
    _prof("pas", t0)
    return res, after


def _choose(tm: TileMap, pos, cur: dict, geo: Geo, c, last, blocked: set, approach: int, approach_max: int = 0):
    """(direction, raison, code). On ne choisit QUE des cases de destination déjà reconnues comme étincelantes dans la carte du monde, ET qui ne
    contredisent pas la capture actuelle (case entièrement visible mais sans aucune croix -> refusée). Case inconnue = case interdite.
    code : ok | none (aucune étincelle connue) | outside (perso hors de la zone) | stuck (coin ou obstacles)."""
    need = c["cross_min"]
    sp = tm.sparkled(need)
    if not sp:
        return None, "aucune étincelle en vue", "none"
    opposite = {"up": "down", "down": "up", "left": "right", "right": "left"}
    def spk(t) -> bool:
        return tm.score(t) >= need or t in tm.confirmed

    def around(t) -> int:                                            # cases étincelantes parmi les 8 voisines
        return sum(1 for i in (-1, 0, 1) for j in (-1, 0, 1) if (i or j) and spk((t[0] + i, t[1] + j)))

    def inferred(dest, dx, dy) -> bool:
        """Case voisine CACHÉE par le sprite du perso (donc jamais lue). On ne la croit étincelante que si elle est ENTOURÉE par le nuage, pas seulement
        adossée à son bord : ses DEUX voisines latérales sont étincelantes, ou (une latérale ET la case juste derrière elle, dans le même sens).
        Avant : 3 voisines étincelantes suffisaient, ce qui faisait « déduire » la case au-dessus du bord HAUT du nuage (les 3 cases en dessous) -> le perso sortait des étincelles.
        Jamais pour une case qu'on voit, ni pour une case déjà vue vide."""
        if geo.visible(dx, dy) or dest in tm.empty:
            return False
        ax, ay = abs(dy), abs(dx)                                    # décalage latéral (perpendiculaire au pas)
        lat = int(spk((dest[0] + ax, dest[1] + ay))) + int(spk((dest[0] - ax, dest[1] - ay)))
        beyond = spk((dest[0] + dx, dest[1] + dy))
        if lat == 2 or (lat == 1 and beyond):
            return True
        # Nuage d'environ 2 x 2 cases (cas courant) : la case cachée par le perso est le 4e coin d'un CARRÉ dont les 3 autres cases sont vues étincelantes
        # (sa voisine latérale ET la case du perso juste à côté, du même côté). Sans cette règle le bot ne montait / descendait JAMAIS : la case du dessus
        # est toujours cachée par le sprite, et sur un nuage de 2 rangées elle n'a qu'une seule voisine latérale étincelante.
        for sx, sy in ((ax, ay), (-ax, -ay)):
            if spk((dest[0] + sx, dest[1] + sy)) and spk((pos[0] + sx, pos[1] + sy)):
                return True
        return False

    guessed = set()
    own = spk(pos) or around(pos) >= 2                               # la case du perso est toujours cachée par son sprite : on la déduit de ses voisines
    good = []
    for d, (dx, dy) in _DIRS.items():
        if d in blocked:
            continue
        dest = (pos[0] + dx, pos[1] + dy)
        if tm.score(dest) >= need:
            if geo.visible(dx, dy) and cur.get((dx, dy), 0) == 0:
                continue                                             # on voit la case, elle n'a aucune croix en ce moment : on ne s'y fie pas à la mémoire
        elif dest in tm.confirmed:
            pass
        elif inferred(dest, dx, dy):
            guessed.add(d)
        else:
            continue
        good.append(d)
    if good:
        sure = [d for d in good if d not in guessed]
        if sure and guessed and random.random() >= c["up_down_bias"]:
            good = sure                                              # une case VUE étincelante reste plus sûre qu'une case seulement déduite, mais on tente quand même les déduites (haut / bas) une fois sur deux environ
        if last in good and random.random() < c["keep_dir"]:
            d = last
        else:
            d = random.choice([x for x in good if x != opposite.get(last)] or good)
        return d, ("dans les étincelles (déduit)" if d in guessed else "dans les étincelles"), "ok"
    if own:
        return None, "aucune case voisine étincelante accessible : j'attends", "stuck"
    if approach < approach_max:
        tx, ty = min(sp, key=lambda t: abs(t[0] - pos[0]) + abs(t[1] - pos[1]))
        dx, dy = tx - pos[0], ty - pos[1]
        if abs(dx) + abs(dy) > c["approach_dist"]:
            return None, "perso hors de la zone d'étincelles", "outside"       # nuage trop loin : on ne s'aventure pas dans l'herbe normale
        order = (["right" if dx > 0 else "left", "down" if dy > 0 else "up"] if abs(dx) >= abs(dy)
                 else ["down" if dy > 0 else "up", "right" if dx > 0 else "left"])
        for d in order:
            if d not in blocked and (dx if d in ("left", "right") else dy) != 0:
                return d, "vers les étincelles", "ok"
    return None, "perso hors de la zone d'étincelles", "outside"


# ---------------------------------------------------------------- clics (FUITE)
def _screen_pos(rx: float, ry: float):
    """Position écran d'un point de la capture donné en fraction (ex. le bouton FUITE) + fenêtre cible pour un clic en arrière-plan.
    Tient compte de la mise à l'échelle : la capture est au repère de référence, la vraie fenêtre peut avoir n'importe quelle taille."""
    return frac_to_screen(rx, ry)


def _click_post(rx: float, ry: float) -> None:
    """Clic envoyé par messages Windows (sans prendre le focus, sans bouger la souris)."""
    import win32api
    import win32con
    import win32gui
    hwnd, sx, sy = _screen_pos(rx, ry)
    cands = []
    try:
        top = win32gui.WindowFromPoint((sx, sy))
        if top and (top == hwnd or win32gui.GetAncestor(top, win32con.GA_ROOT) == hwnd):
            cands.append(top)
    except Exception:
        pass
    kids = []
    try:
        win32gui.EnumChildWindows(hwnd, lambda h, _p: kids.append(h), None)
    except Exception:
        pass
    kids.sort(key=lambda h: -((lambda r: (r[2] - r[0]) * (r[3] - r[1]))(win32gui.GetClientRect(h))))
    cands += [k for k in kids[:2] if k not in cands] + [hwnd]
    for target in cands:
        cx, cy = win32gui.ScreenToClient(target, (sx, sy))
        lp = win32api.MAKELONG(cx & 0xFFFF, cy & 0xFFFF)
        win32gui.PostMessage(target, win32con.WM_MOUSEMOVE, 0, lp)
        win32gui.PostMessage(target, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lp)
        time.sleep(0.06)
        win32gui.PostMessage(target, win32con.WM_LBUTTONUP, 0, lp)
        time.sleep(0.05)


def _click_real(rx: float, ry: float) -> None:
    """Vrai clic de souris (le jeu passe au premier plan un instant ; la souris revient ensuite où elle était)."""
    import win32api
    import win32con
    _hwnd, sx, sy = _screen_pos(rx, ry)
    prev, ok = legend._focus_game()
    if not ok:
        legend._restore_focus(prev)
        raise SystemExit("Clic réel impossible : Windows refuse de mettre le jeu au premier plan (je ne clique pas dans une autre fenêtre).")
    old = win32api.GetCursorPos()
    try:
        win32api.SetCursorPos((sx, sy))
        time.sleep(0.08)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(0.06)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        time.sleep(0.08)
    finally:
        win32api.SetCursorPos(old)
        legend._restore_focus(prev)


def _menu_gone(c, timeout: float = 2.0) -> bool:
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        check_stop()
        if not battle_menu(_grab(), c):
            return True
        time.sleep(c["gpoll"])
    return False


def _flee_point(c):
    """Bouton FUITE en fractions de la capture ACTUELLE : collé au même bord que le menu de combat (battle_anchor), donc au bon endroit à tout format."""
    fx, fy = c["flee_xy"]
    W, H = frame_size()
    return layout.x_of(W, H, fx, battle_anchor()) / float(W), fy


def _flee(c) -> bool:
    """Clique sur FUITE ; essaie plusieurs méthodes et VÉRIFIE que le menu de combat a disparu."""
    rx, ry = _flee_point(c)
    for _attempt in range(3):
        if c["flee_keys"]:
            for key, pause in c["flee_keys"]:
                key_press(key)
                _wait(pause)
            if _menu_gone(c):
                return True
        for method in c["flee_methods"]:
            check_stop()
            try:
                (_click_post if method == "post" else _click_real)(rx, ry)
            except SystemExit:
                raise
            except Exception as e:
                log(f"Clic FUITE ({method}) impossible : {e!r}")
                continue
            if _menu_gone(c):
                log(f"FUITE cliquée (méthode {method})")
                return True
    return False


def _back_to_map(c) -> bool:
    """Après la fuite : attend le retour sur la carte ; E de temps en temps pour passer les messages (« Vous prenez la fuite ! »)."""
    end = time.perf_counter() + c["flee_timeout"]
    last_e = 0.0
    while time.perf_counter() < end:
        check_stop()
        rgb = _grab()
        if overworld(rgb) and not battle_menu(rgb, c):
            return True
        if battle_menu(rgb, c):
            return False                                  # le combat est toujours là : la fuite n'a pas marché
        if time.perf_counter() - last_e >= c["dismiss_every"]:
            key_press(KEYS["a"])
            last_e = time.perf_counter()
        time.sleep(c["gpoll"])
    return False


def flee_to_map(c, find_star, tag: str, tries: int = 3) -> str:
    """Fuit et attend la carte. Retourne "fled", ou "shiny" si une étoile apparaît entre deux essais.
    Combat double (2 Pokémon sauvages) : l'intro est plus longue ; le clic sur FUITE peut tomber pendant une animation, le menu disparaît
    un instant puis REVIENT. Avant, le bot s'arrêtait (« retour sur la carte non reconnu ») : maintenant il revérifie l'étoile (le 2e Pokémon
    peut apparaître en retard) puis refuit, jusqu'à `tries` fois."""
    for attempt in range(1, tries + 1):
        if not _flee(c):
            save_debug(f"{tag}_fuite_impossible")
            notify("alert")
            raise SystemExit("La fuite n'a eu aucun effet (clic sur FUITE sans résultat) : je m'arrête. Voir ./debug/ ; réglage : GRASS_FLEE_BUTTON, GRASS_FLEE_METHODS ou GRASS_FLEE_KEYS.")
        if _back_to_map(c):
            if attempt > 1:
                log(f"Fuite réussie au {attempt}e essai")
            return "fled"
        if not battle_menu(_grab(), c) or attempt == tries:
            break
        log(f"Menu de combat revenu après la fuite (essai {attempt}/{tries}, combat double ?) : je revérifie l'étoile puis je refuis")
        ui_set(action=f"Combat toujours là : nouvel essai de fuite ({attempt + 1}/{tries})")
        _wait(0.4)
        if find_star():
            return "shiny"
    save_debug(f"{tag}_retour_carte")
    notify("alert")
    raise SystemExit("Retour sur la carte non reconnu après la fuite : je m'arrête (voir ./debug/).")


def _stars_now(c) -> list:
    """Étoile shiny sur quelques captures (même nombre que la recherche normale)."""
    for _k in range(max(1, c["star_samples"])):
        stars = battle_stars(_grab(), c)
        if stars:
            return stars
        _wait(c["star_gap"])
    return []


# ---------------------------------------------------------------- rencontre
def _encounter(n: int, c) -> str:
    """Gère une rencontre. Renvoie \"shiny\" (le bot doit s'arrêter), \"fled\" ou \"false_alarm\"."""
    t0 = time.perf_counter()
    while not battle_menu(_grab(), c):                    # intro du combat
        check_stop()
        rgb = _grab()
        if overworld(rgb):
            return "false_alarm"
        if time.perf_counter() - t0 > c["battle_timeout"]:
            save_debug("grass_combat_inconnu")
            notify("alert")
            raise SystemExit("Écran ni carte ni combat reconnu : je m'arrête sans rien faire (voir ./debug/).")
        time.sleep(c["gpoll"])
    _prof("intro", t0)
    t1 = time.perf_counter()
    # Recherche de l'étoile : jamais moins de star_samples captures ET jamais moins de star_window secondes après l'apparition du menu (le 2e Pokémon
    # d'un double, ou l'étoile elle-même, peut apparaître un peu après le menu). Un shiny raté est irrécupérable : ici on ne gagne pas de temps.
    stars, k = [], 0
    while True:
        stars = battle_stars(_grab(), c)
        k += 1
        if stars:
            break
        if k >= max(1, c["star_samples"]) and time.perf_counter() - t1 >= c["star_window"]:
            break
        _wait(c["star_gap"])
    _prof("etoile", t1)
    if stars:
        try:
            save_debug("shiny_herbes")
        except Exception:
            pass
        return "shiny"
    ui_set(action=f"Rencontre {n} : pas de shiny, fuite...")
    t2 = time.perf_counter()
    res = flee_to_map(c, lambda: _stars_now(c), "grass")
    _prof("fuite", t2)
    if res == "shiny":
        try:
            save_debug("shiny_herbes")
        except Exception:
            pass
    return res


def run() -> None:
    global _REUSE
    c = _cfg()
    _PROF.clear()
    _REUSE = None
    enc_mark = 0
    ui_set(state="run", title="Chasse shiny herbes", label="Rencontres", value=0, total=c["max_enc"],
           footer="", phase=None, p_total=None, mirror=False, show_count=True, steps_per_egg=1, ivs=None, iv_head=None)
    print(f"Démarrage dans {c['start_delay']:.0f} secondes... place-toi SUR le nuage d'étincelles (pas à côté), jeu au premier plan.")
    _wait(c["start_delay"])
    rgb = _grab()
    if not overworld(rgb):
        save_debug("grass_depart")
        raise SystemExit("Je ne vois pas l'équipe en haut à gauche (carte non affichée ?) : je ne bouge pas. Voir ./debug/.")
    n, last, blocked, lost, approach, outside, entered = 0, None, set(), 0, 0, 0, False
    tm, pos = TileMap(), (0, 0)
    pend, turn = None, 0                                           # pend = pas supposé réussi (non vérifiable sur le moment) à re-vérifier avec les croix au tour suivant
    heal, stuck_n, fresh = 0, 0, False                             # « coincé » consécutifs (remis à 0 dès qu'un pas réussit) ; fresh = re-lire l'écran en rafale
    while n < c["max_enc"]:
        t_top = time.perf_counter()
        check_stop()
        c = _cfg()                                        # relu à chaque tour : les réglages du HUD s'appliquent tout de suite
        _prof("b_cfg", t_top)
        rgb, _REUSE = (_REUSE if _REUSE is not None else _grab()), None
        t_scr = time.perf_counter()
        turn += 1
        in_battle = battle_menu(rgb, c) or (turn % max(1, c["ov_every"]) == 0 and not overworld(rgb))      # la détection de l'équipe (HUD) coûte du temps : pas à chaque pas
        _prof("b_ecran", t_scr)
        if in_battle:
            res = _encounter(n + 1, c)
            if res == "shiny":
                msg = f"SHINY TROUVÉ ! (rencontre {n + 1}). Je m'arrête : le combat reste ouvert."
                print("\n=== " + msg + " ===")
                log("Chasse herbes : " + msg)
                ui_set(state="done", title="SHINY TROUVÉ !", action=msg)
                notify("jackpot")
                return
            if res == "fled":
                n += 1
                print(f"Rencontre {n} : pas de shiny, fuite.")
                log(f"Chasse herbes : rencontre {n} fuie")
                ui_set(value=n, action=f"{n} rencontre(s) fuie(s)")
                last, blocked, lost = None, set(), 0          # la carte des cases est conservée : le perso n'a pas bougé pendant le combat
                if c["profile"] and n % 25 == 0:
                    _profile_report(n, n - enc_mark)
                    enc_mark = n
            continue
        if pend is not None:
            p_pts, p_dir, p_pos = pend
            pend = None
            g0 = Geo(c, rgb.shape[1], rgb.shape[0])
            if _moved_by_points(p_pts, _cross_pts(rgb, c, g0), p_dir, g0) is False:     # les croix sont restées aux mêmes endroits : en fait le perso n'avait PAS avancé
                tm.confirmed.discard(pos)
                pos, last = p_pos, None
                blocked.add(p_dir)
        t_obs = time.perf_counter()
        rgb, cur, geo, pts_now = observe(rgb, c, tm, pos, frames=3 if fresh else None)
        _prof("detection", t_obs)
        fresh = False
        if tm.score(pos) >= c["cross_min"] or pos in tm.confirmed:
            entered = True                                    # le perso est dans le nuage : plus d'approche à travers l'herbe normale, jamais
        t_ch = time.perf_counter()
        direction, why, code = _choose(tm, pos, cur, geo, c, last, blocked, approach, c["approach_max"])   # nuage déplacé : on le rejoint (distance et nombre de pas limités)
        _prof("b_choix", t_ch)
        if direction is None:
            lost += 1
            outside = outside + 1 if code == "outside" else 0
            if code in ("outside", "none") and heal < 2:
                # Avant de conclure « perdu » : la carte a pu dériver (pas mal compté, nuage déplacé, cases fantômes). On la reconstruit depuis l'écran
                # (le perso est toujours au centre) et on relit en rafale. Ce n'est « vraiment perdu » que si cela échoue encore après 2 reconstructions.
                heal += 1
                tm, pos, blocked, last, fresh = TileMap(), (0, 0), set(), None, True
                ui_set(action=f"{why} : je relis l'écran ({heal})")
                _wait(0.2)
                continue
            if outside >= 3:
                save_debug("grass_hors_zone")
                notify("alert")
                raise SystemExit("Le perso n'est pas dans la zone d'étincelles et aucune case étincelante n'est à côté : je m'arrête (je ne marche jamais dans l'herbe normale). "
                                 "Place-toi sur les étincelles puis relance. Voir ./debug/.")
            if code == "none" and lost >= c["lost_limit"]:
                save_debug("grass_etincelles_introuvables")
                notify("alert")
                raise SystemExit("Aucune étincelle en vue depuis plusieurs contrôles : je m'arrête (voir ./debug/). Je ne marche jamais hors des herbes à étincelles.")
            if code == "stuck":
                stuck_n += 1
                if stuck_n >= 12:
                    save_debug("grass_bloque")
                    notify("alert")
                    raise SystemExit(f"Bloqué ({why}) : plusieurs essais de récupération ont échoué, je m'arrête (voir ./debug/).")
                # Récupération : une direction marquée « bloquée » n'était jamais oubliée tant qu'aucun pas n'était tenté -> attente éternelle.
                # 1er essai : on oublie les directions bloquées ; ensuite on oublie aussi la carte et on la reconstruit depuis l'écran (le perso est toujours au centre).
                blocked, last = set(), None
                if stuck_n >= 2:
                    tm, pos, fresh = TileMap(), (0, 0), True
                lost = 0
                ui_set(action=f"{why} : je réessaie ({stuck_n})")
                _wait(0.3)
                continue
            if lost >= 4 * c["lost_limit"]:
                save_debug("grass_bloque")
                notify("alert")
                raise SystemExit(f"Bloqué ({why}) depuis trop longtemps : je m'arrête (voir ./debug/).")
            _ui_action(why)
            _wait(0.3)
            continue
        lost, outside = 0, 0
        approach = approach + 1 if why.startswith("vers") else 0
        entered = entered or why.startswith("dans")
        _ui_action(f"{why} ({direction})")
        if c["fast"]:
            res, _img = _step_fast(direction, c, rgb, pts_now)
        else:
            res = _step(direction, c, before=rgb, pts_before=pts_now)
        _prof("tour", t_top)
        if res is True or (res is None and c["fast"]):        # None en mode rapide = pas non vérifiable : on SUPPOSE qu'il a réussi (re-vérifié au tour suivant avec les croix)
            stuck_n, heal = 0, 0
            old_pos = pos
            last, blocked = direction, set()
            pos = (pos[0] + _DIRS[direction][0], pos[1] + _DIRS[direction][1])
            if res is None:
                pend = (pts_now, direction, old_pos)
            elif why == "dans les étincelles":
                tm.confirmed.add(pos)                         # case choisie parce qu'étincelante : on la retient (le sprite la cache une fois dessus)
                entered = True
        elif res is False:
            blocked.add(direction)
            if len(blocked) >= 4:
                blocked = set()
                _wait(0.5)
        else:                                             # indécis : on ne sait plus où on est -> on oublie la carte et on la reconstruit depuis l'écran
            tm, pos, blocked, last = TileMap(), (0, 0), set(), None
            _wait(0.3)
    ui_set(state="done", title="Limite de rencontres atteinte")
    notify("done")


# ---------------------------------------------------------------- tests
def check_now() -> None:
    """--grass-now : analyse l'écran actuel (sans rien envoyer au jeu) et enregistre ./debug/grass_now.png."""
    print("Analyse dans 3 secondes : jeu visible (carte avec le nuage d'étincelles, ou écran de combat pour tester l'étoile)...")
    time.sleep(3)
    c = _cfg()
    rgb = _grab()
    h, w = rgb.shape[:2]
    tm = TileMap()
    rgb, cur, geo, pts = observe(rgb, c, tm, (0, 0), frames=4, gap=0.12)
    stars = battle_stars(rgb, c)
    share = menu_share(rgb, c)
    ow = overworld(rgb)
    need = c["cross_min"]
    print(f"Capture : {w}x{h} | case mesurée sur tes réglages : {geo.tw:.0f} x {geo.th:.0f} px (GRASS_TILE_W / GRASS_TILE_H), centre du perso ({geo.px:.0f}, {geo.py:.0f})")
    print(f"Carte (équipe visible en haut à gauche) : {'OUI' if ow else 'non'} | combat (bouton ATTAQUE, rouge {share:.2f}, seuil {c['menu_min']:.2f}) : {'OUI' if share >= c['menu_min'] else 'non'}")
    print(f"Étoiles shiny en haut à gauche : {len(stars)}")
    print(f"Étincelles : {len(tm.t) and sum(len(v) for v in tm.t.values())} croix distinctes rangées dans {len(tm.sparkled(need))} case(s) étincelante(s) (minimum {need} croix par case)")
    if not len(pts):
        print("   AUCUNE croix reconnue : baisse GRASS_SPARKLE_VMIN / GRASS_SPARKLE_CONTRAST, ou monte GRASS_PALE_SAT_MAX, puis relance ce test.")
    print("Cases autour du perso (@ = perso, chiffre = croix vues, . = rien, # = cachée par le perso/hors zone et rien en mémoire, * = étincelante) :")
    for ty in range(-3, 4):
        line = ""
        for tx in range(-4, 5):
            s = tm.score((tx, ty))
            ch = "@" if (tx, ty) == (0, 0) else (str(min(s, 9)) if s else ("#" if not geo.visible(tx, ty) else "."))
            line += (ch + ("*" if s >= need else " ")) + " "
        print("   " + line)
    d, why, code = _choose(tm, (0, 0), cur, geo, c, None, set(), 0, c["approach_max"])
    print(f"Le bot ferait : {d or 'rien'} ({why})")
    img = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    sx0, sx1, sy0, sy1 = geo.sprite
    cv2.rectangle(img, (int(sx0), int(sy0)), (int(sx1), int(sy1)), (255, 255, 0), 2)
    for tx in range(-4, 5):
        for ty in range(-3, 4):
            cx, cy = geo.centre(tx, ty)
            hx, hy = geo.tw / 2, geo.pitch(ty) / 2
            s = tm.score((tx, ty))
            col = (0, 200, 0) if s >= need else ((0, 165, 255) if s else (90, 90, 90))
            if (tx, ty) == (0, 0):
                col = (255, 0, 255)
            cv2.rectangle(img, (int(cx - hx), int(cy - hy)), (int(cx + hx), int(cy + hy)), col, 2)
            if s:
                cv2.putText(img, str(s), (int(cx - hx) + 4, int(cy - hy) + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.8, col, 2)
    for x, y in pts:
        cv2.circle(img, (int(x), int(y)), 9, (0, 0, 255), 2)
    for sx, sy, sw in stars:
        cv2.rectangle(img, (int(sx - sw), int(sy - sw)), (int(sx + sw), int(sy + sw)), (0, 0, 255), 4)
    try:
        dd = os.path.join(SCRIPT_DIR, "debug")
        os.makedirs(dd, exist_ok=True)
        cv2.imwrite(os.path.join(dd, "grass_now.png"), img)
        print("Image annotée : ./debug/grass_now.png (cercles rouges = croix reconnues, cases vertes = étincelantes, orange = quelques croix seulement, "
              "gris = rien, magenta = case du perso, cadre cyan = zone du sprite ignorée).")
    except Exception as e:
        print("(image non enregistrée :", e, ")")


def step_test() -> None:
    """--grass-step-test : un pas dans chaque direction, pour régler GRASS_TAP / GRASS_STEP_WAIT."""
    c = _cfg()
    print("Départ dans 3 secondes : jeu au premier plan, perso sur la carte, place libre autour. Le perso va faire 1 pas droite, gauche, bas, haut.")
    time.sleep(3)
    for d in ("right", "left", "down", "up"):
        moved = _step(d, c)
        print(f"  {d:<5} : {'a avancé d une case' if moved else ('AUCUN mouvement détecté' if moved is False else 'INDÉCIS (écran trop uniforme ?)')} (appui {c['tap']:.2f} s, attente {c['step_wait']:.2f} s)")
    print("Si « aucun mouvement » alors qu'il a bougé : augmente GRASS_STEP_WAIT ; s'il ne bouge pas du tout : augmente GRASS_TAP (config.py).")


def zones_now(path=None) -> None:
    """--grass-zones : dessine TOUTES les zones que le bot regarde sur une capture et l'enregistre dans ./debug/grass_zones.png (rien n'est envoyé au jeu).
    Sans argument : capture le jeu dans 3 s (mets-toi sur la carte, ou sur un combat pour voir la zone de l'étoile). Avec un chemin : dessine sur cette image.
      rouge   = zone de recherche de l'ÉTOILE shiny (SHUNT_STAR_REGION)
      bleu    = zone du bouton ATTAQUE, qui sert à savoir qu'on est en combat (SHUNT_MENU_REGION)
      vert    = zone de recherche des CROIX d'étincelles (GRASS_ROI)
      gris    = interface ignorée pour les croix (GRASS_IGNORE_BOXES)
      cyan    = sprite du perso, ignoré (GRASS_SPRITE_BOX) ; magenta = case du perso (GRASS_PLAYER_POS)
      jaune   = bouton FUITE cliqué (GRASS_FLEE_BUTTON)"""
    c = _cfg()
    if path:
        rgb = np.array(__import__("PIL.Image", fromlist=["Image"]).open(path).convert("RGB"))
    else:
        print("Capture dans 3 secondes : jeu visible (carte pour voir les croix, combat pour voir l'étoile)...")
        time.sleep(3)
        rgb = _grab()
    h, w = rgb.shape[:2]
    img = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    th = max(2, w // 600)
    fs = max(0.7, w / 2400.0)

    def box(region, col, label, anchor="center"):
        bx0, by0, bx1, by1 = layout.box((h, w), region, anchor)
        x0, y0, x1, y1 = bx0 / w, by0 / h, bx1 / w, by1 / h
        p0, p1 = (bx0, by0), (bx1, by1)
        cv2.rectangle(img, p0, p1, col, th)
        cv2.putText(img, label, (p0[0] + 6, p0[1] + int(30 * fs)), cv2.FONT_HERSHEY_SIMPLEX, fs, col, th)
        print(f"  {label:<22} x {p0[0]:>4}-{p1[0]:<4} y {p0[1]:>4}-{p1[1]:<4}  ({x0:.2f}, {y0:.2f}, {x1:.2f}, {y1:.2f})")

    print(f"Capture {w}x{h}. Zones (pixels, puis fractions de la fenêtre) :")
    box(c["roi"], (0, 200, 0), "CROIX (GRASS_ROI)")
    for i, b in enumerate(c["ignore"]):
        box(b, (150, 150, 150), f"ignoree {i + 1}", _IGNORE_ANCHORS[i] if i < len(_IGNORE_ANCHORS) else "center")
    box(c["menu_region"], (255, 120, 0), "ATTAQUE (menu)", battle_anchor())
    box(c["star_region"], (0, 0, 255), "ETOILE shiny", "left")
    geo = Geo(c, w, h)
    sx0, sx1, sy0, sy1 = geo.sprite
    cv2.rectangle(img, (int(sx0), int(sy0)), (int(sx1), int(sy1)), (255, 255, 0), th)
    cv2.putText(img, "sprite ignore", (int(sx0) + 6, int(sy0) + int(30 * fs)), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 255, 0), th)
    cx, cy = geo.centre(0, 0)
    cv2.rectangle(img, (int(cx - geo.tw / 2), int(cy - geo.pitch(0) / 2)), (int(cx + geo.tw / 2), int(cy + geo.pitch(0) / 2)), (255, 0, 255), th)
    fx, fy = layout.x_of(w, h, c["flee_xy"][0], battle_anchor()) / w, c["flee_xy"][1]
    cv2.circle(img, (int(fx * w), int(fy * h)), max(12, w // 80), (0, 255, 255), th + 1)
    cv2.putText(img, "FUITE", (int(fx * w) + 20, int(fy * h)), cv2.FONT_HERSHEY_SIMPLEX, fs, (0, 255, 255), th)
    print(f"  {'FUITE (clic)':<22} x {int(fx * w):>4}       y {int(fy * h):>4}       ({fx:.3f}, {fy:.3f})")
    try:
        dd = os.path.join(SCRIPT_DIR, "debug")
        os.makedirs(dd, exist_ok=True)
        out = os.path.join(dd, "grass_zones.png")
        cv2.imwrite(out, img)
        print("Image enregistrée :", out)
    except Exception as e:
        print("(image non enregistrée :", e, ")")


if __name__ == "__main__":                                           # python -m eggbot.grasshunt [image.png]
    import sys
    zones_now(sys.argv[1] if len(sys.argv) > 1 else None)
