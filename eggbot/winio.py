"""Entrées clavier et capture d'écran de la fenêtre du jeu (Windows).
Mode arrière-plan : touches envoyées par PostMessage + capture PrintWindow, donc indépendant de la fenêtre active."""
import ctypes
import os
import random
import threading
import time

import keyboard
import numpy as np
import pyautogui
import pydirectinput
import pygetwindow as gw
import win32api
import win32con
import win32gui
import win32ui
from PIL import Image

from .config import *      # noqa: F401,F403
from . import autoscale, framing
from .dpi import enable_dpi_awareness

enable_dpi_awareness()          # vrais pixels partout (captures, position du HUD) : voir dpi.py. Sans effet si déjà fait par egg_bot.py

pydirectinput.PAUSE = 0.02
pyautogui.FAILSAFE = True

_VK = {"up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "esc": 0x1B, "escape": 0x1B,
       "enter": 0x0D, "return": 0x0D}
_EXT = {"up", "down", "left", "right"}


def _vk_scan(name: str):
    if name in _VK:
        vk = _VK[name]
    else:
        vk = win32api.VkKeyScan(name) & 0xFF
    return vk, win32api.MapVirtualKey(vk, 0)


def _game_hwnd() -> int:
    return game_window()._hWnd


def _post_key(name: str, down: bool) -> None:
    vk, sc = _vk_scan(name)
    lparam = 1 | (sc << 16) | ((1 << 24) if name in _EXT else 0)
    if down:
        win32api.PostMessage(_game_hwnd(), win32con.WM_KEYDOWN, vk, lparam)
    else:
        win32api.PostMessage(_game_hwnd(), win32con.WM_KEYUP, vk, lparam | (1 << 30) | (1 << 31))


def key_down(name: str) -> None:
    if BACKGROUND_MODE:
        _post_key(name, True)
    else:
        pydirectinput.keyDown(name)


def key_up(name: str) -> None:
    if BACKGROUND_MODE:
        _post_key(name, False)
    else:
        pydirectinput.keyUp(name)


def key_press(name: str) -> None:
    key_down(name)
    time.sleep(0.03)
    key_up(name)



_stop_flag = threading.Event()      # posé par le bouton Stop du menu

# ---------------------------------------------------------------- pause / reprise
PAUSE_KEY = globals().get("PAUSE_KEY", "f7")    # touche pause / reprise (F7 par défaut ; modifiable dans config.py)
_pause_flag = threading.Event()      # posé = le bot est en pause
_active = threading.Event()          # posé = un mode tourne (sinon la pause n'a pas de sens)
_pause_listeners = []                # fonctions appelées avec True (pause) / False (reprise) : le HUD s'y branche
_last_toggle = 0.0
_hotkey_registered = False


def is_paused() -> bool:
    return _pause_flag.is_set()


def pause_available() -> bool:
    """La pause n'a de sens que pendant qu'un mode tourne."""
    return _active.is_set()


def set_paused(want: bool) -> None:
    """Met le bot en pause (want=True) ou le reprend (want=False). Sans effet si l'état demandé est déjà le bon."""
    if want and not pause_available():
        return
    if want == _pause_flag.is_set():
        return
    if want:
        _pause_flag.set()
    else:
        _pause_flag.clear()
    for cb in list(_pause_listeners):
        try:
            cb(want)
        except Exception:
            pass


def toggle_pause() -> None:
    """Bouton du menu ou touche PAUSE_KEY. Anti-rebond : la touche maintenue ne doit pas pause/reprendre en boucle."""
    global _last_toggle
    now = time.time()
    if now - _last_toggle < 0.35:
        return
    _last_toggle = now
    set_paused(not _pause_flag.is_set())


def register_pause_hotkey() -> None:
    """Active la touche PAUSE_KEY (touche globale : marche même quand le jeu a le focus)."""
    global _hotkey_registered
    if _hotkey_registered:
        return
    try:
        keyboard.add_hotkey(PAUSE_KEY, toggle_pause)
        _hotkey_registered = True
    except Exception as e:
        print(f"(Touche de pause {PAUSE_KEY.upper()} indisponible : {e})")


def begin_run() -> None:
    """Début d'un mode : remet à zéro Stop et Pause, et autorise la pause."""
    _stop_flag.clear()
    _pause_flag.clear()
    _active.set()
    CAPTURE_STATS.update(captures=0, shared=0, ms=0.0)


def end_run() -> None:
    """Fin d'un mode (normale, arrêt ou erreur) : plus de pause possible, et on ne laisse jamais un état de pause traîner."""
    _active.clear()
    _pause_flag.clear()


def wait_while_paused() -> None:
    """Bloque tant que le bot est en pause (touches relâchées). Un Stop pendant la pause arrête le bot."""
    if not _pause_flag.is_set():
        return
    release_all_keys()
    while _pause_flag.is_set():
        if stop_requested():
            raise SystemExit("Arrêt demandé.")
        time.sleep(0.05)


def stop_requested() -> bool:
    return _stop_flag.is_set() or keyboard.is_pressed(STOP_KEY)


def check_stop() -> None:
    """Point de contrôle appelé partout dans les boucles : arrêt d'urgence, et pause si elle est demandée."""
    if stop_requested():
        raise SystemExit("Arrêt demandé.")
    if _pause_flag.is_set():
        wait_while_paused()


def hold(key: str, seconds: float, abort=None) -> None:
    """Maintient une touche pendant 'seconds' secondes, avec une précision de quelques ms."""
    key_down(key)
    end = time.perf_counter() + seconds
    while not stop_requested():
        if abort is not None and abort.is_set():      # ex. : le texte "Oh !" est apparu, on lâche la touche tout de suite
            break
        if _pause_flag.is_set():
            # Pause au milieu d'un appui : on lâche la touche, on attend, puis on reprend le temps qui restait.
            remaining = end - time.perf_counter()
            key_up(key)
            wait_while_paused()                       # lève SystemExit si Stop pendant la pause (touche déjà relâchée)
            end = time.perf_counter() + max(0.0, remaining)
            key_down(key)
            continue
        remaining = end - time.perf_counter()
        if remaining <= 0:
            break
        if remaining > 0.03:
            time.sleep(0.01)          # attente légère tant qu'on est loin de la fin
    key_up(key)


def tap(key: str, times: int = 1, delay: float = 0.3) -> None:
    for _ in range(times):
        check_stop()
        key_press(key)
        time.sleep(delay + random.uniform(0, 0.05))


_WIN_CACHE = None


def game_window():
    """Fenêtre du jeu, mise en cache : getWindowsWithTitle() énumère TOUTES les fenêtres (lent) et était appelé
    plusieurs fois par capture. On ne cherche à nouveau que si la fenêtre a disparu."""
    global _WIN_CACHE
    w = _WIN_CACHE
    if w is not None:
        try:
            if win32gui.IsWindow(w._hWnd):
                return w
        except Exception:
            pass
    wins = [x for x in gw.getWindowsWithTitle(WINDOW_TITLE) if x.width > 100 and x.height > 100] or gw.getWindowsWithTitle(WINDOW_TITLE)
    if not wins:
        _WIN_CACHE = None
        raise SystemExit(f"Fenêtre '{WINDOW_TITLE}' introuvable. Est-elle ouverte et visible ?")
    # plusieurs fenêtres peuvent contenir ce titre (dossier de l'Explorateur, onglet de navigateur...) : titre exact d'abord, puis la plus grande
    wins.sort(key=lambda x: (x.title.strip().lower() != WINDOW_TITLE.strip().lower(), -(x.width * x.height)))
    _WIN_CACHE = wins[0]
    return _WIN_CACHE


def _client_box(hwnd: int, rect, raw_size):
    """Zone d'affichage du jeu (x, y, largeur, hauteur) DANS la capture brute de la fenêtre entière, ou None si elle ne peut pas être lue
    (alors toute la capture est considérée comme l'écran du jeu)."""
    try:
        _l, _t, cr, cb = win32gui.GetClientRect(hwnd)
        px, py = win32gui.ClientToScreen(hwnd, (0, 0))
        return (px - rect[0], py - rect[1], cr, cb)
    except Exception:
        return None


_GEOM = {"g": None}              # géométrie de la dernière capture (sert aux clics et à frame_size())
_BARS = {"key": None, "box": None, "pending": None, "t": 0.0, "since": None}      # bandes noires : zone de jeu retenue pour cette taille de fenêtre


def _content_box(img, box):
    """Zone réellement dessinée par le jeu dans la zone d'affichage `box` (x, y, w, h de la capture brute) : retire les bandes noires éventuelles
    (jeu qui garde son format dans une fenêtre / un écran d'un autre format).

    PRUDENT (avant : une pièce du jeu plus petite que l'écran était prise pour une bande noire, la capture était recadrée différemment à chaque scène,
    donc les zones de lecture tombaient à côté et les images de debug étaient coupées) :
      - une bande ne compte que si elle est SYMÉTRIQUE (même épaisseur des deux côtés), voir framing.detect_bars(symmetric=True) ;
      - elle doit être mesurée IDENTIQUE pendant FRAME_BARS_CONFIRM_S secondes d'affilée avant d'être adoptée (aucune mesure différente entre-temps) ;
      - dès qu'une mesure la contredit, on revient tout de suite à la zone d'affichage entière ;
      - FRAME_AUTO_BARS = False dans config.py désactive tout (la zone d'affichage de Windows est alors utilisée telle quelle)."""
    if box is None:
        box = (0, 0, img.width, img.height)
    if not globals().get("FRAME_AUTO_BARS", True):
        return box
    key = (img.size, tuple(box))
    now = time.time()
    if _BARS["key"] != key:
        _BARS.update(key=key, box=None, pending=None, t=0.0, since=None)
    if now - _BARS["t"] >= (1.0 if _BARS["box"] is not None else 0.5):
        _BARS["t"] = now
        try:
            cx, cy, cw, ch = box
            gray = np.asarray(img.crop((cx, cy, cx + cw, cy + ch)).convert("L"))
            found = framing.detect_bars(gray, symmetric=True)
            found = None if found is None else (found[0] + cx, found[1] + cy, found[2], found[3])
            if found is None and float(gray.mean()) < 6:
                pass                                              # image noire (fondu, chargement) : on ne conclut rien
            elif found is None:
                _BARS.update(box=None, pending=None, since=None)  # plus de bande : zone entière, tout de suite
            else:
                if found != _BARS["pending"]:
                    _BARS.update(pending=found, since=now)        # nouvelle mesure : le compte à rebours repart
                    if _BARS["box"] is not None and found != _BARS["box"]:
                        _BARS["box"] = None                       # la mesure contredit la bande adoptée : on la quitte
                elif now - (_BARS["since"] or now) >= float(globals().get("FRAME_BARS_CONFIRM_S", 25.0)):
                    _BARS["box"] = found
        except Exception:
            pass
    return _BARS["box"] or box


# Capture : UNE seule à la fois. La surveillance de la vitesse (speedread.py) capture aussi l'écran, depuis un autre fil ; deux captures
# simultanées faisaient échouer Windows (« win32ui.error: CreateCompatibleDC failed », arrêt de la Chasse herbes miel le 30/11).
_GRAB_LOCK = threading.Lock()
_GRAB_ERRORS = tuple(e for e in (getattr(win32ui, "error", None), getattr(win32gui, "error", None), OSError)
                     if isinstance(e, type) and issubclass(e, BaseException))
_GRAB_TRIES = 4


# ---------------------------------------------------------------- capture PARTAGÉE
# Plusieurs fils regardent le jeu en même temps (éclosion, monsieur, vitesse du jeu, vélo bloqué...). Avant, chacun prenait SA photo et
# attendait son tour derrière les autres. Maintenant, quand un fil demande une image pendant qu'une capture est déjà en cours, il attend
# simplement celle-ci au lieu d'en refaire une : UNE photo sert à tous ceux qui l'attendaient.
# Garantie inchangée : l'image rendue a toujours été prise APRÈS la demande (jamais une vieille image d'avant un appui de touche).
# Désactivable : SHARED_CAPTURE = False dans config.json (retour exact à l'ancien comportement).
_SHARE = threading.Condition()
_SHARED = {"frame": None, "t": float("-inf"), "busy": False}
CAPTURE_STATS = {"captures": 0, "shared": 0, "ms": 0.0}


def _grab_raw():
    """Capture BRUTE de la fenêtre entière (barre de titre et bordures comprises) + sa géométrie. Retourne (image PIL, rect, hwnd).
    Partagée entre les fils (voir plus haut) : l'image rendue a été prise après l'appel, mais peut servir à plusieurs appelants."""
    if not globals().get("SHARED_CAPTURE", True):
        return _grab_raw_direct()
    t_req = time.perf_counter()
    with _SHARE:
        while True:
            if _SHARED["frame"] is not None and _SHARED["t"] >= t_req:     # une capture commencée APRÈS ma demande vient de finir
                CAPTURE_STATS["shared"] += 1
                return _SHARED["frame"]
            if not _SHARED["busy"]:                                        # personne ne capture : c'est moi qui m'y colle
                _SHARED["busy"] = True
                break
            _SHARE.wait(2.0)                                               # une capture est en cours : j'attends la suivante
    t0 = time.perf_counter()
    try:
        frame = _grab_raw_direct()
    except BaseException:
        with _SHARE:
            _SHARED["busy"] = False
            _SHARE.notify_all()                                            # un autre fil reprendra la main
        raise
    with _SHARE:
        _SHARED.update(frame=frame, t=t0, busy=False)
        CAPTURE_STATS["captures"] += 1
        CAPTURE_STATS["ms"] += 1000.0 * (time.perf_counter() - t0)
        _SHARE.notify_all()
    return frame


def capture_stats_text() -> str:
    """« 1234 captures, 567 images partagées (31 % de captures évitées) » : à écrire dans le journal en fin de mode."""
    c, sh = CAPTURE_STATS["captures"], CAPTURE_STATS["shared"]
    tot = c + sh
    if not tot:
        return "aucune capture"
    avg = f", {CAPTURE_STATS['ms'] / c:.0f} ms par capture" if c else ""
    return f"{c} captures{avg}, {sh} images partagées ({100 * sh / tot:.0f} % de captures évitées)"


def _grab_raw_direct():
    """Une vraie capture Windows (verrou + nouvel essai en cas de refus passager de Windows)."""
    for attempt in range(1, _GRAB_TRIES + 1):
        try:
            with _GRAB_LOCK:
                return _grab_raw_once()
        except _GRAB_ERRORS as e:
            if attempt == _GRAB_TRIES:
                raise
            try:
                from .logger import log
                log(f"Capture refusée par Windows ({e!r}) : nouvel essai {attempt}/{_GRAB_TRIES - 1}")
            except Exception:
                pass
            time.sleep(0.05 * attempt)


def _grab_raw_once():
    w = game_window()
    hwnd = w._hWnd
    if not BACKGROUND_MODE:
        l, t, r, b = win32gui.GetWindowRect(hwnd)
        return pyautogui.screenshot(region=(l, t, r - l, b - t)), (l, t, r, b), hwnd
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)   # restaure sans prendre le focus
        time.sleep(0.3)
    rect = win32gui.GetWindowRect(hwnd)
    l, t, r, b = rect
    width, height = r - l, b - t
    hdc = src = mem = bmp = None
    try:                                                         # tout ce qui est créé est TOUJOURS rendu à Windows, même en cas d'échec
        hdc = win32gui.GetWindowDC(hwnd)
        src = win32ui.CreateDCFromHandle(hdc)
        mem = src.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(src, width, height)
        mem.SelectObject(bmp)
        ctypes.windll.user32.PrintWindow(hwnd, mem.GetSafeHdc(), 2)    # 2 = PW_RENDERFULLCONTENT
        info = bmp.GetInfo()
        raw = bmp.GetBitmapBits(True)
        img = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]), raw, "raw", "BGRX", 0, 1)
    finally:
        for release in ((lambda: win32gui.DeleteObject(bmp.GetHandle())) if bmp is not None else None,
                        mem.DeleteDC if mem is not None else None,
                        src.DeleteDC if src is not None else None,
                        (lambda: win32gui.ReleaseDC(hwnd, hdc)) if hdc is not None else None):
            if release is not None:
                try:
                    release()
                except Exception:
                    pass
    return img, rect, hwnd


def _geometry_for(img, rect, hwnd):
    if not FRAME_NORMALIZE:
        g = framing.Geometry(img.width, img.height, 0, 0, img.width, img.height, 1.0)
    else:
        box = _client_box(hwnd, rect, img.size)
        box = _content_box(img, box)                  # sans les bandes noires éventuelles (format de fenêtre différent de celui du jeu)
        g = framing.make_geometry(img.size, box, FRAME_SCALE_FIX)
        fix = autoscale.factor(g.cw, g.ch)           # correction mesurée par le bot lui-même (autoscale.py) : 1.0 tant qu'il n'a rien trouvé à corriger
        if fix != 1.0:
            g = framing.make_geometry(img.size, box, FRAME_SCALE_FIX * fix)
    _GEOM["g"] = g
    _GEOM["info"] = {"raw": tuple(img.size), "rect": tuple(rect), "client": _client_box(hwnd, rect, img.size), "bars": _BARS["box"], "dpi": None}
    try:
        from . import dpi as _dpi
        _GEOM["info"]["dpi"] = _dpi.dpi_scale(hwnd)
    except Exception:
        pass
    return g


def geometry_summary() -> str:
    """Résumé d'une ligne de la dernière capture (écrit sur les images de debug) : taille brute, zone d'affichage Windows, bandes noires retenues, échelle."""
    g, i = _GEOM.get("g"), _GEOM.get("info") or {}
    if g is None:
        return "geometrie inconnue"
    return (f"brut {i.get('raw')} | zone Windows {i.get('client')} | bandes noires {i.get('bars') or 'aucune'} | "
            f"zone retenue {g.cw}x{g.ch} a ({g.cx},{g.cy}) | echelle {g.scale:.3f} | Windows {int(round(100 * (i.get('dpi') or 1.0)))}%")


def grab_window(roi=None):
    """Capture la fenêtre du jeu (même cachée derrière une autre), RAMENÉE AU REPÈRE DE RÉFÉRENCE (voir framing.py) : quelle que soit la taille
    réelle de la fenêtre ou de l'écran, l'image a toujours les proportions et la taille de la fenêtre pour laquelle le bot a été réglé.
    roi = (x, y, w, h) dans ce repère de référence."""
    img, rect, hwnd = _grab_raw()
    cached = _norm_cached(img, ("win", tuple(roi) if roi else None))
    if cached is not None:
        return cached
    g = _geometry_for(img, rect, hwnd)
    if not FRAME_NORMALIZE:
        out = img.crop((roi[0], roi[1], roi[0] + roi[2], roi[1] + roi[3])) if roi else img
        return _norm_store(img, ("win", tuple(roi) if roi else None), out)
    # mesure automatique de l'échelle, en arrière-plan (ne fait qu'un test d'horloge tant qu'elle n'est pas due)
    autoscale.feed(lambda: np.asarray(_full_normalized(img, g).convert("L")), g.cw, g.ch)
    if roi:
        return _norm_store(img, ("win", tuple(roi)), framing.normalize_roi(img, g, roi))
    return _full_normalized(img, g)


# Image partagée => mise au repère partagée aussi : chaque image brute n'est redimensionnée qu'UNE fois. On ne garde que la dernière image.
_NORM = {"src": None, "out": {}}
_NORM_LOCK = threading.Lock()


def _norm_cached(img, key):
    if not globals().get("SHARED_CAPTURE", True):
        return None
    with _NORM_LOCK:
        return _NORM["out"].get(key) if _NORM["src"] is img else None


def _norm_store(img, key, out):
    if globals().get("SHARED_CAPTURE", True):
        with _NORM_LOCK:
            if _NORM["src"] is not img:
                _NORM.update(src=img, out={})
            out = _NORM["out"].setdefault(key, out)        # deux fils ont fait le même calcul en même temps : tous gardent le premier
    return out


def _full_normalized(img, g):
    out = _norm_cached(img, ("win", None))
    return out if out is not None else _norm_store(img, ("win", None), framing.normalize(img, g))


def grab_native():
    """Comme grab_window(), mais SANS mise à l'échelle : la zone d'affichage garde ses pixels réels (voir framing.normalize_native).
    Réservé aux lectures qui s'adaptent seules à la taille (IV, étoiles, « Parfait », HUD shiny...). Désactivable : NATIVE_READ = False."""
    if not FRAME_NORMALIZE or not globals().get("NATIVE_READ", True):
        return grab_window()
    img, rect, hwnd = _grab_raw()
    cached = _norm_cached(img, ("native",))
    if cached is not None:
        return cached
    g = _geometry_for(img, rect, hwnd)
    return _norm_store(img, ("native",), framing.normalize_native(img, g))


def screenshot_game():
    return grab_window()


def current_geometry():
    """Géométrie de la dernière capture (fait une capture si aucune n'a encore été prise)."""
    if _GEOM["g"] is None:
        grab_window()
    return _GEOM["g"]


def frame_size():
    """(largeur, hauteur) des images rendues par grab_window() : le repère dans lequel travaille le bot."""
    return current_geometry().out_size


def frac_to_screen(fx: float, fy: float):
    """Point donné en FRACTION de l'image du bot (ex. bouton FUITE) -> (hwnd, x_écran, y_écran) pour un clic. Tient compte de la mise à l'échelle."""
    hwnd = game_window()._hWnd
    l, t, _r, _b = win32gui.GetWindowRect(hwnd)
    g = _GEOM["g"]
    if g is None or not FRAME_NORMALIZE:
        _l, _t, r, b = win32gui.GetWindowRect(hwnd)
        return hwnd, int(l + fx * (r - l)), int(t + fy * (b - t))
    rx, ry = framing.frac_to_raw(g, fx, fy)
    return hwnd, int(round(l + rx)), int(round(t + ry))


def go_home() -> None:
    """Se colle contre le mur pour retrouver toujours exactement le même point de départ."""
    hold(KEYS[HOME_DIRECTION], HOME_SECONDS)
    time.sleep(0.4)



def release_all_keys() -> None:
    """Relâche toutes les touches utilisées (nettoyage après une erreur ou un arrêt)."""
    names = set(KEYS.values()) | set(SCAN_TO_NAME.values())
    for name in names:
        try:
            key_up(name)
        except Exception:
            pass


def console_hwnd() -> int:
    """Fenêtre de la console qui a lancé le bot (0 si lancé avec pythonw : pas de console)."""
    try:
        return int(ctypes.windll.kernel32.GetConsoleWindow())
    except Exception:
        return 0


def set_console_visible(visible: bool) -> bool:
    """Affiche ou cache la console. False si elle ne peut pas être contrôlée (pas de console, Windows Terminal)."""
    hwnd = console_hwnd()
    if not hwnd or os.environ.get("WT_SESSION"):
        return False
    try:
        ctypes.windll.user32.ShowWindow(hwnd, 5 if visible else 0)     # SW_SHOW / SW_HIDE
        return True
    except Exception:
        return False
