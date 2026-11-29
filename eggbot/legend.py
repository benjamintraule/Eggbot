"""Mode « Reset légendaire ».

Boucle : séquence de touches devant le légendaire (LEGEND_SEQUENCE) -> ouverture du résumé (LEGEND_OPEN_SEQUENCE) ->
contrôle du SHINY sur la 1re page -> Droite -> contrôle des IV sur la page Stats.
  * shiny trouvé, ou IV voulus trouvés  -> le bot s'arrête SANS fermer les menus (tu reprends la main sur le Pokémon) ;
  * sinon -> Retour x4 (LEGEND_CLOSE_SEQUENCE), RESET_KEY (Ctrl+R, touches simultanées), « y », pause, et on recommence.
En cas de doute (page IV non reconnue, image du shiny absente) le bot ne reset JAMAIS : il s'arrête.

Image utilisée dans ./templates : iv_shiny.png (forme de l'étoile shiny en blanc sur noir).
Test de la détection : python egg_bot.py --legend-shiny-now   (page résumé affichée).
"""
import os
import time

import cv2
import numpy as np

from .config import *      # noqa: F401,F403
from .logger import log, notify
from .ui import print, ui_set      # noqa: A004
from .vision import save_debug
from .winio import check_stop, game_window, grab_window, hold, key_press
from . import ivcheck, layout, legend_cfg as cfg, shiny as shiny_mod

_STAT_NAMES = cfg.STAT_NAMES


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


def question_score(rgb) -> float:
    """Confiance (0-1) que le texte « Give a nickname to the ... » est affiché dans la boîte de dialogue en bas à gauche.
    On cherche le TEXTE (et non les boutons Oui / Non, qui apparaissent aussi pour d'autres questions)."""
    tpl = ivcheck._template(LEGEND_QUESTION_TEMPLATE)
    if tpl is None:
        raise SystemExit(f"Image manquante : {os.path.join(TEMPLATES_DIR, LEGEND_QUESTION_TEMPLATE)} "
                         "(fournie avec le mode), ou mets LEGEND_QUESTION_WAIT = 0.")
    gray = cv2.cvtColor(ivcheck._crop(rgb, LEGEND_QUESTION_REGION, "left"), cv2.COLOR_RGB2GRAY)      # texte de la boîte de dialogue : collé à GAUCHE
    s0 = rgb.shape[0] / 1343.0                    # l'image de référence a été prise sur une fenêtre de 1343 px de haut
    score, _scale = ivcheck._scores(gray, tpl, [round(s0 * k, 3) for k in (0.94, 1.0, 1.06)])
    return max(0.0, score)


def question_visible() -> bool:
    return question_score(ivcheck._grab()) >= LEGEND_QUESTION_CONF


def _play_sequence(scale: float) -> None:
    """Joue LEGEND_SEQUENCE en surveillant la question de surnom « Give a nickname to the caught ... ? » :
      - si elle est déjà affichée avant un E, on N'APPUIE PLUS sur E (E = « Oui » = écran de renommage) et on saute aux Retour ;
      - avant le 1er Retour, on attend qu'elle soit affichée (LEGEND_QUESTION_WAIT s max), pour que le Retour réponde « Non »."""
    skip_e, waited = False, False
    for key, pause in LEGEND_SEQUENCE:
        check_stop()
        if key == KEYS["a"]:
            if skip_e:
                continue
            if LEGEND_QUESTION_WAIT > 0 and question_visible():
                skip_e = True
                log("Question de surnom déjà affichée : je n'appuie plus sur E")
                continue
        elif key == LEGEND_BACK_KEY and not waited:
            waited = True
            if LEGEND_QUESTION_WAIT > 0:
                end = time.perf_counter() + LEGEND_QUESTION_WAIT
                while not question_visible():
                    if time.perf_counter() > end:
                        log("Question de surnom non vue : je continue quand même")
                        break
                    _wait(0.1)
        _tap(key, pause * scale)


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
    Renvoie (fenêtre qui avait le focus avant, le jeu a-t-il VRAIMENT le focus maintenant)."""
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
    if RESET_INPUT == "attach":
        if _combo_attached(parts):
            return
        log("Mode « attach » indisponible : repli sur « real »")
    if RESET_INPUT == "post":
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


def _shiny_template():
    tpl = ivcheck._template(LEGEND_SHINY_TEMPLATE)
    if tpl is None:
        raise SystemExit(f"Image manquante : {os.path.join(TEMPLATES_DIR, LEGEND_SHINY_TEMPLATE)} "
                         "(forme de l'étoile shiny, blanc sur noir), ou décoche « S'arrêter sur un shiny » dans l'onglet LÉGENDAIRE.")
    return tpl


def _star_masks(rgb) -> list:
    """Masques binaires (255 = pixel de la couleur de l'étoile) de la zone : rouge, jaune/orangé, et « toute couleur vive ».
    L'image iv_shiny.png est la FORME de l'étoile en blanc sur noir (comme iv_parfait.png) : on la compare à ces masques."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h, s_, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = ((s_ >= 110) & (v >= 120) & ((h <= 10) | (h >= 165))).astype(np.uint8) * 255
    anyc = ((s_ >= 90) & (v >= 110)).astype(np.uint8) * 255
    return [red, ivcheck._yellow_mask(rgb), anyc]


def read_shiny(rgb) -> tuple:
    """(est_shiny, score) : cherche la forme de l'étoile (iv_shiny.png) dans LEGEND_SHINY_REGION de la 1re page du résumé.
    On garde le meilleur score parmi plusieurs masques de couleur : mieux vaut un arrêt à tort qu'un shiny raté."""
    tpl = _shiny_template()
    tpl = (tpl > 127).astype(np.uint8) * 255
    # la page Résumé est retrouvée sur l'image (mot « RÉSUMÉ », toute la largeur) puis ramenée à la taille de référence : l'étoile se cherche à l'échelle 1
    info = shiny_mod.read_page(rgb)
    panel = info["panel"] if info["on_page"] else shiny_mod.page_panel(rgb)
    canon = panel.canonical(rgb)
    crop = ivcheck._crop(canon, LEGEND_SHINY_REGION, panel=layout.Panel(1.0, 0.0, 0.0, True))
    best = 0.0
    for mask in _star_masks(crop):
        score, _scale, _loc = layout.find(mask, tpl, hint=1.0, conf=LEGEND_SHINY_CONF)
        best = max(best, score)
    if info.get("on_page"):                                  # lecture par la FORME de l'étoile (shiny.star_match) : insensible à la couleur de la barre du nom
        if info["star"] >= shiny_mod.SHINY_STAR_CONF:
            return True, max(best, info["star"])
    return best >= LEGEND_SHINY_CONF, best


def iv_wanted(info: dict, st: dict) -> bool:
    """True si les IV lus correspondent au critère choisi dans le menu (stats imposées, sinon nombre minimal de stats à 31)."""
    if st["stats"]:
        return all(info["stats"][_STAT_NAMES.index(n)] for n in st["stats"])
    return st["min"] > 0 and info["perfect"] >= st["min"]


def _use_iv(st: dict) -> bool:
    return st["iv"] and bool(st["stats"] or st["min"] > 0)


def _hud_iv(info, head) -> None:
    rows = [{"g": None, "s": list(info["values"]) if info else [None] * 6, "n": info["perfect"] if info else None}]
    ivcheck._push(rows, iv_head=head)


def _found(attempt: int, why: str) -> None:
    msg = f"{why} (tentative {attempt}). Je m'arrête : les menus restent ouverts."
    print("\n=== " + msg + " ===")
    log("Reset légendaire : " + msg)
    ui_set(state="done", title=why, action=msg)
    notify("jackpot")


def run() -> None:
    """Boucle principale du mode Reset légendaire. Les critères (shiny, IV) et les pauses se règlent dans l'onglet LÉGENDAIRE du menu."""
    st = cfg.snapshot()
    if st["shiny"]:
        _shiny_template()                                   # échoue tout de suite si l'image manque
    if not st["shiny"] and not _use_iv(st):
        raise SystemExit("Aucun critère d'arrêt actif (onglet LÉGENDAIRE : shiny et/ou IV) : je resetterais sans fin.")
    ui_set(state="run", title="Reset légendaire", label="Tentatives", value=0, total=LEGEND_MAX_RESETS,
           footer="", phase=None, p_total=None, mirror=False, show_count=True, steps_per_egg=1, ivs=None, iv_head=None)
    print(f"Démarrage dans {LEGEND_START_DELAY:.0f} secondes... place-toi devant le légendaire, jeu au premier plan.")
    crit = f"{'shiny' if st['shiny'] else '(shiny ignoré)'} / IV : {cfg.describe(st) if _use_iv(st) else 'ignorés'}"
    print("Arrêt sur : " + crit)
    log(f"Reset légendaire : {crit}, reset={RESET_KEY}")
    _wait(LEGEND_START_DELAY)

    for attempt in range(1, LEGEND_MAX_RESETS + 1):
        check_stop()
        st = cfg.snapshot()                                 # réglages du menu : pris en compte à chaque tentative
        if not st["shiny"] and not _use_iv(st):
            raise SystemExit("Plus aucun critère d'arrêt actif : j'arrête avant de resetter sans fin.")
        print(f"--- Tentative {attempt} ---")
        ui_set(value=attempt, action=f"Tentative {attempt} : séquence en cours...", footer=f"Tentative {attempt}")

        _play_sequence(st["scale"])                         # séquence devant le légendaire (avec surveillance de la question de surnom)
        for key in LEGEND_OPEN_SEQUENCE:                    # o, Droite, E, E : 1re page du résumé
            ivcheck._press(key)

        # --- shiny (1re page du résumé)
        shiny, score = (False, 0.0)
        if st["shiny"]:
            shiny, score = read_shiny(ivcheck._grab())
            print(f"  Shiny : {'OUI' if shiny else 'non'} (confiance {score:.2f}, seuil {LEGEND_SHINY_CONF:.2f})")
            log(f"Tentative {attempt} : shiny={shiny} ({score:.2f})")
            if shiny:
                _found(attempt, "SHINY TROUVÉ !")
                return

        # --- IV (page Stats)
        if _use_iv(st):
            ivcheck._press(IV_STATS_KEY)
            info = ivcheck._read_with_retry()
            if not info["on_page"]:
                save_debug("legend_iv_page")
                notify("alert")
                _hud_iv(None, ("lecture impossible", "error"))
                raise SystemExit("Page IV non reconnue : je ne reset pas dans le doute et je m'arrête (voir ./debug/).")
            found = " ".join(f"{_STAT_NAMES[k]}={v}" for k, v in enumerate(info["values"]))
            print(f"  IV : {info['perfect']} stat(s) à 31 [{found}]")
            log(f"Tentative {attempt} : IV {info['perfect']}x31 ({found})")
            if iv_wanted(info, st):
                _hud_iv(info, ("IV VOULUS TROUVÉS !", "gold"))
                _found(attempt, "IV VOULUS TROUVÉS !")
                return
            _hud_iv(info, (f"aucun · {info['perfect']}×31", "none"))

        # --- rien d'intéressant : on referme, on reset, on recommence
        ui_set(action="Pas ce qu'il faut : Retour x4 puis reset...")
        for key in LEGEND_CLOSE_SEQUENCE:
            _tap(key, LEGEND_CLOSE_DELAY * st["scale"])
        press_combo(RESET_KEY)
        _wait(RESET_CONFIRM_DELAY * st["scale"])
        _tap(RESET_CONFIRM_KEY, st["reset_wait"])

    ui_set(state="done", title="Limite de tentatives atteinte")
    print(f"{LEGEND_MAX_RESETS} tentatives sans résultat : j'arrête.")
    notify("done")


def legend_shiny_now() -> None:
    """--legend-shiny-now : teste la détection du shiny sur la 1re page du résumé actuellement affichée."""
    print("Analyse dans 3 secondes : affiche la 1re page du résumé du Pokémon (avec l'icône shiny si possible).")
    time.sleep(3)
    rgb = ivcheck._grab()
    shiny, score = read_shiny(rgb)
    ivcheck._annotated(rgb, "shiny_now", [("shiny", shiny_mod.page_panel(rgb).frac_box(rgb.shape, LEGEND_SHINY_REGION), (0, 215, 255))])
    print(f"Shiny : {'OUI' if shiny else 'non'} (confiance {score:.2f}, seuil {LEGEND_SHINY_CONF:.2f}).")
    print("Si l'étoile n'est pas reconnue : le cadre de l'image annotée (./debug/) doit l'entourer -> ajuste LEGEND_SHINY_REGION ; "
          "sinon baisse LEGEND_SHINY_CONF.")


def legend_question_now() -> None:
    """--legend-question-now : teste la détection de la question « Give a nickname ... ? » sur l'écran actuel."""
    print("Analyse dans 3 secondes : affiche la question de surnom, puis relance sur un autre écran pour comparer.")
    time.sleep(3)
    rgb = ivcheck._grab()
    r = question_score(rgb)
    ivcheck._annotated(rgb, "question_now", [("texte", layout.frac_box(rgb.shape, LEGEND_QUESTION_REGION, "left"), (255, 0, 255))])
    print(f"Question de surnom : {'OUI' if r >= LEGEND_QUESTION_CONF else 'non'} (confiance {r:.2f}, seuil {LEGEND_QUESTION_CONF:.2f})")
