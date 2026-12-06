"""Pension : l'annonce « an Egg is waiting at the Day-Care » du journal du jeu (Breed express / Breed shiny)."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _mocks  # noqa: F401,E402
from eggbot import daycare  # noqa: E402
from eggbot.gamelog import parse_line  # noqa: E402

bad = []


def check(ok, msg):
    print(("OK    " if ok else "ECHEC ") + msg)
    if not ok:
        bad.append(msg)


class Fake:
    available = True

    def __init__(self):
        self.lines = []

    def poll(self):
        out = [e for e in (parse_line(x) for x in self.lines) if e]
        self.lines = []
        return out


check(parse_line("12:44:41 INFO  WISH     an Egg is waiting at the Day-Care") == ("oeuf",), "journal : annonce d'un œuf lue")
f = Fake()
daycare.start(lambda: f)
check(daycare.state() is None, "au départ (après un reset) : on ne sait pas -> détection à l'image, comme avant")
f.lines.append("12:44:41 INFO  WISH     an Egg is waiting at the Day-Care")
daycare.poll(force=True)
check(daycare.state() is True, "œuf annoncé : le bot réagit à la 1re image du monsieur « de côté »")
daycare.taken()
check(daycare.state() is False, "œuf pris : plus d'œuf -> les « de côté » sont des fausses alertes, ignorées")
f.lines.append("12:45:08 INFO  WISH     an Egg is waiting at the Day-Care")
daycare.poll(force=True)
check(daycare.state() is True, "nouvel œuf annoncé")
daycare.taken()
daycare._st["since"] = time.time() - 1000
check(daycare.state() is None, "journal muet trop longtemps : retour à l'image seule (sécurité)")
f.lines.append("x INFO  WISH     an Egg is waiting at the Day-Care")
daycare.taken()                       # annonce arrivée juste avant la prise : elle compte pour CET œuf
check(daycare.state() is False, "annonce juste avant la prise : comptée pour l'œuf pris")
daycare.stop()
check(daycare.state() is None, "mode arrêté : aucun effet")
import eggbot.config as cfg  # noqa: E402
cfg.DAYCARE_FROM_LOG = False
daycare.start(lambda: f)
check(daycare.state() is None, "DAYCARE_FROM_LOG = False : désactivé (image seule)")
print()
print("TOUT EST OK" if not bad else f"{len(bad)} ECHEC(S)")
sys.exit(1 if bad else 0)
