"""Vues Grottes / Ruines / Zones à part de la carte (comme Shiny Tracker) : chaque étage d'une grotte, chaque salle de ruine est un
morceau de sa carte du jeu, posé à sa place sur une grande planche, avec un cadre par lieu, les chemins entre étages en pointillés,
les portes et les objets ramassables. Chaque étage est une zone à part (clic = ses Pokémon, ses herbes rares).

data/layers.json : pour chaque vue, l'origine (cases de la grande carte), les morceaux [carte du jeu, zone, position, découpe], les
cadres des lieux, les chemins, les portes, les objets ; data/layer_<vue>.png : types de cases (maprender), calculés une fois depuis
map_matrix.narc / land_data.narc (données de positions de Shiny Tracker). Ne dépend ni de Windows ni de tkinter.
"""
import json
import os

from . import data
from . import maprender

KEYS = ("cave", "ruins", "side")
NAMES = {"over": "Grande carte", "cave": "Grottes", "ruins": "Ruines", "side": "Zones à part"}
KIND_LAYER = {"cave": "cave", "ruins": "ruins", "side": "side"}          # genre de pastille (data.markers) -> vue
_cache = {}


def load() -> dict:
    if "d" not in _cache:
        with open(os.path.join(data.DATA_DIR, "layers.json"), encoding="utf-8") as f:
            _cache["d"] = json.load(f)
    return _cache["d"]


def grid(key):
    return maprender.type_grid(os.path.join(data.DATA_DIR, f"layer_{key}.png"))


def layer(key) -> dict:
    return load()[key]


def part_at(key, x, y):
    """Morceau (étage / salle) sous la case (x, y) de la vue, ou None."""
    g = grid(key)
    xi, yi = int(x), int(y)
    if not (0 <= yi < g.shape[0] and 0 <= xi < g.shape[1]) or g[yi, xi] == maprender.VOID:
        return None
    for p in layer(key)["parts"]:
        if p["x"] <= xi < p["x"] + p["w"] and p["y"] <= yi < p["y"] + p["h"]:
            return p
    return None


def parts_of_zone(key, zone) -> list:
    return [p for p in layer(key)["parts"] if p["zone"] == zone]


def place_box(group_en):
    """(vue, [nom, x0, y0, x1, y1]) du cadre d'un lieu (nom anglais de data.markers), ou None."""
    for key in KEYS:
        for pl in layer(key)["places"]:
            if pl[0] == group_en:
                return key, pl
    return None


def locate(matrix, tx, ty):
    """Case (tx, ty) de la carte du jeu n° matrix -> (vue, x, y, zone) sur les planches, ou None."""
    for key in KEYS:
        for p in layer(key)["parts"]:
            if p["m"] == matrix and p["ox"] <= tx < p["ox"] + p["w"] and p["oy"] <= ty < p["oy"] + p["h"]:
                return key, p["x"] + tx - p["ox"], p["y"] + ty - p["oy"], p["zone"]
    return None


def part_label(zone) -> str:
    """Nom court d'un étage / d'une salle : le nom du lieu sans le nom de la grotte (« 1F Nord, Salle 1 »...)."""
    full = data.load()["zone_names"].get(zone, "")
    names = [data.load()["places"][a]["name"] for a in data.areas_for_zone(zone)]
    if names:
        best = names[0]
        grp = data.load()["places"][data.areas_for_zone(zone)[0]]["group"]
        short = best[len(grp):].strip(" ,-") if best.startswith(grp) else best
        short = short.replace("(", "").replace(")", "").strip()
        return (short[:1].upper() + short[1:]) if short else best
    return full


def entrances() -> list:
    """Entrées des lieux à part sur la grande carte, EXACTEMENT sur leur porte (comme Shiny Tracker) :
    [{"x", "y" (cases de la grande carte), "layer", "lx", "ly" (où l'on arrive dans la vue), "zone", "group"}]."""
    return load().get("entrances") or []


def groups_with_entrance() -> set:
    return {e["group"] for e in entrances()}
