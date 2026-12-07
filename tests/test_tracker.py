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
check(s3.sync_shiny_tracker() == "" and not s3.hunt.get("target"), "synchro Shiny Tracker coupée par défaut : rien n'est repris")
s3.s.setdefault("settings", {})["st_sync"] = True          # les tests de synchro ci-dessous : synchro activée
msg = s3.sync_shiny_tracker()
check(s3.hunt["target"] == "PORYGON" and s3.hunt["count"] == 924 and s3.hunt["method"] == "masuda", "synchro : chasse en cours reprise (Porygon 924, Masuda)")
s6 = Store(os.path.join(tmp, "v1b.json"), st_dir=std)
with open(os.path.join(tmp, "v1b.json"), "w") as f:
    json.dump({"hunt": {"target": "PORYGON", "method": "Rencontres sauvages", "count": 1000, "st_run": 111}}, f)
s6 = Store(os.path.join(tmp, "v1b.json"), st_dir=std)
s6.s.setdefault("settings", {})["st_sync"] = True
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

# ---------------------------------------------------------------- herbes rares : phases d'une famille (règle lue dans le journal du jeu)
from eggbot.tracker import raregrass as RG
ph = {p["sid"]: round(p["pct"] * 100) for p in RG.phases("PUPITAR")}
check(ph == {"LARVITAR": 80, "PUPITAR": 16, "TYRANITAR": 4}, f"phases en herbes rares : Embrylex 80 %, Ymphect 16 %, Tyranocif 4 % ({ph})")
check(len(RG.phases("MILTANK")) == 1 and RG.phases("BIDOOF") == [], "phases : Écrémeuh seul, Keunotor jamais en herbes rares")
check(RG.relation("LARVITAR", "TYRANITAR") == "évolution" and RG.relation("TYRANITAR", "LARVITAR") == "pré-évolution"
      and RG.relation("LARVITAR", "ABRA") == "autre", "rencontre : évolution / pré-évolution / autre Pokémon")
# ---------------------------------------------------------------- shiny vu en combat -> dans le dex SEULEMENT à la capture
from eggbot.gamelog import parse_line
check(parse_line("19:11:34 INFO  CATCH    caught battler 1 slot 3 species 246") == ("capture", 246), "journal : ligne de capture lue")
s7 = Store(os.path.join(tmp, "t7.json"), st_dir=os.path.join(tmp, "nost7"))
s7.start_hunt("LARVITAR", "rare", battles="double")
s7.encounter("LARVITAR", 30, battle_start=True)
s7.shiny_seen("LARVITAR")
check("LARVITAR" not in s7.dex() and s7.hunt["count"] == 1 and s7.s["pending"], "shiny vu : PAS encore dans le dex, chasse intacte")
check(s7.celebrate and s7.celebrate["kind"] == "seen", "shiny vu : écran « Shiny trouvé ! »")
s7.caught("LARVITAR")
check("LARVITAR" in s7.dex() and s7.hunt["count"] == 0 and s7.hunt["status"] == "running" and s7.active,
      "capturé : dans le dex, chasse à 0 qui continue (le compteur reste affiché)")
check(s7.celebrate["kind"] == "caught", "capturé : écran « Shiny capturé ! »")
s7.shiny_seen("TYRANITAR")
s7.s["pending"]["when"] -= 60
s7.encounter("LARVITAR", 30, battle_start=True)
check("TYRANITAR" not in s7.dex() and s7.history()[0].get("lost") and not s7.s["pending"],
      "shiny K.O. ou enfui (nouveau combat sans capture) : « raté » dans l'historique, pas dans le dex")
check(s7.caught("ABRA") is None, "capture normale (pas de shiny en attente) : rien ne change")
s7.toggle_run()
check(s7.active and not s7.running, "pause : le compteur reste affiché (la chasse existe toujours)")
# ---------------------------------------------------------------- sauvegarde du jeu : shinies déjà attrapés
import struct
from eggbot.tracker import savescan
def _pk4(pid, species, tid, sid_):
    a = struct.pack("<HHHH", species, 0, tid, sid_) + bytes(24)
    blocks = {"A": a, "B": bytes(32), "C": bytes(32), "D": bytes(32)}
    order = savescan._ORDERS[((pid >> 13) & 31) % 24]
    body = b"".join(blocks[c] for c in order)
    words = struct.unpack("<64H", body)
    chk = sum(words) & 0xFFFF
    seed, out = chk, []
    for w in words:
        seed = (seed * 0x41C64E6D + 0x6073) & 0xFFFFFFFF
        out.append(w ^ (seed >> 16))
    return struct.pack("<IHH", pid, 0, chk) + struct.pack("<64H", *out)
tid, sid_ = 12345, 54321
shiny_pid = ((tid ^ sid_ ^ 0x1234) << 16) | 0x1234          # xor = 0 -> shiny
from eggbot.tracker import boxes as _bx
def _save(mons_half0, mons_half1=None, c0=1, c1=0):
    """Fausse sauvegarde de 512 Ko : Pokémon dans la boîte 1 de chaque copie, compteurs du bloc PC c0 / c1."""
    b = bytearray(2 * _bx.HALF)
    for half, mons in ((0, mons_half0), (_bx.HALF, mons_half1 or [])):
        for k, raw in enumerate(mons):
            o = half + _bx.BOXES[0][0] + k * 136
            b[o:o + 136] = raw
    struct.pack_into("<I", b, _bx.STORAGE_COUNTER, c0)
    struct.pack_into("<I", b, _bx.HALF + _bx.STORAGE_COUNTER, c1)
    return bytes(b)
blob = _save([_pk4(shiny_pid, 246, tid, sid_), _pk4(0x11112222, 63, tid, sid_)])
sp = os.path.join(tmp, "save.bin")
with open(sp, "wb") as f:
    f.write(blob)
found = savescan.scan(sp)
check(found == [(shiny_pid, "LARVITAR")], f"sauvegarde : le shiny est trouvé, pas le Pokémon normal ({found})")
sp2 = os.path.join(tmp, "save_gts.bin")
with open(sp2, "wb") as f:                                # la copie la plus récente des boîtes n'a plus le shiny (envoyé sur la GTS)
    f.write(_save([_pk4(shiny_pid, 246, tid, sid_)], [_pk4(0x11112222, 63, tid, sid_)], c0=5, c1=6))
check(savescan.scan(sp2) == [] and _bx.read(sp2)["count"] == 1,
      "sauvegarde : boîtes lues dans la copie la plus récente (un Pokémon envoyé sur la GTS n'apparaît plus)")
s8 = Store(os.path.join(tmp, "t8.json"), st_dir=os.path.join(tmp, "nost8"))
check(s8.import_save(found) == ["LARVITAR"] and s8.import_save(found) == [] and s8.dex()["LARVITAR"]["n"] == 1,
      "sauvegarde relue : chaque Pokémon compté une seule fois")
check(s8.import_save([(shiny_pid, "PUPITAR")]) == ["PUPITAR"] and s8.import_save([(shiny_pid, "PUPITAR")]) == [],
      "sauvegarde relue : un shiny qui a évolué ajoute sa nouvelle espèce au shiny dex (Gobou -> Flobio)")
from eggbot.tracker import profile as _PRT
s8.s["history"] = [{"target": "LARVITAR", "when": 1}, {"target": "ABSOL", "when": 2}]
s8.s["history"] = []
_PRT.stats(s8)                                           # début de saison
s8.s["history"] = [{"target": "LARVITAR", "when": 1}, {"target": "ABSOL", "when": 2}]
_x1 = _PRT.stats(s8)["xp"]
s8.s["history"] = []                                     # des données disparaissent (chasse supprimée, synchro...)
_x2 = _PRT.stats(s8)["xp"]
check(_x1 > 0 and _x2 == _x1, f"profil : l'XP ne redescend jamais ({_x1} -> {_x2})")
s9 = Store(os.path.join(tmp, "t9.json"), st_dir=os.path.join(tmp, "nost9"))
_PRT.stats(s9)
s9.s["paused"] = [dict(P.new_hunt("CHIMCHAR", "rare"), count=1760, secs=2979, status="paused")] if hasattr(P, "new_hunt") else []
_xa = _PRT.stats(s9)["xp"]
_done = s9.finish_paused(0)
_xb = _PRT.stats(s9)["xp"]
check(_done and not s9.paused() and len(s9.ended()) == 1 and _xb == _xa and _xa >= 120,
      f"chasse en pause « Terminée » : gardée (rencontres, temps), l'XP ne bouge pas ({_xa} -> {_xb})")
s9.unfinish(_done)
check(len(s9.paused()) == 1 and not s9.ended(), "« Annuler » : la chasse revient dans les chasses en pause")
import json as _json
_bk = _json.load(open(os.path.join(tmp, "profil_chasseur_t8.json"), encoding="utf-8"))
s8b = Store(os.path.join(tmp, "t8.json"), st_dir=os.path.join(tmp, "nost8"))
s8b.s["profile"] = {}                                    # tracker.json perdu / remis à zéro
check(_bk["xp"] == _x1 and _PRT.stats(s8b)["xp"] >= _x1, f"profil : niveau retrouvé grâce à profil_chasseur.json ({_bk})")
s8.s["history"] = [{"target": "LARVITAR", "when": 1}, {"target": "ABSOL", "when": 2}]
check(_PRT.total_shinies(s8) == 2, f"total shinies : le Embrylex (évolué en Ymphect) compte une fois, l'Absol échangé est compté ({_PRT.total_shinies(s8)})")
from eggbot.tracker import boxes as BX
bp = BX.decode(_pk4(shiny_pid, 246, tid, sid_))
check(bp and bp["sid"] == "LARVITAR" and bp["shiny"] and bp["level"] >= 1 and len(bp["stats"]) == 6, "boîtes PC : Pokémon décodé (espèce, shiny, stats)")
check(BX.nature_effect(15) == (3, 1) and BX.hidden_power([31] * 6) == ("Ténèbres", 70), "boîtes PC : nature Modeste, Puissance Cachée")
check(BX.nm(392, 228) == "Boule Fumée" and BX.nm(647, 247) == "Ball’Ombre", "boîtes PC : noms des objets et attaques du jeu")
# ---------------------------------------------------------------- profil de chasseur
from eggbot.tracker import profile as PRF
check(PRF.level_of(0)[0] == 1 and PRF.level_of(PRF.xp_for(10))[0] == 10 and PRF.level_of(10 ** 9)[0] == PRF.MAX_LEVEL,
      "profil : courbe des niveaux (1 -> 100)")
ps = PRF.stats(s7)
check(ps["shinies"] >= 1 and ps["xp_raw"] > 0 and ps["xp"] == 0 and ps["level"] == 1, f"profil : saison 1, on repart du niveau 1 ({ps['xp_raw']} XP d'avant non comptés)")
bdg = {b[0]: b for b in PRF.badges(ps)}
check(bdg["first"][4] >= 0 and bdg["collect"][4] == -1, "profil : badge « Premier éclat » obtenu, « Collectionneur » pas encore")
check(PRF.title_for(1) == "Débutant" and PRF.title_for(100) == "Champion chromatique" and len(PRF.unlocked_styles(1)) == 1,
      "profil : titres et styles débloqués par niveau")
# ---------------------------------------------------------------- musique
from eggbot.tracker import sound
check(sound.DEFAULT == "lagon" and all(os.path.exists(os.path.join(sound.DIR, k + ".wav")) for k, _n, _f in sound.SOUNDS),
      "musique : Lagon par défaut, les 5 sons doux et graves sont là")
os.environ.setdefault("EGGBOT_DATA_DIR", tmp)
fake = os.path.join(tmp, "mon son.mp3")
with open(fake, "wb") as f:
    f.write(b"ID3" + bytes(100))
dst = sound.import_file(fake)
check(dst.endswith("son_shiny_perso.mp3") and os.path.exists(dst), "son perso : un .mp3 choisi est copié avec le bot")
try:
    sound.import_file(os.path.join(tmp, "x.ogg"))
    check(False, "son perso : seulement .wav / .mp3")
except ValueError:
    check(True, "son perso : seulement .wav / .mp3")
raw = sound._scaled(os.path.join(sound.DIR, "lagon.wav"), 50)
check(raw[:4] == b"RIFF" and len(raw) > 10000, "musique : volume appliqué (wav valide)")

print()
print("TOUT EST OK" if not bad else f"{len(bad)} ECHEC(S)")
sys.exit(1 if bad else 0)
