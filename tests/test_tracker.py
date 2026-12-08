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

# ---------------------------------------------------------------- corrections du 07/12
from eggbot import gamelog as _GL
from eggbot.tracker.logcounter import Counter as _Ctr


class _FakeStore:
    def __init__(self):
        self.enc = self.bat = 0

    def encounter(self, sid, lvl, battle_start=False, now=None):
        self.enc += 1
        self.bat += bool(battle_start)

    def radar(self, *a):
        pass

    def battle_size(self, n):
        pass


_fs = _FakeStore()
_c = _Ctr(_fs)
for _l in ["DISPLAY  context field", "WILD     shiny chance 4 in 8192 for species 137 at level 35",
           "WILD     shiny chance 4 in 8192 for species 137 at level 35", "DISPLAY  context battle", "DISPLAY  context field",
           "WILD     shiny chance 4 in 8192 for species 233 at level 35", "DISPLAY  context battle", "DISPLAY  context field"]:
    _e = _GL.parse_line("08:39:50 INFO  " + _l)
    if _e:
        _c.handle(_e)
check(_fs.enc == 3 and _fs.bat == 2, "journal : combat double = 2 rencontres mais 1 seul combat")
check(_GL.parse_line("09:00:00 INFO  UI       bag page: use item 431 (request 20431)") == ("radar",),
      "journal : Poké Radar utilisé depuis le sac reconnu")
_t = 1000.0
_st2 = P.Store(os.path.join(tmp, "idle.json"), read_shared=False)
_st2.start_hunt(None, method="full")
for _g in (0, 4, 5, 60, 3):
    _t += _g
    _st2.encounter(1, 5, True, now=_t)
check(_st2.hunt["secs"] == 22 and _st2.idle(now=_t + 11) and not _st2.idle(now=_t + 5),
      "chrono : pause auto après 10 s sans rencontre")
_d = {"hunt": {**P.new_hunt("FALINKS", "rare", battles="double", st_run=7, status="running"), "count": 100, "battles_n": 100},
      "paused": [{**P.new_hunt("FALINKS", "rare", st_run=7), "count": 40}, {**P.new_hunt("DRATINI"), "count": 5}]}
with open(os.path.join(tmp, "old.json"), "w", encoding="utf-8") as _f:
    json.dump(_d, _f)
_st3 = P.Store(os.path.join(tmp, "old.json"), read_shared=False)
check(_st3.hunt["battles_n"] == 50 and [r["target"] for r in _st3.paused()] == ["DRATINI"],
      "anciennes données : combats doubles corrigés, copie en double de la chasse retirée")

# ---------------------------------------------------------------- shiny de la cible trouvé dans la sauvegarde / vraie chance du jeu
import time as _time
_st4 = P.Store(os.path.join(tmp, "save_target.json"), read_shared=False)
_st4.start_hunt("FALINKS", method="rare", battles="double")
for _i in range(10):
    _st4.encounter("FALINKS", 30, battle_start=(_i % 2 == 0))
_lt = _time.localtime()
_today = (_lt.tm_year % 100, _lt.tm_mon, _lt.tm_mday)
_det = {"tid": 111, "mons": [{"sid": "FALINKS", "pid": 5, "tid": 999, "met_date": _today},          # échangé : ignoré
                              {"sid": "FALINKS", "pid": 6, "tid": 111, "met_date": (20, 1, 1)},    # trop ancien : ignoré
                              {"sid": "DRAMPA", "pid": 7, "tid": 111, "met_date": _today}]}        # autre espèce : ignoré
check(_st4.target_in_save(_det) is None and _st4.hunt["count"] == 10, "sauvegarde : shiny échangé / ancien / autre espèce ignorés")
_det["mons"].append({"sid": "FALINKS", "pid": 8, "tid": 111, "met_date": _today})
_e = _st4.target_in_save(_det)
check(bool(_e) and _e["count"] == 10 and _st4.hunt["count"] == 0 and _st4.history()[0]["target"] == "FALINKS",
      "sauvegarde : shiny de la cible attrapé à la main -> chasse terminée et notée")
for _i in range(4):
    _st4.encounter("FALINKS", 30, battle_start=True)
check(_st4.target_in_save(_det) is None and _st4.hunt["count"] == 4, "sauvegarde : le même shiny ne ferme pas la chasse suivante")
_st5 = P.Store(os.path.join(tmp, "chance.json"), read_shared=False)
_st5.start_hunt("FALINKS", method="radar")
_st5.set_chance(41, 8192)
check(abs(P.odds(_st5.hunt) - 8192 / 41) < 1e-6, "chances : la vraie chance écrite par le jeu fait foi (radar, charmes...)")
_st5.update_hunt(method="full")
check(P.odds(_st5.hunt) == 4096, "chances : une chance lue avec une autre méthode n'est pas reprise")

# une chasse par évolution sur la même herbe rare : le shiny d'une chasse EN PAUSE remet CETTE chasse à 0, la chasse lancée continue
_st6 = P.Store(os.path.join(tmp, "evos.json"), read_shared=False)
_st6.start_hunt("PUPITAR", method="rare")
for _i in range(7):
    _st6.encounter("PUPITAR", 30, battle_start=True)
_st6.end_hunt()                                                    # Ymphect en pause (7 rencontres)
_st6.start_hunt("LARVITAR", method="rare")
for _i in range(5):
    _st6.encounter("LARVITAR", 30, battle_start=True)
_e6 = _st6.target_in_save({"tid": 1, "mons": [{"sid": "PUPITAR", "pid": 42, "tid": 1, "met_date": _today}]})
_pp = [r for r in _st6.paused() if r["target"] == "PUPITAR"]
check(bool(_e6) and _e6["count"] == 7 and _pp and _pp[0]["count"] == 0 and _st6.hunt["target"] == "LARVITAR"
      and _st6.hunt["count"] == 5 and _st6.hunt["status"] == "running",
      "sauvegarde : shiny d'une chasse en pause -> elle repart à 0, la chasse lancée continue")
_e7 = _st6.target_in_save({"tid": 1, "mons": [{"sid": "LARVITAR", "pid": 43, "tid": 1, "met_date": _today}]})
check(bool(_e7) and _st6.hunt["target"] == "LARVITAR" and _st6.hunt["count"] == 0 and _st6.hunt["status"] == "running",
      "sauvegarde : shiny de la chasse lancée -> compteur à 0, la chasse continue (rien à relancer)")
_st6.s["settings"]["save_autoclose"] = False
_st6.encounter("LARVITAR", 30, battle_start=True)
check(_st6.target_in_save({"tid": 1, "mons": [{"sid": "LARVITAR", "pid": 44, "tid": 1, "met_date": _today}]}) is None
      and _st6.hunt["count"] == 1, "sauvegarde : réglage coupé -> la chasse ne bouge pas")

# ---------------------------------------------------------------- chasse lancée toute seule sur herbe rare
def _rare_battle(ctr, base, mons):
    ctr.handle(("carte",))
    ctr.handle(("herbe_rare", base))
    for m in mons:
        ctr.handle(("rencontre", m, 35))
    ctr.handle(("combat",))


_por, _por2 = 137, 233                                             # Porygon, Porygon2 (numéros du jeu)
_st7 = P.Store(os.path.join(tmp, "auto.json"), read_shared=False)
_c7 = _Ctr(_st7)
_rare_battle(_c7, _por, [_por, _por])
_rare_battle(_c7, _por, [_por2, _por2])                            # une évolution ne casse pas la série
check(_st7.hunt["status"] != "running", "herbe rare auto : rien avant le 3e combat")
_rare_battle(_c7, _por, [_por, _por])
check(_st7.hunt["status"] == "running" and _st7.hunt["target"] == "PORYGON" and _st7.hunt["method"] == "rare"
      and _st7.hunt["battles"] == "double" and _st7.hunt["count"] == 6 and _st7.hunt["battles_n"] == 3,
      "herbe rare auto : 3e combat -> chasse Porygon lancée, doubles, les 3 combats comptés")
_st7.end_hunt()                                                    # Porygon en pause
_st7.start_hunt("FALINKS", method="radar")
for _i in range(3):
    _rare_battle(_c7, _por, [_por])
check(_st7.hunt["target"] == "FALINKS", "herbe rare auto : une chasse Poké Radar n'est jamais touchée")
_st7.update_hunt(method="rare")
for _i in range(3):
    _rare_battle(_c7, _por, [_por])
check(_st7.hunt["target"] == "PORYGON" and _st7.hunt["count"] == 9
      and [r for r in _st7.paused() if r["target"] == "FALINKS"][0]["count"] == 3,
      "herbe rare auto : autre herbe -> la chasse en pause de la famille reprend, les rencontres retirées de l'ancienne")
for _i in range(3):
    _rare_battle(_c7, _por, [_por2])
check(_st7.hunt["target"] == "PORYGON" and _st7.hunt["count"] == 12, "herbe rare auto : même famille -> la chasse continue")
_st7.toggle_run()
for _i in range(3):
    _rare_battle(_c7, 621, [621])
check(_st7.hunt["target"] == "PORYGON" and _st7.hunt["status"] == "paused", "herbe rare auto : chasse mise en pause par toi -> pas touchée")
_st7.toggle_run()
_st7.s["settings"]["auto_rare"] = False
for _i in range(3):
    _rare_battle(_c7, 621, [621])
check(_st7.hunt["target"] == "PORYGON", "herbe rare auto : réglage coupé -> rien")
check(_GL.parse_line("08:38:30 INFO  RARE     rare grass at 335,230: species 137 from 78 choices (route level 35)") == ("herbe_rare", 137),
      "journal : case d'herbe rare reconnue")

# solo / duo suivi combat par combat ; noms français des Pokémon modernes
_st8 = P.Store(os.path.join(tmp, "solo.json"), read_shared=False)
_c8 = _Ctr(_st8)
_st8.start_hunt("FALINKS", method="rare", battles="double")
_rare_battle(_c8, 621, [621])
check(_st8.hunt["battles"] == "single", "combats : chasse commencée en doubles, relancée en simple -> passe en simples")
_rare_battle(_c8, 621, [621, 621])
check(_st8.hunt["battles"] == "double", "combats : de nouveau un combat double -> repasse en doubles")
from eggbot.tracker import data as _D
check([s["id"] for s in _D.find("Grenousse")][:1] == ["FROAKIE"] and [s["id"] for s in _D.find("hexadron")][:1] == ["FALINKS"]
      and [s["id"] for s in _D.find("Froakie")][:1] == ["FROAKIE"] and [s["id"] for s in _D.find("ectoplasma")][:1] == ["GENGAR"],
      "recherche : noms français des Pokémon modernes (Grenousse, Hexadron) en plus des noms anglais")

# ---------------------------------------------------------------- chances de capture (fiche Pokédex)
from eggbot.tracker import catchcalc as _CC
check(abs(_CC.chance(3, 1.0, 100, 100) - 0.00416) < 0.0002, "capture : Terhal (taux 3), PV pleins, Poké Ball ≈ 0,42 %")
check(_CC.chance(3, None, 100, 100) == 1.0 and _CC.chance(255, 2.0, 100, 1, 2.0) == 1.0, "capture : Master Ball et cas faciles = 100 %")
check(_CC.chance(3, 2.0, 100, 1, 2.0) > _CC.chance(3, 1.0, 100, 100), "capture : PV bas + sommeil + Hyper Ball font monter la chance")
check(_CC.ball_bonus("faiblo", level=5) == 3.5 and _CC.ball_bonus("faiblo", level=35) == 1.0 and _CC.ball_bonus("rapide", turn=1) == 4.0
      and _CC.ball_bonus("chrono", turn=40) == 4.0 and _CC.ball_bonus("filet", types=["Water"]) == 3.0, "capture : bonus des Balls à condition")
_wd = tempfile.mkdtemp()
with open(os.path.join(_wd, "world.ini"), "w", encoding="utf-8") as _f:
    _f.write("# CATCH RATE: normal / double / four_times / always. Now: double\ncatch_rate=2\n")
check(_CC.world_setting(_wd) == ("double", 2.0) and _CC.world_setting(tempfile.mkdtemp()) == ("normal", 1.0),
      "capture : réglage « taux de capture » du monde lu dans world.ini")

check(_CC.advice("BELDUM", 30).startswith("Ball : Rapide Ball au 1er tour") and "ensuite Hyper Ball" in _CC.advice("BELDUM", 30),
      "compteur : Ball conseillée pour la cible (Rapide Ball au 1er tour, puis Hyper Ball)")

# ---------------------------------------------------------------- PV et statut du shiny lus à l'écran (chances de capture)
from eggbot.tracker import battlehud as _BH
from PIL import Image as _Img
import numpy as _np
_dd = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
_ta = _np.array(_Img.open(os.path.join(_dd, "combat_tauros_som_29pv.png")).convert("RGB"))
_au = _np.array(_Img.open(os.path.join(_dd, "combat_audino_shiny.png")).convert("RGB"))
_r = [(f["hp"], f["status"]) for f in _BH.read(_ta)]
check(_r == [(100, "sleep"), (29, "none")], f"combat : Tauros endormi (SOM) à 100 % et Tauros à 29 % lus à l'écran {_r}")
check([(f["hp"], f["status"]) for f in _BH.read(_au)] == [(100, "none"), (100, "none")], "combat : 2 Audino à 100 %, sans statut")
_ok = True
for _sz in ((1920, 1080), (1600, 900), (2560, 1440), (2560, 1080)):        # (le bot ramène toujours la capture à sa taille de référence)
    _rs = _np.array(_Img.fromarray(_ta).resize(_sz, _Img.BILINEAR))
    _rr = _BH.read(_rs)
    _ok = _ok and len(_rr) == 2 and [f["status"] for f in _rr] == ["sleep", "none"] and _rr[0]["hp"] >= 98 and abs(_rr[1]["hp"] - 29) <= 2
check(_ok, "combat : PV et statut lus à plusieurs tailles et formats (16:9, 21:9)")
_fs = _BH.read(_ta)
check(_BH.pick(_fs, _fs[1]["y"] - 40)["hp"] == 29 and _BH.pick(_fs, None) is None and _BH.pick(_fs[:1], None)["hp"] == 100,
      "combat : le cadre du shiny = celui sous l'étoile")
_full = _CC.top3("BELDUM", 30)[0][1]
_low = _CC.top3("BELDUM", 30, hp_pct=29, status="sleep")[0][1]
check(_low > _full * 2.5, f"capture : 29 % de PV + sommeil font bien monter les chances ({_full:.3f} -> {_low:.3f})")

# tour du combat lu dans le journal : la Rapide Ball n'est conseillée qu'au 1er tour
_st9 = P.Store(os.path.join(tmp, "tour.json"), read_shared=False)
_c9 = _Ctr(_st9)
for _l in ["WILD     shiny chance 4 in 8192 for species 128 at level 31", "DISPLAY  context battle",
           "BATTLE   move 13 stood still 90 frames at its end", "UI       keys: a page"]:
    _c9.handle(_GL.parse_line("11:02:05 INFO  " + _l))
_t1 = _st9.s.get("battle_turn")
for _l in ["UI       keys: a page", "BATTLE   move 399 stood still 116 frames at its end", "BATTLE   move 206 stood still 52 frames",
           "UI       keys: a page", "CATCH    ball 2 from battler 2 at battler 1 (picked 1)"]:
    _c9.handle(_GL.parse_line("11:02:41 INFO  " + _l))
check(_t1 == 1 and _st9.s.get("battle_turn") == 3, f"combat : animations d'ouverture pas comptées, puis 2 tours joués (tour {_t1} -> {_st9.s.get('battle_turn')})")
_b1 = [n for n, _p, _x in _CC.top3("TAUROS", 31, turn=1)]
_b2 = [n for n, _p, _x in _CC.top3("TAUROS", 31, turn=2)]
check(_b1[0] == "Rapide Ball" and "Rapide Ball" not in _b2[:1], f"capture : Rapide Ball en tête au 1er tour seulement ({_b1[0]} puis {_b2[0]})")

# barre de PV SANS l'option « pourcentage » du jeu (autre style : bordure gris-bleu, fond bleu nuit) : Métang à 5 % endormi
_me = _np.array(_Img.open(os.path.join(_dd, "combat_metang_som_5pv_sans_pourcent.png")).convert("RGB"))
_me0 = _np.array(_Img.open(os.path.join(_dd, "combat_metang_5pv_sans_pourcent.png")).convert("RGB"))
_rm = [(f["hp"], f["status"]) for f in _BH.read(_me)]
check(len(_rm) == 1 and 3 <= _rm[0][0] <= 8 and _rm[0][1] == "sleep", f"combat (barre sans %) : Métang à ~5 % et endormi {_rm}")
_rm0 = [(f["hp"], f["status"]) for f in _BH.read(_me0)]
check(len(_rm0) == 1 and _rm0[0][1] == "none", f"combat (barre sans %) : même Métang avant le sommeil {_rm0}")
from eggbot import grasshunt as _gh
_fp = []
for _f in ("iv_page_ectoplasma.png", "dialogue_its_you.webp", "man_walking_above.webp", "reference_frame.png"):
    _im = _np.array(_Img.open(os.path.join(_dd, _f)).convert("RGB"))
    if _gh.battle_menu(_im, _gh._cfg()):
        _fp.append(_f)
check(not _fp, f"combat : hors du menu de combat (page IV, dialogue, carte), aucune lecture de PV {_fp}")

# tour du combat SANS les lignes « UI keys » (VM) : compté au temps entre les actions
import eggbot.tracker.logcounter as _LC
_T = [1000.0]
_real_time = _LC.time.time
_LC.time.time = lambda: _T[0]
try:
    _st10 = P.Store(os.path.join(tmp, "tour_vm.json"), read_shared=False)
    _c10 = _Ctr(_st10)
    for _dt, _l in ((0, "WILD     shiny chance 4 in 8192 for species 602 at level 31"), (0, "WILD     shiny chance 4 in 8192 for species 603 at level 31"),
                    (0, "DISPLAY  context battle"), (2, "BATTLE   move 13 stood still 90 frames"), (1, "BATTLE   move 13 stood still 90 frames"),
                    (12, "BATTLE   move 399 stood still 116 frames"), (1, "BATTLE   move 206 stood still 52 frames"),
                    (15, "CATCH    ball 2 from battler 2 at battler 1 (picked 1)")):
        _T[0] += _dt
        _c10.handle(_GL.parse_line("11:02:05 INFO  " + _l))
    check(_st10.s.get("battle_turn") == 3, f"combat sans lignes de menu : intro ignorée, 2 tours comptés (tour {_st10.s.get('battle_turn')})")
    check(_st10.s.get("battle_foes") == [_D.from_internal(602), _D.from_internal(603)],
          "combat double : les 2 espèces du combat notées dans l'ordre du journal")
finally:
    _LC.time.time = _real_time
# shiny mal deviné (l'autre Pokémon du combat double) : corrigé, et la capture fait foi
_st11 = P.Store(os.path.join(tmp, "evo_shiny.json"), read_shared=False)
_st11.start_hunt("TYNAMO", method="rare")
_st11.encounter("TYNAMO", 31, battle_start=True)
_st11.shiny_seen("TYNAMO", source="test")
_st11.fix_pending("EELEKTRIK")
check(_st11.s["pending"]["sid"] == "EELEKTRIK" and _st11.s["pending"]["phase"], "shiny corrigé d'après l'étoile : Lampéroie (phase de la chasse Anchwatt)")
_st12 = P.Store(os.path.join(tmp, "evo_shiny2.json"), read_shared=False)
_st12.start_hunt("TYNAMO", method="rare")
_st12.encounter("TYNAMO", 31, battle_start=True)
_st12.shiny_seen("TYNAMO", source="test")
_e12 = _st12.caught("EELEKTRIK")
check(bool(_e12) and _e12["target"] == "EELEKTRIK" and "EELEKTRIK" in _st12.dex(), "capture : le Pokémon attrapé fait foi (Lampéroie, pas Anchwatt)")

print()
print("TOUT EST OK" if not bad else f"{len(bad)} ECHEC(S)")
sys.exit(1 if bad else 0)
