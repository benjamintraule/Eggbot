"""Journal de session, statistiques et notifications sonores."""
import glob
import os
import threading
import time
import winsound

from .config import LOG_DIR, LOG_ENABLED, LOG_KEEP_FILES, RUNTIME

_lock = threading.Lock()
_file = None
stats = {"hatched": 0, "eggs_taken": 0, "errors": 0, "batches": 0, "t0": None, "mode": ""}


def start_session(mode: str) -> None:
    """Ouvre un nouveau journal (un fichier par lancement de mode) et remet les compteurs à zéro."""
    global _file
    stats.update(hatched=0, eggs_taken=0, errors=0, batches=0, t0=time.time(), mode=mode)
    if not LOG_ENABLED:
        return
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        old = sorted(glob.glob(os.path.join(LOG_DIR, "session_*.log")))
        for path in old[:max(0, len(old) - LOG_KEEP_FILES + 1)]:
            try:
                os.remove(path)
            except OSError:
                pass
        path = os.path.join(LOG_DIR, time.strftime("session_%Y%m%d_%H%M%S.log"))
        with _lock:
            if _file:
                _file.close()
            _file = open(path, "a", encoding="utf-8", buffering=1)
        log(f"=== Session : {mode} ===")
    except OSError:
        _file = None


def log(msg: str) -> None:
    if _file is None:
        return
    stamp = time.strftime("%H:%M:%S")
    with _lock:
        try:
            for line in str(msg).splitlines() or [""]:
                _file.write(f"[{stamp}] {line}\n")
        except (OSError, ValueError):
            pass


def bump(key: str, n: int = 1) -> None:
    stats[key] = stats.get(key, 0) + n
    if key == "hatched":                 # tracker shiny : un œuf éclos = une « rencontre » pour une chasse Masuda / Œufs
        try:
            from . import tracker
            tracker.egg_hatched(n)
        except Exception:
            pass


def duration() -> float:
    return 0.0 if stats["t0"] is None else time.time() - stats["t0"]


def summary() -> str:
    m, s = divmod(int(duration()), 60)
    h, m = divmod(m, 60)
    return (f"{stats['hatched']} éclosion(s), {stats['eggs_taken']} oeuf(s) pris, "
            f"{stats['batches']} lot(s), {stats['errors']} erreur(s) en {h}h{m:02d}m{s:02d}s")


def end_session(reason: str) -> None:
    global _file
    if stats["t0"] is None:
        return
    log(f"=== Fin : {reason} | {summary()} ===")
    with _lock:
        if _file:
            _file.close()
            _file = None
    stats["t0"] = None


# --- notifications sonores (dans un thread pour ne jamais bloquer le bot) ---
_PATTERNS = {
    "done":  [(900, 180), (1150, 180), (1400, 300)],       # fin d'un lot / d'un mode
    "alert": [(600, 350), (600, 350), (600, 350)],         # le bot ne peut plus continuer
    "error": [(400, 600)],                                 # erreur inattendue
    "stop":  [(700, 150)],                                 # arrêt demandé
}


def notify(kind: str) -> None:
    if not RUNTIME.get("sound", True):
        return
    if kind == "jackpot":                    # shiny : la musique choisie dans le tracker (Réglages), une seule fois par shiny
        try:
            from .tracker import sound
            sound.play()
        except Exception:
            pass
        return

    def play() -> None:
        for freq, ms in _PATTERNS.get(kind, []):
            try:
                winsound.Beep(freq, ms)
            except RuntimeError:
                return
    threading.Thread(target=play, daemon=True).start()
