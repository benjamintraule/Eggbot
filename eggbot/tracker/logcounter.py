"""Compteur de rencontres en fond : lit le journal du jeu (gamelog.LogWatcher) en permanence, que ce soit le bot ou toi qui joues.

Une ligne « WILD ... for species N » = une rencontre (un combat double en écrit deux : 2 rencontres, 1 combat).
Poké Radar : « used item 431 » arme le radar ; le combat suivant est un combat de chaîne. Même espèce que la chaîne et le combat
précédent de la chaîne gagné (K.O.) -> chaîne + 1, sinon la chaîne repart à 1. Un combat hors radar casse la chaîne.
La chance exacte (« shiny chance a in b ») est aussi lue à chaque combat : c'est elle qui fait foi.
Toutes les 3 s : synchro avec Shiny Tracker si son fichier a changé.
"""
import threading
import os
import time

from . import data


class Counter:
    def __init__(self, store, watcher_factory=None, poll: float = 0.25):
        self.store = store
        self.poll = poll
        self._factory = watcher_factory
        self.watcher = None
        self.status = "Journal du jeu : recherche..."
        self._stop = threading.Event()
        self._thread = None
        self.in_battle = False
        self.first_of_battle = False
        self.burst_n = 0                     # nombre de lignes WILD du combat qui commence (2 = combat double)
        self.rare_next = None                # espèce de la case d'herbe rare annoncée pour le combat qui commence
        self.streak = []                     # combats d'affilée sur une herbe rare de la même famille : [(espèce de la case, [rencontres])]
        self.wild_burst = False              # lignes WILD d'un même combat (un combat double en écrit deux, AVANT « context battle »)
        self.radar_armed = False
        self.radar_battle = False
        self.radar_ko = False
        self.chain, self.chain_sid = 0, None

    # ------------------------------------------------------------------ thread
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="tracker-compteur", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.store.flush(force=True)

    def _make_watcher(self):
        if self._factory:
            return self._factory()
        from ..gamelog import LogWatcher
        return LogWatcher()

    def _run(self) -> None:
        last_sync = last_try = last_save = 0.0
        save_mtime = None
        while not self._stop.is_set():
            now = time.time()
            try:
                if now - last_save >= 30.0:                 # shinies déjà dans le jeu (sauvegarde lue, jamais modifiée)
                    last_save = now
                    save_mtime = self._read_save(save_mtime)
                if now - last_sync >= 3.0:
                    last_sync = now
                    self.store.sync_shiny_tracker()
                if self.watcher is None or not self.watcher.available:
                    if now - last_try >= 10.0:
                        last_try = now
                        self.watcher = self._make_watcher()
                        self.status = ("Journal du jeu : lu en direct" if self.watcher.available
                                       else "Journal du jeu introuvable (lance le jeu une fois)")
                else:
                    self.step()
                self.store.flush()
            except Exception as e:                       # le compteur ne doit jamais tomber
                self.status = f"Compteur : erreur {e!r}"
            self._stop.wait(self.poll)

    def _read_save(self, last_mtime):
        from . import savescan
        p = savescan.save_path()
        try:
            m = os.path.getmtime(p)
        except OSError:
            return last_mtime
        if m == last_mtime:
            return last_mtime
        new = self.store.import_save(savescan.scan(p))
        try:
            got = self.store.target_in_save(savescan.scan_details(p))
            if got:
                from . import _request
                _request("show")
                from ..logger import log
                log(f"Tracker : shiny de la cible trouvé dans la sauvegarde ({data.name(got['target'])}, {got['count']} rencontres) : "
                    "chasse terminée et notée dans l'historique")
        except Exception:
            pass
        if new:
            try:
                from ..logger import log
                from . import data
                log("Tracker : shinies trouvés dans la sauvegarde du jeu : " + ", ".join(data.name(s) for s in new))
            except Exception:
                pass
        return m

    # ------------------------------------------------------------------ un tour : lit les nouvelles lignes
    def step(self) -> None:
        events = self.watcher.poll()
        for e in events:
            self.handle(e)
        ch = getattr(self.watcher, "last_chance", None)
        if ch and list(ch) != self.store.s.get("last_chance"):
            self.store.set_chance(*ch)

    def handle(self, e) -> None:
        kind = e[0]
        if kind == "combat":
            if self.burst_n:                             # 1 Pokémon = combat simple, 2 = double : le réglage de la chasse suit
                self.store.battle_size(self.burst_n)
                self.burst_n = 0
            self.in_battle, self.first_of_battle = True, not self.wild_burst
            self.wild_burst = False
        elif kind == "carte":
            self.in_battle = self.wild_burst = False
        elif kind == "menu":                             # le menu du tour est apparu : la prochaine action termine ce tour
            self.await_action = True
        elif kind == "action":
            # Tour du combat (pour la Rapide Ball, ×4 au 1er tour seulement, et la Chrono Ball). Les animations d'ouverture du
            # combat (talents...) sont aussi des « move » dans le journal, dans les toutes premières secondes. Un tour est compté :
            #  - à la 1re action après l'apparition d'un menu (« UI keys: a page »), quand le journal l'écrit ;
            #  - sinon (pas toujours écrit, ex. sur une VM) : action au moins 6 s après le début du combat et 3 s après la
            #    précédente (les actions d'un même tour s'enchaînent sans pause ; entre deux tours il faut choisir).
            now = time.time()
            t0 = getattr(self, "_battle_t0", 0.0)
            last = getattr(self, "_last_act", 0.0)
            if getattr(self, "await_action", False) or (t0 and now - t0 >= 6.0 and now - last >= 3.0):
                self.await_action = False
                self._set_turn(self._turn() + 1)
            self._last_act = now
        elif kind == "herbe_rare":
            self.rare_next = data.from_internal(e[1])
        elif kind == "radar":
            self.radar_armed = True
        elif kind == "ko":
            if self.radar_battle:
                self.radar_ko = True
        elif kind == "capture":                          # un Pokémon sauvage attrapé : si c'est le shiny vu en combat -> shiny dex
            entry = self.store.caught(data.from_internal(e[1]))
            if entry:
                try:
                    from . import _request
                    _request("show")                     # le panneau (et l'écran « Shiny capturé ! ») s'affiche même s'il était fermé
                except Exception:
                    pass
                try:
                    from ..logger import log
                    log(f"Tracker : shiny capturé, ajouté au dex : {data.name(entry['target'])}")
                except Exception:
                    pass
        elif kind == "rencontre":
            sid = data.from_internal(e[1])
            # Le jeu écrit les lignes WILD sur la carte, juste AVANT « context battle » : en combat double, la 2e ligne qui suit
            # directement la 1re est le même combat (sinon chaque Pokémon comptait pour un combat : combats x2).
            start = (self.first_of_battle or not self.in_battle) and not self.wild_burst
            if not self.in_battle:
                self.burst_n = 1 if start else self.burst_n + 1
            self.first_of_battle = False
            self.wild_burst = not self.in_battle
            if start:
                self._battle_starts(sid)
                self._foes = []
            if not self.in_battle or start:
                self._foes = (getattr(self, "_foes", None) or []) + [sid]
                d = getattr(self.store, "s", None)
                if isinstance(d, dict):
                    d["battle_foes"] = list(self._foes)
                self._set_turn(1)                               # nouveau combat : 1er tour
                self.await_action = False
                self._battle_t0, self._last_act = time.time(), 0.0
            now = time.time()
            self.store.encounter(sid, e[2], battle_start=start, now=now)
            self._rare_streak(sid, e[2], start, now)

    # ------------------------------------------------------------------ tour du combat (Rapide Ball, Chrono Ball)
    def _turn(self) -> int:
        d = getattr(self.store, "s", None)
        return int(d.get("battle_turn") or 1) if isinstance(d, dict) else 1

    def _set_turn(self, n: int) -> None:
        d = getattr(self.store, "s", None)
        if isinstance(d, dict):
            d["battle_turn"] = int(n)

    # ------------------------------------------------------------------ chasse lancée toute seule sur herbe rare
    def _rare_streak(self, sid, level, start, now) -> None:
        """Note les combats d'affilée sur la même herbe rare ; au 3e, la chasse de cette herbe est lancée (ou reprise) toute seule,
        avec ces premières rencontres comptées (rien de perdu)."""
        if start:
            base, self.rare_next = self.rare_next, None
            if base is None:                             # combat hors herbe rare : la série s'arrête
                self.streak = []
                return
            if self.streak and not self.store.same_family(self.streak[-1][0], base):
                self.streak = []
            self.streak.append((base, []))
        if not self.streak:
            return
        self.streak[-1][1].append((sid, level, bool(start), now))
        if len(self.streak) >= self.store.auto_rare_after():
            h = self.store.auto_rare(self.streak[-1][0], self.streak)
            self.streak = []                             # lancée, ou rien à faire (chasse Radar, même famille...) : on repart de zéro
            if h:
                try:
                    from . import _request
                    _request("show")                     # le petit compteur apparaît : la chasse tourne
                    from ..logger import log
                    log(f"Tracker : herbe rare de {data.name(h['target'])} : chasse lancée toute seule ({h['count']} rencontres déjà comptées)")
                except Exception:
                    pass

    def _battle_starts(self, sid) -> None:
        if self.radar_armed:
            self.radar_armed = False
            if self.chain and sid == self.chain_sid and self.radar_ko:
                self.chain += 1
            else:
                self.chain, self.chain_sid = 1, sid
            self.radar_battle, self.radar_ko = True, False
            self.store.radar(self.chain, self.chain_sid)
        else:
            self.radar_battle = False
            if self.chain:
                self.chain, self.chain_sid = 0, None
                self.store.radar(0, None)
