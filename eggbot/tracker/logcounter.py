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
            self.in_battle, self.first_of_battle = True, True
        elif kind == "carte":
            self.in_battle = False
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
            start = self.first_of_battle or not self.in_battle
            self.first_of_battle = False
            if start:
                self._battle_starts(sid)
            self.store.encounter(sid, e[2], battle_start=start)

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
