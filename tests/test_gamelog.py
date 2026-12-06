"""Tests sans jeu : lecture du journal de Platinum Together (gamelog.py). python tests/test_gamelog.py"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
from unittest import mock   # noqa: E402

from eggbot import gamelog   # noqa: E402

bad = []


def check(ok, msg):
    print(("OK    " if ok else "ECHEC ") + msg)
    if not ok:
        bad.append(msg)


# ---- lignes réelles (journal du 4 décembre 2026)
check(gamelog.parse_line("17:14:44 INFO  WILD     shiny chance 2 in 8192 for species 396 at level 2") == ("rencontre", 396, 2),
      "rencontre : espèce 396 (Étourmi) niveau 2")
check(gamelog.parse_line("16:38:52 INFO  WILD     shiny chance 4 in 8192 for species 242 at level 35 (sweet scent on rare grass)")
      == ("rencontre", 242, 35), "rencontre avec texte en plus à la fin")
check(gamelog.parse_line("17:14:56 INFO  FAINT    battler 1 state 0") == ("ko",), "K.O. de l'adversaire")
check(gamelog.parse_line("17:14:56 INFO  FAINT    battler 1 state 4") is None, "étapes suivantes du K.O. ignorées")
check(gamelog.parse_line("17:14:42 INFO  UI       Y wheel: used item 431 (1)") == ("radar",), "Poké Radar utilisé (objet 431)")
check(gamelog.parse_line("17:14:45 INFO  DISPLAY  context battle") == ("combat",), "entrée en combat")
check(gamelog.parse_line("17:15:00 INFO  DISPLAY  context field") == ("carte",), "retour sur la carte")
check(gamelog.parse_line("17:14:49 INFO  GEN5     GRENINJA/1 ready in 0.2 ms") is None, "ligne sans intérêt ignorée")

# ---- noms : modernes (anglais, comme le jeu) + 1 à 493 depuis lang\names\fr.tsv
check(gamelog.species_name(584) == "TEPIG" and gamelog.species_name(539) == "FROAKIE" and gamelog.species_name(628) == "FRIGIBAX",
      "Pokémon modernes : 584 TEPIG, 539 FROAKIE, 628 FRIGIBAX")
check(len(gamelog.MODERN_NAMES) == 119 and min(gamelog.MODERN_NAMES) == 512 and max(gamelog.MODERN_NAMES) == 630, "119 Pokémon modernes (512 à 630)")
tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, "lang", "names"))
os.makedirs(os.path.join(tmp, "logs"))
with open(os.path.join(tmp, "lang", "names", "fr.tsv"), "w", encoding="utf-8") as f:
    f.write("412\t396\tETOURMI\n412\t399\tKEUNOTOR\n412\t29\tNIDORAN♀\n392\t1\tautre chose\n")
with mock.patch.object(gamelog, "game_dir", lambda: tmp):
    gamelog._names_cache.clear()
    check(gamelog.species_name(396) == "ETOURMI" and gamelog.species_name(29) == "NIDORAN♀", "noms français lus dans le jeu (fr.tsv)")
    check(gamelog.species_name(5) == "n°5", "espèce absente du fichier -> « n°5 »")

# ---- suivi en direct : seules les NOUVELLES lignes, passage au fichier suivant
log1 = os.path.join(tmp, "logs", "session-20261205-050000.log")
with open(log1, "w", encoding="utf-8") as f:
    f.write("05:00:01 INFO  WILD     shiny chance 2 in 8192 for species 399 at level 3\n")
w = gamelog.LogWatcher(tmp)
check(w.available and w.last_encounter == (399, 3), "au démarrage : dernière rencontre déjà écrite retrouvée (mode lancé en plein combat)")
check(w.poll() == [], "au démarrage : les anciennes lignes ne sont pas des événements")
with open(log1, "a", encoding="utf-8") as f:
    f.write("05:01:00 INFO  WILD     shiny chance 2 in 8192 for species 396 at level 4\n05:01:05 INFO  FAINT    battler 1 state 0\n05:01:06 INFO  WI")
check(w.poll() == [("rencontre", 396, 4), ("ko",)], "nouvelles lignes lues dans l'ordre")
with open(log1, "a", encoding="utf-8") as f:
    f.write("LD     shiny chance 2 in 8192 for species 403 at level 5\n")
check(w.poll() == [("rencontre", 403, 5)], "ligne écrite en deux fois : lue une seule fois, entière")
time.sleep(0.05)
log2 = os.path.join(tmp, "logs", "session-20261205-060000.log")
with open(log2, "w", encoding="utf-8") as f:
    f.write("06:00:01 INFO  WILD     shiny chance 2 in 8192 for species 255 at level 15\n")
os.utime(log2, (time.time() + 5, time.time() + 5))
check(w.poll() == [("rencontre", 255, 15)], "jeu relancé : nouveau journal suivi depuis le début")

print()
print("TOUT EST BON" if not bad else f"{len(bad)} ECHEC(S)")
sys.exit(1 if bad else 0)
