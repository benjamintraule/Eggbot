"""Tests sans jeu : tracker shiny (données, compteur, synchro Shiny Tracker, shiny dex). python tests/test_tracker.py"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402

from eggbot.tracker import data            # noqa: E402
from eggbot.tracker.logcounter import Counter  # noqa: E402
from eggbot.tracker.progress import Store      # noqa: E402

bad = []


def check(ok, msg):
    print(("OK    " if ok else "ECHEC ") + msg)
    if not ok:
        bad.append(msg)


# ---- données
d = data.load()
check(len(d["species"]) >= 600 and len(d["wild"]) > 1500, "données : 600+ espèces, 1500+ rencontres")
check(data.from_internal(396) == "STARLY" and data.from_internal(584) == "TEPIG", "numéros internes du jeu : 396 Étourmi, 584 Tepig")
check(data.from_slug("nidoran-f") == "NIDORAN_F" and data.from_slug("mr-mime") == "MR_MIME", "slugs Shiny Tracker : nidoran-f, mr-mime")
check(data.name("PIKACHU") == "Pikachu" and data.name("BULBASAUR") == "Bulbizarre", "noms français du jeu")
check("route_201" in data.places_for_zone(342), "carte : la zone 342 est la Route 201")
check(data.zone_at(3 * 32 + 5, (26 - 5) * 32 + 5) == 342, "carte : case de la Route 201 -> zone 342")
check(any(w["m"] == "radar" for w in data.wild("route_204_south")), "rencontres Poké Radar présentes (Route 204)")
check("TOGEPI" in data.radar_only(), "Togepi : seulement au Poké Radar")
check(data.places_for_marker("Oreburgh Mine"), "grotte : Mine Charbourg cliquable sur la carte")


# ---- compteur : faux journal
class FakeWatcher:
    available = True

    def __init__(self):
        self.queue, self.last_chance = [], None

    def poll(self):
        out, self.queue = self.queue, []
        return out


tmp = tempfile.mkdtemp()
st = Store(os.path.join(tmp, "tracker.json"), st_dir=os.path.join(tmp, "absent"))
st.start_hunt("STARLY", "rare", battles="double")
fw = FakeWatcher()
c = Counter(st, watcher_factory=lambda: fw)
c.watcher = fw
fw.queue = [("combat",), ("rencontre", 396, 4), ("rencontre", 399, 4), ("carte",), ("combat",), ("rencontre", 396, 5), ("carte",)]
c.step()
h = st.hunt
check(h["count"] == 3 and h["battles_n"] == 2 and h["target_seen"] == 2, f"double combat = 2 rencontres, 1 combat ({h['count']}/{h['battles_n']}/{h['target_seen']})")
from eggbot.tracker import progress as P   # noqa: E402
check(P.odds(h) == 2048 and round(P.per_battle(h)) == 1024, "herbes rares : 1 sur 2048 par Pokémon, 1 sur 1024 par combat double")
# Poké Radar : chaîne
fw.queue = [("radar",), ("combat",), ("rencontre", 25, 10), ("ko",), ("carte",), ("radar",), ("combat",), ("rencontre", 25, 10), ("ko",), ("carte",)]
c.step()
check(st.s["radar"]["chain"] == 2 and st.s["radar"]["species"] == "PIKACHU", "chaîne Poké Radar : 2 Pikachu")
fw.queue = [("combat",), ("rencontre", 396, 4), ("carte",)]
c.step()
check(st.s["radar"]["chain"] == 0 and st.s["radar"]["best"] == 2, "combat hors radar : chaîne cassée, meilleure = 2")
# chasse en pause : rien ne compte
st.toggle_run()
fw.queue = [("combat",), ("rencontre", 396, 4), ("carte",)]
c.step()
check(st.hunt["count"] == 6 and st.s["world"]["encounters"] == 7, "chasse en pause : la chasse ne bouge pas, le total oui")
st.toggle_run()
st.adjust(1)
check(st.hunt["count"] == 8, "+1 en combat double = 2 Pokémon")
st.adjust(-1)

# ---- shiny trouvé
e = st.shiny_found("PIKACHU")
check(e["phase"] and "PIKACHU" in st.dex() and st.hunt["count"] == 6, "shiny d'une autre espèce = phase, chasse continue")
e = st.shiny_found("STARLY")
check(not e["phase"] and st.hunt["count"] == 0 and st.hunt["target"] == "STARLY" and st.hunt["battles"] == "double",
      "shiny de la cible : chasse finie, repart à 0 avec les mêmes réglages")
check(len(st.history()) == 2, "historique : 2 shiny")
st.remove_dex("PIKACHU")
check("PIKACHU" not in st.dex(), "retrait du dex")
st.save()
st2 = Store(os.path.join(tmp, "tracker.json"), st_dir=os.path.join(tmp, "absent"))
check("STARLY" in st2.dex() and st2.hunt["target"] == "STARLY", "progression relue depuis tracker.json")

# ---- œufs (Masuda) : comptés par le bot
s4 = Store(os.path.join(tmp, "t4.json"), st_dir=os.path.join(tmp, "absent"))
s4.start_hunt("PORYGON", "masuda")
s4.hatched(5)
check(s4.hunt["count"] == 5 and round(P.odds(s4.hunt)) == 1365, "Masuda : 5 œufs éclos = 5, chance 1 sur 1365")
s4.update_hunt(charms=1)
check(P.odds(s4.hunt) == 1024, "Masuda + Charme Chroma : 1 sur 1024")
s4.update_hunt(lure=True)
check(round(P.odds(s4.hunt)) == 819, "Masuda + Charme + Shiny Lure : 1 sur 819 (le maximum)")
s4.update_hunt(method="full", charms=3, lure=True)
check(round(P.odds(s4.hunt)) == 1024, "sauvage + 3 charmes + Lure : 8 tirages = 1 sur 1024")
s4.update_hunt(method="full", charms=0, lure=False)
s4.hatched(5)
check(s4.hunt["count"] == 5 and s4.s["world"]["eggs"] == 10, "chasse sauvage : les œufs ne comptent pas dans la chasse")

# ---- ancienne progression (version 1) : relue et convertie
old = {"hunt": {"target": "FALINKS", "method": "Herbes rares (miel)", "count": 1156, "battles": 600, "target_seen": 1100},
       "paused": [{"target": "DRATINI", "method": "Rencontres sauvages", "count": 4623, "battles": 2669}]}
with open(os.path.join(tmp, "v1.json"), "w") as f:
    json.dump(old, f)
s5 = Store(os.path.join(tmp, "v1.json"), st_dir=os.path.join(tmp, "absent"))
check(s5.hunt["method"] == "rare" and s5.hunt["count"] == 1156 and s5.hunt["battles_n"] == 600 and s5.running,
      "ancienne progression : méthode convertie, compteur gardé, la chasse continue")
check(s5.paused()[0]["status"] == "paused" and s5.paused()[0]["method"] == "full", "ancienne progression : chasses en pause converties")

# ---- synchro Shiny Tracker (lecture seule)
std = os.path.join(tmp, "ShinyTracker")
os.makedirs(std)
cfg = {"count": 924, "battles": 916, "target_seen": 3, "target": "porygon", "hunt_method": "Masuda", "run_id": 111,
       "run_started_unix": 1796384808, "run_stats": {"hunt_secs": 60},
       "history": [{"slug": "combusken", "target": "Combusken", "encounters": 2726, "battles": 1363, "when_unix": 1796357926,
                    "method": "Rare grass · Doubles", "odds_one_in": 2048.0, "phase": False}],
       "logged": [{"slug": "goomy", "when_unix": 1794654000, "place": "Route 210"}],
       "cards_shiny_keys": ["1796309608242:pupitar:phase"],
       "saved_runs": [{"id": 222, "target": "dratini", "count": 4623, "battles": 2669, "target_seen": 3902}]}
with open(os.path.join(std, "config.json"), "w") as f:
    json.dump(cfg, f)
before = os.path.getmtime(os.path.join(std, "config.json"))
s3 = Store(os.path.join(tmp, "t3.json"), st_dir=std)
msg = s3.sync_shiny_tracker()
check(s3.hunt["target"] == "PORYGON" and s3.hunt["count"] == 924 and s3.hunt["method"] == "masuda", "synchro : chasse en cours reprise (Porygon 924, Masuda)")
s6 = Store(os.path.join(tmp, "v1b.json"), st_dir=std)
with open(os.path.join(tmp, "v1b.json"), "w") as f:
    json.dump({"hunt": {"target": "PORYGON", "method": "Rencontres sauvages", "count": 1000, "st_run": 111}}, f)
s6 = Store(os.path.join(tmp, "v1b.json"), st_dir=std)
cfg["battle_type"] = "Doubles"
cfg["hunt_method"] = "Rare grass"
with open(os.path.join(std, "config.json"), "w") as f:
    json.dump(cfg, f)
s6.sync_shiny_tracker()
check(s6.hunt["battles"] == "double" and s6.hunt["method"] == "rare" and s6.hunt["count"] == 1000,
      "ancienne chasse liée à Shiny Tracker : ses réglages (doubles, herbes rares) repris, compteur gardé")
cfg["battle_type"] = ""
cfg["hunt_method"] = "Masuda"
with open(os.path.join(std, "config.json"), "w") as f:
    json.dump(cfg, f)
check({"COMBUSKEN", "GOOMY", "PUPITAR"} <= set(s3.dex()), "synchro : dex = historique + notés à la main + cartes")
check([r["target"] for r in s3.paused()] == ["DRATINI"] and s3.paused()[0]["count"] == 4623, "synchro : chasses en pause de Shiny Tracker")
# le bot compte, puis Shiny Tracker écrit une valeur plus haute : on garde la plus grande, sans additionner
s3.encounter("PORYGON", 5, battle_start=True)
cfg["count"] = 930
with open(os.path.join(std, "config.json"), "w") as f:
    json.dump(cfg, f)
os.utime(os.path.join(std, "config.json"), (before + 10, before + 10))
s3.sync_shiny_tracker()
check(s3.hunt["count"] == 930, f"synchro : max(bot, Shiny Tracker) et jamais la somme ({s3.hunt['count']})")
s3.sync_shiny_tracker(force=True)
check(len(s3.paused()) == 1, "synchro répétée : pas de doublon de chasses en pause")
s3.remove_dex("GOOMY")
s3.sync_shiny_tracker(force=True)
check("GOOMY" not in s3.dex(), "espèce retirée à la main : la synchro ne la remet pas")
with open(os.path.join(std, "config.json")) as f:
    check(json.load(f) == cfg, "Shiny Tracker : son fichier n'est jamais modifié")

print()
print("TOUT EST OK" if not bad else f"{len(bad)} ECHEC(S)")
sys.exit(1 if bad else 0)
