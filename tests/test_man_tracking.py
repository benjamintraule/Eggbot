"""Rejoindre le monsieur / dialogue « Ah, it's you! ».   python tests/test_man_tracking.py

tests/data/man_walking_above.webp : capture réelle, arrêté au-dessus du monsieur (en pleine marche) : le toit de la pension ressemble plus au gabarit
                                    « de côté » (score ~0.84) que le vrai monsieur (~0.63) -> le bot oscillait entre les deux.
tests/data/dialogue_its_you.webp  : capture réelle du dialogue « Ah, it's you! » (1 oeuf) qui n'était pas reconnu (pic d'échelle étroit : x0.99).
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
from unittest import mock  # noqa: E402

from PIL import Image  # noqa: E402

from eggbot import movement, vision  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FAILS = []


def check(name, ok, detail=""):
    print(("OK    " if ok else "ECHEC ") + name + (" " + str(detail) if detail else ""))
    if not ok:
        FAILS.append(name)


# ---------------------------------------------------------------- 1) vraie capture : la zone attendue écarte le toit
ref = Image.open(os.path.join(DATA, "man_walking_above.webp")).convert("RGB")
with mock.patch.object(vision, "screenshot_game", lambda *a, **k: ref):
    gpos, gscore = vision.locate_man_aside(with_score=True)
    check("sans zone : le toit gagne (comportement qui causait le bug)", abs(gpos[1] - 222) < 40 and gscore > 0.7, f"{[round(v) for v in gpos]} {gscore:.2f}")
    expect = (951.0, 902.0 - 150.0)                          # position attendue approximative (erreur de 150 px)
    bpos, bscore = vision.locate_man_aside(with_score=True, box=(expect[0] - 275, expect[1] - 275, expect[0] + 275, expect[1] + 275))
    check("avec la zone attendue : le vrai monsieur est retrouvé", abs(bpos[0] - 951) < 40 and abs(bpos[1] - 902) < 40 and bscore >= 0.5,
          f"{[round(v) for v in bpos]} {bscore:.2f}")

# ---------------------------------------------------------------- 2) simulation de goto : un faux candidat plus fort que le vrai monsieur
TARGET = {"x": 1071.0, "y": 608.0, "face": "left"}
SPEED = 3700.0


def simulate(roof_offset, start):
    world = {"man": list(start)}
    calls = []

    def fake_hold(key, seconds, *a, **k):
        d = SPEED * seconds * 0.9                                # vitesse réelle un peu différente de l'estimation
        if key == "down":
            world["man"][1] -= d
        elif key == "up":
            world["man"][1] += d
        elif key == "left":
            world["man"][0] += d
        elif key == "right":
            world["man"][0] -= d
        calls.append((key, round(seconds, 3)))

    def locate_man_aside(with_score=False, box=None):
        man = (world["man"][0], world["man"][1])
        cands = [(man, 0.63), ((man[0] + roof_offset[0], man[1] + roof_offset[1]), 0.84)]      # le « toit » a un meilleur score que le monsieur
        if box is not None:
            cands = [c for c in cands if box[0] <= c[0][0] <= box[2] and box[1] <= c[0][1] <= box[3]]
        if not cands:
            return (0, 0), -1.0
        pos, sc = max(cands, key=lambda c: c[1])
        return pos, sc

    with mock.patch.object(movement, "hold", fake_hold), mock.patch.object(movement.time, "sleep", lambda *_: None), \
            mock.patch.object(movement, "_hatch_on_the_way", lambda: False), mock.patch.object(movement, "check_stop", lambda: None), \
            mock.patch.object(movement, "load_targets", lambda: {"egg": TARGET, "ride": {"x": 386.5, "y": 600.5}}), \
            mock.patch.object(movement, "_SPEED_MEMO", 3733.0):
        ok = movement.goto("egg", axis_first="y", blind_dir="down", conf=0.5, lost_limit=2, locate=locate_man_aside)
    return ok, world["man"], calls


# départ réel déduit de ta console : monsieur sur la colonne de la ligne (~313, 1190) ; le « toit » est vu 212 px à gauche et 740 px au-dessus (101, 450)
ok, man, calls = simulate(roof_offset=(-212, -740), start=(313.0, 1190.0))
check("goto : arrive devant le monsieur malgré le toit", ok and abs(man[0] - TARGET["x"]) <= 80 and abs(man[1] - TARGET["y"]) <= 80, f"man={[round(v) for v in man]} {len(calls)} appuis")
check("goto : pas d'oscillation (peu d'appuis)", len(calls) < 25, calls[:12])

# ---------------------------------------------------------------- 3) dialogue « Ah, it's you! » (1 oeuf) : pic d'échelle étroit
dlg = Image.open(os.path.join(DATA, "dialogue_its_you.webp")).convert("RGB")
with mock.patch.object(vision, "grab_window", lambda *a, **k: dlg):
    for cached in (None, 0.98, 1.0, 1.02, 1.1):
        vision._DLG_F["f"] = cached
        n = vision.egg_dialog_once()
        check(f"dialogue « Ah, it's you! » reconnu (échelle mémorisée {cached})", n == 1, f"score {vision._DLG_LAST.get('one', 0):.2f}")
    check("l'échelle retenue est le vrai pic (~0.99), pas un bord", abs(vision._DLG_F["f"] - 0.99) <= 0.01, vision._DLG_F["f"])
    check("score confortable (> 0.9) au lieu de 0.81 de justesse", vision._DLG_LAST.get("one", 0) > 0.9, f"{vision._DLG_LAST.get('one', 0):.2f}")

if FAILS:
    print("\n%d ECHEC(S) : %s" % (len(FAILS), FAILS))
    sys.exit(1)
print("\nTOUT EST OK")
