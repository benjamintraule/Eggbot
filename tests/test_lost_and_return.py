"""Retour au départ depuis la place « devant le monsieur », appui vérifié après « oeuf reçu », reset de secours du Breed express.
    python tests/test_lost_and_return.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
from unittest import mock  # noqa: E402

from eggbot import movement, session  # noqa: E402

FAILS = []
TARGETS = {"egg": {"x": 1071.0, "y": 608.0, "face": "left"}, "ride": {"x": 386.5, "y": 600.5}, "ride_aside": {"x": 405.0, "y": 608.0}}


def check(name, ok, detail=""):
    print(("OK    " if ok else "ECHEC ") + name + (" " + str(detail) if detail else ""))
    if not ok:
        FAILS.append(name)


def _common():
    return [mock.patch.object(movement.time, "sleep", lambda *_: None), mock.patch.object(movement, "_hatch_on_the_way", lambda: False),
            mock.patch.object(movement, "check_stop", lambda: None), mock.patch.object(movement, "load_targets", lambda: TARGETS),
            mock.patch.object(movement, "_SPEED_MEMO", 3733.0), mock.patch.object(movement, "save_debug", lambda *a, **k: None),
            mock.patch.object(movement, "go_home", lambda: calls.append("MUR"))]


# ---------------------------------------------------------------- 1) retour au départ : le monsieur est vu à ~666 px de sa colonne
SCORE = 0.70


def run_return(corridor):
    global man, calls
    man, calls = [1052.5, 600.5], []

    def locate(with_score=True, **_k):
        return (tuple(man), SCORE)

    def fake_hold(key, secs, **_k):
        calls.append((key, round(secs, 3)))
        d = 3733.0 * secs
        if key == movement.KEYS["right"]:
            man[0] -= d
        elif key == movement.KEYS["left"]:
            man[0] += d
    ps = _common() + [mock.patch.object(movement, "hold", fake_hold)]
    for p in ps:
        p.start()
    try:
        ok = movement.goto("ride", blind_dir="right", axis_first="x", locate=locate, corridor=corridor, max_steps=40)
    finally:
        for p in ps:
            p.stop()
    return ok, list(calls)


with mock.patch.object(movement, "load_targets", lambda: TARGETS):
    corr = movement._return_corridor()
check("couloir de retour calculé", corr is not None and corr[0] < 386.5 and corr[1] > 1071 and corr[2] <= 600.5 <= corr[3], corr)
ok_new, c_new = run_return(corr)
check("retour : arrivé au départ", ok_new and abs(man[0] - 386.5) <= movement.RIDE_TOLERANCE_PX, f"man={round(man[0])}")
check("retour : pas de mur, 1er appui = grand pas direct (plus de pas aveugles)", "MUR" not in c_new and c_new[0][1] > 0.1, c_new)
check("retour : peu d'appuis", len(c_new) <= 4, c_new)
SCORE = 0.70
ok_low, c_low = None, None
_save = run_return
def run_return_score(corr, score):
    global SCORE
    SCORE = score
    try:
        return _save(corr)
    finally:
        SCORE = 0.70
ok_low, c_low = run_return_score(corr, 0.61)
check("retour : monsieur à 0.61 dans le couloir -> accepté, pas de pas aveugle", ok_low and c_low and c_low[0][1] > 0.1, c_low)
ok_bad, c_bad = run_return_score(corr, 0.50)
check("retour : score 0.50 -> toujours refusé (pas aveugle)", c_bad and c_bad[0][1] < 0.1, c_bad[:2])
ok_old, c_old = run_return(None)
check("sans couloir : l'ancien comportement (pas aveugles) est toujours là", any(k != "MUR" and k[1] < 0.1 for k in c_old[:3]), c_old[:4])

# ---------------------------------------------------------------- 2) « oeuf reçu » : appui vérifié par CHANGEMENT de la boîte
import numpy as np  # noqa: E402
PAGE = np.full((20, 80), 30, np.uint8)
PAGE[5:15, 5:60] = 200                         # texte « ... received the Egg ... » (identique d'un oeuf à l'autre)
TYPING = np.full((20, 80), 30, np.uint8)
TYPING[5:15, 5:20] = 200                       # la page suivante commence à s'écrire


def sim_received(eaten):
    """Le jeu ignore les `eaten` premiers appuis (jingle), puis passe à une page « oeuf reçu » IDENTIQUE (2e oeuf)."""
    taps, st = [], {"left": eaten, "frames": []}

    def fake_tap(key, delay=0.0):
        taps.append(key)
        if st["left"] > 0:
            st["left"] -= 1
        else:
            st["frames"] = [TYPING, PAGE]          # la page s'efface et se réécrit... avec le même texte
    def snap():
        return st["frames"].pop(0) if st["frames"] else PAGE
    t = [0.0]

    def fake_time():
        t[0] += 0.05
        return t[0]
    with mock.patch.object(movement, "tap", fake_tap), mock.patch.object(movement, "_dlg_text_snap", snap), \
            mock.patch.object(movement, "check_stop", lambda: None), mock.patch.object(movement.time, "sleep", lambda *_: None), \
            mock.patch.object(movement.time, "time", fake_time), mock.patch.object(movement, "log", lambda *_: None):
        movement._press_past_received()
    return len(taps)


check("oeuf reçu -> oeuf reçu identique : UN seul appui (bug de la discussion relancée)", sim_received(0) == 1, sim_received(0))
check("oeuf reçu : 2 appuis mangés -> 3 appuis", sim_received(2) == 3, sim_received(2))
check("oeuf reçu : jamais plus de EGG_RECEIVED_TRIES appuis", sim_received(10) == movement.EGG_RECEIVED_TRIES, sim_received(10))

# ---------------------------------------------------------------- 2b) boîte restée ouverte : fermée avec Retour, rien si pas de boîte
for opened, label in ((2, "boîte ouverte -> Retour jusqu'à fermeture"), (0, "pas de boîte -> aucun appui")):
    st2, keys = {"open": opened}, []

    def fake_tap2(key, delay=0.0):
        keys.append(key)
        st2["open"] -= 1
    with mock.patch.object(movement, "tap", fake_tap2), mock.patch.object(movement, "dialog_box_open", lambda: st2["open"] > 0), \
            mock.patch.object(movement, "check_stop", lambda: None), mock.patch.object(movement.time, "sleep", lambda *_: None), \
            mock.patch.object(movement, "log", lambda *_: None):
        n = movement.close_leftover_dialog("test")
    check(f"dialogue resté ouvert : {label}", n == opened and all(k == movement.KEYS["b"] for k in keys), keys)

# ---------------------------------------------------------------- 3) Breed express : reset de secours quand le bot est perdu
def run_express(shiny_only, batches, hud=None):
    """batches : liste d'actions par lot ('lost', 'lost_after_hatch', 'ok'). Retourne (resets, message d'arrêt)."""
    seq = list(batches)
    resets = []

    def fake_batch(lot):
        act = seq.pop(0) if seq else "stop"
        if act == "stop":
            raise SystemExit("fin du test")
        if act == "lost_after_hatch":
            session._lot_hatched = 2
            raise movement.Lost("Impossible de revenir au point de départ")
        if act == "lost":
            raise movement.Lost("Impossible d'aller chercher un oeuf")
        session._lot_hatched = 5
    pats = [mock.patch.object(session, "_run_batch", fake_batch), mock.patch.object(session, "_check_egg_at_start", lambda: None),
            mock.patch.object(session, "_reset_game", lambda: resets.append(1)), mock.patch.object(session, "ui_set", lambda **k: None),
            mock.patch.object(session, "notify", lambda *_: None), mock.patch.object(session, "bump", lambda *a, **k: None),
            mock.patch.object(session, "FETCH_EGG_AT_START", False), mock.patch.object(session.time, "sleep", lambda *_: None),
            mock.patch.object(session.hudshiny, "check", lambda *a, **k: hud or {"shinies": [], "slots": 6, "error": None, "results": [], "jackpots": []}),
            mock.patch.object(session, "_express_limit", lambda: None)]
    for p in pats:
        p.start()
    msg = None
    try:
        session._express_loop(shiny_only, 5, 0, 0)
    except SystemExit as e:
        msg = str(e)
    finally:
        for p in pats:
            p.stop()
    return len(resets), msg


n, msg = run_express(True, ["lost", "stop"])
check("shiny : perdu -> 1 reset puis lot suivant", n == 1 and msg == "fin du test", (n, msg))
n, msg = run_express(True, ["lost", "lost", "lost", "lost"])
check("shiny : 4 pertes d'affilée -> 3 resets puis arrêt", n == 3 and "4 fois de suite" in (msg or ""), (n, msg))
n, msg = run_express(True, ["lost_after_hatch", "stop"])
check("shiny : perdu après éclosions, pas d'étoile -> reset", n == 1 and msg == "fin du test", (n, msg))
n, msg = run_express(True, ["lost_after_hatch"], hud={"shinies": [3], "slots": 6, "error": None})
check("shiny : perdu avec un SHINY dans l'équipe -> PAS de reset", n == 0 and "SHINY" in (msg or ""), (n, msg))
n, msg = run_express(True, ["lost_after_hatch"], hud={"shinies": [], "slots": 0, "error": "HUD introuvable"})
check("shiny : perdu, équipe illisible -> PAS de reset", n == 0 and "SANS reset" in (msg or ""), (n, msg))
n, msg = run_express(False, ["lost", "stop"])
check("IV : perdu avant toute éclosion -> reset", n == 1 and msg == "fin du test", (n, msg))
n, msg = run_express(False, ["lost_after_hatch"])
check("IV : perdu après des éclosions -> PAS de reset (IV non vérifiés)", n == 0 and "SANS reset" in (msg or ""), (n, msg))
check("Lost reste un SystemExit (les autres modes s'arrêtent comme avant)", issubclass(movement.Lost, SystemExit))

print()
print("TOUT EST OK" if not FAILS else f"{len(FAILS)} ECHEC(S) : {FAILS}")
sys.exit(1 if FAILS else 0)
