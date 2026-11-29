"""Réglages du mode Reset légendaire modifiables depuis l'onglet « LÉGENDAIRE » du menu (enregistrés dans legend_settings.json).
Les valeurs de départ viennent de config.py (LEGEND_*). Pas de dépendance à l'interface : utilisable par legend.py comme par ui.py.
Les changements sont pris en compte à la tentative suivante, même pendant que le mode tourne."""
import json
import os
import threading

from . import config as C

FILE = os.path.join(C.SCRIPT_DIR, "legend_settings.json")
STAT_NAMES = ("PV", "Atq", "Déf", "A.Sp", "D.Sp", "Vit")
_lock = threading.Lock()
_S = None


def _defaults() -> dict:
    return {"stats": [n for n in C.LEGEND_IV_STATS if n in STAT_NAMES], "min": int(C.LEGEND_IV_MIN_PERFECT),
            "shiny": bool(C.LEGEND_STOP_ON_SHINY), "iv": bool(C.LEGEND_IV_CHECK),
            "scale": 1.0, "reset_wait": float(C.LEGEND_AFTER_RESET_WAIT)}


def _load() -> dict:
    s = _defaults()
    try:
        with open(FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data.get("stats"), list):
            s["stats"] = [n for n in data["stats"] if n in STAT_NAMES]
        if "min" in data:
            s["min"] = max(0, min(6, int(data["min"])))
        for k in ("shiny", "iv"):
            if k in data:
                s[k] = bool(data[k])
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
        out = {**_S, "stats": list(_S["stats"])}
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
        if key in ("shiny", "iv"):
            s[key] = bool(val)
        elif key == "min":
            s[key] = max(0, min(6, int(val)))
        elif key == "scale":
            s[key] = round(max(0.3, min(3.0, float(val))), 1)
        elif key == "reset_wait":
            s[key] = round(max(0.5, min(60.0, float(val))), 1)
    _edit(f)


def toggle_stat(i: int) -> None:
    def f(s):
        n = STAT_NAMES[i]
        s["stats"] = [x for x in STAT_NAMES if (x in s["stats"]) != (x == n)]      # garde l'ordre PV..Vit
    _edit(f)


def clear_stats() -> None:
    _edit(lambda s: s.update(stats=[]))


def add_min(d: int) -> None:
    _edit(lambda s: s.update(min=max(0, min(6, s["min"] + d))))


def toggle(key: str) -> None:
    _edit(lambda s: s.update({key: not s[key]}))


def add_scale(d: float) -> None:
    _edit(lambda s: s.update(scale=round(max(0.3, min(3.0, s["scale"] + d)), 1)))


def add_reset_wait(d: float) -> None:
    _edit(lambda s: s.update(reset_wait=round(max(0.5, min(60.0, s["reset_wait"] + d)), 1)))


def describe(s: dict = None) -> str:
    s = s or snapshot()
    if s["stats"]:
        return "31 en " + ", ".join(s["stats"])
    return f"au moins {s['min']} stat(s) à 31" if s["min"] > 0 else "aucun critère IV"
