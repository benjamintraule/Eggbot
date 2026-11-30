"""Mode « Chasse herbes miel ».

Le perso reste IMMOBILE (il n'est jamais déplacé par ce mode). Boucle :
  I (inventaire), E (choisir le miel), E (confirmer)  -> l'écran de combat apparaît
  -> on cherche l'étoile jaune à côté du nom des Pokémon adverses (en haut à gauche), comme dans la Chasse shiny herbes :
       * étoile = SHINY : le bot s'arrête, le combat reste ouvert, tu reprends la main ;
       * pas d'étoile : il clique sur FUITE, attend le retour sur la carte et recommence I, E, E.
Tous les HONEY_RESET_EVERY essais (100 par défaut ; 0 = jamais) le bot RESET le jeu : RESET_KEY (Ctrl+R), « y », attente du retour sur la carte. Le jeu recharge
la dernière sauvegarde, donc le miel dépensé depuis est rendu : SAUVEGARDE le jeu sur place, avec ton miel dans le sac, avant de lancer le mode.
Dans le doute (combat jamais vu après plusieurs séquences, fuite sans effet, écran non reconnu) le bot s'arrête avec une capture dans ./debug/ :
il n'envoie jamais de touches au hasard.

La détection du combat, de l'étoile et la fuite sont celles de la Chasse shiny herbes (grasshunt.py) : mêmes zones (SHUNT_*), même bouton FUITE
(GRASS_FLEE_BUTTON / GRASS_FLEE_METHODS / GRASS_FLEE_KEYS / GRASS_FLEE_TIMEOUT / GRASS_DISMISS_EVERY).
Réglages propres au miel : HONEY_* dans config.py (ou dans le HUD, onglet « Miel »).

Test sans fuir : python egg_bot.py --honey-test   -> joue I, E, E une fois et dit si le combat apparaît (rien d'autre n'est envoyé).
"""
import time

from .config import *      # noqa: F401,F403
from .logger import log, notify
from .ui import print, ui_set      # noqa: A004
from .vision import save_debug
from .winio import check_stop, key_press
from . import grasshunt as gh, legend, legend_cfg as cfg


def _cfg() -> dict:
    """Réglages de la Chasse herbes (combat, fuite) + ceux du miel."""
    c = dict(gh._cfg())
    c.update(star_samples=HONEY_STAR_SAMPLES, star_window=HONEY_STAR_WINDOW, star_gap=HONEY_STAR_GAP)
    return c


def _tap(key: str, pause: float) -> None:
    check_stop()
    key_press(key)
    gh._wait(pause)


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


def _find_star(c) -> list:
    """Cherche l'étoile : jamais moins de HONEY_STAR_SAMPLES captures ET jamais moins de HONEY_STAR_WINDOW secondes après l'apparition du menu
    (le 2e Pokémon d'un double, ou l'étoile elle-même, peut apparaître un peu après). Un shiny raté est irrécupérable."""
    t0 = time.perf_counter()
    k = 0
    while True:
        stars = gh.battle_stars(gh._grab(), c)
        k += 1
        if stars:
            return stars
        if k >= max(1, c["star_samples"]) and time.perf_counter() - t0 >= c["star_window"]:
            return []
        gh._wait(c["star_gap"])


def _recover_to_map(c) -> bool:
    """Après une séquence sans combat : un message ou l'inventaire est peut-être resté ouvert. On referme avec Retour (X), au plus 4 fois,
    en regardant la carte entre chaque appui. True si la carte (équipe en haut à gauche) est de retour."""
    for _i in range(5):
        rgb = gh._grab()
        if gh.battle_menu(rgb, c):
            return True                                           # le combat est finalement arrivé en retard : on le traitera
        if gh.overworld(rgb):
            return True
        _tap(KEYS["b"], 0.5)
    rgb = gh._grab()
    return gh.battle_menu(rgb, c) or gh.overworld(rgb)


def _reset_game() -> bool:
    """Ctrl+R, « y » (comme les modes Reset légendaire), puis attend le retour sur la carte. True si la carte (équipe en haut à gauche) est de retour."""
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
    while n < HONEY_MAX_ENCOUNTERS:
        check_stop()
        c = _cfg()                                                # relu à chaque tour : les réglages du HUD s'appliquent tout de suite
        ui_set(action=f"Rencontre {n + 1} : {KEYS['inv'].upper()}, {KEYS['a'].upper()}, {KEYS['a'].upper()}...")
        _honey_sequence()
        if not _wait_battle(c):
            misses += 1
            log(f"Chasse herbes miel : pas de combat après la séquence ({misses}/{HONEY_MAX_MISSES})")
            if misses >= HONEY_MAX_MISSES:
                save_debug("miel_pas_de_combat")
                notify("alert")
                raise SystemExit(f"Aucun combat après {misses} séquences {KEYS['inv'].upper()}, {KEYS['a'].upper()}, {KEYS['a'].upper()} de suite (plus de miel ? mauvais objet sélectionné ? "
                                 "pauses trop courtes ?) : je m'arrête. Voir ./debug/ ; réglage : HONEY_PAUSE_I / _E1 / _E2.")
            ui_set(action=f"Pas de combat ({misses}/{HONEY_MAX_MISSES}) : je referme et je réessaie")
            if not _recover_to_map(c):
                save_debug("miel_ecran_inconnu")
                notify("alert")
                raise SystemExit("Écran ni carte ni combat reconnu après la séquence : je m'arrête sans rien faire d'autre (voir ./debug/).")
            continue
        misses = 0
        ui_set(action=f"Rencontre {n + 1} : recherche de l'étoile...")
        if _find_star(c):
            try:
                save_debug("shiny_miel")
            except Exception:
                pass
            msg = f"SHINY TROUVÉ ! (rencontre {n + 1}). Je m'arrête : le combat reste ouvert."
            print("\n=== " + msg + " ===")
            log("Chasse herbes miel : " + msg)
            ui_set(state="done", title="SHINY TROUVÉ !", action=msg)
            notify("jackpot")
            return
        ui_set(action=f"Rencontre {n + 1} : pas de shiny, fuite...")
        if gh.flee_to_map(c, lambda: _find_star(c), "miel") == "shiny":      # combat double : étoile vue entre deux essais de fuite
            try:
                save_debug("shiny_miel")
            except Exception:
                pass
            msg = f"SHINY TROUVÉ ! (rencontre {n + 1}). Je m'arrête : le combat reste ouvert."
            print("\n=== " + msg + " ===")
            log("Chasse herbes miel : " + msg)
            ui_set(state="done", title="SHINY TROUVÉ !", action=msg)
            notify("jackpot")
            return
        n += 1
        print(f"Rencontre {n} : pas de shiny, fuite.")
        log(f"Chasse herbes miel : rencontre {n} fuie")
        ui_set(value=n, action=f"{n} rencontre(s) fuie(s)")
        since += 1
        if HONEY_RESET_EVERY > 0 and since >= HONEY_RESET_EVERY:       # relu à chaque tour : réglable en direct dans le HUD
            if not _reset_game():
                save_debug("miel_reset_carte")
                notify("alert")
                raise SystemExit("Carte non revue après le reset (Ctrl+R, Y) : je m'arrête. Voir ./debug/ ; réglages : onglet Reset (attente, envoi de Ctrl+R) ou HONEY_AFTER_RESET_MAX.")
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
