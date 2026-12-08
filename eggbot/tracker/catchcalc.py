"""Chances de capture (formule de Pokémon Platine, 4e génération), pour la fiche Pokédex.

Le taux de capture de chaque espèce vient des données du tracker (dex_data.json, « catch »). Le calcul est celui des jeux de
4e génération, sur lesquels Platinum Together est construit :
  a = (3 × PV max − 2 × PV restants) × taux × bonus de la Ball / (3 × PV max) × bonus du statut
  a ≥ 255 -> capture sûre ; sinon b = 1048560 / √(√(16711680 / a)) et la chance = (b / 65536)⁴ (4 secousses réussies).
Le réglage « Taux de capture » du monde (world.ini du jeu : normal / double / four_times / always) multiplie le taux.
Platinum Together ne publie pas sa formule exacte : les chances sont très proches, pas garanties au dixième près.
Ne dépend pas de tkinter : tests/test_tracker.py.
"""
import math
import os
import re

# (clé, nom affiché, bonus de base). Les Balls à condition calculent leur bonus dans ball_bonus().
BALLS = (
    ("poke", "Poké Ball", 1.0),
    ("super", "Super Ball", 1.5),
    ("hyper", "Hyper Ball", 2.0),
    ("master", "Master Ball", None),
    ("rapide", "Rapide Ball", None),
    ("sombre", "Sombre Ball", None),
    ("chrono", "Chrono Ball", None),
    ("faiblo", "Faiblo Ball", None),
    ("filet", "Filet Ball", None),
    ("scuba", "Scuba Ball", None),
    ("bis", "Bis Ball", None),
    ("safari", "Safari Ball", 1.5),
    ("luxe", "Luxe Ball", 1.0),
    ("soin", "Soin Ball", 1.0),
    ("honor", "Honor Ball", 1.0),
)

STATUS = (("none", "Aucun", 1.0), ("sleep", "Sommeil / Gel", 2.0), ("para", "Paralysie / Poison / Brûlure", 1.5))

WORLD_MULT = {"normal": 1.0, "double": 2.0, "four_times": 4.0, "always": math.inf}


def ball_bonus(key, level=50, types=(), turn=1, night_or_cave=False, underwater=False, caught_before=False):
    """Bonus de la Ball dans la situation donnée (4e génération), ou None pour la Master Ball (toujours)."""
    if key == "master":
        return None
    if key == "rapide":
        return 4.0 if turn <= 1 else 1.0
    if key == "sombre":
        return 3.5 if night_or_cave else 1.0
    if key == "chrono":
        return min(4.0, (max(1, turn) + 9) / 10.0)                # +0,1 par tour, ×4 au maximum (tour 31)
    if key == "faiblo":
        return max(1.0, (40 - int(level)) / 10.0)                # meilleure sur les bas niveaux, plus d'effet dès le niveau 30
    if key == "filet":
        return 3.0 if {"Water", "Bug"} & set(types or ()) else 1.0
    if key == "scuba":
        return 3.5 if underwater else 1.0
    if key == "bis":
        return 3.0 if caught_before else 1.0
    for k, _n, b in BALLS:
        if k == key:
            return b
    return 1.0


def max_hp(base_hp: int, level: int, iv: int = 15) -> int:
    """PV max d'un Pokémon sauvage (EV 0, IV moyen 15 par défaut)."""
    if base_hp == 1:                                             # Munja
        return 1
    return (2 * base_hp + iv) * level // 100 + level + 10


def chance(rate: int, ball: float, hp_max: int, hp_now: int, status: float = 1.0, world: float = 1.0) -> float:
    """Chance de capture d'un lancer (0 à 1)."""
    if ball is None or world == math.inf:
        return 1.0
    hp_max = max(1, int(hp_max))
    hp_now = max(1, min(int(hp_now), hp_max))
    a = (3 * hp_max - 2 * hp_now) * (rate * world * ball) / (3 * hp_max) * status
    a = math.floor(a)
    if a >= 255:
        return 1.0
    if a <= 0:
        return 0.0
    b = math.floor(1048560 / math.floor(math.sqrt(math.floor(math.sqrt(math.floor(16711680 / a))))))
    return min(1.0, (b / 65536) ** 4)


def balls_needed(p: float) -> float:
    """Nombre moyen de lancers pour une chance p par lancer."""
    return math.inf if p <= 0 else 1.0 / p


def table(rate, base_hp, types, level=50, hp_pct=100.0, one_hp=False, status="none", turn=1, night_or_cave=False,
          underwater=False, caught_before=False, world=1.0):
    """[(clé, nom, bonus ou None, chance)] pour toutes les Balls, de la meilleure à la moins bonne (Master Ball à part en tête)."""
    hm = max_hp(base_hp, level)
    hn = 1 if one_hp else max(1, round(hm * max(0.0, min(100.0, hp_pct)) / 100))
    st = next((m for k, _n, m in STATUS if k == status), 1.0)
    out = []
    for key, name, _b in BALLS:
        bb = ball_bonus(key, level, types, turn, night_or_cave, underwater, caught_before)
        out.append((key, name, bb, chance(rate, bb, hm, hn, st, world)))
    master = [x for x in out if x[0] == "master"]
    rest = sorted([x for x in out if x[0] != "master"], key=lambda x: -x[3])
    return master + rest


def world_setting(game_dir: str = None):
    """(nom du réglage, multiplicateur) lus dans world.ini du jeu : « CATCH RATE ... Now: double ». ("normal", 1) par défaut."""
    try:
        if game_dir is None:
            from ..gamelog import game_dir as _gd
            game_dir = _gd()
        with open(os.path.join(game_dir, "world.ini"), encoding="utf-8", errors="replace") as f:
            txt = f.read()
        m = re.search(r"#\s*CATCH RATE:.*?Now:\s*([a-z_]+)", txt, re.I)
        if m and m.group(1).lower() in WORLD_MULT:
            return m.group(1).lower(), WORLD_MULT[m.group(1).lower()]
    except OSError:
        pass
    return "normal", 1.0


WORLD_FR = {"normal": "normal", "double": "doublé (×2)", "four_times": "×4", "always": "toujours réussie"}


def _pct(p: float) -> str:
    return "100 %" if p >= 1 else (f"{p * 100:.1f} %" if p >= 0.01 else f"{p * 100:.2f} %").replace(".", ",")


def advice(sid, level=None) -> str:
    """Petite ligne du compteur : la meilleure Ball pour la cible, PV pleins et sans statut (le cas d'une chasse shiny).
    Ex. « Rapide Ball au 1er tour : 27 % · ensuite Hyper Ball : 11,8 % ». "" si inconnu."""
    try:
        from . import data, dexinfo
        inf = dexinfo.info(sid)
        sp = data.species(sid) or {}
    except Exception:
        return ""
    rate = inf.get("catch")
    if rate is None:
        return ""
    _w, mult = world_setting()
    lv = int(level or 30)
    base_hp = (inf.get("stats") or [50])[0]
    first = [r for r in table(rate, base_hp, sp.get("types") or (), level=lv, turn=1, world=mult) if r[0] != "master"]
    later = [r for r in table(rate, base_hp, sp.get("types") or (), level=lv, turn=2, world=mult)
             if r[0] not in ("master", "rapide", "safari")]
    b1, b2 = first[0], later[0]
    if b2[3] >= 1:                                   # même après le 1er tour, une Ball simple réussit à coup sûr
        return f"Ball : {b2[1]} suffit (100 %)"
    if b1[0] == b2[0]:
        return f"Ball conseillée : {b1[1]} ({_pct(b1[3])})"
    return f"Ball : {b1[1]} au 1er tour ({_pct(b1[3])}) · ensuite {b2[1]} ({_pct(b2[3])})"


def top3(sid, level=None, hp_pct=100.0, status="none", turn=1) -> list:
    """Les 3 meilleures Balls pour la cible, pour le compteur : [(nom, chance, note)]. PV (en %) et statut lus à l'écran
    (battlehud) quand on les connaît, sinon PV pleins et sans statut.
    La Rapide Ball ne vaut ×4 qu'au 1er tour : elle est notée « 1er tour »."""
    try:
        from . import data, dexinfo
        inf = dexinfo.info(sid)
        sp = data.species(sid) or {}
    except Exception:
        return []
    rate = inf.get("catch")
    if rate is None:
        return []
    _w, mult = world_setting()
    rows = [r for r in table(rate, (inf.get("stats") or [50])[0], sp.get("types") or (), level=int(level or 30), turn=int(turn or 1), world=mult,
                             hp_pct=hp_pct, status=status)
            if r[0] not in ("master", "safari")]
    return [(name, p, "1er tour" if key == "rapide" and int(turn or 1) <= 1 else "") for key, name, _b, p in rows[:3]]
