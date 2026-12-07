"""Données du tracker (lecture seule) : espèces, lieux, rencontres sauvages, carte de Sinnoh.

Fichiers dans eggbot/tracker/data/ :
  tracker_data.json  espèces (noms FR du jeu), lieux, 1 507 rencontres (herbes, grottes, surf, cannes, Poké Radar), zones de la carte.
                     Extrait de Shiny Tracker 0.7.6 (wiki Platinum Together) et des fichiers de carte du jeu (map_matrix / land_data).
  sinnoh_map.png     carte dessinée depuis les fichiers du jeu : 1 pixel = 1 case, 32 x 32 cases par morceau de carte.
  sprites/<slug>.png sprites shiny (première image des sprites de Shiny Tracker).
Ne dépend ni de Windows ni de tkinter.
"""
import json
import os
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")

METHODS = {          # méthode -> (libellé, ordre d'affichage)
    "grass": ("Herbes", 0), "cave": ("Grotte", 1), "surf": ("Surf", 2), "old_rod": ("Canne", 3),
    "good_rod": ("Super Canne", 4), "super_rod": ("Méga Canne", 5), "radar": ("Poké Radar", 6),
}
SETTINGS = {None: "", "modern": "MODERN POKéMON", "more": "MORE POKéMON"}
PERIODS = ("Matin", "Jour", "Nuit")

_cache = {}


def load() -> dict:
    """Toutes les données (chargées une seule fois)."""
    if "d" not in _cache:
        with open(os.path.join(DATA_DIR, "tracker_data.json"), encoding="utf-8") as f:
            d = json.load(f)
        d["by_id"] = {s["id"]: s for s in d["species"]}
        d["from_internal"] = {int(k): v for k, v in d["from_internal"].items()}
        d["zone_names"] = {int(k): v for k, v in d["zone_names"].items()}
        by_slug = {}
        for s in d["species"]:
            by_slug[slug_of(s["en"])] = s["id"]
            by_slug[s["id"].lower()] = s["id"]
        d["by_slug"] = by_slug
        zone_places = {}
        for key, p in d["places"].items():
            for z in p["chunk_zones"]:
                zone_places.setdefault(z, []).append(key)
        d["zone_places"] = zone_places
        zone_all = {}
        for key, p in d["places"].items():
            for z in p["zones"]:
                zone_all.setdefault(z, []).append(key)
        d["zone_all"] = zone_all
        marker_places = {}
        for key, p in d["places"].items():
            if p.get("marker"):
                marker_places.setdefault(p["marker"], []).append(key)
        d["marker_places"] = marker_places
        wild_by_area = {}
        for w in d["wild"]:
            wild_by_area.setdefault(w["a"], []).append(w)
        d["wild_by_area"] = wild_by_area
        _cache["d"] = d
    return _cache["d"]


def slug_of(name: str) -> str:
    """Nom anglais -> slug des sprites (pokemondb) : « Mr. Mime » -> mr-mime, « Nidoran♀ » -> nidoran-f, « Flabébé » -> flabebe."""
    s = name.replace("♀", "-f").replace("♂", "-m")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = s.lower().replace("'", "").replace(".", "").replace(":", "")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def species(sid: str):
    return load()["by_id"].get(sid)


def name(sid) -> str:
    s = species(sid) if sid else None
    return s["name"] if s else (str(sid).title() if sid else "—")


def from_internal(n: int):
    """Numéro interne du jeu (journal : « for species 396 ») -> identifiant d'espèce (« STARLY »), ou None."""
    return load()["from_internal"].get(int(n))


def from_slug(slug: str):
    """Slug de Shiny Tracker (« combusken », « nidoran-f ») -> identifiant d'espèce, ou None."""
    if not slug:
        return None
    return load()["by_slug"].get(slug.lower().split(":")[0])


# Noms français des Pokémon « modernes » (le jeu les affiche en anglais) : la recherche les trouve aussi par leur nom français.
MODERN_FR = {
    "VICTINI": "Victini", "SNIVY": "Vipélierre", "SERVINE": "Lianaja", "SERPERIOR": "Majaspic", "OSHAWOTT": "Moustillon",
    "DEWOTT": "Mateloutre", "SAMUROTT": "Clamiral", "COTTONEE": "Doudouvet", "WHIMSICOTT": "Farfaduvet", "SANDILE": "Mascaïman",
    "KROKOROK": "Escroco", "KROOKODILE": "Crocorible", "ZORUA": "Zorua", "ZOROARK": "Zoroark", "LITWICK": "Funécire", "LAMPENT":
    "Mélancolux", "CHANDELURE": "Lugulabre", "AXEW": "Coupenotte", "FRAXURE": "Incisache", "HAXORUS": "Tranchodon", "DEINO":
    "Solochi", "ZWEILOUS": "Diamat", "HYDREIGON": "Trioxhydre", "LARVESTA": "Pyronille", "VOLCARONA": "Pyrax", "RESHIRAM":
    "Reshiram", "ZEKROM": "Zekrom", "FROAKIE": "Grenousse", "FROGADIER": "Croâporal", "GRENINJA": "Amphinobi", "FLETCHLING":
    "Passerouge", "FLETCHINDER": "Braisillon", "TALONFLAME": "Flambusard", "HONEDGE": "Monorpale", "DOUBLADE": "Dimoclès",
    "AEGISLASH": "Exagide", "SWIRLIX": "Sucroquin", "SLURPUFF": "Cupcanaille", "TYRUNT": "Ptyranidur", "TYRANTRUM": "Rexillius",
    "SYLVEON": "Nymphali", "HAWLUCHA": "Brutalibré", "GOOMY": "Mucuscule", "SLIGGOO": "Colimucus", "GOODRA": "Muplodocus",
    "NOIBAT": "Sonistrelle", "NOIVERN": "Bruyverne", "XERNEAS": "Xerneas", "YVELTAL": "Yveltal", "WISHIWASHI": "Froussardine",
    "MIMIKYU": "Mimiqui", "ROOKIDEE": "Minisange", "CORVISQUIRE": "Bleuseille", "CORVIKNIGHT": "Corvaillus", "HATENNA":
    "Bibichut", "HATTREM": "Chapotus", "HATTERENE": "Sorcilence", "KUBFU": "Wushours", "URSHIFU": "Shifours", "SPRIGATITO":
    "Poussacha", "FLORAGATO": "Matourgeon", "MEOWSCARADA": "Miascarade", "TINKATINK": "Forgerette", "TINKATUFF": "Forgella",
    "TINKATON": "Forgelina", "CHESPIN": "Marisson", "QUILLADIN": "Boguérisse", "CHESNAUGHT": "Blindépique", "FENNEKIN": "Feunnec",
    "BRAIXEN": "Roussil", "DELPHOX": "Goupelin", "AUDINO": "Nanméouïe", "TEPIG": "Gruikui", "PIGNITE": "Grotichon", "EMBOAR":
    "Roitiflam", "DRILBUR": "Rototaupe", "EXCADRILL": "Minotaupe", "VENIPEDE": "Venipatte", "WHIRLIPEDE": "Scobolide",
    "SCOLIPEDE": "Brutapode", "SCRAGGY": "Baggiguane", "SCRAFTY": "Baggaïd", "TYNAMO": "Anchwatt", "EELEKTRIK": "Lampéroie",
    "EELEKTROSS": "Ohmassacre", "GOLETT": "Gringolem", "GOLURK": "Golemastoc", "LITLEO": "Hélionceau", "PYROAR": "Némélios",
    "FLABEBE": "Flabébé", "FLOETTE": "Floette", "FLORGES": "Florges", "ESPURR": "Psystigri", "MEOWSTIC": "Mistigrix", "INKAY":
    "Sepiatop", "MALAMAR": "Sepiatroce", "BINACLE": "Opermine", "BARBARACLE": "Golgopathe", "SKRELP": "Venalgue", "DRAGALGE":
    "Kravarech", "ZYGARDE": "Zygarde", "DIANCIE": "Diancie", "CRABRAWLER": "Crabagarre", "CRABOMINABLE": "Crabominable", "WIMPOD":
    "Sovkipou", "GOLISOPOD": "Sarmuraï", "DRAMPA": "Draïeul", "MAGEARNA": "Magearna", "ZERAORA": "Zeraora", "FALINKS": "Hexadron",
    "CAPSAKID": "Piétacé", "SCOVILLAIN": "Scovilain", "GLIMMET": "Germéclat", "GLIMMORA": "Floréclat", "TATSUGIRI": "Nigirigon",
    "DONDOZO": "Oyacata", "FRIGIBAX": "Frigodo", "ARCTIBAX": "Cryodo", "BAXCALIBUR": "Glaivodo",
}


def find(text: str) -> list:
    """Espèces dont le nom FR ou anglais commence par / contient le texte (recherche du dex et du choix de cible).
    Les Pokémon modernes se trouvent aussi par leur nom français (Grenousse -> Froakie, Hexadron -> Falinks)."""
    t = _fold(text)
    if not t:
        return list(load()["species"])

    def names(s):
        return (_fold(s["name"]), _fold(s["en"]), _fold(MODERN_FR.get(s["id"], "")))
    first = [s for s in load()["species"] if any(n and n.startswith(t) for n in names(s))]
    other = [s for s in load()["species"] if s not in first and any(n and t in n for n in names(s))]
    return first + other


def _fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()


def sprite_path(sid):
    s = species(sid)
    if not s:
        return None
    for suffix in (".png", ".v2.png"):            # « .v2 » : sprites des Pokémon modernes (autre source dans Shiny Tracker)
        p = os.path.join(DATA_DIR, "sprites", slug_of(s["en"]) + suffix)
        if os.path.exists(p):
            return p
    return None


def map_path() -> str:
    return os.path.join(DATA_DIR, "sinnoh_map.png")


def zone_at(x: int, y: int):
    """Zone du jeu sous la case (x, y) de la carte (0 = mer / décor), ou None hors carte."""
    g = load()["grid"]
    cx, cy = int(x) // g["chunk"], int(y) // g["chunk"]
    if not (0 <= cx < g["cols"] and 0 <= cy < g["rows"]):
        return None
    return g["zones"][cy * g["cols"] + cx]


def zone_chunks(zone: int) -> list:
    """Morceaux de carte (cx, cy) d'une zone : sert à la surligner."""
    g = load()["grid"]
    return [(i % g["cols"], i // g["cols"]) for i, z in enumerate(g["zones"]) if z == zone]


def places_for_zone(zone: int) -> list:
    return load()["zone_places"].get(zone, [])


def areas_for_zone(zone: int) -> list:
    """Lieux (avec leurs Pokémon) d'une zone du jeu, grande carte ou étage de grotte."""
    return load()["zone_all"].get(int(zone), [])


def places_for_marker(group: str) -> list:
    return load()["marker_places"].get(group, [])


def wild(area: str, method: str = None, setting_ok=("modern", "more", None)) -> list:
    rows = [w for w in load()["wild_by_area"].get(area, []) if (method is None or w["m"] == method) and w["set"] in setting_ok]
    return sorted(rows, key=lambda w: (METHODS.get(w["m"], ("", 9))[1], -max(w["c"])))


def where(sid: str) -> list:
    """Lieux où trouver une espèce à l'état sauvage : [(clé du lieu, méthode)]."""
    out = []
    for w in load()["wild"]:
        if w["s"] == sid and (w["a"], w["m"]) not in out:
            out.append((w["a"], w["m"]))
    return out


def radar_only(area: str = None) -> list:
    """Espèces qu'on ne trouve QU'au Poké Radar (nulle part ailleurs à l'état sauvage dans le jeu). area : limitées à ce lieu."""
    d = load()
    if "radar_only" not in d:
        normal = {w["s"] for w in d["wild"] if w["m"] != "radar"}
        d["radar_only"] = sorted({w["s"] for w in d["wild"] if w["m"] == "radar"} - normal)
    if area is None:
        return list(d["radar_only"])
    here = {w["s"] for w in d["wild_by_area"].get(area, []) if w["m"] == "radar"}
    return [s for s in d["radar_only"] if s in here]


HOW_FR = {"Gift": "Cadeau", "Egg": "Œuf", "Swarm": "Essaim", "Honey tree": "Arbre à miel", "Encounter": "Rencontre unique",
          "Great Marsh": "Grand Marais", "Trophy Garden": "Jardin Trophée", "Fossil": "Fossile", "Breed": "Élevage",
          "Roaming": "Vagabond", "Trade": "Échange", "Event": "Événement", "Other": "Autre"}


def other_ways(sid: str) -> list:
    """Autres façons de l'obtenir (cadeaux, essaims, arbres à miel, herbes rares, fossiles...) : [(type FR, où, quand)].
    Le détail vient du wiki Platinum Together (en anglais)."""
    return [(HOW_FR.get(o["how"], o["how"]), o["where"], o.get("when") or "") for o in load().get("other", []) if o["s"] == sid]


def evolves_from(sid: str):
    """(espèce de base, méthode en anglais) ou None."""
    for e in load().get("evolutions", []):
        if e["s"] == sid:
            return e["from"], e["method"]
    return None


def unobtainable(sid: str) -> bool:
    return sid in load().get("unobtainable", [])
