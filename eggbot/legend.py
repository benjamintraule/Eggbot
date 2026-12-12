"""Outils partagés par les modes qui RESETTENT le jeu (Chasse shiny légendaire, Chasse herbes miel, Breed express) :
pauses réactives à Stop / Pause, appui sur une touche, combinaison de touches simultanées (Ctrl+R, RESET_KEY), mise au premier plan
du jeu le temps du reset, et message « trouvé » de fin de chasse.

(Ce fichier contenait aussi l'ancien mode « Reset légendaire » : retiré, plus aucun mode ne l'utilisait.)
"""
import time

import numpy as np

from .config import *      # noqa: F401,F403
from .logger import log, notify
from .ui import print, ui_set      # noqa: A004
from .winio import check_stop, game_window, grab_window, hold, key_press
from . import legend_cfg as cfg      # noqa: F401  (legend.cfg est utilisé par session.py)



def _wait(seconds: float) -> None:
    """Pause découpée en petits morceaux pour que Stop / Pause restent réactifs."""
    end = time.perf_counter() + max(0.0, seconds)
    while True:
        check_stop()
        left = end - time.perf_counter()
        if left <= 0:
            return
        time.sleep(min(0.05, left))


def _screen() -> np.ndarray:
    """Image réduite de TOUTE la fenêtre du jeu (gris) : sert à savoir si un appui a eu un effet."""
    return np.array(grab_window().convert("L").resize((96, 54))).astype(np.int16)


def _back() -> None:
    """Appuie sur Retour (x maintenue LEGEND_BACK_HOLD s) et VÉRIFIE que l'écran a réagi ; sinon (appui mangé) il réessaie
    LEGEND_BACK_RETRIES fois. Une fois l'écran réagi, on attend qu'il soit stable avant de continuer."""
    for _attempt in range(LEGEND_BACK_RETRIES + 1):
        check_stop()
        before = _screen()
        if LEGEND_BACK_HOLD > 0:
            hold(LEGEND_BACK_KEY, LEGEND_BACK_HOLD)
        else:
            key_press(LEGEND_BACK_KEY)
        t0 = time.perf_counter()
        changed, cur = False, before
        while time.perf_counter() - t0 < LEGEND_BACK_CHANGE_WAIT:
            check_stop()
            time.sleep(0.03)
            cur = _screen()
            if float(np.abs(cur - before).mean()) >= IV_CHANGE_THRESH:
                changed = True
                break
        if changed:
            prev, stable, t1 = cur, 0, time.perf_counter()
            while stable < 2 and time.perf_counter() - t1 < IV_MAX_WAIT:
                check_stop()
                time.sleep(0.03)
                cur = _screen()
                stable = stable + 1 if float(np.abs(cur - prev).mean()) <= IV_STABLE_THRESH else 0
                prev = cur
            return
        log("Retour sans effet visible : j'appuie à nouveau")
    # toujours rien après les essais : on continue (certains Retour n'ont réellement aucun effet visible)


def _tap(key: str, pause: float) -> None:
    check_stop()
    if key == LEGEND_BACK_KEY:
        _back()
    else:
        key_press(key)
    _wait(pause)


def _force_foreground(hwnd: int) -> bool:
    """Essaie de mettre `hwnd` au premier plan (Windows refuse souvent à un programme d'arrière-plan : on insiste avec plusieurs
    astuces) et renvoie True SEULEMENT si la fenêtre a bien le focus."""
    import ctypes
    import win32api
    import win32con
    import win32gui
    import win32process
    u32 = ctypes.windll.user32
    for _try in range(4):
        if win32gui.GetForegroundWindow() == hwnd:
            return True
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            if _try >= 1:                                          # astuce : une pression sur Alt débloque SetForegroundWindow
                win32api.keybd_event(0x12, 0, 0, 0)
                win32api.keybd_event(0x12, 0, win32con.KEYEVENTF_KEYUP, 0)
            fg = win32gui.GetForegroundWindow()
            tid_fg = win32process.GetWindowThreadProcessId(fg)[0] if fg else 0
            tid_me = win32api.GetCurrentThreadId()
            attached = bool(tid_fg) and tid_fg != tid_me and u32.AttachThreadInput(tid_me, tid_fg, True)
            try:
                win32gui.BringWindowToTop(hwnd)
                win32gui.SetForegroundWindow(hwnd)
            finally:
                if attached:
                    u32.AttachThreadInput(tid_me, tid_fg, False)
        except Exception as e:
            log(f"Mise au premier plan (essai {_try + 1}) : {e!r}")
        end = time.perf_counter() + 0.25                           # on sort dès que le jeu a le focus (sondage toutes les 20 ms)
        while time.perf_counter() < end and win32gui.GetForegroundWindow() != hwnd:
            time.sleep(0.02)
    return win32gui.GetForegroundWindow() == hwnd


def _focus_game():
    """Met la fenêtre du jeu au premier plan pour une vraie combinaison de touches (Ctrl+R).
    Renvoie (fenêtre qui avait le focus avant, le jeu a-t-il VRAIMENT le focus maintenant).
    NEVER_TAKE_FOCUS : ne fait rien et répond « pas de focus » (aucune saisie réelle ne part alors)."""
    if globals().get("NEVER_TAKE_FOCUS", True):
        return 0, False
    try:
        import win32gui
        hwnd = game_window()._hWnd
        prev = win32gui.GetForegroundWindow()
        if prev == hwnd:
            return 0, True
        ok = _force_foreground(hwnd)
        time.sleep(RESET_FOCUS_SETTLE)
        return prev, ok
    except Exception as e:
        log(f"Mise au premier plan du jeu impossible : {e!r}")
        return 0, False


def _restore_focus(prev) -> None:
    """Rend le focus à la fenêtre d'avant (ne fait rien si le jeu l'avait déjà ou si elle a disparu)."""
    if not prev or not RESET_RESTORE_FOCUS:
        return
    try:
        import win32gui
        if win32gui.IsWindow(prev):
            win32gui.SetForegroundWindow(prev)
    except Exception as e:
        log(f"Focus non rendu à la fenêtre précédente : {e!r}")


def _combo_attached(parts) -> bool:
    """Ctrl+R SANS focus : on s'attache à la file d'entrée du thread du jeu, on y met l'état « Ctrl enfoncé »,
    puis on poste la touche finale à la fenêtre. Renvoie False si ça n'a pas pu être fait (on se rabat alors sur "real")."""
    try:
        import ctypes
        import win32api
        import win32process
        from . import winio
        mods = {"ctrl": (0x11, 0xA2), "control": (0x11, 0xA2), "shift": (0x10, 0xA0), "alt": (0x12, 0xA4)}
        winio._VK.update({"ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12})
        *mod_keys, last = parts
        if last in mods or any(m not in mods for m in mod_keys):
            return False
        hwnd = game_window()._hWnd
        tid_game, _pid = win32process.GetWindowThreadProcessId(hwnd)
        tid_me = win32api.GetCurrentThreadId()
        u32 = ctypes.windll.user32
        if not u32.AttachThreadInput(tid_me, tid_game, True):
            return False
        try:
            state = (ctypes.c_ubyte * 256)()
            u32.GetKeyboardState(ctypes.byref(state))
            saved = bytes(state)
            for m in mod_keys:
                for vk in mods[m]:
                    state[vk] = 0x80
            u32.SetKeyboardState(ctypes.byref(state))
            for m in mod_keys:
                winio.key_down(m)                      # WM_KEYDOWN de Ctrl, pour les jeux qui suivent les messages
            time.sleep(0.05)
            winio.key_down(last)
            time.sleep(0.1)
            winio.key_up(last)
            for m in reversed(mod_keys):
                winio.key_up(m)
            time.sleep(0.05)
            ctypes.memmove(ctypes.byref(state), saved, 256)
            u32.SetKeyboardState(ctypes.byref(state))
        finally:
            u32.AttachThreadInput(tid_me, tid_game, False)
        return True
    except Exception as e:
        log(f"Combo sans focus impossible : {e!r}")
        return False


def press_combo(combo: str) -> None:
    """Appuie SIMULTANÉMENT sur une combinaison (ex. « ctrl+r »). Voir RESET_INPUT dans config.py : "real", "attach" ou "post"."""
    check_stop()
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    if not parts:
        raise SystemExit("RESET_KEY est vide dans config.py.")
    no_focus = globals().get("NEVER_TAKE_FOCUS", True)
    if RESET_INPUT == "attach" or no_focus:               # NEVER_TAKE_FOCUS : Ctrl+R toujours sans focus (attach, sinon messages)
        if _combo_attached(parts):
            return
        log("Mode « attach » indisponible : repli sur " + ("« post » (sans focus)" if no_focus else "« real »"))
    if RESET_INPUT == "post" or no_focus:
        from . import winio
        winio._VK.update({"ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12})     # noms absents de winio
        try:
            for k in parts:
                winio.key_down(k)
                time.sleep(0.05)
            time.sleep(0.12)
        finally:
            for k in reversed(parts):
                try:
                    winio.key_up(k)
                except Exception:
                    pass
        return
    import keyboard
    prev, ok = _focus_game()
    if not ok:                                   # JAMAIS de vraies touches si le jeu n'a pas le focus : elles partiraient dans une autre fenêtre
        _restore_focus(prev)
        log("Le jeu n'a pas pu passer au premier plan : Ctrl+R NON envoyé en saisie réelle")
        if _combo_attached(parts):
            return
        raise SystemExit("Ctrl+R non envoyé : Windows refuse de mettre le jeu au premier plan (je n'envoie rien pour ne pas "
                         "taper dans une autre fenêtre). Clique une fois sur le jeu puis relance, ou essaie RESET_INPUT = \"attach\".")
    try:
        keyboard.press("+".join(parts))
        time.sleep(RESET_PRESS_HOLD)
        keyboard.release("+".join(parts))
    finally:
        _restore_focus(prev)


def _found(attempt: int, why: str) -> None:
    msg = f"{why} (tentative {attempt}). Je m'arrête : les menus restent ouverts."
    print("\n=== " + msg + " ===")
    log("Chasse : " + msg)
    ui_set(state="done", title=why, action=msg)
    notify("jackpot")


