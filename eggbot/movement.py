"""Déplacements : retour au point de départ, rejoindre le monsieur, prendre l'oeuf."""
import math
import os
import threading
import time

import cv2
import numpy as np

from .config import *      # noqa: F401,F403
from .logger import log, notify
from .routes import replay_route
from .ui import print, ui_set      # noqa: A004
from . import layout as _layout
from .vision import (_dlg_dark_area, arrow_visible, see, wait_dialog_ready, dialog_box_open, pc_message_visible, received_message_visible, egg_dialog_count, egg_dialog_enabled, egg_dialog_where, egg_waiting, load_targets, locate_man, man_quick_error, save_debug,    # noqa: F401
                     aside_enabled, _man_roi, man_scores_gray, LAST_LOC)
from .winio import check_stop, go_home, grab_window, hold, key_press, tap
import keyboard
import pydirectinput

# Retour de fin de lot SANS le mur : on cherche le monsieur (réglages dans config.py ; valeurs par défaut si absents)
END_FIND_MAN = globals().get("END_FIND_MAN", True)                       # True = chercher le monsieur au lieu d'aller au mur
END_FIND_MAN_TRIPS = globals().get("END_FIND_MAN_TRIPS", 2)              # aller-retours faits pour le retrouver s'il est hors cadre
END_FIND_MAN_MIN = globals().get("END_FIND_MAN_MIN", EGG_RIDE_STATE_MIN)    # score minimal pour dire « je le vois » en roulant (même seuil que la surveillance de l'oeuf : 0.50)
END_FIND_MAN_HITS = globals().get("END_FIND_MAN_HITS", 2)                # captures d'affilée nécessaires
# Le monsieur est toujours sur la MÊME colonne de l'écran (la ligne d'allers-retours est verticale) : une détection à plus de
# MAN_MAX_DX_PX de cette colonne est une fausse détection (décor, PNJ, panneau...), surtout la nuit. On l'ignore.
MAN_MAX_DX_PX = globals().get("MAN_MAX_DX_PX", 300)
# Dans goto() : monsieur hors écran -> AVANT d'aller au mur, on refait quelques allers-retours en surveillant le monsieur (comme pour l'oeuf)
GOTO_FIND_TRIPS = globals().get("GOTO_FIND_TRIPS", END_FIND_MAN_TRIPS)
END_FIND_MAN_WALL_FALLBACK = globals().get("END_FIND_MAN_WALL_FALLBACK", True)   # introuvable après les aller-retours : ancien chemin par le mur

_SPEED_MEMO = None

# Retour au départ : le monsieur est vu depuis la place « devant lui » (calibration egg), à ~650 px de sa colonne habituelle. Ce n'est PAS une
# fausse détection : on accepte donc, pour ce trajet seulement, une détection dans le couloir horizontal entre ses deux places à l'écran.
RETURN_CORRIDOR_MARGIN_X = globals().get("RETURN_CORRIDOR_MARGIN_X", 150)   # (px) marge à gauche / à droite du couloir
RETURN_CORRIDOR_MARGIN_Y = globals().get("RETURN_CORRIDOR_MARGIN_Y", 200)   # (px) écart vertical toléré par rapport aux deux places
RETURN_CORRIDOR_CONF = globals().get("RETURN_CORRIDOR_CONF", 0.56)          # seuil de reconnaissance du monsieur DANS ce couloir (MAN_CONF = 0.62 ailleurs)
# Monsieur repéré en roulant puis plus reconnu une fois arrêté : pas « aveugles » plus grands et pause plus courte (avant : 6 petits pas, ~4 s)
# None = valeurs d'origine (BLIND_STEP_SECONDS, BLIND_SETTLE_SECONDS). Essais du 02/12 : des pas plus grands rendent la distance parcourue
# irrégulière (vélo) -> une fois 614 px trop loin, une fois monsieur introuvable (12 s perdues). Les petits pas d'origine sont plus fiables.
EGG_BLIND_FIRST_STEP = globals().get("EGG_BLIND_FIRST_STEP", None)        # (s) 1er pas aveugle (puis x BLIND_RAMP à chaque pas)
EGG_BLIND_SETTLE = globals().get("EGG_BLIND_SETTLE", None)                # (s) pause après chaque pas aveugle dans ce cas


class Lost(SystemExit):
    """Le bot ne retrouve plus son chemin (monsieur introuvable, point de départ inatteignable, bloqué).
    Sous-classe de SystemExit : hors Breed express, rien ne change (arrêt). Le Breed express l'attrape et fait un reset de secours."""


def realign_to_start() -> None:
    """Se replace exactement au point de départ (calibration 'ride') AVANT de regarder le monsieur."""
    if not load_targets().get("ride"):
        return
    quick = man_quick_error()
    hint = None
    if quick is not None:
        score, err, hint = quick
        if score >= EGG_STATE_MIN and err <= RIDE_TOLERANCE_PX * 1.5:
            return
        if hint is None and score < MAN_CONF:
            print(f"Monsieur hors cadre (score {score:.2f}) : je remonte d'un demi-aller...")
            hold(KEYS["up"], RIDE_DRIFT_UP_SECONDS)
            time.sleep(0.2)
            quick = man_quick_error()
            if quick is not None:
                score, err, hint = quick
                if score >= EGG_STATE_MIN and err <= RIDE_TOLERANCE_PX * 1.5:
                    return
        sens = {"down": ", je descends", "up": ", je monte"}.get(hint, "")
        print(f"Je me replace au point de départ (monsieur à {err:.0f} px de sa place, score {score:.2f}{sens})...")
    else:
        print("Je me replace au point de départ avant de regarder le monsieur...")
    return_to_start_or_stop(fast=True, hint=hint)
    time.sleep(0.1)


def _hatch_frame():
    """Capture réduite 4x en gris, sans le coin haut-droit (mini-carte, horloge) qui change tout seul."""
    a = np.asarray(grab_window().convert("L"))
    h, w = a.shape
    small = cv2.resize(a, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
    small[: int(small.shape[0] * 0.25), int(small.shape[1] * 0.75):] = 0
    return small


NICK_BOX_REGION = (0.835, 0.585, 0.97, 0.77)     # cadre « Yes / No » de la question de surnom (collé au bord droit), fractions de l'image de référence


def _nickname_box_open() -> bool:
    """La question « Would you like to nickname the newly hatched ... ? » est-elle affichée ? On reconnaît son petit cadre sombre Yes / No à droite
    (texte blanc sur fond noir). Cette question n'a PAS de flèche ▼ et son curseur clignote : avant, seule la grande boîte du bas était cherchée, dans une
    bande fixe, et sur certaines fenêtres elle n'était pas vue -> le bot croyait l'éclosion finie et laissait la question ouverte (blocage)."""
    try:
        g = np.asarray(grab_window().convert("L"))
        x0, y0, x1, y1 = _layout.box(g.shape, NICK_BOX_REGION, "right")
        reg = g[y0:y1, x0:x1]
        if reg.size == 0:
            return False
        return float(np.mean(reg < 60)) >= 0.85 and float(np.mean(reg > 200)) >= float(globals().get("NICK_TEXT_FRAC", 0.02))
    except SystemExit:
        raise
    except Exception:
        return False


def _hatch_dialog_open() -> bool:
    """Une boîte de dialogue est-elle affichée en bas de l'écran ? Flèche ▼ de fin de page reconnue, ou grand rectangle sombre portant BEAUCOUP de
    texte blanc (la seule zone sombre ne suffit pas : de nuit, forêts et herbes sont sombres)."""
    try:
        if arrow_visible():
            return True
    except SystemExit:
        raise
    except Exception:
        pass
    g = np.asarray(grab_window().convert("L"))
    h, w = g.shape
    reg = _dlg_dark_area(g)
    if float(np.mean(reg < 60)) >= 0.80 and float(np.mean(reg > 200)) >= float(globals().get("HATCH_TEXT_FRAC", 0.045)):
        return True
    # repli : bande plus haute (0.80-0.97) si la boîte n'est pas à la hauteur habituelle ; et cadre Yes / No de la question de surnom
    x0, _y0, x1, _y1 = _layout.box(g.shape, (0.15, 0.0, 0.85, 1.0), "center")
    wide = g[int(h * 0.80):int(h * 0.97), x0:x1]
    if wide.size and float(np.mean(wide < 60)) >= 0.75 and float(np.mean(wide > 200)) >= 0.03:
        return True
    return _nickname_box_open()


def _press_and_settle(key: str, pause: float) -> None:
    """Appuie sur une touche puis attend avec l'attente intelligente : l'écran doit d'abord CHANGER (la touche a été prise en compte),
    puis se STABILISER (animation / texte finis). Si rien ne change, on attend simplement la pause prévue ; si l'écran bouge encore, au plus
    pause x SMART_WAIT_CEIL_FACTOR. Les seuils sont ceux de SMART_WAIT_* (config.py), donc identiques au PC et à la sortie du Centre."""
    first = float(globals().get("SMART_WAIT_FIRST", 0.08))
    poll = float(globals().get("SMART_WAIT_POLL", 0.03))
    pad = float(globals().get("SMART_WAIT_PAD", 0.05))
    change_px = int(globals().get("SMART_WAIT_CHANGE_PX", 40))
    stable_px = int(globals().get("SMART_WAIT_STABLE_PX", 12))
    stable_n = int(globals().get("SMART_WAIT_STABLE_N", 2))
    ceil = pause * float(globals().get("SMART_WAIT_CEIL_FACTOR", 2.0))
    base = _hatch_frame()                                        # image AVANT l'appui : sert à savoir si l'écran a réagi
    key_press(key)
    t0 = time.time()
    time.sleep(first)
    prev, changed, stable = base, False, 0
    while True:
        check_stop()
        elapsed = time.time() - t0
        cur = _hatch_frame()
        if prev.shape == cur.shape:
            if not changed and int(np.count_nonzero(cv2.absdiff(base, cur) > 25)) >= change_px:
                changed = True
            if changed:
                stable = stable + 1 if int(np.count_nonzero(cv2.absdiff(prev, cur) > 25)) <= stable_px else 0
                if stable >= stable_n:
                    time.sleep(pad)
                    return
        prev = cur
        if (not changed and elapsed >= pause) or elapsed >= ceil:
            return
        time.sleep(poll)


def _hatch_dialog_seen() -> bool:
    """Le texte « Oh ! » ou une boîte de dialogue est-il à l'écran ? (une seule lecture)"""
    try:
        return bool(see(HATCH_TEMPLATE) or _hatch_dialog_open())
    except SystemExit:
        raise
    except Exception:
        return False


def _hatch_wait_dialog(max_s: float) -> bool:
    """Attend (au plus max_s) qu'un dialogue APPARAISSE (2 lectures d'affilée). Sert à patienter pendant le jingle, entre « Oh ! » et la
    question « Voulez-vous le renommer ? », où l'écran est un instant SANS boîte de dialogue."""
    end, hits = time.time() + max_s, 0
    while time.time() < end:
        check_stop()
        hits = hits + 1 if _hatch_dialog_seen() else 0
        if hits >= 2:
            return True
        time.sleep(0.1)
    return False


def _hatch_quiet_for(window: float) -> bool:
    """True si AUCUN dialogue n'apparaît pendant `window` secondes d'affilée (2 lectures positives d'affilée = dialogue réapparu)."""
    end, hits = time.time() + window, 0
    while time.time() < end:
        check_stop()
        hits = hits + 1 if _hatch_dialog_seen() else 0
        if hits >= 2:
            return False
        time.sleep(0.1)
    return True


def finish_hatch() -> None:
    """Après l'éclosion : appuie sur Retour (X) au moins HATCH_BACK_PRESSES fois (« Oh ! ... » puis « Voulez-vous le renommer ? » -> Non), sans JAMAIS
    appuyer trop vite. Avant CHAQUE appui : la page de dialogue doit être terminée (flèche ▼ ou image immobile) et un écart minimal depuis
    l'appui précédent doit être écoulé. Après chaque appui : attente visuelle identique aux autres dialogues.
    Anti-blocage sur la question : (1) « plus de boîte » juste après le 1er appui n'est PAS la fin (c'est le jingle, la question arrive
    ensuite) : on attend qu'elle apparaisse (HATCH_QUESTION_WAIT) ; (2) on ne sort qu'après HATCH_VERIFY_SECONDS sans AUCUN dialogue ;
    (3) s'il en reste un, on rappuie (au plus HATCH_EXTRA_PRESSES_MAX fois), le tout limité à HATCH_FINISH_MAX secondes."""
    min_presses = int(HATCH_BACK_PRESSES)
    extra_max = int(globals().get("HATCH_EXTRA_PRESSES_MAX", 4))
    gap_first = float(globals().get("HATCH_FIRST_GAP", 1.0))          # (s) minimum entre le 1er et le 2e appui (la question arrive après le jingle)
    gap_next = float(globals().get("HATCH_PRESS_MIN_GAP", 0.5))       # (s) minimum entre deux autres appuis
    ready_max = float(globals().get("HATCH_READY_MAX", 3.0))          # (s) attente maximale que la page soit finie avant d'appuyer
    ready_still = float(globals().get("HATCH_READY_STILL", 0.3))      # (s) d'immobilité qui valent « page finie » quand il n'y a pas de flèche ▼
    verify = float(globals().get("HATCH_VERIFY_SECONDS", 0.8))        # (s) sans aucun dialogue avant de conclure que c'est fini
    question_wait = float(globals().get("HATCH_QUESTION_WAIT", 3.0))  # (s) d'attente de la question « renommer ? » après le 1er appui
    max_total = float(globals().get("HATCH_FINISH_MAX", 25.0))        # (s) garde-fou : on ne reste jamais plus longtemps dans cette fonction
    t_start = time.time()
    presses, last = 0, 0.0
    while True:
        check_stop()
        if time.time() - t_start > max_total:
            print("  (éclosion : trop long pour valider les dialogues, je continue quand même)")
            log("Éclosion : HATCH_FINISH_MAX dépassé, je continue")
            save_debug("eclosion_trop_longue")
            break
        if presses >= min_presses:
            if presses >= min_presses + extra_max:
                print("  (éclosion : dialogue toujours ouvert après tous les appuis autorisés)")
                log("Éclosion : dialogue encore ouvert après HATCH_EXTRA_PRESSES_MAX appuis")
                save_debug("eclosion_bloquee")
                break
            if _hatch_quiet_for(verify):                             # plus aucun dialogue pendant `verify` s : vraiment fini
                break
            print("  (le dialogue d'éclosion est encore ouvert : j'appuie encore sur Retour)")
            log("Éclosion : dialogue encore ouvert, appui supplémentaire sur Retour")
        elif presses >= 1 and not _hatch_dialog_seen():
            # Entre « Oh ! » et la question : jingle, aucune boîte à l'écran. Ce n'est PAS la fin : on attend que la question arrive.
            if not _hatch_wait_dialog(question_wait):
                print("  (la question « renommer ? » n'est jamais apparue : je continue)")
                log("Éclosion : question de renommage non apparue après le 1er appui")
                save_debug("eclosion_sans_question")
                if _nickname_box_open():
                    continue
                break
        if presses >= 1 and _nickname_box_open():              # question de surnom : curseur clignotant, pas de flèche -> on n'attend pas « l'image immobile »
            time.sleep(0.15)
            state = "ready"
        else:
            state = wait_dialog_ready(ready_max, new_page=False, still_s=ready_still)
        if state == "closed" and presses >= 1:                        # lecture « fermé » : on repart au début de la boucle (revérification longue)
            continue
        gap = gap_first if presses == 1 else gap_next
        wait = gap - (time.time() - last)
        if last and wait > 0:
            time.sleep(wait)
        pause = HATCH_BACK_DELAY + (HATCH_QUESTION_DELAY if presses == 0 else 0)
        if bool(globals().get("HATCH_SMART", True)):
            _press_and_settle(KEYS["b"], pause)
        else:
            key_press(KEYS["b"])
            time.sleep(pause)
        last = time.time()
        presses += 1
    time.sleep(HATCH_END_DELAY)


def return_to_start_or_stop(fast: bool = False, hint: str = None, tol: int = None) -> None:
    """Revient au point de départ des allers-retours (avec recherche du monsieur si besoin)."""
    for attempt in range(1, 4):
        if goto("ride", lost_limit=1 if fast else 3, blind_dir=hint if attempt == 1 else None, tol_override=tol):
            return
        print(f"Échec pour revenir au point de départ (tentative {attempt}/3).")
    notify("alert")
    raise Lost("Impossible de revenir au point de départ : je m'arrête plutôt que de rouler au mauvais endroit.")


def _ride_columns() -> list:
    t = load_targets()
    return [t[n]["x"] for n in ("ride", "ride_aside") if n in t]


def _man_plausible(pos) -> bool:
    """Le monsieur détecté est-il sur sa colonne habituelle ? (sinon : fausse détection)"""
    cols = _ride_columns()
    return pos is not None and (not cols or min(abs(pos[0] - c) for c in cols) <= MAN_MAX_DX_PX)


def _man_watcher(stop_evt: threading.Event, found: threading.Event, roi) -> None:
    """Thread : pendant un aller-retour de recherche, capture l'écran en boucle (comme pour l'oeuf) et signale dès que le monsieur est
    vu (END_FIND_MAN_HITS captures d'affilée, score >= END_FIND_MAN_MIN, et sur sa colonne habituelle)."""
    hits = 0
    cols = _ride_columns()
    try:
        while not stop_evt.is_set():
            full = np.array(grab_window().convert("L"))
            gray = full[roi[1]:roi[1] + roi[3], roi[0]:roi[0] + roi[2]]
            s_normal, s_aside = man_scores_gray(gray, scale=EGG_RIDE_SCALE)
            state, sc = ("normal", s_normal) if s_normal >= s_aside else ("aside", s_aside)
            ok = sc >= END_FIND_MAN_MIN
            if ok and cols:
                loc = LAST_LOC.get(state)
                if loc is not None:
                    ok = min(abs(roi[0] + loc[0] - c) for c in cols) <= MAN_MAX_DX_PX
            hits = hits + 1 if ok else 0
            if hits >= END_FIND_MAN_HITS:
                found.set()
                return
    except BaseException:
        return


def _man_search_trip() -> bool:
    """Un aller-retour (haut puis bas) en surveillant le monsieur : on lâche la touche dès qu'on le voit. True = vu."""
    roi = _man_roi(full_height=True, margin=EGG_RIDE_ROI_MARGIN)
    stop_evt, found = threading.Event(), threading.Event()
    watcher = None
    if roi is not None:
        watcher = threading.Thread(target=_man_watcher, args=(stop_evt, found, roi), daemon=True)
        watcher.start()
    try:
        hold(KEYS["up"], RIDE_SECONDS, abort=found)
        if not found.is_set():
            time.sleep(RIDE_PAUSE_SECONDS)
            hold(KEYS["down"], RIDE_SECONDS, abort=found)
    finally:
        stop_evt.set()
        if watcher is not None:
            watcher.join(timeout=2.0)
    time.sleep(RIDE_SETTLE_SECONDS)                   # le vélo glisse encore un peu : on le laisse s'arrêter
    return found.is_set()


HATCH_ON_WAY = 0            # éclosions validées PENDANT un déplacement (goto) : session.py les récupère avec pop_hatch_on_way()


def pop_hatch_on_way() -> int:
    """Retourne le nombre d'éclosions faites en marchant vers le monsieur (ou au retour) depuis le dernier appel, et remet à zéro."""
    global HATCH_ON_WAY
    n, HATCH_ON_WAY = HATCH_ON_WAY, 0
    return n


def _hatch_on_the_way() -> bool:
    """Un oeuf éclot pendant qu'on marche : le texte « Oh ! » est à l'écran (2 détections d'affilée). On valide alors tous les dialogues
    d'éclosion avec finish_hatch() puis on rend la main à goto(), qui reprend là où il en était."""
    global HATCH_ON_WAY
    try:
        if not see(HATCH_TEMPLATE):
            return False
        time.sleep(0.15)
        if not see(HATCH_TEMPLATE):
            return False
    except SystemExit:
        raise
    except Exception:
        return False
    print("Un oeuf éclot en chemin : je valide l'éclosion avant de continuer.")
    log("Éclosion pendant un déplacement (goto) : dialogues validés")
    finish_hatch()
    HATCH_ON_WAY += 1
    time.sleep(0.3)
    return True


def _aside_box(track, expect, expect_r):
    """Bornes (x0, y0, x1, y1) du CENTRE du monsieur pour locate_man_aside pendant goto().
      - après un déplacement : autour de la position attendue (rayon expect_r) ;
      - avant le 1er déplacement : la zone surveillée en roulant (colonne du monsieur +- EGG_RIDE_ROI_MARGIN, toute la hauteur), là où il vient d'être vu ;
      - sans déplacement mais position connue (après une éclosion...) : large fenêtre autour de la dernière position.
    None = pas de restriction."""
    big = 10 ** 5
    if expect is not None:
        r = max(200.0, expect_r)
        return (expect[0] - r, expect[1] - r, expect[0] + r, expect[1] + r)
    if track is not None:
        return (track[0] - 450.0, track[1] - 450.0, track[0] + 450.0, track[1] + 450.0)
    cols = _ride_columns()
    if not cols:
        return None
    mg = float(globals().get("EGG_RIDE_ROI_MARGIN", 120))
    return (min(cols) - mg, -big, max(cols) + mg, big)


def goto(name: str, max_steps: int = 150, search: bool = True, blind_dir: str = None, lost_limit: int = 3,
         locate=None, conf: float = None, tol_override: int = None, axis_first: str = None,
         corridor=None, blind_first: float = None, blind_settle: float = None) -> bool:
    """corridor : (x0, x1, y0, y1) zone où une détection loin de la colonne du monsieur est quand même acceptée (retour depuis sa place
    « devant lui ») ; blind_first / blind_settle : 1er pas aveugle et pause après chaque pas (sinon BLIND_STEP_SECONDS / BLIND_SETTLE_SECONDS)."""
    locate = locate or locate_man
    conf = conf or MAN_CONF
    target = load_targets().get(name)
    aside = load_targets().get("ride_aside") if name == "ride" else None
    if target is None:
        print(f"Pas de calibration '{name}'. Lance : python egg_bot.py --calibrate {name}")
        return False

    tol = tol_override or (RIDE_TOLERANCE_PX if name == "ride" else TOLERANCE_PX)
    loose = int(tol * 1.5) if name == "ride" else 200
    lost, homed, searched, stuck = 0, False, 0, 0
    tripped = False                       # les allers-retours de recherche ont déjà été faits (une seule fois par appel)
    global _SPEED_MEMO
    speed, prev = float(_SPEED_MEMO or MOVE_SPEED_PX), None
    last_err = None
    step, last_dir, flips = STEP_SECONDS, None, 0
    # Détection « de côté » (après avoir vu l'oeuf en roulant) : on ne cherche le monsieur que là où il peut être, sinon le toit / l'enseigne de la
    # pension (visible quand on est arrêté au-dessus de lui) bat le vrai monsieur et le bot oscille entre les deux positions.
    aside_loc = getattr(locate, "__name__", "") == "locate_man_aside"
    track, expect, expect_r = None, None, 0.0       # dernière position acceptée ; position attendue après le dernier mouvement ; rayon de tolérance
    for _ in range(max_steps):
        check_stop()
        if aside_loc and lost == 0:
            pos, score = locate(with_score=True, box=_aside_box(track, expect, expect_r))
        else:                                                   # monsieur perdu : on retombe sur la recherche sur tout l'écran (ancien comportement)
            pos, score = locate(with_score=True)
        if score < conf:
            # Retour depuis le monsieur : juste après la discussion il est reconnu à ~0.61 (seuil 0.62) -> un pas aveugle inutile. Dans le
            # couloir du retour seulement, un seuil un peu plus souple suffit (le couloir écarte déjà les fausses détections).
            near = (corridor is not None and pos is not None and score >= float(RETURN_CORRIDOR_CONF)
                    and corridor[0] <= pos[0] <= corridor[1] and corridor[2] <= pos[1] <= corridor[3])
            if not near:
                pos = None
        # Éclosion : le texte « Oh ! » s'affiche PAR-DESSUS le décor, donc le monsieur est encore reconnu normalement (pos n'est pas None).
        # On doit donc tester l'éclosion à CHAQUE tour, pas seulement quand le monsieur est perdu (sinon le bot continue d'appuyer sur les
        # flèches pendant le dialogue, ne bouge plus, puis abandonne en « bloqué »).
        if _hatch_on_the_way():
            lost, searched, stuck, prev, last_err = 0, 0, 0, None, None
            continue
        if pos is not None and name == "ride":
            far = min(abs(pos[0] - t["x"]) for t in (target, aside) if t)
            in_corr = corridor is not None and corridor[0] <= pos[0] <= corridor[1] and corridor[2] <= pos[1] <= corridor[3]
            if far > MAN_MAX_DX_PX and not in_corr:
                print(f"  (détection ignorée : à {far:.0f} px de la colonne du monsieur, c'est une fausse détection)")
                pos = None
        if pos is None:
            lost += 1
            print(f"  monsieur non reconnu (score {score:.2f}, seuil {conf:.2f})")
            if lost == 2 and prev is not None and last_err is not None:
                reach = speed * prev[2] * 1.3 + 150
                if last_err <= max(250.0, reach):
                    time.sleep(0.8)
                    _, score2 = locate(with_score=True)
                    if score2 < conf:
                        print("Monsieur masqué juste après mon déplacement : j'estime être arrivé devant lui.")
                        return True
            if lost < lost_limit:
                time.sleep(0.2)
                continue
            if blind_dir:
                if searched >= SEARCH_MAX_STEPS:
                    print("Monsieur introuvable.")
                    return False
                searched += 1
                print(f"Monsieur non visible : j'avance vers {blind_dir} ({searched}/{SEARCH_MAX_STEPS})...")
                blind_secs = min(BLIND_MAX_SECONDS, (blind_first or BLIND_STEP_SECONDS) * (BLIND_RAMP ** (searched - 1)))
                hold(KEYS[blind_dir], blind_secs)
                time.sleep(BLIND_SETTLE_SECONDS if blind_settle is None else blind_settle)
                lost = 2
                continue
            if not search:
                print("Monsieur non visible : pas d'ajustement fin.")
                return False
            if not tripped and name == "ride" and int(GOTO_FIND_TRIPS) > 0:
                tripped = True
                trips = int(GOTO_FIND_TRIPS)
                found_again = False
                for n in range(trips):
                    check_stop()
                    print(f"Monsieur hors écran : aller-retour pour le retrouver ({n + 1}/{trips})...")
                    ui_set(title=f"Recherche du monsieur ({n + 1}/{trips})")
                    seen = _man_search_trip()                     # surveillance continue, on lâche la touche dès qu'il est vu
                    pos2, score2 = locate(with_score=True)
                    conf2 = min(conf, EGG_RIDE_FIND_CONF) if seen else conf
                    if score2 >= conf2 and _man_plausible(pos2):
                        print(f"  Monsieur retrouvé (score {score2:.2f}).")
                        conf = conf2                              # seuil plus souple pour la suite, comme après l'avoir vu en roulant
                        found_again = True
                        break
                if found_again:
                    lost = 0
                    continue
                print("Monsieur introuvable après les allers-retours.")
            if not homed:
                print("Monsieur hors écran : je me replace contre le mur.")
                save_debug("perdu")
                go_home()
                homed, lost = True, 0
                continue
            if searched >= SEARCH_MAX_STEPS:
                print("Monsieur introuvable même en le cherchant.")
                return False
            searched += 1
            print(f"Je cherche le monsieur ({searched}/{SEARCH_MAX_STEPS})...")
            hold(KEYS[SEARCH_DIRECTION], SEARCH_STEP_SECONDS)
            time.sleep(0.15)
            lost = 2
            continue
        lost = 0
        track = pos

        if prev is not None:
            ppos, paxis, psec = prev
            moved = abs(pos[0] - ppos[0]) if paxis == "x" else abs(pos[1] - ppos[1])
            if psec >= 0.2 and moved > 20:
                speed = 0.5 * speed + 0.5 * (moved / psec)
                _SPEED_MEMO = speed
            if psec >= 0.15 and moved <= 8:
                stuck += 1
                if stuck >= 3:
                    if _hatch_dialog_open():           # dialogue ouvert que le gabarit « Oh ! » n'a pas reconnu : on le valide au lieu d'abandonner
                        print("Dialogue ouvert pendant le déplacement : je le valide avant de continuer.")
                        log("goto : dialogue ouvert détecté pendant un blocage, finish_hatch lancé")
                        finish_hatch()
                        lost, searched, stuck, prev, last_err = 0, 0, 0, None, None
                        continue
                    print("Le personnage n'avance plus malgré mes appuis (bloqué ?).")
                    save_debug("bloque")
                    return False
            else:
                stuck = 0

        cur = target
        if aside is not None:
            d_normal = max(abs(pos[0] - target["x"]), abs(pos[1] - target["y"]))
            d_aside = max(abs(pos[0] - aside["x"]), abs(pos[1] - aside["y"]))
            if d_aside < d_normal:
                cur = aside
        dx, dy = pos[0] - cur["x"], pos[1] - cur["y"]
        last_err = max(abs(dx), abs(dy))
        if abs(dx) <= tol and abs(dy) <= tol:
            if name == "ride":
                time.sleep(RIDE_ARRIVAL_CHECK_SECONDS)
                pos2, score2 = locate(with_score=True)
                if score2 >= conf and (abs(pos2[0] - cur["x"]) > tol or abs(pos2[1] - cur["y"]) > tol):
                    print(f"  position pas stable, je continue")
                    continue
            return True

        if axis_first == "x":          # on règle d'abord la position horizontale
            use_x = abs(dx) > tol
        elif axis_first == "y":        # on règle d'abord la position verticale (le long de la ligne), puis on se décale de côté
            use_x = abs(dy) <= tol
        else:
            use_x = abs(dx) >= abs(dy)
        if use_x:
            key, err, axis = (KEYS["right"] if dx > 0 else KEYS["left"]), abs(dx), "x"
        else:
            key, err, axis = (KEYS["down"] if dy > 0 else KEYS["up"]), abs(dy), "y"

        direction = (axis, (dx > 0) if axis == "x" else (dy > 0))
        if last_dir is not None and last_dir[0] == axis and last_dir[1] != direction[1]:
            flips += 1
            step = max(MIN_STEP_SECONDS, step * 0.7)
            if flips >= 4 and err <= loose:
                print(f"Position acceptée à environ une case près (écart {err:.0f} px).")
                return True
        last_dir = direction

        if err <= 250:
            seconds = step
        else:
            seconds = max(STEP_SECONDS, min(MAX_HOLD, 0.8 * (err - 130) / speed))
        print(f"  écart ({dx:+.0f}, {dy:+.0f}) -> {key} {seconds:.2f}s (vitesse ~{speed:.0f} px/s)")
        hold(key, seconds)
        prev = (pos, axis, seconds)
        move = speed * seconds                                  # le personnage va vers la cible : le monsieur se rapproche de sa place sur l'écran
        expect = (pos[0] - (math.copysign(move, dx) if axis == "x" else 0.0), pos[1] - (math.copysign(move, dy) if axis == "y" else 0.0))
        expect_r = 0.5 * move + 200.0
        time.sleep(0.25)
    print("Trop d'essais pour atteindre la position.")
    return False


EGG_ROOM_FN = None          # fournie par session.py : places libres dans l'équipe pour des oeufs (EGGS_TARGET - oeufs déjà là)
LAST_EGGS_TAKEN = 1          # nombre d'oeufs reçus lors du dernier fetch_egg() réussi (le monsieur peut en stocker jusqu'à 3)


def _noarrow_pause(result: str) -> None:
    """Pages du dialogue du monsieur SANS flèche ▼ (« Vous avez reçu l'oeuf », « envoyé au PC »...) : rien à l'écran ne dit quand le jeu est prêt
    (animation / son en arrière-plan), donc on ajoute une pause fixe en plus avant l'appui suivant."""
    if result in ("still", "timeout"):
        try:
            received = received_message_visible()
        except SystemExit:
            raise
        except Exception:
            received = False
        if received:                                      # « ... received the Egg from the Day-Care Man. » : jingle en arrière-plan
            if EGG_RECEIVED_VERIFY:                       # plus de longue pause fixe : le prochain E sera vérifié (et refait s'il est mangé)
                global _RECEIVED_PENDING
                _RECEIVED_PENDING = True
                log("Message « oeuf reçu » : prochain E vérifié")
                time.sleep(float(EGG_RECEIVED_MIN))
            else:
                log("Message « oeuf reçu » : pause plus longue avant le prochain E")
                time.sleep(float(globals().get("EGG_RECEIVED_EXTRA", 1.2)))
        else:                                             # les autres pages sans flèche : pause courte (dialogue plus rapide)
            time.sleep(float(globals().get("EGG_TALK_NOARROW_EXTRA", 0.25)))


# Appui « vérifié » après « oeuf reçu » : DÉSACTIVÉ. Le jeu prend l'appui pendant le jingle mais ne change l'écran qu'après : le bot croyait l'appui
# mangé, rappuyait, et relançait la discussion (essais du 02/12). On garde la pause fixe EGG_RECEIVED_EXTRA, qui est fiable.
EGG_RECEIVED_VERIFY = globals().get("EGG_RECEIVED_VERIFY", False)
EGG_RECEIVED_MIN = globals().get("EGG_RECEIVED_MIN", 0.35)        # (s) pause minimale après « oeuf reçu » avant d'essayer d'appuyer
EGG_RECEIVED_CHECK = globals().get("EGG_RECEIVED_CHECK", 0.5)    # (s) temps laissé au message pour disparaître après l'appui ; sinon l'appui a été mangé
EGG_RECEIVED_TRIES = globals().get("EGG_RECEIVED_TRIES", 3)       # appuis au maximum sur ce message (sécurité)
EGG_RECEIVED_CHANGE_PX = globals().get("EGG_RECEIVED_CHANGE_PX", 12)   # pixels (zone réduite 4x) qui doivent changer pour dire « la page a changé »
LEFTOVER_DIALOG_MAX_PRESSES = globals().get("LEFTOVER_DIALOG_MAX_PRESSES", 6)   # Retour au maximum pour fermer une boîte restée ouverte
LEFTOVER_DIALOG_PAUSE = globals().get("LEFTOVER_DIALOG_PAUSE", 0.45)          # (s) pause après chaque Retour
_RECEIVED_PENDING = False


def _dlg_text_snap():
    """Zone du texte de la boîte de dialogue, réduite (même zone que vision.wait_dialog_ready)."""
    g = np.asarray(grab_window().convert("L"))
    h, w = g.shape
    x0 = int(0.04 * _layout.ref_width(h))
    x1 = max(x0 + 8, min(w, int(0.80 * _layout.ref_width(h))))
    return cv2.resize(g[int(h * 0.84):int(h * 0.94), x0:x1], None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)


def _dlg_changed(before, after) -> bool:
    return before is None or after is None or before.shape != after.shape or \
        int(np.count_nonzero(cv2.absdiff(before, after) > 25)) > int(EGG_RECEIVED_CHANGE_PX)


def _press_past_received() -> None:
    """Le message « oeuf reçu » est affiché (pas de flèche ▼, jingle derrière : un E trop tôt est ignoré par le jeu). On appuie, puis on vérifie
    que la BOÎTE a changé (nouvelle page qui s'écrit, ou boîte fermée). Attention : avec 2 ou 3 oeufs, les pages « oeuf reçu » se suivent avec le
    MÊME texte : on ne peut donc pas attendre que le message disparaisse (c'est ce qui relançait la discussion). Si rien n'a bougé, l'appui a été
    mangé : on rappuie (au plus EGG_RECEIVED_TRIES fois)."""
    for k in range(int(EGG_RECEIVED_TRIES)):
        check_stop()
        try:
            before = _dlg_text_snap()
        except SystemExit:
            raise
        except Exception:
            before = None
        tap(KEYS["a"], delay=0.05)
        if before is None:
            return
        t_end = time.time() + float(EGG_RECEIVED_CHECK)
        while time.time() < t_end:
            check_stop()
            try:
                changed = _dlg_changed(before, _dlg_text_snap())
            except SystemExit:
                raise
            except Exception:
                changed = True
            if changed:
                if k:
                    log(f"Message « oeuf reçu » : {k} appui(s) mangé(s) pendant le jingle, rattrapé(s)")
                return
            time.sleep(0.03)
    log("Message « oeuf reçu » : la boîte ne change pas après plusieurs appuis, je continue")


def close_leftover_dialog(reason: str = "") -> int:
    """Une boîte de dialogue est restée ouverte (discussion relancée, page ratée...) : on la ferme avec Retour, qui fait défiler / ferme le
    dialogue SANS jamais relancer une discussion (contrairement à E). On n'appuie QUE si la boîte est à l'écran (Retour sur la carte retirerait
    le sprint). Retourne le nombre d'appuis faits."""
    n = 0
    for _ in range(int(LEFTOVER_DIALOG_MAX_PRESSES)):
        check_stop()
        try:
            still_open = dialog_box_open()
        except SystemExit:
            raise
        except Exception:
            still_open = False
        if not still_open:
            break
        tap(KEYS["b"], delay=0.05)
        n += 1
        time.sleep(float(LEFTOVER_DIALOG_PAUSE))
    if n:
        print(f"  Boîte de dialogue restée ouverte{(' (' + reason + ')') if reason else ''} : fermée avec Retour ({n} appui{'s' if n > 1 else ''}).")
        log(f"Dialogue resté ouvert ({reason}) : {n} appui(s) sur Retour")
    return n


def _talk_press() -> None:
    """Un appui sur E pendant le dialogue du monsieur, puis attente que la page suivante ait fini de s'écrire (flèche ▼), sinon l'appui d'après est mangé."""
    global _RECEIVED_PENDING
    min_d = float(globals().get("EGG_TALK_MIN_DELAY", 0.25))
    if _RECEIVED_PENDING:
        _RECEIVED_PENDING = False
        _press_past_received()
    else:
        tap(KEYS["a"], delay=0.05)
    if globals().get("EGG_TALK_WAIT_TEXT", True):
        r = wait_dialog_ready(float(globals().get("EGG_TALK_MAX_DELAY", 1.2)), min_s=min_d,
                              still_s=float(globals().get("EGG_TALK_NOARROW_PAUSE", 0.6)))
        _noarrow_pause(r)
    else:
        time.sleep(max(0.0, EGG_TALK_DELAY - 0.05))


def _talk_to_man() -> int:
    """Parle au monsieur et retourne le nombre d'oeufs reçus (1, 2 ou 3).
    Le 1er appui sur E ouvre le dialogue ; on le lit (1 oeuf = texte anglais, 2 / 3 = « J'ai 2 / 3 Oeufs pour toi »), puis on
    termine avec le bon nombre d'appuis (EGG_TALK_PRESSES_BY_COUNT : 1 -> 8, 2 -> 6, 3 -> 7 au total).
    Dialogue non reconnu (gabarits absents, texte illisible) : schéma classique (EGG_TALK_PRESSES), compté comme 1 oeuf."""
    global _RECEIVED_PENDING
    _RECEIVED_PENDING = False
    table = globals().get("EGG_TALK_PRESSES_BY_COUNT", {1: EGG_TALK_PRESSES})
    tap(KEYS["a"], delay=float(globals().get("EGG_DIALOG_FIRST_DELAY", 0.05)))     # 1er E : ouvre le dialogue ; on lit tout de suite
    n = egg_dialog_count()
    if n is None:
        why = f"gabarits du dialogue absents : {egg_dialog_where()}" if not egg_dialog_enabled() else "dialogue non reconnu"
        print(f"  ({why} : schéma classique, je compte 1 oeuf)")
        log(f"Dialogue du monsieur illisible : {EGG_TALK_PRESSES} appuis, 1 oeuf supposé")
        n, total = 1, EGG_TALK_PRESSES
    else:
        total = int(table.get(n, EGG_TALK_PRESSES))
        print(f"  Le monsieur donne {n} oeuf{'s' if n > 1 else ''} : {total} appuis sur E au total.")
        log(f"Dialogue du monsieur : {n} oeuf(s), {total} appuis")
    if globals().get("EGG_TALK_WAIT_TEXT", True):
        _noarrow_pause(wait_dialog_ready(float(globals().get("EGG_TALK_MAX_DELAY", 1.2)), new_page=False))        # 1re page finie ?
    for _ in range(max(0, total - 1)):
        _talk_press()
    if _RECEIVED_PENDING:                  # le dernier appui a amené « oeuf reçu » : même pause qu'avant (jingle), puis on continue comme avant
        _RECEIVED_PENDING = False
        time.sleep(max(0.0, float(globals().get("EGG_RECEIVED_EXTRA", 1.2)) - float(EGG_RECEIVED_MIN)))
    # Équipe pleine : chaque oeuf en trop part au PC et ajoute un message (« L'Oeuf a été envoyé au PC. ») à valider avec E.
    # On n'appuie QUE si ce message est bien à l'écran, et au plus une fois par oeuf en trop : un E de trop relancerait la discussion.
    room = EGG_ROOM_FN() if EGG_ROOM_FN else None
    overflow = None if room is None else max(0, n - room)          # oeufs en trop attendus (None = inconnu)
    strict = not overflow                                          # aucun oeuf en trop attendu : seul le message exact autorise un appui
    cap = overflow if overflow else 1
    wait = float(globals().get("EGG_PC_MSG_WAIT", 1.2)) if not strict else 0.4
    extra = 0
    for _ in range(cap):
        t_end, open_since, seen = time.time() + wait, None, False
        while time.time() < t_end:
            check_stop()
            if pc_message_visible():
                seen = True
                break
            if not strict:                                         # message pas reconnu mais la boîte reste là (autre langue ?)
                open_since = (open_since or time.time()) if dialog_box_open() else None
                if open_since and time.time() - open_since >= 0.5:
                    seen = True
                    break
            time.sleep(0.05)
        if not seen:
            break
        extra += 1
        # Message du monsieur sans flèche ▼ : rien à l'écran ne dit quand il est « prêt » (animation / son en arrière-plan) -> pauses fixes plus longues.
        time.sleep(float(globals().get("EGG_PC_MSG_PAUSE_BEFORE", 1.0)))
        print(f"  Message « oeuf envoyé au PC » : j'appuie sur E ({extra})")
        tap(KEYS["a"], delay=0.05)
        time.sleep(float(globals().get("EGG_PC_MSG_PAUSE_AFTER", 0.8)))
    got = max(0, n - extra)
    if room is not None:
        got = min(got, room)
    if got != n:
        print(f"  Équipe pleine : {got} oeuf(s) gardé(s) sur {n} (le reste est parti au PC).")
        log(f"Dialogue du monsieur : {n} oeuf(s) proposé(s), {got} gardé(s), {extra} appui(s) supplémentaire(s)")
    return got


def _return_corridor():
    """Couloir horizontal entre la place du monsieur vue du point de départ (ride / ride_aside) et sa place vue « devant lui » (egg)."""
    t = load_targets()
    pts = [t[n] for n in ("ride", "ride_aside", "egg") if n in t]
    if "egg" not in t or len(pts) < 2:
        return None
    mx, my = float(RETURN_CORRIDOR_MARGIN_X), float(RETURN_CORRIDOR_MARGIN_Y)
    return (min(p["x"] for p in pts) - mx, max(p["x"] for p in pts) + mx, min(p["y"] for p in pts) - my, max(p["y"] for p in pts) + my)


def fetch_egg(axis_first: str = None, blind_dir: str = None, conf: float = None, lost_limit: int = 3, locate=None,
              blind_first: float = None, blind_settle: float = None) -> bool:
    """Va devant le monsieur, prend l'oeuf, puis revient au point de départ du vélo."""
    global LAST_EGGS_TAKEN
    LAST_EGGS_TAKEN = 1
    if not os.path.exists(TARGETS_FILE):
        if os.path.exists(ROUTE_FILE):
            go_home()
            replay_route()
        return True

    print("Je rejoins le monsieur...")
    if not goto("egg", axis_first=axis_first, blind_dir=blind_dir, conf=conf, lost_limit=lost_limit, locate=locate,
                blind_first=blind_first, blind_settle=blind_settle):
        return False
    if _hatch_on_the_way():            # un oeuf a éclos pile au dernier pas : dialogue validé, on revérifie la position avant de parler
        if not goto("egg", axis_first=axis_first, blind_dir=blind_dir, conf=conf, lost_limit=lost_limit, locate=locate):
            return False
    face = load_targets()["egg"].get("face")
    if face:
        key_press(KEYS[face])
        time.sleep(EGG_TURN_SECONDS)
    print("Discussion avec le monsieur...")
    LAST_EGGS_TAKEN = _talk_to_man()
    time.sleep(EGG_AFTER_TALK_SECONDS)
    close_leftover_dialog("après la discussion avec le monsieur")
    print("Retour au départ du vélo...")
    if RETURN_MODE == "route":
        if not os.path.exists(RETURN_ROUTE_FILE):
            raise SystemExit("Aucun trajet de retour enregistré. Lance : python egg_bot.py --record-return")
        replay_route(RETURN_ROUTE_FILE)
        if RETURN_FINE_TUNE and load_targets().get("ride"):
            time.sleep(0.5)
            goto("ride", max_steps=40, search=False)
    elif RETURN_MODE == "vision":
        goto("ride", blind_dir=RETURN_BLIND_DIRECTION, axis_first=RETURN_AXIS_FIRST, corridor=_return_corridor())
    else:
        go_home()
        if RIDE_START_OFFSET_SECONDS > 0:
            hold(KEYS[SEARCH_DIRECTION], RIDE_START_OFFSET_SECONDS)
            time.sleep(0.3)
    return True


def fetch_egg_or_stop() -> int:
    for attempt in range(1, 4):
        if fetch_egg():
            return LAST_EGGS_TAKEN
        print(f"Échec pour rejoindre le monsieur (tentative {attempt}/3).")
    notify("alert")
    raise Lost("Impossible d'aller chercher un oeuf : je m'arrête plutôt que de rouler pour rien.")

