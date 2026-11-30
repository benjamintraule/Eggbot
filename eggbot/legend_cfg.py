"""Réglages des resets du jeu (vitesse des pauses, attente après le reset), modifiables depuis l'onglet « Reset » du HUD (enregistrés dans legend_settings.json).
Les valeurs de départ viennent de config.py (LEGEND_*). Pas de dépendance à l'interface : utilisable par legend.py comme par ui.py.
Les changements sont pris en compte à la tentative suivante, même pendant que le mode tourne."""
import json
import os
import threading

from . import config as C

FILE = os.path.join(C.SCRIPT_DIR, "legend_settings.json")
_lock = threading.Lock()
_S = None


def _defaults() -> dict:
    return {"scale": 1.0, "reset_wait": float(C.LEGEND_AFTER_RESET_WAIT)}


def _load() -> dict:
    s = _defaults()
    try:
        with open(FILE, encoding="utf-8") as f:
            data = json.load(f)
        if "scale" in data:
            s["scale"] = max(0.3, min(3.0, float(data["scale"])))
        if "reset_wait" in data:
            s["reset_wait"] = max(0.5, min(60.0, float(data["reset_wait"])))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return s


def _save() -> None:
    try:
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(_S, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


_FACTOR = 1.0          # facteur de vitesse du jeu (x4 = 1.0, x1 = 4.0) : appliqué aux pauses par snapshot(), voir settings.py


def set_factor(f: float) -> None:
    global _FACTOR
    _FACTOR = max(0.1, float(f))


def snapshot(raw: bool = False) -> dict:
    """Copie des réglages actuels (chargés au premier appel). Par défaut, « scale » et « reset_wait » sont multipliés par le facteur de
    vitesse du jeu (x1 = pauses 4 fois plus longues) : le bot les lit tels quels. raw=True : valeurs saisies dans le HUD, sans facteur."""
    global _S
    with _lock:
        if _S is None:
            _S = _load()
        out = dict(_S)
    if not raw:
        out["scale"] = round(out["scale"] * _FACTOR, 3)
        out["reset_wait"] = round(out["reset_wait"] * _FACTOR, 3)
    return out


def _edit(fn) -> None:
    snapshot()
    with _lock:
        fn(_S)
        _save()


def set_value(key: str, val) -> None:
    """Fixe un réglage par son nom (utilisé par le catalogue de réglages du HUD)."""
    def f(s):
        if key == "scale":
            s[key] = round(max(0.3, min(3.0, float(val))), 1)
        elif key == "reset_wait":
            s[key] = round(max(0.5, min(60.0, float(val))), 1)
    _edit(f)
