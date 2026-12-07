"""Mode « Chasse herbes miel ».

Le perso reste IMMOBILE (il n'est jamais déplacé par ce mode). Boucle :
  I (inventaire), E (choisir le miel), E (confirmer)  -> l'écran de combat apparaît
  -> on cherche l'étoile jaune à côté du nom des Pokémon adverses (en haut à gauche) :
       * étoile = SHINY : le bot s'arrête, le combat reste ouvert, tu reprends la main ;
       * pas d'étoile : il clique sur FUITE, attend le retour sur la carte et recommence I, E, E.
Tous les HONEY_RESET_EVERY essais (100 par défaut ; 0 = jamais) le bot RESET le jeu : RESET_KEY (Ctrl+R), « y », attente du retour sur la carte. Le jeu recharge
la dernière sauvegarde, donc le miel dépensé depuis est rendu : SAUVEGARDE le jeu sur place, avec ton miel dans le sac, avant de lancer le mode.
Dans le doute (combat jamais vu après plusieurs séquences, fuite sans effet, écran non reconnu) le bot s'arrête avec une capture dans ./debug/ :
il n'envoie jamais de touches au hasard.

La détection du combat, de l'étoile et la fuite sont dans grasshunt.py : mêmes zones (SHUNT_*), même bouton FUITE
(GRASS_FLEE_BUTTON / GRASS_FLEE_METHODS / GRASS_FLEE_KEYS / GRASS_FLEE_TIMEOUT / GRASS_DISMISS_EVERY).
Réglages propres au miel : HONEY_* dans config.py (ou dans le HUD, onglet « Miel »).

Test sans fuir : python egg_bot.py --honey-test   -> joue I, E, E une fois et dit si le combat apparaît (rien d'autre n'est envoyé).
"""
import time

import numpy as np

from .config import *      # noqa: F401,F403
from .logger import log, notify
from .ui import print, ui_set      # noqa: A004
from .vision import save_debug
from .winio import check_stop, key_press
from . import grasshunt as gh, legend, legend_cfg as cfg, screens


# ---------------------------------------------------------------- chronomètre : où part le temps d'une rencontre ?
_PHASES = (("seq", "touches I,E,E"), ("intro", "intro du combat"), ("star", "étoile"), ("flee", "clic FUITE"), ("back", "retour carte"))
HONEY_TIMING_EVERY = globals().get("HONEY_TIMING_EVERY", 10)      # bilan des temps toutes les N rencontres (0 = seulement à la fin)


class _Chrono:
    def __init__(self):
        self.sum = {k: 0.0 for k, _ in _PHASES}
        self.n = 0
        self.cur = {}

    def add(self, key: str, dt: float) -> None:
        self.cur[key] = self.cur.get(key, 0.0) + dt

    def done(self) -> None:
        """Une rencontre complète (fuie) : ses temps entrent dans la moyenne. Les rencontres ratées ou shiny n'y entrent pas."""
        for k, v in self.cur.items():
            self.sum[k] += v
        self.n += 1
        self.cur = {}

    def text(self) -> str:
        if not self.n:
            return "pas encore de rencontre complète"
        avg = {k: self.sum[k] / self.n for k, _ in _PHASES}
        tot = sum(avg.values())
        parts = " | ".join(f"{label} {avg[k]:.2f}s" for k, label in _PHASES)
        f, full = STAR_STATS["fast"], STAR_STATS["full"]
        fast_txt = f" (étoile : arrêt rapide {f}/{f + full})" if f + full else ""
        return f"{tot:.2f} s par rencontre en moyenne ({self.n}) : {parts}{fast_txt}"


def _cfg() -> dict:
    """Réglages de la Chasse herbes (combat, fuite) + ceux du miel."""
    c = dict(gh._cfg())
    c.update(star_samples=HONEY_STAR_SAMPLES, star_window=HONEY_STAR_WINDOW, star_gap=HONEY_STAR_GAP)
    return c


def _tap(key: str, pause: float) -> None:
    check_stop()
    key_press(key)
    gh._wait(pause)


# ---------------------------------------------------------------- carte « posée » avant la séquence
# Après la fuite, la carte est reconnue très tôt (retour carte ≈ 0,06 s) alors que le jeu finit encore sa transition : sur un PC plus
# lent (VM, Parsec...), le I envoyé à ce moment est perdu -> « pas de combat après la séquence » une rencontre sur deux, 12 s perdues.
# On attend donc que la carte soit vue SANS INTERRUPTION pendant HONEY_MAP_SETTLE secondes avant d'envoyer I, E, E.
# Si un « pas de combat » arrive quand même, l'attente monte toute seule de 0,15 s (jusqu'à HONEY_MAP_SETTLE_MAX).
HONEY_MAP_SETTLE = globals().get("HONEY_MAP_SETTLE", 0.25)          # (s) attente de départ (0 = l'ancien comportement)
HONEY_MAP_SETTLE_MAX = globals().get("HONEY_MAP_SETTLE_MAX", 1.2)   # (s) plafond de l'attente apprise
_settle = {"s": None}


def _settle_s() -> float:
    if _settle["s"] is None:
        _settle["s"] = float(HONEY_MAP_SETTLE)
    return _settle["s"]


def _wait_map_settled(c) -> None:
    """Attend que la carte soit vue sans interruption pendant _settle_s() secondes (au plus 3 s en tout)."""
    need = _settle_s()
    if need <= 0:
        return
    end = time.perf_counter() + 3.0
    since = None
    while time.perf_counter() < end:
        check_stop()
        if gh.overworld(gh._grab()):
            since = since or time.perf_counter()
            if time.perf_counter() - since >= need:
                return
        else:
            since = None
        time.sleep(0.03)


def _settle_more() -> None:
    old = _settle_s()
    new = min(float(HONEY_MAP_SETTLE_MAX), old + 0.15)
    if new > old:
        _settle["s"] = new
        log(f"Chasse herbes miel : séquence perdue -> attente sur la carte avant I portée à {new:.2f} s")


def _honey_sequence() -> None:
    """I, E, E avec les pauses réglées (HONEY_PAUSE_I / _E1 / _E2)."""
    _tap(KEYS["inv"], HONEY_PAUSE_I)
    _tap(KEYS["a"], HONEY_PAUSE_E1)
    _tap(KEYS["a"], HONEY_PAUSE_E2)


def _wait_battle(c) -> bool:
    """Attend l'écran de combat (gros bouton rouge ATTAQUE). La carte reste visible un moment après E, E : ce n'est PAS un signal d'échec ici,
    seul le délai HONEY_BATTLE_WAIT l'est. Renvoie True si le menu de combat est apparu."""
    end = time.perf_counter() + HONEY_BATTLE_WAIT
    while time.perf_counter() < end:
        check_stop()
        if gh.battle_menu(gh._grab(), c):
            return True
        time.sleep(c["gpoll"])
    return False


# Arrêt rapide de la recherche d'étoile : dès que la zone du nom et des barres de vie (en haut à gauche) ne BOUGE PLUS, tout ce qui devait s'y
# afficher est affiché (nom, étoile, 2e Pokémon d'un double, étincelles finies) : inutile d'attendre la fenêtre complète. Tant que l'image change,
# on continue ; si elle ne se stabilise jamais, on garde l'ancienne règle (HONEY_STAR_SAMPLES captures ET HONEY_STAR_WINDOW secondes).
HONEY_STAR_STABLE = globals().get("HONEY_STAR_STABLE", True)       # False = ancienne règle seule (toujours ~0,6 s)
HONEY_STAR_STABLE_S = globals().get("HONEY_STAR_STABLE_S", 0.15)   # (s) durée pendant laquelle la zone doit rester identique
HONEY_STAR_MIN_S = globals().get("HONEY_STAR_MIN_S", 0.15)         # (s) recherche minimale après l'apparition du menu, même si tout est immobile
HONEY_STAR_STABLE_DIFF = globals().get("HONEY_STAR_STABLE_DIFF", 2.0)   # écart moyen de couleur (0-255) en dessous duquel deux images sont « identiques »
STAR_STATS = {"fast": 0, "full": 0}


def _star_zone(rgb, c):
    """Zone du nom / barres de vie adverses, réduite (1 pixel sur 4) : assez pour voir un changement, très rapide à comparer."""
    crop, _x, _y = gh._crop(rgb, c["star_region"], "left")
    return crop[::4, ::4].astype(np.int16)


def _find_star(c) -> list:
    """Cherche l'étoile après l'apparition du menu de combat. Un shiny raté est irrécupérable : on ne s'arrête que si
    - la zone du nom est IMMOBILE depuis HONEY_STAR_STABLE_S (et au moins HONEY_STAR_MIN_S et 3 captures), ou
    - l'ancienne règle est remplie : HONEY_STAR_SAMPLES captures ET HONEY_STAR_WINDOW secondes."""
    t0 = time.perf_counter()
    k = 0
    prev, still_since = None, None
    fast = HONEY_STAR_STABLE
    while True:
        rgb = gh._grab()
        stars = gh.battle_stars(rgb, c)
        k += 1
        if stars:
            return stars
        now = time.perf_counter()
        if fast:
            zone = _star_zone(rgb, c)
            if prev is not None and prev.shape == zone.shape and float(np.abs(zone - prev).mean()) <= HONEY_STAR_STABLE_DIFF:
                still_since = still_since or now
            else:
                still_since = None                            # ça bouge encore (étincelles, 2e Pokémon, texte...) : on attend
            prev = zone
            if (k >= 3 and now - t0 >= HONEY_STAR_MIN_S and still_since is not None
                    and now - still_since >= HONEY_STAR_STABLE_S):
                STAR_STATS["fast"] += 1
                return []
        if k >= max(1, c["star_samples"]) and now - t0 >= c["star_window"]:
            STAR_STATS["full"] += 1
            return []
        gh._wait(min(c["star_gap"], 0.05) if fast else c["star_gap"])


# ---------------------------------------------------------------- déblocage automatique
# Au lieu de s'arrêter dès que l'écran n'est pas celui attendu, le bot regarde OÙ il est (screens.what) et ramène le jeu sur la carte :
#   dialogue -> E (passer le texte) | combat -> on cherche l'étoile, puis FUITE | écran noir -> on attend | autre (sac, menu...) -> Retour (X)
# Il n'appuie JAMAIS sur E hors d'une boîte de dialogue (dans le menu Start, E pourrait choisir « Sauver » ou « Quitter »).
# Une étoile shiny vue à n'importe quel moment = arrêt immédiat, rien d'autre n'est envoyé.
HONEY_RECOVER_MAX_S = globals().get("HONEY_RECOVER_MAX_S", 25.0)   # (s) temps max d'un déblocage avant l'arrêt de sécurité
HONEY_RECOVER_MAX_BACK = globals().get("HONEY_RECOVER_MAX_BACK", 6)  # appuis sur Retour (X) au plus sur un écran inconnu ; ensuite on attend seulement
HONEY_RECOVER_IN_ROW = globals().get("HONEY_RECOVER_IN_ROW", 3)    # déblocages de suite sans rencontre normale entre deux : arrêt (quelque chose ne va pas)
RECOVER_STATS = {}                                                  # raison -> nombre de déblocages réussis


def _recover(c, why: str) -> str:
    """Ramène le jeu sur la carte. Renvoie "map" (c'est bon), "shiny" (étoile vue : on s'arrête là) ou "lost" (pas réussi)."""
    log(f"Chasse herbes miel : déblocage ({why})")
    ui_set(action=f"Déblocage : {why}...")
    end = time.perf_counter() + HONEY_RECOVER_MAX_S
    map_hits, unknown_saved, steps, backs = 0, False, [], 0
    while time.perf_counter() < end:
        check_stop()
        rgb = gh._grab()
        where = screens.what(rgb, c)
        if not steps or steps[-1] != where:
            steps.append(where)
        if where != "map" and where != "black" and gh.battle_stars(rgb, c):
            return "shiny"                                    # (jamais sur la carte : l'étoile d'un Pokémon de TON équipe serait prise pour un shiny sauvage)
        if where == "map":
            map_hits += 1
            if map_hits >= 3:                                 # carte vue 3 fois de suite : elle est bien là (pas un passage furtif)
                RECOVER_STATS[why] = RECOVER_STATS.get(why, 0) + 1
                log(f"Chasse herbes miel : débloqué ({why}) : {' > '.join(steps)}")
                return "map"
            gh._wait(0.1)
            continue
        map_hits = 0
        if where == "battle":
            if _find_star(c):
                return "shiny"
            if gh.flee_to_map(c, lambda: _find_star(c), "miel", strict=False) == "shiny":
                return "shiny"
        elif where == "black":
            gh._wait(0.2)
        elif where == "dialog":
            _tap(KEYS["a"], 0.5)
        else:
            if not unknown_saved:                             # une image de chaque écran inconnu : on saura lesquels ajouter
                save_debug("miel_ecran_inconnu")
                unknown_saved = True
            if backs < HONEY_RECOVER_MAX_BACK:
                _tap(KEYS["b"], 0.5)
                backs += 1
            else:
                gh._wait(0.3)
    log(f"Chasse herbes miel : déblocage raté ({why}) : {' > '.join(steps)}")
    return "lost"


def _announce_shiny(n: int) -> None:
    try:
        save_debug("shiny_miel")
    except Exception:
        pass
    msg = f"SHINY TROUVÉ ! (rencontre {n + 1}). Je m'arrête : le combat reste ouvert."
    print("\n=== " + msg + " ===")
    log("Chasse herbes miel : " + msg)
    ui_set(state="done", title="SHINY TROUVÉ !", action=msg)
    notify("jackpot")
    from . import tracker
    tracker.on_shiny("wild")                # shiny dex + fin de chasse (espèce lue dans le journal du jeu)


def _recover_or_stop(c, why: str, n: int, stop_msg: str, tag: str) -> bool:
    """Tente de se débloquer. True = shiny trouvé (le mode doit s'arrêter là, combat ouvert) ; False = de retour sur la carte, on continue.
    Pas réussi : arrêt de sécurité avec l'ancien message (comme avant le déblocage automatique)."""
    r = _recover(c, why)
    if r == "shiny":
        _announce_shiny(n)
        return True
    if r == "lost":
        save_debug(tag)
        notify("alert")
        raise SystemExit(stop_msg)
    print(f"Débloqué tout seul ({why}) : on continue.")
    return False


def _recover_text() -> str:
    tot = sum(RECOVER_STATS.values())
    if not tot:
        return "aucun"
    return f"{tot} fois (" + ", ".join(f"{n} {why}" for why, n in RECOVER_STATS.items()) + ")"


def _reset_game() -> bool:
    """Ctrl+R, « y » (comme la Chasse shiny légendaire), puis attend le retour sur la carte. True si la carte (équipe en haut à gauche) est de retour."""
    st = cfg.snapshot()
    ui_set(action="Reset du jeu (Ctrl+R, Y) : retour à la dernière sauvegarde...")
    legend.press_combo(RESET_KEY)
    legend._wait(RESET_CONFIRM_DELAY * st["scale"])
    legend._tap(RESET_CONFIRM_KEY, st["reset_wait"])
    end = time.perf_counter() + HONEY_AFTER_RESET_MAX
    while time.perf_counter() < end:
        check_stop()
        if gh.overworld(gh._grab()):
            return True
        time.sleep(0.25)
    return False


def run() -> None:
    c = _cfg()
    ui_set(state="run", title="Chasse herbes miel", label="Rencontres", value=0, total=HONEY_MAX_ENCOUNTERS,
           footer="", phase=None, p_total=None, mirror=False, show_count=True, steps_per_egg=1, ivs=None, iv_head=None)
    print(f"Démarrage dans {HONEY_START_DELAY:.0f} secondes... place-toi dans les herbes, jeu au premier plan, miel dans le sac (le perso ne bougera pas).")
    log(f"Chasse herbes miel : séquence {KEYS['inv']}, {KEYS['a']}, {KEYS['a']} ; attente du combat {HONEY_BATTLE_WAIT:.0f}s")
    gh._wait(HONEY_START_DELAY)
    rgb = gh._grab()
    if not gh.overworld(rgb):
        save_debug("miel_depart")
        raise SystemExit("Je ne vois pas l'équipe en haut à gauche (carte non affichée ?) : je n'envoie rien. Voir ./debug/.")
    n, misses, since, resets = 0, 0, 0, 0                         # since = essais depuis le dernier reset
    chrono = _Chrono()
    STAR_STATS.update(fast=0, full=0)
    RECOVER_STATS.clear()
    try:
        _loop(c, chrono, n, misses, since, resets)
    finally:
        if chrono.n:
            print("Temps : " + chrono.text())
            log("Chasse herbes miel, temps : " + chrono.text())
        if RECOVER_STATS:
            print("Débloqué tout seul : " + _recover_text())


def _loop(c, chrono, n, misses, since, resets) -> None:
    in_row = 0                                                    # déblocages de suite sans rencontre normale
    while n < HONEY_MAX_ENCOUNTERS:
        check_stop()
        c = _cfg()                                                # relu à chaque tour : les réglages du HUD s'appliquent tout de suite
        ui_set(action=f"Rencontre {n + 1} : {KEYS['inv'].upper()}, {KEYS['a'].upper()}, {KEYS['a'].upper()}...")
        _wait_map_settled(c)                                      # carte bien posée : le I n'est plus perdu (PC lent, VM)
        t0 = time.perf_counter()
        _honey_sequence()
        t1 = time.perf_counter()
        chrono.add("seq", t1 - t0)
        battle = _wait_battle(c)
        t2 = time.perf_counter()
        chrono.add("intro", t2 - t1)
        if not battle:
            chrono.cur = {}
            misses += 1
            log(f"Chasse herbes miel : pas de combat après la séquence ({misses}/{HONEY_MAX_MISSES})")
            _settle_more()
            if misses >= HONEY_MAX_MISSES:
                save_debug("miel_pas_de_combat")
                notify("alert")
                raise SystemExit(f"Aucun combat après {misses} séquences {KEYS['inv'].upper()}, {KEYS['a'].upper()}, {KEYS['a'].upper()} de suite (plus de miel ? mauvais objet sélectionné ? "
                                 "pauses trop courtes ?) : je m'arrête. Voir ./debug/ ; réglage : HONEY_PAUSE_I / _E1 / _E2.")
            ui_set(action=f"Pas de combat ({misses}/{HONEY_MAX_MISSES}) : je referme et je réessaie")
            in_row += 1
            if in_row > HONEY_RECOVER_IN_ROW:
                save_debug("miel_trop_de_deblocages")
                notify("alert")
                raise SystemExit(f"{in_row - 1} déblocages de suite sans rencontre normale : je m'arrête (voir ./debug/).")
            if _recover_or_stop(c, "pas de combat", n, "Écran ni carte ni combat reconnu après la séquence, déblocage impossible : je m'arrête (voir ./debug/).",
                                "miel_ecran_inconnu"):
                return
            continue
        misses = 0
        ui_set(action=f"Rencontre {n + 1} : recherche de l'étoile...")
        star = _find_star(c)
        t3 = time.perf_counter()
        chrono.add("star", t3 - t2)
        if star:
            _announce_shiny(n)
            return
        ui_set(action=f"Rencontre {n + 1} : pas de shiny, fuite...")
        fled = gh.flee_to_map(c, lambda: _find_star(c), "miel", strict=False)
        if fled == "failed":                                              # fuite sans effet ou carte pas revue : on essaie de se débloquer
            in_row += 1
            if in_row > HONEY_RECOVER_IN_ROW:
                save_debug("miel_trop_de_deblocages")
                notify("alert")
                raise SystemExit(f"{in_row - 1} déblocages de suite sans rencontre normale : je m'arrête (voir ./debug/).")
            if _recover_or_stop(c, "fuite ratée", n, "Fuite ou retour sur la carte impossible, déblocage raté : je m'arrête (voir ./debug/).",
                                "miel_retour_carte"):
                return
        else:
            in_row = 0
        if fled == "shiny":      # combat double : étoile vue entre deux essais de fuite
            _announce_shiny(n)
            return
        chrono.add("flee", gh.FLEE_TIMES["flee"])
        chrono.add("back", gh.FLEE_TIMES["back"])
        chrono.done()
        n += 1
        print(f"Rencontre {n} : pas de shiny, fuite.")
        if HONEY_TIMING_EVERY and n % int(HONEY_TIMING_EVERY) == 0:
            print("Temps : " + chrono.text())
        log(f"Chasse herbes miel : rencontre {n} fuie")
        ui_set(value=n, action=f"{n} rencontre(s) fuie(s)")
        since += 1
        if HONEY_RESET_EVERY > 0 and since >= HONEY_RESET_EVERY:       # relu à chaque tour : réglable en direct dans le HUD
            if not _reset_game():
                if _recover_or_stop(c, "après reset", n, "Carte non revue après le reset (Ctrl+R, Y), déblocage raté : je m'arrête. Voir ./debug/ ; "
                                    "réglages : onglet Reset (attente, envoi de Ctrl+R) ou HONEY_AFTER_RESET_MAX.", "miel_reset_carte"):
                    return
            since, resets = 0, resets + 1
            print(f"Reset n°{resets} fait après {n} rencontres : le miel est rendu.")
            log(f"Chasse herbes miel : reset n°{resets} après {n} rencontres")
            ui_set(action=f"Reset n°{resets} fait : on continue")
    ui_set(state="done", title="Limite de rencontres atteinte")
    print(f"{HONEY_MAX_ENCOUNTERS} rencontres sans shiny : j'arrête.")
    notify("done")


def test_sequence() -> None:
    """--honey-test : joue I, E, E une seule fois et dit si l'écran de combat apparaît (ne cherche pas l'étoile, ne fuit pas)."""
    c = _cfg()
    print(f"Test dans 3 secondes : jeu visible, sur la carte, miel dans le sac. Je vais envoyer {KEYS['inv'].upper()}, {KEYS['a'].upper()}, {KEYS['a'].upper()} UNE fois.")
    time.sleep(3)
    if not gh.overworld(gh._grab()):
        raise SystemExit("Je ne vois pas l'équipe en haut à gauche (carte non affichée ?) : je n'envoie rien.")
    t0 = time.perf_counter()
    _honey_sequence()
    ok = _wait_battle(c)
    dt = time.perf_counter() - t0
    if ok:
        print(f"Combat détecté {dt:.1f} s après le début de la séquence. Étoile : "
              f"{'OUI' if gh.battle_stars(gh._grab(), c) else 'non'} (le combat reste ouvert, rien d'autre n'est envoyé).")
    else:
        save_debug("miel_test")
        print(f"Aucun combat en {HONEY_BATTLE_WAIT:.0f} s. Capture dans ./debug/ : regarde où l'écran est resté "
              "(inventaire encore ouvert = augmente HONEY_PAUSE_I / _E1 / _E2).")
