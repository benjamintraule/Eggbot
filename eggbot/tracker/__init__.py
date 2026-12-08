"""Tracker shiny intégré à EggBot (repris de Shiny Tracker) : compteur de rencontres, carte de Sinnoh cliquable, shiny dex.

  data.py     données : espèces, lieux, rencontres (Poké Radar compris), carte
  progress.py progression (tracker.json) + synchro en lecture seule avec Shiny Tracker
  logcounter.py compteur en fond (journal du jeu)
  window.py   panneau « Tracker » accroché sous le HUD (onglets Chasse / Carte / Pokédex, petit compteur pendant une chasse)

API pour le reste du bot :
  start()             lance le compteur (une seule fois)
  on_shiny(kind)      un mode a trouvé un shiny : "wild" (espèce = dernière rencontre du journal) ou "egg" (espèce = cible de la chasse)
  egg_hatched(n)      œufs éclos par le bot : comptent pour une chasse Masuda / Œufs
  open_window()       demande au HUD de montrer le panneau Tracker ; toggle_window() : l'ouvre / le ferme (★, F6)
"""
import os
import threading

_lock = threading.Lock()
_store = _counter = None
_req = {"kind": None}            # demande pour le panneau : "show" (shiny trouvé) ou "toggle" (bouton ★ / F6)


def store():
    global _store
    with _lock:
        if _store is None:
            from ..config import DATA_DIR
            from .progress import Store
            from .data import DATA_DIR as _TRK_DATA
            from .. import config as _cfg
            # progress_shared.json : écrit sur le PC qui a Shiny Tracker ; LU seulement là où on l'a demandé (config.json de la VM :
            # "TRACKER_USE_SHARED": true). Sans ça, quelqu'un à qui on donne le bot ne voit jamais la progression d'un autre.
            _store = Store(os.path.join(DATA_DIR, "tracker.json"), shared_path=os.path.join(_TRK_DATA, "progress_shared.json"),
                           read_shared=bool(getattr(_cfg, "TRACKER_USE_SHARED", False)))
        return _store


def counter():
    return _counter


def start():
    """Lance le compteur de fond (sans effet s'il tourne déjà). Ne lève jamais d'exception."""
    global _counter
    try:
        with _lock:
            if _counter is not None:
                return _counter
        s = store()
        from .logcounter import Counter
        c = Counter(s)
        c.start()
        _counter = c
        try:                                         # sprites animés de tous les Pokémon, téléchargés une fois en fond
            from .anim import prefetch_all
            prefetch_all()
        except Exception:
            pass
        return c
    except Exception as e:
        try:
            from ..logger import log
            log(f"Tracker : compteur indisponible ({e!r})")
        except Exception:
            pass
        return None


def _shiny_from_screen(s):
    """Combat double avec 2 espèces différentes (herbe rare à évolutions : Anchwatt + Lampéroie) : l'étoile est sur la ligne du
    nom du shiny ; le cadre du haut = la 1re ligne WILD du journal. Retourne l'espèce, ou None si on ne peut pas savoir."""
    try:
        bf = s.s.get("battle_foes") or []
        if len(bf) != 2 or bf[0] == bf[1]:
            return None
        from .. import grasshunt as gh
        from . import battlehud
        rgb = gh._grab()
        foes = battlehud.read(rgb)
        stars = gh.battle_stars(rgb)
        if len(foes) != 2 or not stars:
            return None
        f = battlehud.pick(foes, min(st_[1] for st_ in stars))
        return bf[foes.index(f)] if f else None
    except Exception:
        return None


def on_shiny(kind: str = "wild", place: str = "") -> None:
    """Appelée par les modes quand l'étoile shiny est vue. Ajoute l'espèce au shiny dex et clôt la chasse si c'est la cible."""
    try:
        s = store()
        sid = None
        if kind == "wild":
            if _counter is not None and _counter.watcher is not None:
                try:
                    for e in _counter.watcher.poll():        # lit les toutes dernières lignes (le combat vient de commencer)
                        _counter.handle(e)
                except Exception:
                    pass
            last = s.s.get("last_encounter")
            sid = last[0] if last else None
            sid = _shiny_from_screen(s) or sid             # combat double à 2 espèces : le cadre sous l'étoile dit laquelle
        from ..logger import log
        from . import data
        if kind == "wild":                           # pas encore à nous : il entre dans le dex à la CAPTURE (journal : « CATCH caught »)
            p = s.shiny_seen(sid or s.hunt.get("target"), source="EggBot", place=place)
            log(f"Tracker : shiny vu en combat : {data.name(p['sid'])} (ajouté au shiny dex quand il sera capturé)")
        else:                                        # œuf éclos : il est déjà dans l'équipe
            entry = s.shiny_found(sid or s.hunt.get("target"), source="EggBot", place=place)
            log(f"Tracker : shiny ajouté au dex : {data.name(entry['target'])}" + (" (phase)" if entry["phase"] else ""))
        _request("show")
    except Exception as e:
        try:
            from ..logger import log
            log(f"Tracker : shiny non enregistré ({e!r})")
        except Exception:
            pass


def egg_hatched(n: int = 1) -> None:
    """Appelée à chaque œuf éclos par le bot (logger.bump("hatched"))."""
    try:
        store().hatched(n)
    except Exception:
        pass


def _request(kind: str) -> None:
    with _lock:
        if _req["kind"] != "show":                     # « montrer » l'emporte sur « basculer »
            _req["kind"] = kind


def open_window() -> None:
    """Montre le panneau Tracker sous le HUD."""
    _request("show")


def toggle_window() -> None:
    """Bouton ★ du HUD / touche F6 : ouvre ou ferme le panneau Tracker."""
    _request("toggle")


def open_tab(tab: str) -> None:
    """Ouvre le panneau Tracker sur un onglet (ex. « profile » : clic sur la barre d'XP du HUD)."""
    _request("tab:" + tab)


def take_open_request():
    """Utilisée par le HUD à chaque tick : None, "show" ou "toggle" (une fois par demande)."""
    with _lock:
        kind, _req["kind"] = _req["kind"], None
    return kind


def panel_shown() -> bool:
    try:
        from .window import shown
        return shown()
    except Exception:
        return False


def hunter_level() -> int:
    """Niveau du profil de chasseur (débloque des thèmes et des effets du HUD). 1 si le tracker n'est pas prêt."""
    try:
        from . import profile
        return profile.cached_level(store())
    except Exception:
        return 1


_xpc = {"t": 0.0, "v": None, "gain": 0, "gain_t": 0.0, "last": None}


def xp_progress():
    """Pour la barre d'XP du HUD : (niveau, XP dans le niveau, XP du niveau entier, gain récent, âge du gain en s) ou None.
    Recalculé au plus toutes les 1,5 s : l'XP monte EN DIRECT à chaque rencontre / œuf de la chasse en cours."""
    import time as _t
    now = _t.time()
    try:
        if now - _xpc["t"] > 1.5:
            from . import profile
            s = profile.stats(store())
            xp = s["xp"]
            if _xpc["last"] is not None and xp > _xpc["last"]:
                _xpc["gain"] = (_xpc["gain"] if now - _xpc["gain_t"] < 4 else 0) + xp - _xpc["last"]
                _xpc["gain_t"] = now
            _xpc["last"] = xp
            _xpc["v"] = (s["level"], s["xp_in"], s["xp_need"])
            _xpc["t"] = now
    except Exception:
        return None
    if _xpc["v"] is None:
        return None
    return (*_xpc["v"], _xpc["gain"], now - _xpc["gain_t"])


def bar_label() -> str:
    """Texte de la puce ★ de la barre du HUD (récompense « Puce ★ de la barre » : niveau, rang)."""
    try:
        from . import profile
        st = store()
        lv = profile.cached_level(st)
        it = profile.equipped(st, "bar_badge", lv)
        if it[3]:
            return it[3].format(lv=lv, rank=profile.rank_of(lv))
    except Exception:
        pass
    return "★"
