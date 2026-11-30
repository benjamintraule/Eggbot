"""Fuite en chasse (herbes miel / herbes) : combat double où le menu de combat REVIENT après le 1er clic sur FUITE.
Rejoue la session du 30/11 (arrêt « Retour sur la carte non reconnu après la fuite » sur 2 Salamèche). Sans jeu ni Windows.
Lancer :  python tests/test_fuite.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
from unittest import mock  # noqa: E402

from eggbot import grasshunt as G, speedread  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  ECHEC ") + msg)
    if not cond:
        FAILS.append(msg)


C = {"star_samples": 2, "star_gap": 0.0, "gpoll": 0.0}


def scenario(back_results, menu_after, star_after=False):
    """back_results : résultats successifs de _back_to_map ; menu_after : le menu de combat est-il visible quand le retour échoue."""
    flees = []
    with mock.patch.object(G, "_flee", side_effect=lambda c: flees.append(1) or True), \
         mock.patch.object(G, "_back_to_map", side_effect=list(back_results)), \
         mock.patch.object(G, "battle_menu", return_value=menu_after), \
         mock.patch.object(G, "_grab", return_value=None), \
         mock.patch.object(G, "_wait"), mock.patch.object(G, "save_debug"), mock.patch.object(G, "notify"), \
         mock.patch.object(G, "ui_set"), mock.patch.object(G, "log"):
        try:
            res = G.flee_to_map(C, lambda: star_after, "test")
        except SystemExit as e:
            res = f"arrêt : {e}"
    return res, len(flees)


res, n = scenario([True], False)
check(res == "fled" and n == 1, "combat simple : une fuite suffit")
res, n = scenario([False, True], True)
check(res == "fled" and n == 2, f"combat double : le menu revient -> 2e fuite, la chasse continue ({res}, {n} clics)")
res, n = scenario([False, True], True, star_after=True)
check(res == "shiny" and n == 1, "étoile apparue entre deux essais (2e Pokémon en retard) : shiny, on ne fuit pas")
res, n = scenario([False, False, False], True)
check(res.startswith("arrêt") and n == 3, "menu toujours là après 3 fuites : arrêt propre")
res, n = scenario([False], False)
check(res.startswith("arrêt") and n == 1, "écran inconnu (ni carte ni combat) : arrêt tout de suite, sans insister")

# surveillance de la vitesse : plus d'image debug quand le badge est caché (combat)
with mock.patch.object(speedread, "detect", return_value={"speed": None, "state": "hud", "score": 0.0, "badge": None}), \
     mock.patch.object(speedread, "analyse") as an, mock.patch.object(speedread, "log"):
    st = {"pending": None, "count": 0}
    for _ in range(10):
        speedread._WATCH["dbg_t"] = 0
        speedread._watch_tick(None, st)
check(not an.called, "badge de vitesse caché pendant un combat : aucune image debug enregistrée")

print("\nRÉSULTAT :", "tout est bon" if not FAILS else f"{len(FAILS)} échec(s) : {FAILS}")
sys.exit(1 if FAILS else 0)
