"""Chasse herbes miel : déblocage automatique (honeyhunt._recover) et reconnaissance des écrans (screens.what).
Un faux jeu joue des scénarios : menu resté ouvert, dialogue imprévu, fuite ratée, shiny pendant un déblocage, jeu perdu, arrêt demandé.
Sans jeu ni Windows.   Lancer :  python tests/test_honey_recover.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
from unittest import mock  # noqa: E402

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from eggbot import grasshunt as gh, honeyhunt as H, screens  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  ECHEC ") + msg)
    if not cond:
        FAILS.append(msg)


# ---------------------------------------------------------------- 1) écrans réels, à toutes les tailles de fenêtre (720p -> 4K)
DATA = os.path.join(_mocks.ROOT, "tests", "data")
EXPECT = {"dialogue_its_you.webp": "dialog", "oh_frame.webp": "dialog", "iv_page_ectoplasma.png": "unknown",
          "no_oh_frame.webp": "unknown", "reference_frame.png": "map",
          "battle_double.webp": "battle"}       # vrai combat double (2 Leuphorie, neige), envoyé par l'utilisateur le 01/12
for name, exp in EXPECT.items():
    im = Image.open(os.path.join(DATA, name)).convert("RGB")
    got = []
    for h in (720, 1080, 1440, 2160):
        small = im.resize((round(im.width * h / im.height), h))
        ref = small.resize((round(small.width * 1350 / h), 1350))       # comme grab_window : ramené au repère de référence
        got.append(screens.what(np.asarray(ref)))
    check(all(g == exp for g in got), f"{name} -> {exp} à 720p, 1080p, 1440p, 4K ({got})")
check(screens.what(np.zeros((1350, 2372, 3), np.uint8)) == "black", "écran noir -> black")

# combat double réel : aucune fausse étoile (texte jaune « N. » / « PV », petits carrés blancs, neige), et une vraie étoile est trouvée
import cv2  # noqa: E402
bat = Image.open(os.path.join(DATA, "battle_double.webp")).convert("RGB")
bat = np.asarray(bat.resize((round(bat.width * 1350 / bat.height), 1350))).copy()
check(gh.battle_stars(bat) == [], f"combat double sans shiny : aucune étoile vue ({gh.battle_stars(bat)})")
star = np.array([[450, 311], [464, 325], [450, 339], [436, 325]])          # étoile (couleur exacte) à côté du 2e nom
cv2.fillPoly(bat, [star], (255, 208, 72))
check(len(gh.battle_stars(bat)) == 1 and screens.what(bat) == "battle", "combat double avec une étoile à côté du 2e nom : SHINY vu")
# la page IV a un fond sombre en bas, mais texturé : ce n'est PAS un dialogue (sinon le bot appuierait sur E dedans)
check(screens.what(np.asarray(Image.open(os.path.join(DATA, "iv_page_ectoplasma.png")).convert("RGB"))) != "dialog",
      "page IV : pas prise pour un dialogue")


# ---------------------------------------------------------------- 2) faux jeu pour le déblocage
class FakeGame:
    """Écrans successifs du jeu ; chaque touche fait passer à l'écran suivant de son script."""

    def __init__(self, screens_seq, star_on=None):
        self.seq = list(screens_seq)
        self.keys = []
        self.star_on = star_on or set()

    @property
    def cur(self):
        return self.seq[0] if self.seq else "map"

    def press(self, key):
        self.keys.append(key)
        if len(self.seq) > 1:
            self.seq.pop(0)

    def flee(self, c, find_star, tag, tries=3, strict=True):
        self.keys.append("FUITE")
        if len(self.seq) > 1:
            self.seq.pop(0)
        return "fled"


def run_recover(game, max_s=3.0):
    with mock.patch.object(screens, "what", lambda rgb, c=None: game.cur), \
            mock.patch.object(gh, "_grab", lambda: np.zeros((4, 4, 3), np.uint8)), \
            mock.patch.object(gh, "battle_stars", lambda rgb, c=None: [(1, 1, 1)] if game.cur in game.star_on else []), \
            mock.patch.object(gh, "flee_to_map", game.flee), mock.patch.object(gh, "_wait", lambda s: None), \
            mock.patch.object(gh, "check_stop", lambda: None), mock.patch.object(H, "check_stop", lambda: None), \
            mock.patch.object(H, "key_press", game.press), mock.patch.object(H, "save_debug", lambda tag: None), \
            mock.patch.object(H, "ui_set", lambda **k: None), mock.patch.object(H, "log", lambda *a: None), \
            mock.patch.object(H, "_find_star", lambda c: [(1, 1, 1)] if game.cur in game.star_on else []), \
            mock.patch.object(H, "HONEY_RECOVER_MAX_S", max_s):
        return H._recover(H._cfg(), "test")


g = FakeGame(["unknown", "unknown", "map"])
r = run_recover(g)
check(r == "map" and g.keys == ["x", "x"], f"menu resté ouvert : 2x Retour (X) puis carte ({r}, touches {g.keys})")
check("e" not in g.keys, "jamais E sur un écran inconnu (menu Start : « Sauver » / « Quitter »)")

g = FakeGame(["dialog", "dialog", "map"])
r = run_recover(g)
check(r == "map" and g.keys == ["e", "e"], f"dialogue imprévu : E jusqu'à la carte ({r}, touches {g.keys})")

g2 = FakeGame(["battle", "map"])
r = run_recover(g2)
check(r == "map" and g2.keys == ["FUITE"], f"combat arrivé en retard, pas d'étoile : fuite puis carte ({r}, {g2.keys})")

g = FakeGame(["battle", "map"], star_on={"battle"})
r = run_recover(g)
check(r == "shiny" and g.keys == [], f"combat avec étoile pendant un déblocage : SHINY, aucune touche envoyée ({r}, {g.keys})")

g = FakeGame(["dialog", "map"], star_on={"dialog"})
r = run_recover(g)
check(r == "shiny" and g.keys == [], f"étoile visible pendant un message de combat : SHINY, pas de E ({r}, {g.keys})")

g = FakeGame(["map"], star_on={"map"})
r = run_recover(g)
check(r == "map", f"sur la carte, l'étoile d'un Pokémon de MON équipe n'est pas prise pour un shiny sauvage ({r})")

g = FakeGame(["unknown"])
r = run_recover(g, max_s=0.2)
check(r == "lost" and len(g.keys) == H.HONEY_RECOVER_MAX_BACK, f"écran jamais reconnu : {len(g.keys)} appuis sur X au plus, puis abandon ({r})")


def stop_now():
    raise SystemExit("Arrêt demandé")


g = FakeGame(["unknown", "map"])
try:
    with mock.patch.object(H, "check_stop", stop_now), mock.patch.object(screens, "what", lambda rgb, c=None: g.cur), \
            mock.patch.object(gh, "_grab", lambda: np.zeros((4, 4, 3), np.uint8)), mock.patch.object(H, "ui_set", lambda **k: None), \
            mock.patch.object(H, "log", lambda *a: None):
        H._recover(H._cfg(), "test")
    stopped = False
except SystemExit as e:
    stopped = "Arrêt demandé" in str(e)
check(stopped and not g.keys, "Stop / F12 pendant un déblocage : arrêt immédiat, aucune touche")


# ---------------------------------------------------------------- 3) le mode complet : une fuite ratée ne l'arrête plus
out = []
state = {"enc": 0}


def battle_menu(rgb, c=None):
    return True


def flee(c, fs, tag, tries=3, strict=True):
    state["enc"] += 1
    gh.FLEE_TIMES.update(flee=0.1, back=0.1)
    return "failed" if state["enc"] == 2 else "fled"          # la 2e fuite rate


with mock.patch.object(H, "print", lambda *a, **k: out.append(" ".join(map(str, a)))), \
        mock.patch.object(H, "log", lambda *a: None), mock.patch.object(H, "ui_set", lambda **k: None), \
        mock.patch.object(H, "key_press", lambda k: None), mock.patch.object(H, "check_stop", lambda: None), \
        mock.patch.object(gh, "check_stop", lambda: None), mock.patch.object(H, "save_debug", lambda t: None), \
        mock.patch.object(gh, "_grab", lambda: np.zeros((4, 4, 3), np.uint8)), mock.patch.object(gh, "overworld", lambda r: True), \
        mock.patch.object(gh, "battle_menu", battle_menu), mock.patch.object(gh, "battle_stars", lambda r, c=None: []), \
        mock.patch.object(gh, "flee_to_map", flee), mock.patch.object(H, "_recover", lambda c, why: (H.RECOVER_STATS.__setitem__(why, 1), "map")[1]), \
        mock.patch.object(H, "_find_star", lambda c: []), mock.patch.object(gh, "_wait", lambda s: None), \
        mock.patch.object(H, "HONEY_MAX_ENCOUNTERS", 5), mock.patch.object(H, "HONEY_START_DELAY", 0), mock.patch.object(H, "HONEY_RESET_EVERY", 0):
    H.run()
check(any("Débloqué tout seul (fuite ratée)" in l for l in out), "fuite ratée en plein mode : débloqué, le mode continue")
check(any("5 rencontres sans shiny" in l for l in out), "le mode va jusqu'au bout malgré la fuite ratée")
check(any(l.startswith("Débloqué tout seul : 1 fois") for l in out), "bilan : « Débloqué tout seul : 1 fois (...) »")

print("\nRÉSULTAT :", "tout est bon" if not FAILS else f"{len(FAILS)} échec(s) : {FAILS}")
sys.exit(1 if FAILS else 0)
