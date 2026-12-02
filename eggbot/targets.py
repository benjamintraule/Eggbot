"""Cibles IV du Breed express : des règles « sexe + nombre minimum d'IV à 31 (+ stats obligatoires) ».

Exemple : règle 1 = mâle avec au moins 3 IV à 31, règle 2 = femelle avec au moins 4 IV à 31.
Le bot s'arrête dès qu'un Pokémon remplit UNE des règles (un 6 IV et, au choix, un shiny l'arrêtent toujours aussi).
Sans aucune règle : comportement d'origine (il ne cherche que le 6 IV).

Les règles se modifient dans la fenêtre « Cibles IV » (menu > « Cibles IV ») et sont enregistrées dans iv_rules.json
(à côté du script), donc retrouvées à chaque lancement. Ce module ne dépend d'aucune fenêtre : il se teste seul.
"""
import copy
import json
import os
import threading

from .config import *      # noqa: F401,F403

NAMES = ("PV", "Atq", "Déf", "A.Sp", "D.Sp", "Vit")
SEX_LABEL = {"M": "mâle", "F": "femelle", "*": "peu importe"}
MAX_RULES = 4

_FILE = globals().get("IV_RULES_FILE", os.path.join(SCRIPT_DIR, "iv_rules.json"))
_lock = threading.RLock()
_state = {"rules": [], "stop_shiny": True}


def _clean_rule(d) -> dict:
    """Règle propre à partir d'une valeur quelconque (fichier abîmé, ancienne version...)."""
    d = d if isinstance(d, dict) else {}
    sex = d.get("sex") if d.get("sex") in ("M", "F", "*") else "*"
    try:
        n = int(d.get("n", 6))
    except (TypeError, ValueError):
        n = 6
    req = d.get("req", [])
    req = sorted({int(i) for i in req if isinstance(i, int) and 0 <= i <= 5}) if isinstance(req, list) else []
    return {"sex": sex, "n": max(1, min(6, n)), "req": req}


def load() -> None:
    try:
        with open(_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    with _lock:
        rules = data.get("rules", [])
        _state["rules"] = [_clean_rule(r) for r in rules][:MAX_RULES] if isinstance(rules, list) else []
        _state["stop_shiny"] = bool(data.get("stop_shiny", True))


def save() -> None:
    with _lock:
        data = copy.deepcopy(_state)
    try:
        with open(_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


# --- lecture / modification (appelées par la fenêtre « Cibles IV », depuis un autre thread) ---
def get_rules() -> list:
    with _lock:
        return copy.deepcopy(_state["rules"])


def needs_gender() -> bool:
    """True si au moins une règle demande un sexe précis (♂ ou ♀) : il faut alors lire le sexe de chaque Pokémon (1re page du résumé)."""
    return any(r.get("sex", "*") != "*" for r in get_rules())


def stop_on_shiny() -> bool:
    with _lock:
        return bool(_state["stop_shiny"])


def add_rule() -> None:
    with _lock:
        if len(_state["rules"]) < MAX_RULES:
            _state["rules"].append({"sex": "*", "n": 6, "req": []})
    save()


def delete_rule(k: int) -> None:
    with _lock:
        if 0 <= k < len(_state["rules"]):
            del _state["rules"][k]
    save()


def set_sex(k: int, sex: str) -> None:
    with _lock:
        if 0 <= k < len(_state["rules"]) and sex in ("M", "F", "*"):
            _state["rules"][k]["sex"] = sex
    save()


def set_n(k: int, n: int) -> None:
    with _lock:
        if 0 <= k < len(_state["rules"]):
            _state["rules"][k]["n"] = max(1, min(6, int(n)))
    save()


def toggle_req(k: int, stat: int) -> None:
    with _lock:
        if 0 <= k < len(_state["rules"]) and 0 <= stat <= 5:
            req = set(_state["rules"][k]["req"])
            req.symmetric_difference_update({stat})
            _state["rules"][k]["req"] = sorted(req)
    save()


def toggle_shiny() -> None:
    with _lock:
        _state["stop_shiny"] = not _state["stop_shiny"]
    save()


# --- description ---
def describe_rule(r: dict) -> str:
    t = f"{SEX_LABEL[r['sex']]}, au moins {r['n']} IV à 31"
    if r["req"]:
        t += " dont " + ", ".join(NAMES[i] for i in r["req"])
    return t


def describe() -> str:
    rules = get_rules()
    return "  ·  ou  ·  ".join(describe_rule(r) for r in rules) if rules else "6 IV uniquement"


# --- décision ---
def evaluate(res: dict) -> dict:
    """Compare les Pokémon lus (résultat de ivcheck.run_after_batch) aux règles.
    Retourne {"matches": [(index du Pokémon, index de la règle)], "doubt": [index]}.
    « doubt » = le sexe n'a pas pu être lu, et une règle de sexe précis serait remplie si c'était le bon sexe : dans ce cas le bot ne
    doit RIEN relâcher (on ne jette jamais un Pokémon qui pourrait convenir)."""
    rules = get_rules()
    results, genders, values = res.get("results", []), res.get("genders", []), res.get("values", [])
    matches, doubt = [], []
    for i, n in enumerate(results):
        g = genders[i] if i < len(genders) else None
        vals = values[i] if i < len(values) else None
        hit, maybe = None, False
        for k, r in enumerate(rules):
            if n < r["n"]:
                continue
            if r["req"] and (vals is None or any(vals[s] != 31 for s in r["req"])):
                continue
            if r["sex"] == "*" or r["sex"] == g:
                hit = k
                break
            if g is None:
                maybe = True
        if hit is not None:
            matches.append((i, hit))
        elif maybe:
            doubt.append(i)
    return {"matches": matches, "doubt": doubt}


load()
