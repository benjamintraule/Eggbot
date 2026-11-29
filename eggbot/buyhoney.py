"""Mode « Achat miel » (onglet IV · CENTRE).

Le perso reste IMMOBILE devant le vendeur (Centre Pokémon). Boucle sans fin :
    E, Bas, E, E   puis on recommence
avec une pause réglable après CHAQUE touche + une pause entre deux séquences (BUYHONEY_PAUSE_LOOP) (HUD : onglet « Achat » de la page du mode, ou BUYHONEY_* dans config.py).
Aucune lecture d'écran : le bot ne fait qu'envoyer les touches. Arrêt : bouton Stop du HUD, F12, ou la limite BUYHONEY_MAX_CYCLES (0 = illimité).
Les pauses sont relues à CHAQUE touche : tu peux les changer pendant que le bot tourne.
"""
import time

from .config import *      # noqa: F401,F403
from .logger import log, notify
from .ui import print, ui_set      # noqa: A004
from .winio import check_stop, key_press


def _wait(seconds: float) -> None:
    """Pause découpée en petits morceaux : Stop / Pause réagissent tout de suite."""
    end = time.perf_counter() + max(0.0, seconds)
    while True:
        check_stop()
        left = end - time.perf_counter()
        if left <= 0:
            return
        time.sleep(min(0.05, left))


def _tap(key: str, pause_name: str) -> None:
    check_stop()
    key_press(key)
    _wait(globals()[pause_name])                  # relu à chaque appui (réglage HUD appliqué en direct)


def _cycle() -> None:
    """E, Bas, E, E."""
    _tap(KEYS["a"], "BUYHONEY_PAUSE_E1")
    _tap(KEYS["down"], "BUYHONEY_PAUSE_DOWN")
    _tap(KEYS["a"], "BUYHONEY_PAUSE_E2")
    _tap(KEYS["a"], "BUYHONEY_PAUSE_E3")


def run() -> None:
    seq = f"{KEYS['a'].upper()}, {KEYS['down'].upper()}, {KEYS['a'].upper()}, {KEYS['a'].upper()}"
    total = BUYHONEY_MAX_CYCLES if BUYHONEY_MAX_CYCLES > 0 else None
    ui_set(state="run", title="Achat miel", label="Achats", value=0, total=total,
           footer="", phase=None, p_total=None, mirror=False, show_count=True, steps_per_egg=1, ivs=None, iv_head=None)
    print(f"Démarrage dans {BUYHONEY_START_DELAY:.0f} secondes... place-toi devant le vendeur, jeu au premier plan (le perso ne bougera pas).")
    log(f"Achat miel : séquence {seq} en boucle")
    _wait(BUYHONEY_START_DELAY)
    n = 0
    while BUYHONEY_MAX_CYCLES <= 0 or n < BUYHONEY_MAX_CYCLES:       # relu à chaque tour : la limite se change aussi en direct
        check_stop()
        ui_set(action=f"Achat {n + 1} : {seq}")
        _cycle()
        n += 1
        ui_set(value=n, action=f"{n} achat(s) effectué(s) : pause avant la suivante")
        _wait(BUYHONEY_PAUSE_LOOP)                                   # pause entre deux séquences (relue à chaque tour)
        if n % 50 == 0:
            log(f"Achat miel : {n} séquences jouées")
    ui_set(state="done", title="Limite d'achats atteinte")
    print(f"{n} séquences {seq} jouées : j'arrête.")
    notify("done")
