"""Progression du tracker : chasse en cours, chasses en pause, historique, shiny dex, totaux. Enregistrée dans tracker.json
(dossier du bot, à côté des autres réglages ; pas envoyé sur GitHub : chaque PC garde sa progression).

Synchro avec Shiny Tracker (LECTURE SEULE : ses fichiers ne sont jamais modifiés) :
  %APPDATA%\\ShinyTracker\\config.json est relu au lancement puis dès qu'il change. On en reprend :
   - le shiny dex : toutes les espèces de son historique (« history »), de ses shiny notés à la main (« logged ») et de ses cartes shiny ;
   - son historique de chasses (affiché avec la mention « Shiny Tracker ») ;
   - sa chasse en cours : si le bot n'a pas de chasse, ou si sa chasse vient de Shiny Tracker (même run), les compteurs prennent la
     plus grande des deux valeurs (les deux programmes lisent le même journal du jeu : on ne les additionne JAMAIS) ;
   - ses chasses en pause (« saved_runs »), qu'on peut reprendre dans le bot.
Ne dépend ni de Windows ni de tkinter.
"""
import json
import math
import os
import threading
import time

from . import data

ST_DIR_DEFAULT = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ShinyTracker")

# Méthodes de chasse (comme Shiny Tracker). Le jeu tire le shiny en « tirages sur 8192 » (données du développeur, via Shiny Tracker) :
#   sauvage : 2 tirages (1/4096), herbes rares 4 (1/2048) ; +1 par Charme Chroma, +3 avec un Shiny Lure allumé ; 10 au plus ;
#   œufs : 1 tirage (1/8192), Masuda 6 (1/1365) ; +2 avec le Charme (un seul compte), +2 avec le Lure ; 10 au plus ;
#   Poké Radar : courbe de la 4e génération, jamais pire que le taux de base : 1/4096 jusqu'à 20, environ 1/200 dès 40.
#   clé : (nom, sous-titre, famille, tirages de base)
METHODS = {
    "rare": ("Herbes rares", "Doux Parfum sur herbe rare", "wild", 4),
    "sweet": ("Doux Parfum", "Herbes normales", "wild", 2),
    "full": ("Promenade", "Rencontres en marchant", "wild", 2),
    "sr": ("Soft resets", "Starters, légendaires", "wild", 2),
    "radar": ("Poké Radar", "Chaîne", "radar", 2),
    "masuda": ("Masuda", "Œufs, parent étranger", "egg", 6),
    "eggs": ("Œufs", "Sans Masuda", "egg", 1),
}
METHOD_ORDER = ("rare", "sweet", "full", "sr", "radar", "masuda", "eggs")
BATTLES = {"double": "Doubles", "single": "Simples", "unsure": "Je ne sais pas"}
_OLD_METHODS = {"Herbes rares (miel)": "rare", "Rencontres sauvages": "full", "Soft reset": "sr", "Poké Radar": "radar",
                "Masuda": "masuda", "Œufs (sans Masuda)": "eggs"}


IDLE_PAUSE_DEFAULT = 10                  # pause auto du chrono après 10 s sans rencontre (réglable dans Réglages)


def method_key(m) -> str:
    return m if m in METHODS else _OLD_METHODS.get(m, "full")


def is_egg(h) -> bool:
    return METHODS[method_key(h.get("method"))][2] == "egg"


def rolls(h) -> int:
    """Nombre de tirages sur 8192 pour cette chasse (sans la chaîne du Poké Radar)."""
    name, _sub, fam, base = METHODS[method_key(h.get("method"))]
    charms, lure = int(h.get("charms") or 0), bool(h.get("lure"))
    if fam == "egg":
        n = base + (2 if charms >= 1 else 0) + (2 if lure else 0)
    else:
        n = base + charms + (3 if lure else 0)
    return max(1, min(10, n))


def odds(h, chain: int = 0) -> float:
    """Chance d'un shiny PAR POKÉMON rencontré (ou par œuf) : 1 sur odds(h).
    Chasse sauvage : la chance exacte écrite par le jeu au dernier combat (« shiny chance a in b ») fait foi si elle a été lue avec
    la méthode actuelle (charmes, lure, chaîne du radar compris) ; sinon le calcul ci-dessous."""
    gc = h.get("game_chance")
    if gc and len(gc) == 3 and gc[2] == method_key(h.get("method")) and int(gc[0]) > 0 and not is_egg(h):
        return int(gc[1]) / int(gc[0])
    one_in = 8192 / rolls(h)
    if method_key(h.get("method")) == "radar" and chain >= 20:
        t = min(1.0, (chain - 20) / 20)
        one_in = min(one_in, math.exp(math.log(4096) + (math.log(200) - math.log(4096)) * t))
    return one_in


def per_battle(h, chain: int = 0) -> float:
    """1 sur ... par combat : en combat double, 2 Pokémon à chaque fois."""
    o = odds(h, chain)
    if h.get("battles") == "double" and not is_egg(h):
        return 1 / (1 - (1 - 1 / o) ** 2)
    return o


def step(h) -> int:
    """+1 du compteur : 2 Pokémon par combat en double."""
    return 2 if h.get("battles") == "double" and not is_egg(h) else 1


def progress_n(h) -> int:
    """Nombre qui compte pour les chances : la cible seulement (option) ou toutes les rencontres."""
    return int(h.get("target_seen") or 0) if (h.get("target_only") and not is_egg(h)) else int(h.get("count") or 0)


def luck(h, chain: int = 0) -> float:
    """Probabilité d'avoir déjà eu un shiny à ce stade (0 à 1)."""
    return 1 - (1 - 1 / odds(h, chain)) ** progress_n(h)


def rate(h):
    """Rencontres par heure (None tant qu'on n'a pas assez de temps de chasse)."""
    secs = int(h.get("secs") or 0)
    return h["count"] * 3600 / secs if secs >= 60 and h.get("count") else None


def _now() -> int:
    return int(time.time())


def new_hunt(target=None, method="full", **kw) -> dict:
    h = {"target": target, "method": method_key(method), "battles": "single", "charms": 0, "lure": False, "target_only": True,
         "status": "setup", "count": 0, "battles_n": 0, "target_seen": 0, "secs": 0, "started": _now(), "last": 0, "species": {},
         "phases": [], "st_run": None}
    h.update(kw)
    h["method"] = method_key(h["method"])
    return h


def _upgrade(h: dict) -> dict:
    """Chasses enregistrées par l'ancienne version (méthode en toutes lettres, « battles » = nombre de combats)."""
    h = dict(h)
    if isinstance(h.get("battles"), int):
        h["battles_n"] = h.pop("battles")
    h.setdefault("battles", "single")
    h["method"] = method_key(h.get("method"))
    for k, v in (("charms", 0), ("lure", False), ("target_only", True), ("battles_n", 0), ("species", {}), ("phases", []),
                 ("st_run", None), ("secs", 0), ("last", 0), ("target_seen", 0)):
        h.setdefault(k, v)
    h.setdefault("status", "paused" if h.get("count") else "setup")
    h.pop("odds", None)
    return h


def empty_state() -> dict:
    return {"version": 2, "hunt": new_hunt(), "paused": [], "ended": [], "history": [], "dex": {}, "dex_hidden": [],
            "world": {"encounters": 0, "battles": 0, "shinies": 0, "eggs": 0}, "radar": {"chain": 0, "species": None, "best": 0},
            "last_chance": None, "last_encounter": None, "setup": {}, "settings": {}, "pending": None, "st": {"dir": None, "mtime": 0, "seen": None, "runs": []}}


class Store:
    """État du tracker, partagé entre le compteur (thread de fond) et la fenêtre. Toutes les méthodes sont protégées par un verrou."""

    def __init__(self, path: str, st_dir: str = None, shared_path: str = None, read_shared: bool = True):
        self.path = path
        self.st_dir = st_dir
        self.read_shared = read_shared
        self.shared_path = shared_path          # copie du shiny dex / de l'historique pour les PC sans Shiny Tracker (la VM)
        self.lock = threading.RLock()
        self.celebrate = None                   # dernier shiny à fêter à l'écran (lu puis effacé par la fenêtre)
        self.ver = 0                     # +1 à chaque changement : la fenêtre ne se redessine que si ça bouge
        self.s = empty_state()
        self._dirty_t = 0.0
        self.load()

    # ------------------------------------------------------------------ fichier
    def load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            return
        base = empty_state()
        base.update(saved)
        old = dict(base.get("hunt") or {})
        base["hunt"] = _upgrade({**new_hunt(), **old})
        if "status" not in old:                  # ancienne version : elle comptait tout le temps -> la chasse en cours continue
            base["hunt"]["status"] = "running" if (old.get("count") or old.get("target")) else "setup"
            base["hunt"]["settings_from_st"] = bool(old.get("st_run"))    # combats, charmes... : repris de Shiny Tracker
        base["paused"] = [_upgrade({**h, "status": "paused"}) for h in base.get("paused") or []]
        base["world"] = {**empty_state()["world"], **(base.get("world") or {})}
        _fix_old_data(base)
        base["version"] = 2
        self.s = base
        self._read_shared()

    def save(self) -> None:
        with self.lock:
            tmp = self.path + ".tmp"
            try:
                os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.s, f, ensure_ascii=False)
                os.replace(tmp, self.path)
                self._dirty_t = 0.0
            except OSError:
                pass

    def touch(self, save_now: bool = False) -> None:
        """Note un changement. L'écriture du fichier est regroupée (au plus toutes les 5 s) sauf save_now."""
        self.ver += 1
        if save_now:
            self.save()
        elif not self._dirty_t:
            self._dirty_t = time.time()

    def flush(self, force: bool = False) -> None:
        if self._dirty_t and (force or time.time() - self._dirty_t >= 5.0):
            self.save()

    # ------------------------------------------------------------------ lecture
    @property
    def hunt(self) -> dict:
        return self.s["hunt"]

    @property
    def running(self) -> bool:
        return self.s["hunt"].get("status") == "running"

    @property
    def active(self) -> bool:
        """Une chasse existe (lancée ou mise en pause) : le petit compteur reste affiché, même en pause ou juste après un shiny."""
        return self.s["hunt"].get("status") in ("running", "paused")

    def chain(self) -> int:
        return int((self.s.get("radar") or {}).get("chain") or 0)

    # ------------------------------------------------------------------ comptage (appelé par le compteur)
    def idle_limit(self) -> int:
        """Pause auto du chrono : secondes sans rencontre après lesquelles le temps de chasse s'arrête (0 = jamais)."""
        try:
            return max(0, int((self.s.get("settings") or {}).get("idle_pause", IDLE_PAUSE_DEFAULT)))
        except (TypeError, ValueError):
            return IDLE_PAUSE_DEFAULT

    def idle(self, now=None) -> bool:
        """Vrai si la chasse tourne mais que le chrono est en pause auto (aucune rencontre depuis idle_limit secondes)."""
        h, lim = self.s["hunt"], self.idle_limit()
        if h.get("status") != "running" or is_egg(h) or not lim or not h.get("last"):
            return False
        return (now or time.time()) - h["last"] > lim

    def _tick_time(self, h, now, limit=300, idle=None):
        gap = now - (h.get("last") or 0)
        if h.get("last") and gap > 0:
            if idle:                             # pause auto : au plus « idle » secondes comptées entre deux rencontres
                h["secs"] += int(min(gap, idle))
            elif gap < limit:                    # temps de chasse : seulement entre deux rencontres rapprochées
                h["secs"] += int(gap)
        h["last"] = int(now)

    def encounter(self, sid, level=None, battle_start=False, now=None) -> None:
        """Un Pokémon sauvage vient d'apparaître (journal du jeu). Compté dans la chasse seulement si elle est lancée."""
        now = now or time.time()
        with self.lock:
            s, h = self.s, self.s["hunt"]
            s["world"]["encounters"] += 1
            if battle_start:
                s["world"]["battles"] += 1
            p = s.get("pending")
            if p and battle_start and now - (p.get("when") or now) > 5:
                self.pending_lost()
            s["last_encounter"] = [sid, level, int(now)]
            if h.get("status") == "running" and not is_egg(h):
                h["count"] += 1
                if battle_start:
                    h["battles_n"] += 1
                if sid and sid == h.get("target"):
                    h["target_seen"] += 1
                if sid:
                    h["species"][sid] = h["species"].get(sid, 0) + 1
                self._tick_time(h, now, idle=self.idle_limit())
            self.touch()

    def hatched(self, n: int = 1, now=None) -> None:
        """Œufs éclos par le bot (Breed express / shiny). Comptent pour une chasse aux œufs (Masuda, Œufs) lancée."""
        now = now or time.time()
        with self.lock:
            s, h = self.s, self.s["hunt"]
            s["world"]["eggs"] = s["world"].get("eggs", 0) + n
            if h.get("status") == "running" and is_egg(h):
                h["count"] += n
                h["target_seen"] += n
                self._tick_time(h, now, limit=600)
            self.touch()

    def set_chance(self, a: int, b: int) -> None:
        with self.lock:
            self.s["last_chance"] = [a, b]
            h = self.s["hunt"]
            if h.get("status") == "running" and not is_egg(h) and a > 0:
                h["game_chance"] = [int(a), int(b), method_key(h.get("method"))]   # utilisée par odds() : la vraie chance du jeu
            self.touch()

    def radar(self, chain: int, sid) -> None:
        with self.lock:
            r = self.s["radar"]
            r["chain"], r["species"] = chain, sid
            r["best"] = max(r.get("best", 0), chain)
            self.touch()

    # ------------------------------------------------------------------ chasse
    def setup(self) -> dict:
        """Réglages proposés pour une nouvelle chasse : les derniers utilisés."""
        h = self.s["hunt"]
        d = {"target": h.get("target"), "method": h.get("method"), "battles": h.get("battles"), "charms": h.get("charms", 0),
             "lure": h.get("lure", False), "target_only": h.get("target_only", True)}
        d.update({k: v for k, v in (self.s.get("setup") or {}).items() if v is not None})
        return d

    def start_hunt(self, target, method="rare", battles="single", charms=0, lure=False, target_only=True) -> None:
        """Nouvelle chasse lancée (la chasse en cours, si elle a des rencontres, part dans les chasses en pause)."""
        with self.lock:
            cur = self.s["hunt"]
            if cur.get("count"):
                self.s["paused"].insert(0, {**cur, "status": "paused"})
            self.s["setup"] = {"target": target, "method": method, "battles": battles, "charms": charms, "lure": lure,
                               "target_only": target_only}
            self.s["hunt"] = new_hunt(target, method, battles=battles, charms=int(charms), lure=bool(lure),
                                      target_only=bool(target_only), status="running")
            self.touch(True)

    def update_hunt(self, **kw) -> None:
        """Change un réglage de la chasse en cours (méthode, combats, charmes...) : les chances suivent."""
        with self.lock:
            h = self.s["hunt"]
            for k, v in kw.items():
                if k in ("target", "method", "battles", "charms", "lure", "target_only"):
                    h[k] = method_key(v) if k == "method" else v
            self.touch(True)

    def set_status(self, status: str) -> None:
        with self.lock:
            self.s["hunt"]["status"] = status
            self.touch(True)

    def toggle_run(self) -> None:
        with self.lock:
            h = self.s["hunt"]
            h["status"] = "paused" if h.get("status") == "running" else "running"
            h["last"] = 0                          # pas de « temps de chasse » compté pendant la pause
            self.touch(True)

    def end_hunt(self) -> None:
        """Arrête la chasse (sans shiny) : elle part dans les chasses en pause, retour à l'écran « Nouvelle chasse »."""
        with self.lock:
            h = self.s["hunt"]
            if h.get("count") or h.get("target"):
                self.s["paused"].insert(0, {**h, "status": "paused"})
            self.s["hunt"] = new_hunt(h.get("target"), h["method"], battles=h["battles"], charms=h["charms"], lure=h["lure"],
                                      target_only=h["target_only"])
            self.touch(True)

    def adjust(self, delta: int) -> None:
        """Boutons −1 / +1 : en combat double, un clic = un combat = 2 Pokémon."""
        with self.lock:
            h = self.s["hunt"]
            n = delta * step(h)
            h["count"] = max(0, h["count"] + n)
            if h.get("target"):
                h["target_seen"] = max(0, h["target_seen"] + n)
            if not is_egg(h):
                h["battles_n"] = max(0, h["battles_n"] + delta)
            self.touch(True)

    def set_target(self, sid, method=None) -> None:
        with self.lock:
            h = self.s["hunt"]
            if h["count"] and h.get("target") != sid:            # nouvelle cible : l'ancienne chasse part en pause
                self.s["paused"].insert(0, {**h, "status": "paused"})
                self.s["hunt"] = h = new_hunt(sid, method or h["method"], battles=h["battles"], charms=h["charms"], lure=h["lure"],
                                              target_only=h["target_only"])
            h["target"] = sid
            if method:
                h["method"] = method_key(method)
            self.touch(True)

    def set_method(self, method) -> None:
        self.update_hunt(method=method)

    def pause_hunt(self) -> None:
        self.end_hunt()

    def resume(self, i: int) -> None:
        with self.lock:
            if not (0 <= i < len(self.s["paused"])):
                return
            run = self.s["paused"].pop(i)
            cur = self.s["hunt"]
            if cur["count"]:
                self.s["paused"].insert(0, {**cur, "status": "paused"})
            if run.get("st_run"):                # d'autres copies de la même chasse Shiny Tracker : elles compteraient en double
                self.s["paused"] = [r for r in self.s["paused"] if r.get("st_run") != run["st_run"]
                                    or int(r.get("count") or 0) > int(run.get("count") or 0)]
            self.s["hunt"] = _upgrade({**new_hunt(), **run, "status": "running", "last": 0})
            self.touch(True)

    def finish_paused(self, i: int):
        """« Terminer » une chasse en pause sans shiny : elle part dans les chasses terminées (rencontres, temps et XP gardés, elle
        compte toujours dans les stats et le niveau). Retourne la chasse terminée (ou None)."""
        with self.lock:
            if not (0 <= i < len(self.s["paused"])):
                return None
            r = self.s["paused"].pop(i)
            r = {**r, "status": "ended", "ended": _now()}
            self.s.setdefault("ended", []).insert(0, r)
            del self.s["ended"][500:]
            self.touch(True)
            return dict(r)

    def unfinish(self, r) -> None:
        """Annuler « Terminer » : la chasse revient dans les chasses en pause."""
        with self.lock:
            lst = self.s.setdefault("ended", [])
            for j, e in enumerate(lst):
                if e.get("ended") == r.get("ended") and e.get("target") == r.get("target"):
                    lst.pop(j)
                    self.s["paused"].insert(0, {**e, "status": "paused"})
                    self.touch(True)
                    return

    def ended(self) -> list:
        with self.lock:
            return [dict(r) for r in self.s.get("ended") or []]

    def delete_paused(self, i: int) -> None:
        with self.lock:
            if 0 <= i < len(self.s["paused"]):
                self.s["paused"].pop(i)
                self.touch(True)

    # ------------------------------------------------------------------ shiny trouvé
    # ------------------------------------------------------------------ shiny vu en combat -> capturé (ou perdu)
    def shiny_seen(self, sid, source: str = "bot", place: str = "") -> dict:
        """Le bot voit l'étoile shiny en combat. Rien n'entre dans le shiny dex tant qu'il n'est pas CAPTURÉ (il peut être mis K.O. ou
        s'enfuir) : on note le shiny « en attente » et on prévient (écran + son)."""
        with self.lock:
            h = self.s["hunt"]
            sid = sid or h.get("target")
            p = {"sid": sid, "source": source, "place": place, "when": _now(), "count": h.get("count", 0),
                 "phase": bool(h.get("target")) and sid != h.get("target")}
            self.s["pending"] = p
            self.celebrate = {**p, "target": sid, "kind": "seen", "secs": h.get("secs", 0), "odds": round(odds(h, self.chain())),
                              "method": METHODS[h["method"]][0]}
            self.touch(True)
            return p

    def fix_pending(self, sid) -> None:
        """Le shiny en attente est en fait cette espèce (lue à l'écran : le cadre sous l'étoile)."""
        with self.lock:
            p = self.s.get("pending")
            if p and sid and p.get("sid") != sid:
                p["sid"] = sid
                tgt = self.s["hunt"].get("target")
                p["phase"] = bool(tgt) and sid != tgt
                self.touch(True)

    def caught(self, sid) -> dict:
        """Le journal du jeu dit qu'un Pokémon sauvage vient d'être attrapé. Si c'est le shiny en attente : shiny dex + historique."""
        with self.lock:
            p = self.s.get("pending")
            if not p:
                return None
            # Le shiny attendu peut avoir été mal deviné (combat double : la dernière rencontre du journal était l'AUTRE Pokémon,
            # par ex. Anchwatt au lieu de Lampéroie) : le Pokémon capturé pendant ce combat fait foi.
            self.s["pending"] = None
            entry = self.shiny_found(sid or p.get("sid"), source=p.get("source", "bot"), place=p.get("place", ""))
            self.celebrate = {**entry, "kind": "caught"}
            return entry

    def pending_lost(self) -> dict:
        """Le shiny en attente n'a pas été attrapé (nouveau combat sans capture) : noté « raté » dans l'historique, pas dans le dex."""
        with self.lock:
            p = self.s.get("pending")
            if not p:
                return None
            self.s["pending"] = None
            h = self.s["hunt"]
            self.s["history"].insert(0, {"target": p.get("sid"), "count": p.get("count"), "method": METHODS[h["method"]][0],
                                         "when": _now(), "phase": p.get("phase"), "source": p.get("source"), "lost": True})
            self.touch(True)
            return p

    def shiny_found(self, sid, source: str = "bot", place: str = "") -> dict:
        """Un shiny vient d'être trouvé. Cible de la chasse -> la chasse est terminée (historique) et repart à 0 (en pause) sur la
        même cible et les mêmes réglages. Autre espèce -> « phase » : notée, la chasse continue. L'espèce entre dans le shiny dex."""
        with self.lock:
            h = self.s["hunt"]
            now = _now()
            sid = sid or h.get("target")
            phase = bool(h.get("target")) and sid != h.get("target")
            entry = {"target": sid, "count": h["count"], "battles": h.get("battles_n", 0), "method": METHODS[h["method"]][0],
                     "odds": round(odds(h, self.chain())), "when": now, "started": h.get("started"), "secs": h.get("secs", 0),
                     "phase": phase, "source": source, "place": place}
            self.s["history"].insert(0, entry)
            self.add_dex(sid, source=source, when=now, count=h["count"])
            self.s["world"]["shinies"] += 1
            if phase:
                h["phases"].append({"target": sid, "count": h["count"], "when": now})
            elif sid:                                    # même cible, compteur à 0 : la chasse continue (le compteur reste à l'écran)
                self.s["hunt"] = new_hunt(h.get("target"), h["method"], battles=h["battles"], charms=h["charms"], lure=h["lure"],
                                          target_only=h["target_only"], status="running" if h.get("status") == "running" else "paused")
            self.celebrate = entry                       # l'écran « Shiny trouvé ! » (pas enregistré : un seul affichage)
            self.touch(True)
            return entry

    def import_save(self, found) -> list:
        """Shinies lus dans la sauvegarde du jeu ([(pid, espèce)]). Un même Pokémon (même PID) compte une fois PAR ESPÈCE : s'il évolue
        (Gobou shiny -> Flobio shiny), la nouvelle espèce entre aussi dans le shiny dex. Les espèces retirées à la main ne reviennent pas.
        Retourne les espèces nouvellement ajoutées au shiny dex."""
        new = []
        with self.lock:
            self.s["save_count"] = len(found)                       # nombre total de shinies possédés (équipe + boîtes)
            seen = set(self.s.setdefault("save_seen", []))          # « pid:espèce » déjà traités
            for pid, sid in found:
                key = f"{pid}:{sid}"
                if key in seen:
                    continue
                seen.add(key)
                if sid in self.s["dex_hidden"]:
                    continue
                if sid not in self.s["dex"]:
                    if sid not in new:
                        new.append(sid)
                    self.add_dex(sid, source="jeu")
                elif "jeu" not in self.s["dex"][sid].setdefault("sources", []):
                    self.s["dex"][sid]["sources"].append("jeu")
            self.s["save_seen"] = sorted(seen)
            # (l'ancien "save_pids", par PID seul, est gardé tel quel : il sert encore à compter les shinies échangés avant la mise à jour)
            self.touch(True)
        return new

    def target_in_save(self, details: dict):
        """Un shiny attrapé à la main (sans « ★ Capturé ! ») est dans la sauvegarde. Si c'est la cible de la chasse en cours OU d'une
        chasse en pause (ex. une chasse par évolution sur la même herbe rare : Embrylex, Ymphect, Tyranocif), CETTE chasse est notée dans
        l'historique (rencontres, temps) et repart à 0 avec la même cible et les mêmes réglages, sans s'arrêter : rien à relancer.
        Les autres chasses ne bougent pas. Seulement un Pokémon à TOI (ton ID), rencontré le jour où la chasse a commencé ou après, et
        pas déjà noté dans l'historique depuis ce jour-là. Réglages > « Remettre à 0 la chasse » permet de couper.
        Retourne la dernière entrée d'historique ajoutée, ou None."""
        if not details or not (self.s.get("settings") or {}).get("save_autoclose", True):
            return None
        with self.lock:
            done = set(self.s.setdefault("save_target_pids", []))
            got = None
            for p in details.get("mons") or []:
                sid = p.get("sid")
                if not sid or p.get("pid") in done:
                    continue
                if details.get("tid") is not None and p.get("tid") != details["tid"]:
                    continue                                   # échangé : pas trouvé pendant une de tes chasses
                cur = self.s["hunt"]
                if cur.get("target") == sid and cur.get("status") in ("running", "paused"):
                    where, h = "hunt", cur
                else:
                    k = next((k for k, r in enumerate(self.s["paused"]) if r.get("target") == sid), None)
                    if k is None:
                        continue
                    where, h = k, self.s["paused"][k]
                if is_egg(h) or not h.get("count"):
                    continue
                st_ = time.localtime(h.get("started") or _now())
                met = tuple(p.get("met_date") or (0, 0, 0))
                if met < (st_.tm_year % 100, st_.tm_mon, st_.tm_mday):
                    continue                                   # attrapé avant le début de cette chasse
                done.add(p.get("pid"))
                day0 = time.mktime((2000 + met[0], met[1], met[2], 0, 0, 0, 0, 0, -1))
                if any(r.get("target") == sid and not r.get("lost") and (r.get("when") or 0) >= day0 for r in self.s["history"]):
                    continue                                   # déjà noté (bouton Capturé ou bot) : rien à refaire
                if where == "hunt":
                    got = self.shiny_found(sid, source="jeu", place="sauvegarde du jeu")   # compteur à 0, la chasse continue
                else:
                    now = _now()
                    got = {"target": sid, "count": h["count"], "battles": h.get("battles_n", 0), "method": METHODS[method_key(h["method"])][0],
                           "odds": round(odds(h)), "when": now, "started": h.get("started"), "secs": h.get("secs", 0),
                           "phase": False, "source": "jeu", "place": "sauvegarde du jeu"}
                    self.s["history"].insert(0, got)
                    self.add_dex(sid, source="jeu", when=now, count=h["count"])
                    self.s["world"]["shinies"] += 1
                    self.s["paused"][where] = new_hunt(sid, h["method"], battles=h.get("battles", "single"), charms=h.get("charms", 0),
                                                       lure=h.get("lure", False), target_only=h.get("target_only", True),
                                                       status="paused")
                self.celebrate = {**got, "kind": "caught"}
            self.s["save_target_pids"] = sorted(done)
            if got:
                self.touch(True)
            return got

    def battle_size(self, n: int) -> None:
        """Un combat vient de commencer avec n Pokémon sauvages : la chasse lancée passe toute seule en combats simples (1) ou
        doubles (2), même si elle avait été commencée autrement (les chances par combat suivent)."""
        if n not in (1, 2):
            return
        with self.lock:
            h = self.s["hunt"]
            want = "double" if n == 2 else "single"
            if h.get("status") == "running" and not is_egg(h) and h.get("battles") != want:
                h["battles"] = want
                self.touch(True)

    # ------------------------------------------------------------------ chasse lancée toute seule sur herbe rare
    @staticmethod
    def same_family(a, b) -> bool:
        if not a or not b:
            return False
        if a == b:
            return True
        from . import raregrass
        return raregrass._root(a) == raregrass._root(b)

    def auto_rare_after(self) -> int:
        """Nombre de combats d'affilée sur la même herbe rare avant de lancer la chasse toute seule (0 = jamais)."""
        st_ = self.s.get("settings") or {}
        return 3 if st_.get("auto_rare", True) else 10 ** 9

    def auto_rare(self, base, streak):
        """Combats d'affilée sur l'herbe rare de « base » (streak : [(espèce de la case, [(espèce, niveau, début de combat, heure)])]).
        Lance la chasse toute seule si rien ne tourne, ou si la chasse lancée est une chasse herbes rares d'une AUTRE famille :
          - une chasse en pause de cette famille (Embrylex, Ymphect ou Tyranocif...) est reprise (la plus récente), sinon une
            nouvelle chasse « Herbes rares » sur l'espèce de la case, avec tes derniers charmes / lure ;
          - combats simples ou doubles : vu dans la série ;
          - les rencontres de la série sont comptées dans cette chasse (et retirées de l'ancienne si elle tournait).
        Jamais si la chasse lancée est d'une autre méthode (Poké Radar, Masuda...) ou de la même famille, ni si tu l'as mise en pause.
        Retourne la chasse lancée, ou None."""
        with self.lock:
            if not (self.s.get("settings") or {}).get("auto_rare", True) or not base:
                return None
            h = self.s["hunt"]
            st_ = h.get("status")
            if st_ == "running":
                if method_key(h.get("method")) != "rare" or not h.get("target") or self.same_family(h["target"], base):
                    return None
            elif st_ == "paused" and h.get("count"):
                return None                                   # mise en pause par toi : on n'y touche pas
            encs = [x for _b, lst in streak for x in lst]
            if st_ == "running":                              # ces rencontres ne sont pas à l'ancienne chasse
                for sid, _lv, start, _t in encs:
                    h["count"] = max(0, h["count"] - 1)
                    if start:
                        h["battles_n"] = max(0, h.get("battles_n", 0) - 1)
                    if sid and h["species"].get(sid):
                        h["species"][sid] -= 1
                        if not h["species"][sid]:
                            del h["species"][sid]
                    if sid and sid == h.get("target"):
                        h["target_seen"] = max(0, h["target_seen"] - 1)
            double = any(len(lst) >= 2 for _b, lst in streak)
            k = next((i for i, r in enumerate(self.s["paused"])
                      if method_key(r.get("method")) == "rare" and self.same_family(r.get("target"), base)), None)
            if k is not None:
                self.resume(k)
                self.s["hunt"]["battles"] = "double" if double else "single"
            else:
                su = self.setup()
                self.start_hunt(base, "rare", battles="double" if double else "single", charms=su.get("charms", 0),
                                lure=su.get("lure", False), target_only=su.get("target_only", True))
            self.s["hunt"]["auto"] = True
            for sid, lv, start, t in encs:
                self.encounter(sid, lv, battle_start=start, now=t)
            self.touch(True)
            return dict(self.s["hunt"])

    def add_dex(self, sid, source="manuel", when=None, count=None) -> None:
        if not sid:
            return
        with self.lock:
            d = self.s["dex"].setdefault(sid, {"first": when or _now(), "n": 0, "sources": []})
            d["n"] += 1
            if source not in d["sources"]:
                d["sources"].append(source)
            if count and not d.get("count"):
                d["count"] = count
            if sid in self.s["dex_hidden"]:
                self.s["dex_hidden"].remove(sid)
            self.touch(True)

    def remove_dex(self, sid) -> None:
        """Retire une espèce du dex. Si elle vient de Shiny Tracker, elle est masquée (sinon la synchro la remettrait)."""
        with self.lock:
            self.s["dex"].pop(sid, None)
            if sid not in self.s["dex_hidden"]:
                self.s["dex_hidden"].append(sid)
            self.touch(True)

    def dex(self) -> dict:
        """Espèces du shiny dex : {espèce: infos}. Bot + Shiny Tracker, moins celles masquées à la main."""
        with self.lock:
            out = {k: dict(v) for k, v in self.s["dex"].items()}
            for sid, info in (self.s["st"].get("dex") or {}).items():
                if sid in self.s["dex_hidden"]:
                    continue
                if sid in out:
                    out[sid]["sources"] = sorted(set(out[sid]["sources"]) | {"Shiny Tracker"})
                    out[sid]["first"] = min(out[sid]["first"], info["first"])
                else:
                    out[sid] = {"first": info["first"], "n": info["n"], "sources": ["Shiny Tracker"], "count": info.get("count")}
            return out

    def history(self) -> list:
        """Historique : bot + Shiny Tracker, du plus récent au plus ancien."""
        with self.lock:
            rows = [dict(r) for r in self.s["history"]] + [dict(r) for r in self.s["st"].get("history") or []]
        return sorted(rows, key=lambda r: r.get("when") or 0, reverse=True)

    def paused(self) -> list:
        with self.lock:
            return [dict(r) for r in self.s["paused"]]

    # ------------------------------------------------------------------ partage avec un PC sans Shiny Tracker (la VM)
    def _read_shared(self) -> None:
        """Sans Shiny Tracker sur ce PC : shiny dex et historique repris de la copie faite sur le PC qui l'a (progress_shared.json,
        envoyée sur GitHub avec le bot)."""
        if not self.read_shared or not self.shared_path or self.st_config_path() or not os.path.exists(self.shared_path):
            return
        try:
            with open(self.shared_path, encoding="utf-8") as f:
                sh = json.load(f)
        except (OSError, ValueError):
            return
        st = self.s["st"]
        st["dex"], st["history"] = sh.get("dex") or {}, sh.get("history") or []
        st["shared_from"] = sh.get("when")
        for sid, info in (sh.get("bot_dex") or {}).items():
            if sid not in self.s["dex"] and sid not in self.s["dex_hidden"]:
                self.s["dex"][sid] = {**info, "sources": sorted(set(info.get("sources") or []) | {"autre PC"})}
        known = {(r.get("target"), r.get("when")) for r in self.s["history"]}
        for r in sh.get("bot_history") or []:
            if (r.get("target"), r.get("when")) not in known:
                self.s["history"].append({**r, "source": "autre PC"})

    def _write_shared(self) -> None:
        """Sur le PC qui a Shiny Tracker : copie du shiny dex et de l'historique pour les autres PC (la VM) ; rien de secret."""
        if not self.shared_path:
            return
        st = self.s["st"]
        sh = {"when": _now(), "dex": st.get("dex") or {}, "history": st.get("history") or [],
              "bot_dex": self.s["dex"], "bot_history": [r for r in self.s["history"] if r.get("source") != "autre PC"]}
        try:
            old = None
            if os.path.exists(self.shared_path):
                with open(self.shared_path, encoding="utf-8") as f:
                    old = json.load(f)
            if old and {k: v for k, v in old.items() if k != "when"} == {k: v for k, v in sh.items() if k != "when"}:
                return                                   # rien de nouveau : on ne réécrit pas (pas de changement inutile pour git)
            tmp = self.shared_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(sh, f, ensure_ascii=False, indent=0)
            os.replace(tmp, self.shared_path)
        except (OSError, ValueError):
            pass

    # ------------------------------------------------------------------ synchro Shiny Tracker
    def st_config_path(self):
        d = self.st_dir or ST_DIR_DEFAULT
        p = os.path.join(d, "config.json")
        return p if os.path.exists(p) else None

    def sync_shiny_tracker(self, force: bool = False) -> str:
        """Relit Shiny Tracker si son fichier a changé. Retourne un court compte rendu ("" si rien à faire).
        Désactivée par défaut (le tracker du bot fait tout) : les shinies et le dex déjà importés restent, figés, et comptent toujours ;
        mais Shiny Tracker ne peut plus remplacer la chasse en cours ni retirer des chasses en pause. Réglages > « Synchro Shiny Tracker »."""
        if not (self.s.get("settings") or {}).get("st_sync", False):
            return ""
        p = self.st_config_path()
        if not p:
            return ""
        try:
            mt = os.path.getmtime(p)
        except OSError:
            return ""
        if not force and mt == self.s["st"].get("mtime"):
            return ""
        try:
            with open(p, encoding="utf-8") as f:
                c = json.load(f)
        except (OSError, ValueError):
            return ""                                   # fichier en cours d'écriture : on réessaiera au prochain tour
        with self.lock:
            st = self.s["st"]
            st["dir"], st["mtime"], st["seen"] = os.path.dirname(p), mt, _now()
            st["dex"], st["history"] = _st_dex(c), _st_history(c)
            st["paused"] = _st_paused(c)
            st["hunt_paused"] = bool(c.get("paused"))           # Shiny Tracker en pause : il ne compte pas (et ne donne pas d'XP)
            st["run"] = c.get("run_id")
            msg = self._merge_st_hunt(c)
            known = set(st.get("runs") or [])
            for run in st["paused"]:
                if run["st_run"] not in known:
                    self.s["paused"].append(run)
                    known.add(run["st_run"])
            st["runs"] = sorted(x for x in known if x is not None)
            self.touch(True)
            self._write_shared()
        return msg

    def st_paused_warning(self) -> str:
        """Texte d'avertissement quand la chasse est lancée ici mais que Shiny Tracker est en pause (il ne compte pas : pas d'XP)."""
        st, h = self.s["st"], self.s["hunt"]
        if h.get("status") == "running" and st.get("hunt_paused") and st.get("seen") and h.get("st_run") and h.get("st_run") == st.get("run"):
            return "⚠ Shiny Tracker est en pause : il ne compte pas ces rencontres (pas d'XP). Appuie sur ▶ dans Shiny Tracker."
        return ""

    def _merge_st_hunt(self, c: dict) -> str:
        h = self.s["hunt"]
        run = c.get("run_id")
        sid = data.from_slug(c.get("target") or "")
        cnt, bat, seen = int(c.get("count") or 0), int(c.get("battles") or 0), int(c.get("target_seen") or 0)
        settings = _st_settings(c)
        fresh = h.get("st_run") != run
        if h.get("st_run") == run or (not h.get("count") and h.get("status") != "running" and run not in set(self.s["st"].get("runs") or [])):
            if h.pop("settings_from_st", False):
                h.update(settings)
            if fresh:
                self.s["hunt"] = h = new_hunt(sid, st_run=run, started=int(c.get("run_started_unix") or _now()),
                                              status="paused" if c.get("paused") else "running", **settings)
            h["count"], h["battles_n"], h["target_seen"] = max(h["count"], cnt), max(h["battles_n"], bat), max(h["target_seen"], seen)
            h["target"] = h.get("target") or sid
            rs = c.get("run_stats") or {}
            h["secs"] = max(h.get("secs", 0), int(rs.get("hunt_secs") or 0))
            for k, n in (rs.get("species") or {}).items():          # Pokémon vus pendant la chasse (numéros internes du jeu)
                try:
                    sid2 = data.from_internal(int(k))
                except ValueError:
                    sid2 = None
                if sid2:
                    h["species"][sid2] = max(h["species"].get(sid2, 0), int(n or 0))
            self.s["st"]["runs"] = sorted(set(self.s["st"].get("runs") or []) | {run})
            return f"Chasse Shiny Tracker : {data.name(h['target'])} {h['count']} rencontres"
        if run not in set(self.s["st"].get("runs") or []) and sid:      # le bot chasse autre chose : la chasse de Shiny Tracker part en pause
            self.s["paused"].append(new_hunt(sid, count=cnt, battles_n=bat, target_seen=seen, st_run=run, status="paused",
                                             started=int(c.get("run_started_unix") or _now()), origin="Shiny Tracker", **settings))
            self.s["st"]["runs"] = sorted(set(self.s["st"].get("runs") or []) | {run})
        return ""


def _fix_old_data(base: dict) -> None:
    """Corrige une fois les données écrites par les anciennes versions.
    1) Combats doubles comptés en double (chaque Pokémon comptait pour un combat) : combats = rencontres / 2.
    2) Copies d'une même chasse Shiny Tracker (même st_run) dans les chasses en pause : elles faisaient compter les mêmes
       rencontres et le même temps deux ou trois fois dans le profil. On garde la plus avancée (la chasse en cours d'abord)."""
    fixes = base.setdefault("fixes", [])
    if "battles_x2" not in fixes:
        for h in [base["hunt"]] + base["paused"] + list(base.get("ended") or []):
            n = int(h.get("count") or 0)
            if h.get("battles") == "double" and n and int(h.get("battles_n") or 0) > n * 0.75:
                h["battles_n"] = (n + 1) // 2
        fixes.append("battles_x2")
    cur = base["hunt"]
    best = {}
    if cur.get("st_run"):
        best[cur["st_run"]] = ("hunt", int(cur.get("count") or 0))
    for k, r in enumerate(base["paused"]):
        sr = r.get("st_run")
        if sr and (sr not in best or (best[sr][0] != "hunt" and int(r.get("count") or 0) > best[sr][1])):
            best[sr] = (k, int(r.get("count") or 0))
    base["paused"] = [r for k, r in enumerate(base["paused"]) if not r.get("st_run") or best.get(r["st_run"], (k,))[0] == k]


# ---------------------------------------------------------------------- lecture du format de Shiny Tracker
def _method_from_st(m: str) -> str:
    m = (m or "").lower().replace(" ", "")
    if "masuda" in m:
        return "masuda"
    if "rare" in m:
        return "rare"
    if "radar" in m:
        return "radar"
    if "reset" in m:
        return "sr"
    if "sweet" in m:
        return "sweet"
    return "full"


def _st_settings(c: dict) -> dict:
    bt = (c.get("battle_type") or "").lower()
    return {"method": _method_from_st(c.get("hunt_method")),
            "battles": "double" if bt.startswith("double") else ("single" if bt.startswith("single") else "unsure"),
            "charms": int(c.get("shiny_charms") or 0), "lure": bool(c.get("shiny_lure")),
            "target_only": bool(c.get("odds_target_only", True))}


def _st_dex(c: dict) -> dict:
    out = {}

    def add(slug, when, count=None):
        sid = data.from_slug(slug)
        if not sid:
            return
        d = out.setdefault(sid, {"first": when or 0, "n": 0})
        d["n"] += 1
        if when and (not d["first"] or when < d["first"]):
            d["first"] = when
        if count and not d.get("count"):
            d["count"] = count

    for r in c.get("history") or []:
        add(r.get("slug") or r.get("target"), r.get("when_unix"), r.get("encounters"))
    for r in c.get("logged") or []:
        add(r.get("slug"), r.get("when_unix") or r.get("logged_unix"))
    for key in c.get("cards_shiny_keys") or []:
        parts = str(key).split(":")
        if len(parts) >= 2:
            try:
                when = int(parts[0]) // 1000
            except ValueError:
                when = None
            add(parts[1], when)
    # les cartes répètent souvent un shiny déjà dans l'historique : on ne compte un exemplaire en plus que s'il n'y était pas
    hist = {}
    for r in (c.get("history") or []) + (c.get("logged") or []):
        sid = data.from_slug(r.get("slug") or "")
        if sid:
            hist[sid] = hist.get(sid, 0) + 1
    for sid, d in out.items():
        d["n"] = max(hist.get(sid, 0), 1)
    return out


def _st_history(c: dict) -> list:
    rows = []
    for r in c.get("history") or []:
        rows.append({"target": data.from_slug(r.get("slug") or "") or r.get("target"), "count": r.get("encounters") or 0,
                     "battles": r.get("battles") or 0, "method": METHODS[_method_from_st(r.get("method"))][0], "odds": r.get("odds_one_in"),
                     "when": r.get("when_unix"), "started": r.get("started_unix"), "secs": (r.get("stats") or {}).get("hunt_secs", 0),
                     "phase": bool(r.get("phase")), "source": "Shiny Tracker", "place": ""})
    for r in c.get("logged") or []:
        rows.append({"target": data.from_slug(r.get("slug") or ""), "count": r.get("encounters") or 0, "battles": 0,
                     "method": r.get("method") or "Ajouté à la main", "odds": None, "when": r.get("when_unix") or r.get("logged_unix"),
                     "phase": False, "source": "Shiny Tracker", "place": r.get("place") or ""})
    return rows


def _st_paused(c: dict) -> list:
    out = []
    base = _st_settings(c)
    for r in c.get("saved_runs") or []:
        sid = data.from_slug(r.get("target") or "")
        out.append(new_hunt(sid, count=int(r.get("count") or 0), battles_n=int(r.get("battles") or 0),
                            target_seen=int(r.get("target_seen") or 0), st_run=r.get("id"), started=r.get("started_unix") or 0,
                            secs=int(((r.get("stats") or {}).get("hunt_secs")) or 0), origin="Shiny Tracker", status="paused",
                            **{**base, "method": "full"}))
    return out
