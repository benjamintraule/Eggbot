"""Tests sans jeu : Chasse herbes miel, Achat miel et vérification des pas par les croix (Chasse herbes). python tests/test_honey.py"""
import os, sys, tempfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for name in ("win32gui", "win32con", "win32ui", "win32api", "pygetwindow", "pydirectinput", "pyautogui", "keyboard", "winsound"):
    try:
        __import__(name)
    except Exception:
        sys.modules[name] = mock.MagicMock()
sys.modules["keyboard"].is_pressed = lambda *a, **k: False          # sinon le clavier simulé répondrait « touche Stop appuyée »
os.environ.setdefault("EGGBOT_TEST", "1")
os.environ.setdefault("EGGBOT_DATA_DIR", tempfile.mkdtemp(prefix="eggbot_honey_"))
os.environ.setdefault("EGGBOT_NO_DEFAULTS", "1")

import numpy as np                                                  # noqa: E402
from eggbot import config as C, grasshunt as gh, honeyhunt, buyhoney, modes   # noqa: E402

bad = []


def check(ok, msg):
    print(("OK    " if ok else "ECHEC ") + msg)
    if not ok:
        bad.append(msg)


# ---- modes et touches
check(modes.get("honey") is not None and modes.get("buyhoney") is not None, "modes « Chasse herbes miel » et « Achat miel » présents")
check(modes.get("honey").group == "hunt" and modes.get("buyhoney").group == "tools", "groupes : miel = CHASSE, achat = TEST/OUTILS")
check(C.KEYS["inv"] == "i" and C.SCAN_TO_NAME.get(23) == "i", "touche I connue (inventaire)")

# ---- Achat miel : E, Bas, E, E puis pause de boucle
sent = []
with mock.patch.object(buyhoney, "key_press", lambda k: sent.append(k)), mock.patch.object(buyhoney, "_wait", lambda s: None):
    buyhoney._cycle()
check(sent == ["e", "down", "e", "e"], f"Achat miel : séquence E, Bas, E, E {sent}")

# ---- Chasse herbes miel : I, E, E ; pas d'étoile -> fuite ; puis étoile -> arrêt
sent.clear()
state = {"enc": 0, "fled": 0}
img = np.zeros((10, 10, 3), np.uint8)


def fake_stars(rgb, c):
    return ["star"] if state["enc"] >= 2 else []


def fake_flee(c):
    state["fled"] += 1
    return True


def fake_back(c):
    state["enc"] += 1
    return True


with mock.patch.object(honeyhunt, "key_press", lambda k: sent.append(k)), mock.patch.object(gh, "_wait", lambda s: None), \
        mock.patch.object(gh, "_grab", lambda: img), mock.patch.object(gh, "overworld", lambda rgb: True), \
        mock.patch.object(gh, "battle_menu", lambda rgb, c: True), mock.patch.object(gh, "battle_stars", fake_stars), \
        mock.patch.object(gh, "_flee", fake_flee), mock.patch.object(gh, "_back_to_map", fake_back), \
        mock.patch.object(honeyhunt, "save_debug", lambda *a, **k: None), mock.patch.object(honeyhunt, "notify", lambda *a, **k: None):
    honeyhunt.run()
check(sent[:3] == ["i", "e", "e"] and len(sent) == 9, f"Miel : 3 rencontres = 3 x (I, E, E) {sent}")
check(state["fled"] == 2, f"Miel : 2 fuites puis arrêt sur l'étoile (fuites : {state['fled']})")

# ---- Chasse herbes miel : reset (Ctrl+R, y) tous les N essais
sent.clear()
state.update(enc=0, fled=0)
calls = []


def fake_stars5(rgb, c):
    return ["star"] if state["enc"] >= 5 else []


with mock.patch.object(honeyhunt, "key_press", lambda k: sent.append(k)), mock.patch.object(gh, "_wait", lambda s: None), \
        mock.patch.object(gh, "_grab", lambda: img), mock.patch.object(gh, "overworld", lambda rgb: True), \
        mock.patch.object(gh, "battle_menu", lambda rgb, c: True), mock.patch.object(gh, "battle_stars", fake_stars5), \
        mock.patch.object(gh, "_flee", fake_flee), mock.patch.object(gh, "_back_to_map", fake_back), \
        mock.patch.object(honeyhunt.legend, "press_combo", lambda k: calls.append(("combo", k))), \
        mock.patch.object(honeyhunt.legend, "_wait", lambda s: None), mock.patch.object(honeyhunt.legend, "_tap", lambda k, p: calls.append(("tap", k))), \
        mock.patch.object(honeyhunt, "HONEY_RESET_EVERY", 2), \
        mock.patch.object(honeyhunt, "save_debug", lambda *a, **k: None), mock.patch.object(honeyhunt, "notify", lambda *a, **k: None):
    honeyhunt.run()
check(calls == [("combo", "ctrl+r"), ("tap", "y")] * 2, f"Miel : reset Ctrl+R puis Y après le 2e et le 4e essai (6 rencontres) {calls}")
check(state["fled"] == 5, f"Miel : 5 fuites, puis arrêt sur le shiny (fuites : {state['fled']})")
check(C.HONEY_RESET_EVERY == 100, "Miel : reset tous les 100 essais par défaut")

# ---- Chasse herbes : vérification d'un pas avec les croix d'étincelles
geo = gh.Geo(gh._cfg(), 2347, 1350)
pb = np.array([[800, 600], [955, 640], [840, 730], [1010, 790], [1100, 610]], float)       # croix irrégulières (une grille régulière serait ambiguë)
moved = pb + np.array([-geo.tw, 0.0])                                # le perso va à droite : le décor défile vers la gauche
check(gh._moved_by_points(pb, moved, "right", geo) is True, "croix décalées d'une case : pas réussi")
check(gh._moved_by_points(pb, pb.copy(), "right", geo) is False, "croix aux mêmes endroits : pas bloqué")
check(gh._moved_by_points(pb[:1], pb[:1], "right", geo) is None, "trop peu de croix : indécis")

print("\nRÉSULTAT : " + ("tout est bon" if not bad else f"{len(bad)} échec(s) : {bad}"))
sys.exit(1 if bad else 0)
