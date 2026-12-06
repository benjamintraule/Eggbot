"""Herbes rares du jour (Platinum Together) pour N'IMPORTE QUELLE date : quel Pokémon, sur quelles cases.

Calcul retrouvé dans Shiny Tracker (module rare_calc) et vérifié : 16 jours de son fichier rare-grass.json identiques (Pokémon et nombre
de cases), et 14 herbes rares des journaux du jeu justes. Tous les joueurs ont la même liste : elle ne dépend que de la date (minuit,
heure de Paris).
  1. Graine du jour = lowbias32(année % 100 * 372 + mois * 31 + jour + 24301).
  2. Cases candidates = herbe haute des lieux connus (data/rare_tiles.json, lu une fois dans les fichiers du jeu).
  3. Blocs de 3 x 3 cases : un bloc est rare si lowbias32(graine ^ hachage(bloc)) % 1000 < 25.
  4. Pokémon = liste[lowbias32(lowbias32(graine ^ hachage(bloc)) ^ 0xa11ce) % taille] ; la liste grandit avec le niveau du lieu.
Ne dépend ni de Windows ni de tkinter.
"""
import collections
import datetime
import json
import os

from . import data

M32 = 0xFFFFFFFF
_cache = {}


def _load() -> dict:
    if "d" not in _cache:
        with open(os.path.join(data.DATA_DIR, "rare_tiles.json"), encoding="utf-8") as f:
            _cache["d"] = json.load(f)
    return _cache["d"]


def _lowbias_partial(h: int) -> int:
    h ^= h >> 16
    h = (h * 0x7feb352d) & M32
    h ^= h >> 15
    return (h * 0x846ca68b) & M32


def _lowbias(h: int) -> int:
    h = _lowbias_partial(h)
    return h ^ (h >> 16)


def _block(x: int, y: int) -> int:
    h = _lowbias_partial((((x // 3) * 0x466f45d) ^ ((y // 3) * 0x127409f)) & M32)
    return h ^ (h >> 16)


def seed_for(date: datetime.date) -> int:
    return _lowbias(((date.year % 100) * 372 + date.month * 31 + date.day + 24301) & M32)


def pool(level: int) -> list:
    p = _load()["pools"]
    return p["A"] + (p["B"] if level >= 16 else []) + (p["C"] if level >= 30 else []) + [s for s, lv in p["modern"] if lv <= level]


def paris_today(now: datetime.datetime = None) -> datetime.date:
    """Date du jour pour le jeu : minuit heure de Paris (heure d'été d'Europe comprise)."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    utc = now.astimezone(datetime.timezone.utc)
    y = utc.year

    def last_sunday(month):
        d = datetime.datetime(y, month, 31, 1, tzinfo=datetime.timezone.utc)
        return d - datetime.timedelta(days=(d.weekday() + 1) % 7)
    summer = last_sunday(3) <= utc < last_sunday(10)
    return (utc + datetime.timedelta(hours=2 if summer else 1)).date()


def day(date: datetime.date) -> dict:
    """Herbes rares d'un jour :
       {"places": [{"name", "areas", "map", "marker", "cells": [(x, y, espèce)]}],   (x, y : cases de l'image de la carte pour map 0)
        "species": [(espèce, nb de cases, [(nom du lieu, nb de cases, index du lieu)])]  du plus fréquent au moins fréquent}"""
    key = date.isoformat()
    if key in _cache:
        return _cache[key]
    s = seed_for(date)
    ox, oy = (data.load()["grid"].get("origin_chunk") or [0, 0])
    ox, oy = ox * 32, oy * 32                 # cases de la grande carte -> cases de l'image de la carte (elle commence au morceau 5)
    places = []
    per = collections.defaultdict(collections.Counter)
    for i, p in enumerate(_load()["places"]):
        lst = pool(p["level"])
        cells = []
        for x, y in p["tiles"]:
            v = _lowbias((s ^ _block(x, y)) & M32)
            if v % 1000 < 25:
                sid = lst[_lowbias(v ^ 0xa11ce) % len(lst)]
                cells.append((x - ox, y - oy, sid) if p["map"] == 0 else (x, y, sid))
                per[sid][i] += 1
        places.append({"name": p["name"], "areas": p["areas"], "map": p["map"], "marker": p.get("marker"), "level": p["level"],
                       "cells": cells})
    species = sorted(((sid, sum(c.values()), sorted(((places[i]["name"], n, i) for i, n in c.items()), key=lambda t: -t[1]))
                      for sid, c in per.items()), key=lambda t: (-t[1], data.name(t[0])))
    out = {"date": date, "places": places, "species": species}
    if len(_cache) > 40:
        for k in [k for k in _cache if k != "d"][:20]:
            _cache.pop(k, None)
    _cache[key] = out
    return out


def where_today(sid, date: datetime.date = None) -> list:
    """Lieux où l'espèce est en herbe rare ce jour-là : [(nom du lieu, nb de cases, index du lieu)]."""
    for s, _n, places in day(date or paris_today())["species"]:
        if s == sid:
            return places
    return []


def clusters(place: dict) -> list:
    """Groupes de cases rares voisines d'un lieu (pour poser UN sprite par touffe sur la carte) : [(x moyen, y moyen, espèce, nb)]."""
    groups = []
    for x, y, sid in place["cells"]:
        for g in groups:
            if g[2] == sid and abs(g[3] - x) <= 4 and abs(g[4] - y) <= 4:
                g[0] += x
                g[1] += y
                g[5] += 1
                break
        else:
            groups.append([x, y, sid, x, y, 1])
    return [(g[0] / g[5], g[1] / g[5], g[2], g[5]) for g in groups]
