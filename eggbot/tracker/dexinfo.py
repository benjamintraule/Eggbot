"""Fiche Pokédex : statistiques, talents, reproduction, sensibilités aux types, évolutions, attaques (data/dex_data.json).

Sources (via Shiny Tracker) : wiki Platinum Together (lieux, attaques, évolutions), Pokémon Showdown (stats de Platine, talents, poids),
PokéAPI (taux de capture, croissance, taille, poids, catégorie en français, EV, bonheur et expérience de base des jeux récents),
Pokémon Essentials (groupes d'œufs, sexe, cycles), pokemondb.net (expérience et bonheur de base de Platine, pour les 113 Pokémon que
Shiny Tracker avait téléchargés). Ne dépend ni de Windows ni de tkinter.
"""
import json
import os

from . import data

TYPES = ("Normal", "Fire", "Water", "Electric", "Grass", "Ice", "Fighting", "Poison", "Ground", "Flying", "Psychic", "Bug", "Rock",
         "Ghost", "Dragon", "Dark", "Steel", "Fairy")
TYPE_FR = {"Normal": "Normal", "Fire": "Feu", "Water": "Eau", "Electric": "Électrik", "Grass": "Plante", "Ice": "Glace",
           "Fighting": "Combat", "Poison": "Poison", "Ground": "Sol", "Flying": "Vol", "Psychic": "Psy", "Bug": "Insecte", "Rock": "Roche",
           "Ghost": "Spectre", "Dragon": "Dragon", "Dark": "Ténèbres", "Steel": "Acier", "Fairy": "Fée"}
TYPE_COLOR = {"Normal": "#9fa19f", "Fire": "#e62829", "Water": "#2980ef", "Electric": "#fac000", "Grass": "#3fa129", "Ice": "#3dcef3",
              "Fighting": "#ff8000", "Poison": "#9141cb", "Ground": "#915121", "Flying": "#81b9ef", "Psychic": "#ef4179", "Bug": "#91a119",
              "Rock": "#afa981", "Ghost": "#704170", "Dragon": "#5060e1", "Dark": "#624d4e", "Steel": "#60a1b8", "Fairy": "#ef70ef"}
# efficacité : attaque -> {défense: multiplicateur} (table moderne, la Fée est dans le jeu avec les Pokémon modernes)
_CHART = {
    "Normal": {"Rock": .5, "Ghost": 0, "Steel": .5},
    "Fire": {"Fire": .5, "Water": .5, "Grass": 2, "Ice": 2, "Bug": 2, "Rock": .5, "Dragon": .5, "Steel": 2},
    "Water": {"Fire": 2, "Water": .5, "Grass": .5, "Ground": 2, "Rock": 2, "Dragon": .5},
    "Electric": {"Water": 2, "Electric": .5, "Grass": .5, "Ground": 0, "Flying": 2, "Dragon": .5},
    "Grass": {"Fire": .5, "Water": 2, "Grass": .5, "Poison": .5, "Ground": 2, "Flying": .5, "Bug": .5, "Rock": 2, "Dragon": .5, "Steel": .5},
    "Ice": {"Fire": .5, "Water": .5, "Grass": 2, "Ice": .5, "Ground": 2, "Flying": 2, "Dragon": 2, "Steel": .5},
    "Fighting": {"Normal": 2, "Ice": 2, "Poison": .5, "Flying": .5, "Psychic": .5, "Bug": .5, "Rock": 2, "Ghost": 0, "Dark": 2,
                 "Steel": 2, "Fairy": .5},
    "Poison": {"Grass": 2, "Poison": .5, "Ground": .5, "Rock": .5, "Ghost": .5, "Steel": 0, "Fairy": 2},
    "Ground": {"Fire": 2, "Electric": 2, "Grass": .5, "Poison": 2, "Flying": 0, "Bug": .5, "Rock": 2, "Steel": 2},
    "Flying": {"Electric": .5, "Grass": 2, "Fighting": 2, "Bug": 2, "Rock": .5, "Steel": .5},
    "Psychic": {"Fighting": 2, "Poison": 2, "Psychic": .5, "Dark": 0, "Steel": .5},
    "Bug": {"Fire": .5, "Grass": 2, "Fighting": .5, "Poison": .5, "Flying": .5, "Psychic": 2, "Ghost": .5, "Dark": 2, "Steel": .5,
            "Fairy": .5},
    "Rock": {"Fire": 2, "Ice": 2, "Fighting": .5, "Ground": .5, "Flying": 2, "Bug": 2, "Steel": .5},
    "Ghost": {"Normal": 0, "Psychic": 2, "Ghost": 2, "Dark": .5},
    "Dragon": {"Dragon": 2, "Steel": .5, "Fairy": 0},
    "Dark": {"Fighting": .5, "Psychic": 2, "Ghost": 2, "Dark": .5, "Fairy": .5},
    "Steel": {"Fire": .5, "Water": .5, "Electric": .5, "Ice": 2, "Rock": 2, "Steel": .5, "Fairy": 2},
    "Fairy": {"Fire": .5, "Fighting": 2, "Poison": .5, "Dragon": 2, "Dark": 2, "Steel": .5},
}
EGG_FR = {"monster": "Monstre", "water1": "Aquatique 1", "water2": "Aquatique 2", "water3": "Aquatique 3", "bug": "Insectoïde",
          "flying": "Aérien", "field": "Terrestre", "fairy": "Fée", "grass": "Végétal", "humanlike": "Humanoïde", "mineral": "Minéral",
          "amorphous": "Amorphe", "ditto": "Métamorph", "dragon": "Draconique", "undiscovered": "Inconnu", "noeggs": "Inconnu"}
GROWTH_FR = {"slow": "Lente", "medium-slow": "Parabolique", "medium": "Moyenne", "medium-fast": "Moyenne", "fast": "Rapide",
             "slow-then-very-fast": "Erratique", "fast-then-very-slow": "Fluctuante", "erratic": "Erratique", "fluctuating": "Fluctuante"}
STAT_NAMES = ("PV", "Attaque", "Défense", "Atq. Spé.", "Déf. Spé.", "Vitesse")
CATEGORY_FR = {"Physical": "Physique", "Special": "Spéciale", "Status": "Statut"}

_cache = {}


def load() -> dict:
    if "d" not in _cache:
        with open(os.path.join(data.DATA_DIR, "dex_data.json"), encoding="utf-8") as f:
            _cache["d"] = json.load(f)
    return _cache["d"]


def info(sid) -> dict:
    return load()["species"].get(sid) or {}


def type_fr(t) -> str:
    return TYPE_FR.get(t, t)


def effectiveness(types) -> dict:
    """Dégâts reçus par type d'attaque : {type: multiplicateur}."""
    out = {}
    for atk in TYPES:
        m = 1.0
        for d in types:
            m *= _CHART.get(atk, {}).get(d, 1.0)
        out[atk] = m
    return out


def egg_groups(sid) -> list:
    return [EGG_FR.get(g.lower().replace(" ", "").replace("-", ""), g) for g in info(sid).get("egg") or []]


def gender_text(sid) -> tuple:
    """(texte, part de mâles 0..1 ou None si asexué)."""
    r = info(sid).get("gf")
    if r is None:
        return "?", 0.5
    if r < 0:
        return "Asexué", None
    female = r / 8
    if female == 0:
        return "100 % mâle", 1.0
    if female == 1:
        return "100 % femelle", 0.0
    return f"{round((1 - female) * 100, 1):g} % mâle, {round(female * 100, 1):g} % femelle", 1 - female


def catch_text(sid) -> str:
    c = info(sid).get("catch")
    if c is None:
        return "?"
    return f"{c} ({min(100.0, c / 3 / 255 * 100):.1f} % avec une Poké Ball, PV pleins)"


def growth_text(sid) -> str:
    g = info(sid).get("growth") or ""
    return GROWTH_FR.get(g, g.replace("-", " ").capitalize() or "?")


def cycles_text(sid) -> str:
    c = info(sid).get("cycles")
    return f"{c} (environ {c * 255:,} pas)".replace(",", " ") if c else "?"


def evolution_chain(sid) -> list:
    """Chaîne d'évolution complète de l'espèce, par étapes : [[(espèce, méthode)], [(espèce, méthode), ...], ...]."""
    evos = data.load().get("evolutions") or []
    parent = {e["s"]: (e["from"], e["method"]) for e in evos}
    root = sid
    seen = set()
    while root in parent and root not in seen:
        seen.add(root)
        root = parent[root][0]
    stages = [[(root, "")]]
    while True:
        nxt = [(e["s"], e["method"]) for cur, _m in stages[-1] for e in evos if e["from"] == cur]
        if not nxt:
            break
        stages.append(nxt)
    return stages


def move(mid) -> dict:
    m = load()["moves"].get(mid)
    if not m:
        return {"name": mid.replace("_", " ").title(), "type": "", "cat": "", "power": None, "acc": None, "pp": None, "desc": ""}
    return {"name": m[0], "type": m[1], "cat": CATEGORY_FR.get(m[2], m[2]), "power": m[3], "acc": m[4], "pp": m[5], "desc": m[6]}


def learnset(sid) -> dict:
    """{"lv": [(niveau, attaque)], "tm": [(CT, attaque)], "tutor": [attaque], "egg": [attaque]} (version Platinum Together)."""
    ls = info(sid).get("learn") or {}
    tms = load().get("tms") or {}
    return {"lv": [(lv, m) for lv, m in ls.get("lv") or []],
            "tm": [(t, tms.get(t, t.lower())) for t in ls.get("tm") or []],
            "tutor": list(ls.get("tutor") or []), "egg": list(ls.get("egg") or [])}
