"""Combat des chasses (utilisé par « Chasse herbes miel », honeyhunt.py) : reconnaître la carte et le menu de combat, chercher l'étoile
shiny à côté du nom des Pokémon adverses, cliquer sur FUITE et attendre le retour sur la carte (combat double compris : flee_to_map).
Dans le doute (combat non reconnu, fuite sans effet) le bot s'arrête, il ne fait jamais d'action au hasard.
Réglages : GRASS_FLEE_* / GRASS_DISMISS_EVERY / GRASS_POLL / SHUNT_* dans config.py (ou config.json).

(Ce fichier contenait aussi l'ancien mode « Chasse shiny herbes » qui marchait vers les étincelles : retiré, plus aucun mode ne l'utilisait.)
"""
import time

import cv2
import numpy as np

from . import layout
from .config import *      # noqa: F401,F403
from .logger import log, notify
from .ui import ui_set
from .vision import save_debug
from .winio import check_stop, frac_to_screen, frame_size, grab_window, key_press
from . import hudshiny, legend


def _g(name, default):
    return globals().get(name, default)


# ---------------------------------------------------------------- réglages (valeurs par défaut ; modifiables dans config.py)
def _cfg() -> dict:
    return dict(
        flee_xy=_g("GRASS_FLEE_BUTTON", (0.696, 0.92)), flee_methods=tuple(_g("GRASS_FLEE_METHODS", ("post", "real"))),
        flee_keys=list(_g("GRASS_FLEE_KEYS", [])), flee_timeout=_g("GRASS_FLEE_TIMEOUT", 15.0), dismiss_every=_g("GRASS_DISMISS_EVERY", 1.0),
        star_samples=_g("GRASS_STAR_SAMPLES", 3), star_region=_g("SHUNT_STAR_REGION", (0.0, 0.03, 0.46, 0.32)),
        menu_region=_g("SHUNT_MENU_REGION", (0.45, 0.77, 0.88, 0.83)), menu_min=_g("SHUNT_MENU_MIN", 0.35),
        gpoll=_g("GRASS_POLL", 0.05), star_gap=_g("GRASS_STAR_GAP", 0.10), star_window=_g("GRASS_STAR_WINDOW", 0.60))


_STAR_RGB = np.array((255, 208, 72))        # couleur exacte de l'étoile shiny (même que dans le HUD de l'équipe)


def _wait(seconds: float) -> None:
    end = time.perf_counter() + max(0.0, seconds)
    while True:
        check_stop()
        left = end - time.perf_counter()
        if left <= 0:
            return
        time.sleep(min(0.05, left))


def _grab() -> np.ndarray:
    """Capture en tableau RGB. L'image est déjà en RGB presque toujours : on la lit sans la recopier deux fois (convert + array = 2 copies
    de ~10 Mo à chaque capture avant). Lecture seule : aucune fonction de ce fichier ne modifie l'image."""
    img = grab_window()
    return np.asarray(img if img.mode == "RGB" else img.convert("RGB"))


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


# ---------------------------------------------------------------- déplacements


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
    if globals().get("NEVER_TAKE_FOCUS", True):
        raise RuntimeError("vrai clic désactivé (NEVER_TAKE_FOCUS : le bot ne prend jamais le focus)")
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
    """Clique sur FUITE ; essaie plusieurs méthodes et VÉRIFIE que le menu de combat a disparu.
    NEVER_TAKE_FOCUS : jamais de vrai clic (il mettait le jeu au premier plan et bougeait la souris) ; à la place, plus d'essais par
    messages et plus de patience (un jeu en arrière-plan tourne souvent plus lentement : le clic peut tomber pendant une animation)."""
    rx, ry = _flee_point(c)
    no_focus = globals().get("NEVER_TAKE_FOCUS", True)
    methods = [m for m in c["flee_methods"] if not (no_focus and m == "real")] or ["post"]
    tries, wait = (5, 3.0) if no_focus else (3, 2.0)
    for _attempt in range(tries):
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
            if _menu_gone(c, wait):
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
        if battle_menu(rgb, c):                           # test rapide d'abord (petite zone) : l'équipe n'est cherchée que si le combat est fini
            return False                                  # le combat est toujours là : la fuite n'a pas marché
        if overworld(rgb):
            return True
        if time.perf_counter() - last_e >= c["dismiss_every"]:
            key_press(KEYS["a"])
            last_e = time.perf_counter()
        time.sleep(c["gpoll"])
    return False


FLEE_TIMES = {"flee": 0.0, "back": 0.0}      # durées de la dernière fuite (s) : clic sur FUITE / retour sur la carte


def flee_to_map(c, find_star, tag: str, tries: int = 3, strict: bool = True) -> str:
    """Fuit et attend la carte. Retourne "fled", ou "shiny" si une étoile apparaît entre deux essais.
    Combat double (2 Pokémon sauvages) : l'intro est plus longue ; le clic sur FUITE peut tomber pendant une animation, le menu disparaît
    un instant puis REVIENT. Avant, le bot s'arrêtait (« retour sur la carte non reconnu ») : maintenant il revérifie l'étoile (le 2e Pokémon
    peut apparaître en retard) puis refuit, jusqu'à `tries` fois.
    strict=False : en cas d'échec, renvoie "failed" (capture dans ./debug/) au lieu d'arrêter le bot : l'appelant tente de se débloquer."""
    FLEE_TIMES.update(flee=0.0, back=0.0)
    for attempt in range(1, tries + 1):
        t0 = time.perf_counter()
        fled = _flee(c)
        t1 = time.perf_counter()
        FLEE_TIMES["flee"] += t1 - t0
        if not fled:
            save_debug(f"{tag}_fuite_impossible")
            if not strict:
                return "failed"
            notify("alert")
            raise SystemExit("La fuite n'a eu aucun effet (clic sur FUITE sans résultat) : je m'arrête. Voir ./debug/ ; réglage : GRASS_FLEE_BUTTON, GRASS_FLEE_METHODS ou GRASS_FLEE_KEYS.")
        back = _back_to_map(c)
        FLEE_TIMES["back"] += time.perf_counter() - t1
        if back:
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
    if not strict:
        return "failed"
    notify("alert")
    raise SystemExit("Retour sur la carte non reconnu après la fuite : je m'arrête (voir ./debug/).")


# ---------------------------------------------------------------- rencontre


# ---------------------------------------------------------------- tests
