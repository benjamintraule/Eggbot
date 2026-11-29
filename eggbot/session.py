"""Boucle principale : allers-retours, éclosions, modes Breed total / Éclore / Prendre les oeufs."""
import math
import os
import threading
import time

import cv2
import keyboard
import numpy as np

from . import layout
from .config import *      # noqa: F401,F403
from .logger import bump, log, notify
from .movement import (fetch_egg, fetch_egg_or_stop, finish_hatch, go_back_to_start, realign_to_start,
                       return_to_start_or_stop)
from .ui import print, ui_eggs, ui_party, ui_set      # noqa: A004
from .vision import (_man_roi, aside_enabled, egg_waiting, load_targets, man_scores_gray, man_state_scores, see,
                     see_shot)
from .vision import LAST_LOC, locate_man_aside, man_quick_error
from . import hudshiny, ivcheck, legend, party, targets
from . import movement as _movement
from .winio import _stop_flag, _waiting, check_stop, grab_window, hold

# Détection d'un blocage (arbre, mur) pendant une montée : l'écran ne défile plus alors que la flèche est tenue (réglages dans config.py).
STUCK_DETECT = globals().get("STUCK_DETECT", True)
STUCK_GRACE = globals().get("STUCK_GRACE", 0.3)                # (s) après le début du maintien : le vélo démarre, on ne juge pas encore
STUCK_STILL_SECONDS = globals().get("STUCK_STILL_SECONDS", 0.2)  # (s) d'écran figé d'affilée pour conclure « bloqué »
STUCK_MOVE_FRAC = globals().get("STUCK_MOVE_FRAC", 0.02)       # part de l'écran (réduit) qui doit changer entre deux captures pour dire « ça défile »
STUCK_DOWN_FULL = globals().get("STUCK_DOWN_FULL", True)        # True = après un blocage, la descente dure tout l'aller (RIDE_SECONDS)
STUCK_DOWN_TRIM = globals().get("STUCK_DOWN_TRIM", 0.1)        # (s) retirés à la descente (le vélo glisse un peu après le relâchement)
STUCK_DOWN_MIN = globals().get("STUCK_DOWN_MIN", 0.2)          # (s) descente minimale après un blocage
# Mesure du défilement par corrélation de phase : insensible aux animations (herbe qui bouge, PNJ, bulles) qui faisaient croire que « ça défile ».
STUCK_SHIFT_PX = globals().get("STUCK_SHIFT_PX", 1.5)          # défilement (px de l'image réduite 4x) en dessous duquel l'écran est « figé »
STUCK_RESP_MIN = globals().get("STUCK_RESP_MIN", 0.5)          # confiance minimale de cette mesure (sinon : ancien critère, % de pixels changés)

eggs_in_party = 0           # nombre d'oeufs dans l'équipe (compté par le bot)
_fixed_mons = None          # Pokémon non-oeufs « fixes » lus à l'écran (None = on utilise PARTY_OTHER_MONS du réglage)
hatched_in_party = 0        # Pokémon éclos qui occupent encore une place dans l'équipe (remis à 0 quand tu les ranges)


def _got() -> int:
    """Nombre d'oeufs reçus à la dernière visite chez le monsieur (1, 2 ou 3 : lu dans son dialogue par movement.fetch_egg)."""
    return max(1, int(_movement.LAST_EGGS_TAKEN))


def _bump_eggs(n: int) -> None:
    for _ in range(n):
        bump("eggs_taken")
_leg_t0 = 0.0                # instant (perf_counter) où la jambe en cours a commencé
_ride_leg = ""               # jambe de l'aller-retour en cours : "up", "down" (retour vers le point de départ) ou "extra"
_egg_leg = ""                # jambe de l'aller-retour pendant laquelle l'oeuf a été vu
_egg_finish = False          # True = on a laissé finir le retour (arrêt au point de départ) au lieu de freiner
_egg_seen_pos = None          # (x, y) du monsieur au moment où il a été vu avec un oeuf en roulant (pour savoir de quel côté aller)
_unarmed_trips = 0          # allers-retours faits depuis le dernier oeuf pris sans avoir revu le monsieur « normal »
_need_normal = False        # après un oeuf pris : tant que le monsieur n'a pas été revu « à sa place normale » (sprite rafraîchi), on ne déclenche pas
_trips_before_check = 0     # allers-retours qu'il reste à faire avant de re-regarder le monsieur (après un oeuf pris)
_cur_batch = 0              # numéro du lot en cours (0 = hors Breed total)
_express_active = False     # True pendant le Breed express / shiny express : jamais de pause « range tes Pokémon » (le reset s'en charge)
_lot_hatched = 0            # éclosions faites dans le lot en cours
# Barre « Breed total » du HUD : une série = récupérer EGGS_TARGET oeufs puis les faire éclore (5 + 5 = 10 étapes de 10 %).
GLOBAL_BAR_PER_CYCLE = True  # False = la barre couvre tout le lot (récupérations + éclosions de EGGS_PER_BATCH oeufs)
_cycle_size = 1             # oeufs de la série en cours
_cycle_base = 0             # éclosions déjà faites quand la série a commencé
_cycle_taken = 0            # oeufs récupérés dans la série en cours (ceux déjà dans l'équipe au départ comptent)
_cycle_no = 1               # numéro de la série dans le lot
_hatch_seen = threading.Event()
_egg_seen = threading.Event()       # le monsieur est passé « de côté » (il a un oeuf) pendant un aller-retour
_ride_abort = threading.Event()     # interrompt l'aller-retour en cours (éclosion OU oeuf repéré)
_stuck_event = threading.Event()    # le personnage est bloqué (arbre, mur) pendant une montée : le maintien est interrompu
_stuck_info = {}                    # {"t_move": durée (s) de déplacement réel avant le blocage}


class _StuckDetector:
    """« La flèche est tenue mais l'écran ne défile plus » (arbre, mur).
    1) Mesure principale : on estime le DÉFILEMENT de la scène entre deux captures (corrélation de phase) sur la zone de jeu, sans les HUD ni le
       personnage. Quand le vélo roule, la scène glisse de plusieurs dizaines de px ; bloqué, le défilement est nul même si l'herbe, les PNJ et les
       bulles s'animent (c'est ce qui trompait l'ancien critère près des arbres, dans les hautes herbes).
    2) Si la mesure est peu fiable (chemin sans relief) : ancien critère, part de l'écran réduit qui change entre deux captures."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.prev, self.prev_roi, self.still_since, self.fired = None, None, None, False
        self._win = {}

    @staticmethod
    def _roi(small):
        h, w = small.shape
        roi = small[int(h * 0.12):int(h * 0.88), int(max(0, layout.x_of(w, h, 0.14))):int(min(w, layout.x_of(w, h, 0.82)))].astype(np.float32)
        rh, rw = roi.shape
        roi[int(rh * 0.30):int(rh * 0.70), int(rw * 0.38):int(rw * 0.62)] = float(roi.mean())      # le personnage ne bouge pas à l'écran
        return roi

    def _is_still(self, prev, small, prev_roi, roi) -> bool:
        """True = l'écran ne défile pas."""
        if prev_roi is not None and prev_roi.shape == roi.shape:
            try:
                win = self._win.get(roi.shape)
                if win is None:
                    win = self._win[roi.shape] = cv2.createHanningWindow((roi.shape[1], roi.shape[0]), cv2.CV_32F)
                (dx, dy), resp = cv2.phaseCorrelate(prev_roi, roi, win)
                if resp >= STUCK_RESP_MIN:
                    return abs(dy) < STUCK_SHIFT_PX and abs(dx) < STUCK_SHIFT_PX
            except cv2.error:
                pass
        return np.count_nonzero(cv2.absdiff(prev, small) > 25) / small.size < STUCK_MOVE_FRAC

    def update(self, gray, now: float, leg_t0: float):
        """Retourne la durée (s) de déplacement réel depuis le début du maintien si le personnage est bloqué, sinon None."""
        small = cv2.resize(gray, (max(1, gray.shape[1] // 4), max(1, gray.shape[0] // 4)), interpolation=cv2.INTER_AREA)
        roi = self._roi(small)
        prev, self.prev = self.prev, small
        prev_roi, self.prev_roi = self.prev_roi, roi
        if prev is None or prev.shape != small.shape or self.fired:
            return None
        if not self._is_still(prev, small, prev_roi, roi):
            self.still_since = None
            return None
        if self.still_since is None:
            self.still_since = now
        if now - leg_t0 >= STUCK_GRACE and now - self.still_since >= STUCK_STILL_SECONDS:
            self.fired = True
            return max(0.0, self.still_since - leg_t0)
        return None


def _resolve_stuck():
    """Après un maintien de la flèche Haut : si un blocage a été détecté (et que ce n'est pas une éclosion / un oeuf qui a interrompu),
    annule l'interruption du trajet et retourne la durée de déplacement réel (s). None = pas de blocage à gérer."""
    if not _stuck_event.is_set():
        return None
    _stuck_event.clear()

    def _real_event() -> bool:
        return _hatch_seen.is_set() or (_egg_seen.is_set() and not _egg_finish)
    if _real_event():
        return None
    _ride_abort.clear()
    if _real_event():                    # course rare : l'événement est tombé pendant le nettoyage
        _ride_abort.set()
        return None
    return float(_stuck_info.get("t_move", 0.0))


def _footer() -> str:
    slots = f"  ·  {_slots_used()}/{_party_size()} places" if globals().get("PARTY_COUNT_HATCHED", True) else ""
    if _cur_batch:
        return f"Lot {_cur_batch}  ·  Équipe : {eggs_in_party} oeuf(s){slots}"
    return f"Équipe : {eggs_in_party} oeuf(s){slots}"



def _new_cycle(force: bool = False) -> None:
    """Démarre une nouvelle série pour la barre globale (remise à zéro). force=True : début du lot."""
    global _cycle_size, _cycle_base, _cycle_taken, _cycle_no
    per_cycle = GLOBAL_BAR_PER_CYCLE and aside_enabled()
    if not (per_cycle or force):
        return                                   # barre sur tout le lot : pas de remise à zéro entre deux séries
    _cycle_no = 1 if force else _cycle_no + 1
    remaining = max(1, EGGS_PER_BATCH - _lot_hatched)
    _cycle_size = max(1, min(EGGS_TARGET, remaining, _party_room())) if per_cycle else EGGS_PER_BATCH
    _cycle_base = _lot_hatched if per_cycle else 0
    _cycle_taken = min(eggs_in_party, _cycle_size)


def _absorb_hatches(collecting: bool = True) -> int:
    """Éclosions validées en marchant vers le monsieur (movement.goto) : elles n'ont pas été comptées par la boucle principale.
    On met à jour le compteur d'oeufs, le lot et les statistiques. Retourne leur nombre."""
    global eggs_in_party, _lot_hatched, hatched_in_party
    n = _movement.pop_hatch_on_way()
    for _ in range(n):
        bump("hatched")
        eggs_in_party = max(0, eggs_in_party - 1)
        hatched_in_party += 1
        if _cur_batch:
            _lot_hatched += 1
        log(f"Éclosion en chemin (oeufs dans l'équipe : {eggs_in_party})")
    if n:
        print(f"{n} éclosion{'s' if n > 1 else ''} en chemin -> oeufs dans l'équipe : {eggs_in_party}")
        if _cur_batch:
            _ui_global(footer=_footer())
        else:
            ui_set(footer=_footer())
        _eggs_ui(collecting)
    return n


def _fixed() -> int:
    """Pokémon qui restent en permanence dans l'équipe : le réglage PARTY_OTHER_MONS, sauf si l'écran en montre moins."""
    base = int(globals().get("PARTY_OTHER_MONS", 1))
    return base if _fixed_mons is None else min(base, _fixed_mons)


def _party_room() -> int:
    """Places encore libres pour des oeufs : équipe - Pokémon fixes (Corps Ardent) - Pokémon éclos pas encore rangés."""
    if not globals().get("PARTY_COUNT_HATCHED", True):
        return EGGS_TARGET
    return int(globals().get("PARTY_SIZE", 6)) - _fixed() - hatched_in_party


def _party_size() -> int:
    return int(globals().get("PARTY_SIZE", 6))


def _slots_used() -> int:
    """Places occupées dans l'équipe, oeuf ou Pokémon : Pokémon fixes (Corps Ardent) + Pokémon éclos pas encore rangés + oeufs."""
    return _fixed() + hatched_in_party + eggs_in_party


def _party_full() -> bool:
    """True = les 6 places sont prises : plus aucun oeuf à aller chercher, on enchaîne uniquement les allers-retours pour faire éclore."""
    return bool(globals().get("PARTY_COUNT_HATCHED", True)) and _slots_used() >= _party_size()


def _can_take_more() -> bool:
    """Reste-t-il une place pour un oeuf (et l'objectif EGGS_TARGET n'est-il pas atteint) ?"""
    return eggs_in_party < min(EGGS_TARGET, _party_room())


def _egg_goal() -> int:
    """Nombre d'oeufs à avoir dans l'équipe pour arrêter de chercher le monsieur : EGGS_TARGET, mais jamais plus que ce qu'il reste
    à faire éclore dans le lot (EGGS_PER_BATCH - éclosions déjà faites). Sans ça, un oeuf qui éclot pendant la récupération
    fait retomber le compteur sous EGGS_TARGET et le bot continue à prendre des oeufs en trop jusqu'à la fin du lot."""
    if not _cur_batch:
        return EGGS_TARGET
    return max(0, min(EGGS_TARGET, EGGS_PER_BATCH - _lot_hatched, _party_room()))


def _global_value() -> int:
    """Avancement de la série : oeufs récupérés + éclosions (chaque étape = 100 / (2 x oeufs de la série) %)."""
    return min(_cycle_taken, _cycle_size) + min(max(0, _lot_hatched - _cycle_base), _cycle_size)


def _global_label(batch: int) -> str:
    n_series = -(-EGGS_PER_BATCH // max(1, EGGS_TARGET))
    if GLOBAL_BAR_PER_CYCLE and aside_enabled() and n_series > 1:
        return f"Breed total · lot {batch} · série {min(_cycle_no, n_series)}/{n_series}"
    return f"Breed total · lot {batch}"


def _ui_global(**kw) -> None:
    """Barre « Breed total » : récupération des oeufs + éclosions de la série = complétion globale."""
    ui_set(value=_global_value(), total=2 * _cycle_size, **kw)


def _eggs_ui(collecting: bool) -> None:
    """Carte « Récupération des oeufs » / « Éclosions » du HUD (Breed total). Elle se remplit pendant la prise des oeufs ;
    dès que l'équipe est pleine elle repasse à zéro et compte les éclosions. Sans images du monsieur, pas de phase :
    le HUD revient à l'affichage simple."""
    _show_party()
    if not aside_enabled():
        ui_set(phase=None, p_total=None)
        return
    goal = _egg_goal()
    ui_eggs(collecting and eggs_in_party < goal, min(eggs_in_party, goal), goal)


# ---- Oeufs de l'équipe LUS À L'ÉCRAN (cadre « équipe » en haut à gauche, voir party.py) ----
_last_read = None            # dernier nombre d'oeufs lu à l'écran (None = illisible)


def _screen_count_on() -> bool:
    return bool(globals().get("EGG_COUNT_SCREEN", True)) and bool(RUNTIME.get("egg_screen", True))


def _show_party() -> None:
    """Rangée « ÉQUIPE » du HUD : le chiffre lu à l'écran tant qu'il est d'accord avec le compteur du bot, sinon le compteur."""
    ui_party(_last_read if _last_read == eggs_in_party else None, eggs_in_party, EGGS_TARGET)


def _sync_eggs(reason: str = "", collecting=None):
    """Lit le nombre d'oeufs dans le cadre de l'équipe (3 lectures qui doivent s'accorder) et CORRIGE le compteur du bot s'il se trompe.
    Retourne le nombre lu, ou None si l'écran n'est pas lisible (menu, fondu...) : dans ce cas on ne touche à rien.
    collecting=True : on est en phase de récupération (la barre globale suit alors la correction)."""
    global eggs_in_party, _cycle_taken, _last_read, hatched_in_party, _fixed_mons
    if not _screen_count_on():
        _last_read = None
        _show_party()
        return None
    try:
        state = party.stable_state()
        real = state[0] if state else None
        others = state[1] if state else None
    except SystemExit:
        raise
    except Exception as e:
        log(f"Lecture des oeufs à l'écran impossible : {e!r}")
        real = others = None
    _last_read = real
    if real is not None and others is not None:
        # Pokémon non-oeufs lus à l'écran : c'est la VRAIE place prise dans l'équipe (avant, le bot supposait PARTY_OTHER_MONS + éclos comptés)
        base = int(globals().get("PARTY_OTHER_MONS", 1))
        _fixed_mons = others
        new_h = max(0, others - min(base, others))
        if new_h != hatched_in_party or others != base:
            log(f"Équipe lue à l'écran : {others} Pokémon + {real} oeuf(s) -> places pour oeufs : {max(0, _party_size() - others)}")
        hatched_in_party = new_h
    if real is None:
        _show_party()
        return None
    if real != eggs_in_party:
        old = eggs_in_party
        print(f"[oeufs] je comptais {old}, l'écran en montre {real}" + (f" ({reason})" if reason else "") + " : je corrige.")
        log(f"Oeufs : compteur {old} -> {real} d'après l'écran ({reason})")
        if collecting:
            _cycle_taken = max(0, min(_cycle_size, _cycle_taken + (real - old)))
        eggs_in_party = real
        ui_party(real, real, EGGS_TARGET, f"corrigé : {old} → {real}")
    else:
        _show_party()
    return real


def _resync_after_trip(collecting: bool) -> bool:
    """Fin d'un aller-retour sans événement : une lecture rapide ; si elle contredit le compteur, lecture sûre + correction.
    Retourne True si le MODE doit être réévalué (plus aucun oeuf alors qu'on enchaîne les éclosions, ou équipe pleine alors qu'on en cherche)."""
    global _last_read
    if not _screen_count_on():
        return False
    try:
        quick = party.read_eggs()
    except SystemExit:
        raise
    except Exception:
        return False
    if quick is None:
        return False
    if quick == eggs_in_party:
        _last_read = quick
        _show_party()
        return False
    if _sync_eggs("fin d'aller-retour", collecting) is None:
        return False
    if _cur_batch:
        _ui_global(footer=_footer())
        _eggs_ui(collecting)
    else:
        ui_set(footer=_footer())
    return (not collecting and eggs_in_party <= 0) or (collecting and eggs_in_party >= _egg_goal())


def _hatch_watcher(stop_evt: threading.Event) -> None:
    """Thread : surveille le texte "Oh !" en continu pendant les allers-retours.
    Il faut HATCH_CONFIRM_HITS détections d'affilée pour déclencher (évite un faux positif isolé)."""
    hits = 0
    try:
        while not stop_evt.is_set():
            if see(HATCH_TEMPLATE):
                hits += 1
                if hits >= HATCH_CONFIRM_HITS:
                    _hatch_seen.set()
                    _ride_abort.set()
                    return
            else:
                hits = 0
            time.sleep(0.02)
    except BaseException:
        return


def _egg_watcher(stop_evt: threading.Event, roi) -> None:
    """Thread : pendant les allers-retours, surveille le monsieur sur TOUTE la hauteur du jeu. S'il passe « de côté » (oeuf à donner)
    EGG_RIDE_HITS fois d'affilée, il interrompt l'aller-retour : le bot revient alors au point de départ pour prendre l'oeuf."""
    global _need_normal
    hits = 0
    try:
        while not stop_evt.is_set():
            if _need_normal:
                # Juste après un oeuf pris, le sprite reste « de côté » un moment : on attend de le voir revenir à sa place
                # normale (le jeu l'a rafraîchi). À partir de là, un « de côté » est un VRAI nouvel oeuf, même dès le 1er aller.
                s_normal, s_aside = man_state_scores(roi)
                if s_normal >= EGG_RIDE_STATE_MIN and s_normal > s_aside + EGG_STATE_MARGIN:
                    _need_normal = False
                    hits = 0
                time.sleep(0.005)
                continue
            s_normal, s_aside = man_state_scores(roi, aside_min=EGG_RIDE_STATE_MIN)
            if s_aside >= EGG_RIDE_STATE_MIN and s_aside > s_normal + EGG_STATE_MARGIN:
                hits += 1
                if hits >= EGG_RIDE_HITS:
                    _egg_seen.set()
                    _ride_abort.set()
                    return
            else:
                hits = 0
            time.sleep(0.005)
    except BaseException:
        return


def _ride_watcher(stop_evt: threading.Event, roi) -> None:
    """Thread UNIQUE (mode arrière-plan) : UNE seule capture de la fenêtre par tour, utilisée à la fois pour le texte « Oh ! »
    (éclosion) et, si roi n'est pas None, pour le monsieur sur toute la hauteur du jeu. Deux fois moins de captures qu'avec deux threads."""
    global _need_normal, _egg_seen_pos, _egg_leg, _egg_finish
    hatch_hits = egg_hits = n = 0
    tgt = load_targets().get("ride_aside") or load_targets().get("ride")
    tgt_y = tgt["y"] if tgt else None
    t0 = time.time()
    stuck = _StuckDetector() if STUCK_DETECT else None
    cur_leg = ""
    try:
        while not stop_evt.is_set():
            img = grab_window()
            n += 1
            full = np.array(img.convert("L"))                      # une seule conversion en gris par capture
            if stuck is not None:                                  # arbre / mur : l'écran ne défile plus pendant une montée
                leg = _ride_leg
                if leg != cur_leg:
                    cur_leg = leg
                    stuck.reset()
                if leg in ("up", "extra"):
                    t_move = stuck.update(full, time.perf_counter(), _leg_t0)
                    if t_move is not None:
                        _stuck_info["t_move"] = t_move
                        _stuck_event.set()
                        _ride_abort.set()
                else:
                    stuck.prev = stuck.prev_roi = None
            if roi is None or n % EGG_RIDE_HATCH_EVERY == 0:       # le texte « Oh ! » reste affiché longtemps : inutile de le chercher à chaque capture
                if see_shot(HATCH_TEMPLATE, img, gray=full):
                    hatch_hits += 1
                    if hatch_hits >= HATCH_CONFIRM_HITS:
                        _hatch_seen.set()
                        _ride_abort.set()
                        return
                else:
                    hatch_hits = 0
            if roi is None:
                continue
            gray = full[roi[1]:roi[1] + roi[3], roi[0]:roi[0] + roi[2]]
            if _need_normal:
                s_normal, s_aside = man_scores_gray(gray, scale=EGG_RIDE_SCALE)
                if s_normal >= EGG_RIDE_STATE_MIN and s_normal > s_aside + EGG_STATE_MARGIN:
                    _need_normal = False
                    egg_hits = 0
                continue
            s_normal, s_aside = man_scores_gray(gray, aside_min=EGG_RIDE_STATE_MIN, scale=EGG_RIDE_SCALE)
            aside_ok = s_aside >= EGG_RIDE_STATE_MIN and s_aside > s_normal + EGG_STATE_MARGIN
            egg_hits = egg_hits + 1 if aside_ok else 0
            if aside_ok and egg_hits >= (1 if s_aside >= EGG_RIDE_STRONG_MIN else EGG_RIDE_HITS):
                p = LAST_LOC.get("aside")
                pos = (roi[0] + p[0], roi[1] + p[1]) if p else None
                _egg_seen_pos = pos
                _egg_seen.set()
                # Le vélo glisse sur ~650 px après avoir lâché la touche : impossible de s'arrêter pile en freinant. MAIS le retour vers le
                # point de départ (jambe "down") se termine de lui-même PILE au point de départ. Si le monsieur est vu en approche
                # (encore en dessous de sa place de départ), on laisse donc finir le retour au lieu de freiner et de dépasser.
                finish_leg = (EGG_FINISH_DOWN_LEG and _ride_leg == "down" and pos is not None and tgt_y is not None
                              and pos[1] - tgt_y > EGG_STOP_TOL_PX)
                if EGG_RIDE_STATS:
                    y_txt = f"y={pos[1]:.0f} (départ y={tgt_y:.0f})" if pos is not None and tgt_y is not None else "position ?"
                    print(f"  [oeuf] monsieur vu {y_txt} en jambe '{_ride_leg}' -> "
                          + ("je finis le retour : arrêt au point de départ" if finish_leg else "arrêt immédiat"))
                _egg_leg, _egg_finish = _ride_leg, finish_leg
                if not finish_leg:
                    _ride_abort.set()
                return
    except BaseException:
        return
    finally:
        dt = max(time.time() - t0, 0.001)
        if EGG_RIDE_STATS and roi is not None and n:
            print(f"  [surveillance] {n} captures en {dt:.1f}s ({n / dt:.0f}/s)")


def ride_round_trip(watch_egg: bool = False):
    """Un aller-retour. Pendant le trajet, on surveille en continu le texte "Oh !" (éclosion) et, si watch_egg, le monsieur (oeuf).
    Retourne "hatch" (éclosion), "egg" (le monsieur a un oeuf) ou None (aller-retour terminé sans rien)."""
    global _ride_leg, _leg_t0
    _hatch_seen.clear()
    _egg_seen.clear()
    _ride_abort.clear()
    _stuck_event.clear()
    stop_evt = threading.Event()
    roi = _man_roi(full_height=True, margin=EGG_RIDE_ROI_MARGIN) if watch_egg else None
    if BACKGROUND_MODE:
        watchers = [threading.Thread(target=_ride_watcher, args=(stop_evt, roi), daemon=True)]
    else:                                   # mode « premier plan » : captures d'écran rapides, on garde les deux threads
        watchers = [threading.Thread(target=_hatch_watcher, args=(stop_evt,), daemon=True)]
        if roi is not None:
            watchers.append(threading.Thread(target=_egg_watcher, args=(stop_evt, roi), daemon=True))
    for w in watchers:
        w.start()
    try:
        _leg_t0 = time.perf_counter()
        _ride_leg = "up"
        hold(KEYS["up"], RIDE_SECONDS, abort=_ride_abort)
        down_seconds = RIDE_SECONDS
        t_move = _resolve_stuck()
        if t_move is not None:                  # bloqué par un arbre / un mur : on redescend tout de suite, du temps réellement monté
            if not STUCK_DOWN_FULL:
                down_seconds = max(STUCK_DOWN_MIN, min(RIDE_SECONDS, t_move - STUCK_DOWN_TRIM))
            print(f"  [bloqué] écran figé après {t_move:.2f} s de montée : je redescends {down_seconds:.2f} s (aller complet : {RIDE_SECONDS:.2f} s)")
            log(f"Bloqué en montée après {t_move:.2f} s : descente {down_seconds:.2f} s")
        if not _ride_abort.is_set():
            time.sleep(RIDE_PAUSE_SECONDS)
            _leg_t0 = time.perf_counter()
            _ride_leg = "down"
            hold(KEYS["down"], down_seconds, abort=_ride_abort)
        if not _ride_abort.is_set():
            time.sleep(RIDE_PAUSE_SECONDS)
            if RIDE_UP_EXTRA_SECONDS > 0 and not _egg_seen.is_set():
                _leg_t0 = time.perf_counter()
                _ride_leg = "extra"
                hold(KEYS["up"], RIDE_UP_EXTRA_SECONDS, abort=_ride_abort)
                _resolve_stuck()                # bloqué pendant la montée supplémentaire : le maintien est simplement écourté
                time.sleep(RIDE_PAUSE_SECONDS)
    finally:
        _ride_leg = ""
        stop_evt.set()
        for w in watchers:
            w.join(timeout=2.0)
    if _hatch_seen.is_set():
        return "hatch"
    if _egg_seen.is_set():
        return "egg"
    global _need_normal, _unarmed_trips
    if watch_egg and _need_normal:
        # Sécurité : si le monsieur n'a JAMAIS été revu « normal » (il a reçu un nouvel oeuf avant, donc il reste « de côté »),
        # on arme quand même après EGG_ARM_FALLBACK_TRIPS allers-retours : un « de côté » durable est alors un vrai oeuf.
        _unarmed_trips += 1
        if _unarmed_trips >= EGG_ARM_FALLBACK_TRIPS:
            _need_normal = False
            print("(Monsieur jamais revu à sa place normale : j'arme quand même la détection.)")
    return None


def _egg_taken_rearm() -> None:
    """Appelé après chaque oeuf pris : le bot continue de surveiller le monsieur dès le prochain aller, mais ne déclenche
    qu'une fois son sprite rafraîchi (EGG_ARM_ON_NORMAL), ou impose EGG_REFRESH_TRIPS allers-retours (ancien comportement)."""
    global _need_normal, _trips_before_check, _unarmed_trips
    _unarmed_trips = 0
    if EGG_ARM_ON_NORMAL:
        _need_normal = True
        _trips_before_check = 0
    else:
        _trips_before_check = EGG_REFRESH_TRIPS


def _take_egg_now() -> str:
    """Oeuf repéré en roulant : on est arrêté en pleine ligne. On laisse le vélo s'arrêter, puis on rejoint le monsieur en réglant
    d'abord la position le long de la ligne (EGG_RIDE_AXIS_FIRST) avant de se décaler de côté. Si ça échoue, on repasse par le
    point de départ (chemin éprouvé). Retourne "taken" ou "failed"."""
    time.sleep(EGG_RIDE_STOP_SETTLE)
    # De quel côté est le monsieur ? Si on ne le reconnaît plus une fois arrêté, on AVANCE vers l'endroit où on vient de le voir
    # (au lieu de repartir contre le mur du bas).
    # Direction de secours si le monsieur n'est plus reconnu. Elle ne vient PAS de la position vue avant l'arrêt (périmée : le vélo a
    # glissé ou fini son retour) mais de ce qu'on voit maintenant, sinon de la jambe en cours :
    #   - arrêt pendant l'aller (vers le haut) : on a dépassé le départ vers le nord -> il faut redescendre ;
    #   - arrêt pendant le retour : on a dépassé le départ vers le sud -> il faut remonter ;
    #   - retour terminé (arrêt au point de départ) : seule la petite dérive vers le sud est possible -> on remonte.
    hint = None
    try:
        q = man_quick_error()
        if q is not None:
            hint = q[2]
    except Exception:
        hint = None
    if hint is None:
        hint = "up" if (_egg_finish or _egg_leg == "down") else "down"
    print(f"Arrêt en jambe '{_egg_leg or '?'}'{' (retour fini au départ)' if _egg_finish else ''} : "
          f"si je ne vois plus le monsieur, je vais vers le {'haut' if hint == 'up' else 'bas'}.")
    if fetch_egg(axis_first=EGG_RIDE_AXIS_FIRST, blind_dir=hint, conf=EGG_RIDE_FIND_CONF, lost_limit=2,
                 locate=locate_man_aside if EGG_RIDE_LOCATE_ASIDE else None):
        return "taken"
    print("Je n'arrive pas à rejoindre le monsieur d'ici : je repasse par le point de départ...")
    realign_to_start()
    return "taken" if fetch_egg() else "failed"


def _confirm_and_take_egg() -> str:
    """Un oeuf a été repéré en roulant : retour au point de départ, confirmation, puis prise de l'oeuf.
    Retourne "taken", "failed" (échec en route) ou "none" (fausse alerte : le monsieur n'a pas d'oeuf)."""
    print("Le monsieur a l'air d'avoir un oeuf : je reviens au point de départ...")
    time.sleep(RIDE_SETTLE_SECONDS)
    realign_to_start()
    if not egg_waiting():
        print("Fausse alerte : pas d'oeuf.")
        return "none"
    print("Le monsieur a un oeuf : je le prends...")
    return "taken" if fetch_egg() else "failed"


def ride_until_hatch(collect: bool = True, resync: bool = True) -> None:
    """Allers-retours jusqu'à l'éclosion. Quand il manque des oeufs, le monsieur est surveillé PENDANT les allers-retours
    (toute la hauteur du jeu) : le bot ne revient au point de départ que lorsqu'il le voit avec un oeuf.
    Retourne "hatch" (un oeuf éclot) ou "resync" (le nombre d'oeufs lu à l'écran contredit le compteur du bot et change le mode :
    plus aucun oeuf à faire éclore, ou équipe déjà pleine : l'appelant doit réévaluer, il n'y a PAS eu d'éclosion)."""
    global eggs_in_party, _trips_before_check, _cycle_taken
    fails = 0
    trips = 0
    # resync=False (équipe pleine dans un lot) : on ne relit pas le cadre de l'équipe à chaque aller-retour, seulement tous les
    # HATCH_PHASE_RESYNC_EVERY allers-retours (garde-fou contre un oeuf compté en trop). 1 = à chaque tour (ancien comportement).
    every = 1 if resync else max(0, int(globals().get("HATCH_PHASE_RESYNC_EVERY", 4)))
    while not see(HATCH_TEMPLATE):
        check_stop()
        can_check = collect and aside_enabled() and eggs_in_party < _egg_goal() and fails < 2
        if can_check and _trips_before_check > 0:
            print(f"(encore {_trips_before_check} aller-retour avant de re-regarder le monsieur)")
            can_check = False
        outcome = None
        if can_check and not EGG_WATCH_WHILE_RIDING:           # ancien comportement : arrêt au point de départ à chaque tour
            time.sleep(RIDE_SETTLE_SECONDS)
            realign_to_start()
            if egg_waiting():
                print("Le monsieur a un oeuf : je le prends en passant...")
                outcome = "taken" if fetch_egg() else "failed"
            else:
                outcome = None
        else:
            res = ride_round_trip(watch_egg=can_check)
            if res == "hatch":
                break
            if res == "egg":
                if EGG_TAKE_IMMEDIATELY:
                    # Le monsieur vient d'être vu « de côté » : on est déjà arrêté, on va DIRECTEMENT le voir
                    # (pas de retour au départ ni de nouvelle observation, pendant lesquels il sortait du cadre).
                    print("Oeuf repéré en roulant : je m'arrête et je vais le prendre tout de suite...")
                    outcome = _take_egg_now()
                else:
                    outcome = _confirm_and_take_egg()
                if outcome == "none":
                    _trips_before_check = 1                    # fausse alerte : un aller-retour sans surveiller, pour ne pas boucler
                    continue
        hatched_on_way = _absorb_hatches(collect)      # un oeuf a éclos pendant la marche vers le monsieur (déjà validé)
        if outcome == "taken":
            got = _got()                 # le monsieur peut donner 1, 2 ou 3 oeufs d'un coup
            eggs_in_party += got
            _bump_eggs(got)
            fails = 0
            _egg_taken_rearm()
            print(f"{got} oeuf{'s' if got > 1 else ''} reçu{'s' if got > 1 else ''} -> oeufs dans l'équipe : {eggs_in_party}/{EGGS_TARGET}")
            _cycle_taken += got
            _ui_global(footer=_footer())
            _eggs_ui(True)             # équipe pleine -> la carte passe aux éclosions, remise à zéro
            if hatched_on_way and _cur_batch:
                return "resync"        # éclosion(s) déjà faite(s) en chemin : _run_batch réévalue le mode sans refaire finish_hatch
            continue
        if outcome == "failed":
            fails += 1
            print(f"Oeuf non pris (échec {fails}/2).")
            return_to_start_or_stop()
            _absorb_hatches(collect)
            if hatched_on_way and _cur_batch:
                return "resync"
            continue
        if not EGG_WATCH_WHILE_RIDING and can_check:           # ancien comportement : pas d'oeuf -> un aller-retour normal
            if ride_round_trip():
                break
        if _trips_before_check > 0:
            _trips_before_check -= 1
        trips += 1
        if every and trips % every == 0 and _resync_after_trip(collect):   # le compteur ne correspond pas à l'écran : fini les allers-retours dans le vide
            return "resync"
    return "hatch"



def wait_for_key(key: str, message: str, stop_key: str = None) -> None:
    """Attend un appui sur 'key'."""
    print(message)
    _waiting.set()            # entre deux lots le bot attend déjà l'utilisateur : le bouton Pause est alors inactif
    try:
        while keyboard.is_pressed(key):
            time.sleep(0.05)
        while not keyboard.is_pressed(key):
            if stop_key and (keyboard.is_pressed(stop_key) or _stop_flag.is_set()):
                raise SystemExit("Arrêt demandé.")
            time.sleep(0.05)
        while keyboard.is_pressed(key):
            time.sleep(0.05)
    finally:
        _waiting.clear()



def ask_eggs(default: int) -> int:
    """Demande combien d'oeufs il y a dans l'équipe."""
    if not ASK_EGGS:
        return default
    try:
        raw = input(f"Combien d'oeufs dans l'équipe ? [Entrée = {default}] ").strip()
        return int(raw) if raw else default
    except ValueError:
        return default



def _check_egg_at_start() -> None:
    """Au point de départ, AVANT le premier aller-retour : si le monsieur a déjà un oeuf, on le prend directement.
    Commence par lire le nombre d'oeufs réellement dans l'équipe (cadre en haut à gauche) pour partir d'un compteur juste."""
    global eggs_in_party, _cycle_taken
    _sync_eggs("avant de rouler")
    if not EGG_CHECK_AT_START or FETCH_EGG_AT_START or not aside_enabled() or not _can_take_more():
        return
    print("Je regarde si le monsieur a déjà un oeuf avant de rouler...")
    if egg_waiting():
        print("Le monsieur a un oeuf : je le prends tout de suite...")
        fetch_egg_or_stop()
        _absorb_hatches()
        got = _got()
        eggs_in_party += got
        _bump_eggs(got)
        _cycle_taken += got
        _trips_set_refresh()
        print(f"{got} oeuf{'s' if got > 1 else ''} reçu{'s' if got > 1 else ''} -> oeufs dans l'équipe : {eggs_in_party}/{EGGS_TARGET}")
        _ui_global(footer=_footer())
        _eggs_ui(True)


def _trips_set_refresh() -> None:
    _egg_taken_rearm()


def _wait_party_sorted() -> None:
    """Équipe pleine de Pokémon éclos (plus aucune place pour un oeuf) au milieu d'un lot : on se replace, on attend que tu les ranges (F10)."""
    global hatched_in_party
    print(f"\nL'équipe est pleine de Pokémon éclos ({hatched_in_party}) : aucune place pour un nouvel oeuf.")
    log(f"Équipe pleine de Pokémon éclos ({hatched_in_party}) : pause pour les ranger")
    go_back_to_start()
    ui_set(state="pause", title="Équipe pleine : range les Pokémon éclos")
    notify("alert")
    wait_for_key(RESTART_KEY, f"Range les Pokémon éclos, puis {RESTART_KEY.upper()} pour reprendre.", stop_key=STOP_KEY)
    hatched_in_party = 0
    ui_set(state="run", title="Reprise...", footer=_footer())
    time.sleep(RESTART_DELAY)
    _sync_eggs("après rangement")
    _check_egg_at_start()


def _run_batch(batch: int) -> None:
    """Un lot complet : récupération des oeufs + éclosions (EGGS_PER_BATCH). Utilisé par Breed total et Breed 6IV."""
    global eggs_in_party, _cur_batch, _lot_hatched, _cycle_taken, hatched_in_party
    _cur_batch = batch
    hatched = 0
    _lot_hatched = 0
    _sync_eggs("début du lot")
    _new_cycle(force=True)
    collecting = True
    while hatched < EGGS_PER_BATCH:
        if eggs_in_party <= 0 and _party_room() <= 0:       # équipe pleine de Pokémon éclos : aucune place pour un oeuf, on attend que tu les ranges
            if _express_active:                              # Breed express : pas de pause (comportement du vieux Breed total) -> on passe directement au contrôle
                log(f"Breed express : plus d'oeuf et équipe pleine d'éclos ({hatched_in_party}) après {hatched}/{EGGS_PER_BATCH} éclosions -> contrôle des IV")
                print("Plus aucun oeuf à faire éclore et plus de place : je passe au contrôle.")
                break
            _wait_party_sorted()
        if collecting and (eggs_in_party >= _egg_goal() or _party_full()):
            collecting = False
            print(f"\nÉquipe pleine ({_slots_used()}/{_party_size()} places, dont {eggs_in_party} oeuf(s)) : je ne prends plus d'oeufs, "
                  f"j'enchaîne uniquement les allers-retours pour faire éclore.")
        elif not collecting and eggs_in_party <= 0:
            collecting = True
            _new_cycle()                 # série suivante : la barre repart à 0 %
        _eggs_ui(collecting)
        if aside_enabled() and collecting:
            print(f"Lot {batch} - récupération des oeufs ({eggs_in_party}/{EGGS_TARGET})")
            ui_set(title="Récupération des oeufs")
        else:
            print(f"Lot {batch} - éclosion {hatched + 1}/{EGGS_PER_BATCH} (oeufs dans l'équipe : {eggs_in_party})")
            ui_set(title="Éclosion en cours")
        _ui_global(state="run", label=_global_label(batch), footer=_footer())
        res = ride_until_hatch(collect=collecting, resync=collecting)
        hatched = _lot_hatched           # ride_until_hatch a pu compter des éclosions faites en chemin vers le monsieur
        if res == "resync":
            continue                     # compteur corrigé d'après l'écran (ou éclosion déjà validée en chemin) : on réévalue sans rien relâcher ni compter
        finish_hatch()
        hatched += 1
        _lot_hatched = hatched
        bump("hatched")
        log(f"Éclosion {hatched}/{EGGS_PER_BATCH} (lot {batch})")
        eggs_in_party = max(0, eggs_in_party - 1)
        hatched_in_party += 1                    # le Pokémon éclos garde sa place dans l'équipe : moins de place pour les oeufs
        if collecting and (eggs_in_party >= _egg_goal() or _party_full()):
            collecting = False
            print(f"\nÉquipe pleine ({_slots_used()}/{_party_size()} places) : plus besoin de regarder le monsieur, "
                  f"j'enchaîne les éclosions.")
        _ui_global(footer=_footer())
        _eggs_ui(collecting)
        if aside_enabled():
            if (collecting or eggs_in_party <= 0) and hatched < EGGS_PER_BATCH:
                print("Retour au point de départ...")
                return_to_start_or_stop()
            else:
                print(f"Oeufs en équipe : {eggs_in_party} -> pas besoin de retourner au départ.")
        elif _can_take_more():
            print("Je vais chercher un nouvel oeuf...")
            fetch_egg_or_stop()
            _absorb_hatches()
            eggs_in_party += _got()
            _cycle_taken += _got()

    print("\n=== Lot terminé ===")
    bump("batches")
    log(f"Lot {batch} terminé : {_footer()}")
    ui_set(value=2 * _cycle_size, total=2 * _cycle_size, footer=_footer())


def main(first_run: bool = True) -> None:
    global eggs_in_party, _trips_before_check, _cur_batch, _lot_hatched, _cycle_taken, _need_normal, hatched_in_party
    _trips_before_check = 0
    _need_normal = False
    hatched_in_party = int(globals().get("PARTY_HATCHED_AT_START", 0))
    eggs_in_party = ask_eggs(EGGS_IN_PARTY_AT_START)
    _lot_hatched = 0
    _new_cycle(force=True)
    ui_set(state="run", title="Breed total", label="Breed total", value=0, total=2 * EGGS_PER_BATCH, footer="",
           show_count=False, mirror=False, steps_per_egg=2)
    _eggs_ui(True)
    if not aside_enabled():
        print("(Images du monsieur manquantes : je prends un seul oeuf après chaque éclosion, comme avant.)")
        if eggs_in_party <= 0 and not FETCH_EGG_AT_START:
            raise SystemExit(
                "Sans oeuf dans l'équipe et sans images du monsieur, je roulerais sans fin.\n"
                "  -> Capture-les : python egg_bot.py --capture-man normal   puis   --capture-man aside\n"
                "  -> ou, si le monsieur a déjà un oeuf à donner, mets FETCH_EGG_AT_START = True.")
    if first_run:
        print("Démarrage dans 5 secondes... clique sur la fenêtre du jeu.")
        time.sleep(5)
    else:
        print(f"Relance dans {RESTART_DELAY:.0f} secondes...")
        time.sleep(RESTART_DELAY)

    if FETCH_EGG_AT_START and _can_take_more():
        print("Je commence par aller chercher un oeuf...")
        fetch_egg_or_stop()
        eggs_in_party += _got()
        _eggs_ui(True)
    _check_egg_at_start()

    for batch in range(1, MAX_BATCHES + 1):
        _run_batch(batch)

        # Fin du lot : retour au point de départ des allers-retours (plus de passage par le Centre Pokémon)
        go_back_to_start()
        check_ivs()                                   # ouvre les résumés, lit les IV, affiche « 6 IV TROUVÉ » ou non dans le HUD

        ui_set(state="pause", title=f"Lot {batch} terminé")
        notify("done")
        wait_for_key(RESTART_KEY, f"Trie tes Pokémon, puis {RESTART_KEY.upper()} pour reprendre.", stop_key=STOP_KEY)
        eggs_in_party = ask_eggs(eggs_in_party)
        hatched_in_party = 0                          # tu as trié tes Pokémon : plus de Pokémon éclos dans l'équipe
        print(f"Reprise dans {RESTART_DELAY:.0f} secondes : remonte sur le vélo.")
        ui_set(state="run", title="Reprise...", value=0, footer=_footer(), ivs=None, iv_head=None)
        time.sleep(RESTART_DELAY)
        _check_egg_at_start()



def check_ivs(count: int = None) -> None:
    """Contrôle des IV (6 IV ?) : un souci de lecture ne doit jamais faire planter le bot ; Stop reste prioritaire."""
    try:
        ivcheck.run_after_batch(count)
    except SystemExit:
        raise
    except Exception as e:
        bump("errors")
        print(f"Contrôle des IV impossible : {e!r}")
        log(f"Contrôle des IV : erreur {e!r}")
        ui_set(iv_head=("erreur de lecture", "error"))


def check_iv_only() -> None:
    """Bouton « Check IV » : lit les IV et le sexe des Pokémon de l'équipe, sans rien faire éclore."""
    ui_set(state="run", title="Check IV", ivs=None, iv_head=None, phase=None, p_total=None, footer="")
    print(f"Démarrage dans {HATCH_ONLY_START_DELAY:.0f} secondes...")
    time.sleep(HATCH_ONLY_START_DELAY)
    try:
        ivcheck.run_after_batch(force=True, strict_shiny=False)      # bouton Check IV : un souci de lecture du shiny n'arrête plus la lecture des IV
    except SystemExit:
        raise
    except Exception as e:
        bump("errors")
        print(f"Check IV impossible : {e!r}")
        ui_set(iv_head=("erreur de lecture", "error"))
    ui_set(state="done", title="Check IV terminé")
    notify("done")


def hatch_only(count: int) -> None:
    """Mode "Éclore seulement"."""
    global eggs_in_party, _cur_batch
    _cur_batch = 0
    eggs_in_party = count
    ui_set(state="run", title="Éclosion seulement", label="Éclosions", value=0, total=count, footer=_footer(),
           phase=None, p_total=None, mirror=True, show_count=True, steps_per_egg=1)
    print(f"Démarrage dans {HATCH_ONLY_START_DELAY:.0f} secondes...")
    time.sleep(HATCH_ONLY_START_DELAY)
    real = _sync_eggs("début des éclosions")
    if real is not None and real < count:                 # moins d'oeufs dans l'équipe que demandé : on ne roule pas dans le vide
        print(f"Il n'y a que {real} oeuf(s) dans l'équipe (demandé : {count}) : je fais éclore {real} oeuf(s).")
        count = real
        ui_set(total=max(1, count))
    done = 0
    for i in range(1, count + 1):
        check_stop()
        print(f"Éclosion {i}/{count}")
        if ride_until_hatch(collect=False) == "resync":   # l'écran ne montre plus aucun oeuf : fin
            print("Plus aucun oeuf dans l'équipe : j'arrête les éclosions.")
            break
        finish_hatch()
        bump("hatched")
        log(f"Éclosion {i}/{count}")
        eggs_in_party = max(0, eggs_in_party - 1)
        done = i
        ui_set(value=i, footer=_footer())
    print(f"\n=== {done} éclosion(s) terminée(s) ===")
    if done:
        go_back_to_start(strict=False)
        check_ivs(min(done, IV_CHECK_COUNT))
    ui_set(state="done", title="Éclosions terminées" if done else "Aucun oeuf à faire éclore")
    notify("done")



def collect_only(count: int) -> None:
    """Mode "Prendre les oeufs" : fait les allers-retours et prend les oeufs du monsieur dès qu'il en a un,
    sans faire éclore (arrêt quand 'count' oeufs sont pris). Se lance depuis le point de départ des allers-retours."""
    if not aside_enabled():
        raise SystemExit("Images du monsieur manquantes : capture-les avec --capture-man normal puis --capture-man aside.")
    ui_set(state="run", title="Prise des oeufs", label="Oeufs pris", value=0, total=count, footer="Aller-retour : 0",
           phase=None, p_total=None, mirror=True, show_count=True, steps_per_egg=1)
    print(f"Démarrage dans {HATCH_ONLY_START_DELAY:.0f} secondes...")
    time.sleep(HATCH_ONLY_START_DELAY)
    global _need_normal
    _need_normal = False
    taken, fails, trips, refresh = 0, 0, 0, 0
    while taken < count:
        check_stop()
        outcome = None
        if refresh <= 0 and not EGG_WATCH_WHILE_RIDING:        # ancien comportement : arrêt au point de départ à chaque tour
            time.sleep(RIDE_SETTLE_SECONDS)
            realign_to_start()
            if egg_waiting():
                print("Le monsieur a un oeuf : je le prends...")
                outcome = "taken" if fetch_egg() else "failed"
        if outcome is None:
            trips += 1
            if trips > COLLECT_MAX_TRIPS:
                raise SystemExit(f"{COLLECT_MAX_TRIPS} allers-retours sans assez d'oeufs : j'arrête.")
            print(f"Aller-retour {trips} (oeufs pris : {taken}/{count})")
            ui_set(footer=f"Aller-retour : {trips}")
            res = ride_round_trip(watch_egg=EGG_WATCH_WHILE_RIDING and refresh <= 0)
            if res == "hatch":                  # un oeuf de l'équipe éclot pendant le trajet
                finish_hatch()
                bump("hatched")
            elif res == "egg":
                if EGG_TAKE_IMMEDIATELY:
                    print("Oeuf repéré en roulant : je vais le prendre tout de suite...")
                    outcome = _take_egg_now()
                else:
                    outcome = _confirm_and_take_egg()
                if outcome == "none":
                    refresh = 2                 # fausse alerte : un aller-retour sans surveiller
                    outcome = None
            if outcome is None:
                refresh -= 1
                continue
        for _ in range(_movement.pop_hatch_on_way()):
            bump("hatched")
        if outcome == "taken":
            got = _got()
            taken += got
            _bump_eggs(got)
            fails = 0
            _egg_taken_rearm()
            refresh = 0 if EGG_ARM_ON_NORMAL else EGG_REFRESH_TRIPS
            print(f"{got} oeuf{'s' if got > 1 else ''} reçu{'s' if got > 1 else ''} -> oeufs pris : {taken}/{count}")
            ui_set(value=min(taken, count))
            continue
        fails += 1
        print(f"Oeuf non pris (échec {fails}/3).")
        return_to_start_or_stop()
        if fails >= 3:
            raise SystemExit("Impossible de prendre l'oeuf : j'arrête.")
    print(f"\n=== {taken} oeuf(s) pris ===")
    ui_set(state="done", title="Oeufs récupérés")
    notify("done")


class _ScrollProbe:
    """Mesure la vitesse de défilement de l'écran (px/s, résolution de la capture) pendant un aller-retour : corrélation de phase entre deux
    captures successives (même méthode que la détection de blocage), uniquement pendant les jambes « up » / « down » et après la
    phase d'accélération. Résultat : la médiane des vitesses (robuste aux captures ratées)."""

    def __init__(self):
        self.samples, self.height = [], 1343
        self._stop = threading.Event()
        self._th = None

    def start(self) -> None:
        self._th = threading.Thread(target=self._run, daemon=True)
        self._th.start()

    def _run(self) -> None:
        resp_min = float(globals().get("HAPPINESS_PROBE_RESP", 0.3))
        prev_roi = prev_t = win = None
        try:
            while not self._stop.is_set():
                img = grab_window()
                t = time.perf_counter()
                gray = np.asarray(img.convert("L"))
                self.height = gray.shape[0]
                small = cv2.resize(gray, (max(1, gray.shape[1] // 4), max(1, gray.shape[0] // 4)), interpolation=cv2.INTER_AREA)
                roi = _StuckDetector._roi(small)
                if prev_roi is not None and prev_roi.shape == roi.shape and _ride_leg in ("up", "down") and t - _leg_t0 >= 0.3 and t > prev_t:
                    if win is None or win.shape != roi.shape:
                        win = cv2.createHanningWindow((roi.shape[1], roi.shape[0]), cv2.CV_32F)
                    (_dx, dy), resp = cv2.phaseCorrelate(prev_roi, roi, win)
                    if resp >= resp_min:
                        self.samples.append(abs(dy) * 4.0 / (t - prev_t))
                prev_roi, prev_t = roi, t
        except BaseException:
            return

    def stop(self):
        """Vitesse médiane (px/s) ou None si trop peu de mesures fiables."""
        self._stop.set()
        if self._th is not None:
            self._th.join(timeout=2.0)
        return float(np.median(self.samples)) if len(self.samples) >= 3 else None


def _happiness_steps(points: int) -> int:
    """Pas à faire pour gagner 'points' de bonheur : un tirage tous les 128 pas, 1 chance sur 2 de gagner 1 point.
    Il faut donc en moyenne 2 x points tirages (écart-type sqrt(2 x points)) ; avec HAPPINESS_SAFE (défaut) on ajoute 1,645 écart-type (95 % de réussite)."""
    draws = 2.0 * points + (1.645 * math.sqrt(2.0 * points) if globals().get("HAPPINESS_SAFE", True) else 0.0)
    return int(math.ceil(draws)) * 128


def happiness_mode(count: int) -> None:
    """Mode « Bonheur » : uniquement des allers-retours à vélo pour faire monter le bonheur des Pokémon de l'équipe (chaque case = 1 pas).
    Pas de monsieur, pas d'oeufs à prendre. Se lance depuis le point de départ des allers-retours.
    Objectif : le nombre du menu x HAPPINESS_POINTS_PER_COUNT (10) = points de bonheur à gagner (10 -> +100, soit 120 -> 220),
    ou HAPPINESS_TARGET - HAPPINESS_START si HAPPINESS_TARGET est défini dans config.py.
    Le bot MESURE lui-même la distance d'un aller-retour (défilement de l'écran en pixels / taille d'une case) sur les 2 premiers allers-retours,
    puis tous les HAPPINESS_RECAL_EVERY (50), calcule le nombre de pas par aller-retour et s'arrête quand le nombre de pas nécessaire est atteint.
    HAPPINESS_REALIGN_EVERY (0 par défaut = jamais) : replacement périodique sur le monsieur, à n'activer que si le monsieur est bien reconnu.
    HAPPINESS_STEPS_PER_TRIP impose les pas par aller-retour ; HAPPINESS_MAX_TRIPS limite le nombre d'allers-retours (calibrage)."""
    global eggs_in_party
    g = globals().get
    start = int(g("HAPPINESS_START", 120))
    target = g("HAPPINESS_TARGET", None)
    points = (int(target) - start) if target else max(1, int(count)) * int(g("HAPPINESS_POINTS_PER_COUNT", 10))
    if points <= 0:
        raise SystemExit("Bonheur : la cible doit être supérieure au bonheur de départ (HAPPINESS_START / HAPPINESS_TARGET dans config.py).")
    steps_needed = _happiness_steps(points)
    realign_every, recal = int(g("HAPPINESS_REALIGN_EVERY", 0)), int(g("HAPPINESS_RECAL_EVERY", 50))
    fixed = float(g("HAPPINESS_STEPS_PER_TRIP", 0) or 0)         # > 0 : pas par aller-retour imposés (ex. mesurés avec l'odomètre), pas de mesure automatique
    max_trips = int(g("HAPPINESS_MAX_TRIPS", 0) or 0)             # > 0 : s'arrête après ce nombre d'allers-retours (pour calibrer avec l'odomètre)
    tile_ref, ref_h = float(g("HAPPINESS_TILE_PX", 95.0)), float(g("HAPPINESS_TILE_REF_H", 1343.0))
    move_s = 2.0 * RIDE_SECONDS + RIDE_UP_EXTRA_SECONDS          # secondes de roulage par aller-retour
    expected = float(MOVE_SPEED_PX)                              # vitesse théorique (config) : sert de contrôle et de secours

    def tile_px(height: float) -> float:
        return tile_ref * height / ref_h

    ui_set(state="run", title=f"Bonheur +{points}", label="Mesure de la distance...", value=0, total=None, footer="",
           phase=None, p_total=None, mirror=True, show_count=True, steps_per_egg=1)
    print(f"Mode Bonheur : +{points} points de bonheur = environ {steps_needed} pas (95 % de réussite). Démarrage dans {HATCH_ONLY_START_DELAY:.0f} secondes...")
    time.sleep(HATCH_ONLY_START_DELAY)
    measured, steps_per_trip, steps_done, done, total = [], (fixed if fixed > 0 else None), 0.0, 0, None
    t_begin = time.time()
    while True:
        check_stop()
        measure = fixed <= 0 and (len(measured) < 2 or (recal > 0 and done > 0 and done % recal == 0))
        probe = _ScrollProbe() if measure else None
        if probe is not None:
            probe.start()
        try:
            res = ride_round_trip(watch_egg=False)
        finally:
            speed = probe.stop() if probe is not None else None
        done += 1
        if probe is not None:
            tp = tile_px(probe.height)
            if speed is not None and 0.4 * expected <= speed <= 2.5 * expected:
                measured.append(speed * move_s / tp)
                print(f"  Mesure : défilement {speed:.0f} px/s, case ~{tp:.0f} px -> {measured[-1]:.0f} pas par aller-retour")
            else:
                why = "mesure impossible" if speed is None else f"mesure incohérente ({speed:.0f} px/s)"
                print(f"  {why} : j'utilise la vitesse du config ({expected:.0f} px/s) -> {expected * move_s / tp:.0f} pas par aller-retour")
            steps_per_trip = float(np.median(measured)) if measured else expected * move_s / tp
        if steps_per_trip is None:                  # ne devrait pas arriver (la 1re jambe est toujours mesurée)
            steps_per_trip = expected * move_s / tile_px(ref_h)
        steps_done += steps_per_trip
        if res == "hatch":                          # un oeuf de l'équipe éclot pendant le trajet : on valide les dialogues et on continue
            finish_hatch()
            bump("hatched")
            eggs_in_party = max(0, eggs_in_party - 1)
        remaining = steps_needed - steps_done
        if remaining <= 0:
            break
        if max_trips and done >= max_trips:
            print(f"HAPPINESS_MAX_TRIPS atteint ({max_trips} allers-retours) : j'arrête ici.")
            break
        total = done + int(math.ceil(remaining / steps_per_trip))
        ui_set(value=done, total=total, label="Allers-retours", footer=f"{int(steps_done)}/{steps_needed} pas")
        if done in (1, 2) or (measure and done % recal == 0):
            mins = (time.time() - t_begin) / done * total / 60.0
            print(f"Estimation : {total} allers-retours au total (~{mins:.0f} min), {int(steps_done)}/{steps_needed} pas faits.")
        if realign_every > 0 and done % realign_every == 0 and load_targets().get("ride"):
            time.sleep(RIDE_SETTLE_SECONDS)
            realign_to_start()
    ui_set(value=done, total=done, footer=f"{int(steps_done)}/{steps_needed} pas")
    print(f"\n=== Bonheur : {done} aller(s)-retour(s), environ {int(steps_done)} pas (objectif {steps_needed}) ===")
    ui_set(state="done", title=f"Bonheur +{points} : terminé")
    notify("done")



def _reset_game() -> None:
    """Ctrl+R, « y », puis attente du redémarrage : le jeu revient à la dernière sauvegarde (point de départ des allers-retours).
    Même séquence et mêmes réglages que le mode Reset légendaire (legend.py : press_combo(RESET_KEY), RESET_CONFIRM_DELAY, pause après « y »
    = réglage « attente après reset » de l'onglet LÉGENDAIRE, sinon LEGEND_AFTER_RESET_WAIT)."""
    try:
        st = legend.cfg.snapshot()
        scale, reset_wait = float(st["scale"]), float(st["reset_wait"])
    except Exception:
        scale, reset_wait = 1.0, float(LEGEND_AFTER_RESET_WAIT)
    check_stop()
    legend.press_combo(RESET_KEY)
    legend._wait(RESET_CONFIRM_DELAY * scale)
    legend._tap(RESET_CONFIRM_KEY, reset_wait)


def _express_close_menus() -> None:
    """Breed express : referme les menus du résumé avec la MÊME méthode que le Reset légendaire (Retour maintenu et vérifié à l'écran
    via legend._tap, mêmes pauses), puis rend la main : le reset (Ctrl+R, « y ») enchaîne tout de suite derrière. N'utilise que les
    fonctions de legend.py, sans les modifier."""
    try:
        scale = float(legend.cfg.snapshot()["scale"])
    except Exception:
        scale = 1.0
    for key in IV_CLOSE_SEQUENCE:                    # Retour x3, avec le Retour fiable de legend.py
        if str(key).lower() in ("esc", "escape"):     # Échap ouvre le menu du jeu et bloque le Ctrl+R qui suit : on l'ignore toujours (même si config.json le remet)
            log("Breed express : Échap ignoré dans la fermeture des menus (il rouvrirait le menu avant Ctrl+R)")
            continue
        legend._tap(key, LEGEND_CLOSE_DELAY * scale)
    for _ in range(int(globals().get("EXPRESS_EXTRA_BACK", 1))):   # le contrôle finit sur la page Stats : Stats>Résumé>Équipe>Menu>Jeu, il faut un Retour de plus avant Ctrl+R
        legend._tap(LEGEND_BACK_KEY, LEGEND_CLOSE_DELAY * scale)


def express_mode(shiny_only: bool = False) -> None:
    """Mode « Breed express » (en boucle, SANS Centre Pokémon) : un lot complet (prise des oeufs au monsieur + allers-retours + éclosions),
    puis on s'arrête là où finit la dernière éclosion (pas de retour au départ), contrôle IV + shiny sur place. Si aucun Pokémon ne remplit
    la cible : Ctrl+R puis « y » -> le jeu revient à la dernière sauvegarde (faite au point de départ, avant les oeufs) : les Pokémon éclos
    disparaissent tout seuls, pas besoin de les relâcher au PC. On repart alors sur un nouveau lot. Arrêt (SANS reset) dès qu'un 6 IV,
    un shiny (si targets.stop_on_shiny) ou une cible est trouvé, ou au moindre doute (lecture IV / sexe incomplète)."""
    global eggs_in_party, _trips_before_check, _need_normal, hatched_in_party, _express_active
    count = IV_CHECK_COUNT or EGGS_PER_BATCH
    max_lots = int(globals().get("EXPRESS_MAX_LOTS", 200))
    if not RESET_KEY:
        raise SystemExit("RESET_KEY est vide dans config.py : je ne lance rien.")
    print("Cible du Breed express : " + ("SHINY uniquement" if shiny_only else targets.describe()))
    log(f"Breed express : fermeture des menus = {IV_CLOSE_SEQUENCE}")      # diagnostic : montre la séquence réellement chargée (config.py + config.json)
    start_eggs = ask_eggs(EGGS_IN_PARTY_AT_START)     # état de la sauvegarde : c'est celui qu'on retrouve après chaque reset
    start_hatched = int(globals().get("PARTY_HATCHED_AT_START", 0))
    ui_set(state="run", title="Breed express", label="Breed express", value=0, total=2 * EGGS_PER_BATCH, footer="",
           show_count=False, mirror=False, steps_per_egg=2, ivs=None, iv_head=None)
    if not aside_enabled() and start_eggs <= 0 and not FETCH_EGG_AT_START:
        raise SystemExit("Sans oeuf dans l'équipe et sans images du monsieur, je roulerais sans fin (voir --capture-man).")
    print(f"Démarrage dans {HATCH_ONLY_START_DELAY:.0f} secondes... clique sur la fenêtre du jeu "
          "(la partie doit être sauvegardée au point de départ, sur le vélo).")
    time.sleep(HATCH_ONLY_START_DELAY)

    _express_active = True
    try:
        _express_loop(shiny_only, count, max_lots, start_eggs, start_hatched)
    finally:
        _express_active = False


def _express_loop(shiny_only: bool, count: int, max_lots: int, start_eggs: int, start_hatched: int) -> None:
    global eggs_in_party, _trips_before_check, _need_normal, hatched_in_party
    for lot in range(1, max_lots + 1):
        _trips_before_check = 0
        _need_normal = False
        eggs_in_party, hatched_in_party = start_eggs, start_hatched
        if FETCH_EGG_AT_START and _can_take_more():
            print("Je commence par aller chercher un oeuf...")
            fetch_egg_or_stop()
            eggs_in_party += _got()
        _check_egg_at_start()
        _run_batch(lot)
        # volontairement PAS de go_back_to_start() : on contrôle les Pokémon sur place, puis le reset nous ramène à la sauvegarde
        log(f"Breed express : lot {lot} terminé ({_lot_hatched} éclosions, {eggs_in_party} oeuf(s) restant, {hatched_in_party} éclos en équipe) -> contrôle sur place, PAS de retour au départ")
        time.sleep(float(globals().get("EXPRESS_SETTLE", 0.5)))
        if shiny_only:                               # Breed shiny express : on regarde seulement les étoiles de l'équipe (HUD en haut à gauche), AUCUN menu
            try:
                res = hudshiny.check(count)
            except SystemExit:
                raise
            except Exception as e:
                bump("errors")
                notify("alert")
                raise SystemExit(f"Lecture du HUD de l'équipe impossible ({e!r}) : je m'arrête sans reset.")
            if res["error"]:
                notify("alert")
                raise SystemExit(res["error"] + " : je m'arrête sans reset.")
        else:
            try:
                res = ivcheck.run_after_batch(count, force=True, close=False, shiny_only=shiny_only)   # on referme nous-mêmes juste après (_express_close_menus)
            except SystemExit:
                raise
            except Exception as e:
                bump("errors")
                notify("alert")
                try:
                    _express_close_menus()
                except SystemExit:
                    raise
                except Exception:
                    pass
                raise SystemExit(f"Contrôle des IV impossible ({e!r}) : je m'arrête sans reset.")
            _express_close_menus()                   # menus fermés dans tous les cas ; ensuite : arrêt sur trouvaille, ou reset direct
            if res is None or res["error"] or len(res["results"]) < count:
                notify("alert")
                raise SystemExit("Lecture des IV incomplète : je m'arrête sans reset (vérifie le HUD IV).")
        ev = {"matches": [], "doubt": []} if shiny_only else targets.evaluate(res)   # shiny_only : pas d'IV lus, rien à évaluer
        rules = targets.get_rules()
        slot = lambda i: IV_FIRST_SLOT + i           # noqa: E731
        found = []
        if shiny_only:                               # mode shiny : seuls les shiny comptent (ni 6 IV, ni règles, ni doute sur le sexe)
            rules = []
            ev = {"matches": [], "doubt": []}
        if res["jackpots"] and not rules and not shiny_only:            # 6 IV « tout court » seulement si aucune cible n'est définie ; sinon seules les règles comptent
            found.append("6 IV")
        if res.get("shinies") and (shiny_only or targets.stop_on_shiny()):
            found.append("SHINY")
        if ev["matches"]:
            found.append("cible : " + ", ".join(f"règle {k + 1} (emplacement {slot(i)})" for i, k in ev["matches"]))
        if found:                                    # trouvé : on s'arrête, PAS de reset (sinon on perd les Pokémon)
            title = " + ".join(found) + " trouvé !"
            ui_set(state="done", title=title)
            if rules and ev["matches"]:
                ui_set(iv_head=("CIBLE TROUVÉE : " + ", ".join(f"emplacement {slot(i)}" for i, _k in ev["matches"]), "gold"))
            log(f"Breed express : {title} au lot {lot} (6 IV : {res['jackpots']}, shiny : {res.get('shinies', [])}, règles : {ev['matches']})")
            print(f"\n=== {title} (lot {lot}) : pas de reset, sauvegarde si tu veux les garder ===")
            notify("done")
            return
        if ev["doubt"]:                              # sexe illisible sur un Pokémon qui conviendrait peut-être : jamais de reset
            notify("alert")
            raise SystemExit("Sexe non lu sur l'emplacement " + ", ".join(str(slot(i)) for i in ev["doubt"])
                             + " (il pourrait remplir une règle) : je m'arrête sans reset.")
        print(f"Lot {lot} : " + ("aucun shiny" if shiny_only else ("aucune cible remplie (" + targets.describe() + ")" if rules else "aucun 6 IV")) + " -> Ctrl+R, « y » et on recommence.")
        ui_set(state="run", title="Reset du jeu...", ivs=None, iv_head=None)
        log("Breed express : menus fermés -> Ctrl+R puis « y »")
        _reset_game()
        bump("batches")
        ui_set(state="run", title="Nouveau lot...", value=0)
    print(f"{max_lots} lots sans résultat : j'arrête.")
    ui_set(state="done", title="Limite de lots atteinte")
    notify("done")
