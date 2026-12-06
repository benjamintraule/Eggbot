"""Pension : savoir par le journal du jeu s'il y a VRAIMENT un œuf à prendre (Breed express / Breed shiny).

Le jeu écrit « WISH an Egg is waiting at the Day-Care » dans son journal chaque fois que le monsieur de la Pension a un nouvel œuf.
Le bot s'en sert en plus de l'image du monsieur :
  - pas d'œuf annoncé depuis le dernier pris : le monsieur vu « de côté » est une fausse alerte, ignorée (plus de demi-tour pour rien) ;
  - œuf annoncé : le bot réagit à la PREMIÈRE image « de côté » (plus besoin d'attendre que le sprite se rafraîchisse).
Prudence : tant que le journal n'a rien dit (début de partie, œuf déjà là au lancement) ou s'il se tait trop longtemps
(DAYCARE_LOG_MAX_WAIT secondes), le bot revient à la détection à l'image seule, comme avant. DAYCARE_FROM_LOG = False : désactivé.
"""
import threading
import time

_lock = threading.Lock()
_st = {"watcher": None, "pending": None, "since": 0.0, "last_poll": 0.0, "eggs_announced": 0}


def _enabled() -> bool:
    try:
        from . import config
        return bool(getattr(config, "DAYCARE_FROM_LOG", True))
    except Exception:
        return True


def _max_wait() -> float:
    try:
        from . import config
        return float(getattr(config, "DAYCARE_LOG_MAX_WAIT", 240))
    except Exception:
        return 240.0


def start(factory=None) -> None:
    """Début d'un mode Pension : on suit le journal à partir de MAINTENANT. État inconnu (= détection à l'image) jusqu'au
    premier œuf annoncé ou pris."""
    with _lock:
        _st["pending"], _st["since"], _st["last_poll"] = None, time.time(), 0.0
        if not _enabled():
            _st["watcher"] = None
            return
        try:
            if factory:
                _st["watcher"] = factory()
            else:
                from .gamelog import LogWatcher
                _st["watcher"] = LogWatcher()
        except Exception:
            _st["watcher"] = None


def poll(force: bool = False) -> None:
    """Lit les nouvelles lignes du journal (au plus 4 fois par seconde, appelable depuis n'importe quel thread)."""
    with _lock:
        w = _st["watcher"]
        now = time.time()
        if w is None or (not force and now - _st["last_poll"] < 0.25):
            return
        _st["last_poll"] = now
        try:
            events = w.poll()
        except Exception:
            events = []
        for e in events:
            if e and e[0] == "oeuf":
                _st["pending"] = True
                _st["since"] = now
                _st["eggs_announced"] += 1


def state():
    """True = un œuf attend (annoncé par le jeu), False = pas d'œuf depuis le dernier pris, None = on ne sait pas (image seule)."""
    poll()
    with _lock:
        if _st["watcher"] is None or not getattr(_st["watcher"], "available", True):
            return None
        p = _st["pending"]
        if p is False and time.time() - _st["since"] > _max_wait():
            return None                       # le journal se tait depuis trop longtemps : on ne lui fait plus confiance
        return p


def taken() -> None:
    """Le bot vient de prendre l'œuf (ou les œufs) : plus rien n'attend jusqu'à la prochaine annonce du jeu."""
    poll(force=True)                           # une annonce arrivée juste avant la prise compte pour CET œuf
    with _lock:
        if _st["watcher"] is not None:
            _st["pending"] = False
            _st["since"] = time.time()


def stop() -> None:
    with _lock:
        _st["watcher"] = None
        _st["pending"] = None
