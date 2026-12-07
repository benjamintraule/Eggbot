"""Shinies déjà dans le jeu : lit la sauvegarde (save.bin, LECTURE SEULE) pour remplir le shiny dex dès le premier lancement.

La sauvegarde de Platinum Together garde le format des Pokémon de Platine (136 octets chiffrés par Pokémon, équipe et boîtes du PC).
Un Pokémon est shiny si (ID dresseur ^ ID secret ^ PID haut ^ PID bas) < 8. On ne garde que l'espèce ; chaque Pokémon (son PID) n'est
compté qu'une fois, même si la sauvegarde est relue plus tard. Le fichier n'est jamais modifié ni verrouillé (lu d'un coup puis fermé).
"""
import os
import struct

from . import data

_ORDERS = ("ABCD", "ABDC", "ACBD", "ACDB", "ADBC", "ADCB", "BACD", "BADC", "BCAD", "BCDA", "BDAC", "BDCA",
           "CABD", "CADB", "CBAD", "CBDA", "CDAB", "CDBA", "DABC", "DACB", "DBAC", "DBCA", "DCAB", "DCBA")
_SIZE = 136


def save_path() -> str:
    try:
        from ..gamelog import game_dir
        d = game_dir()
    except Exception:
        d = os.path.join(os.environ.get("LOCALAPPDATA", ""), "PlatinumTogether", "Game")
    return os.path.join(d, "save.bin")


def _decode(raw: bytes):
    pid, _f, chk = struct.unpack_from("<IHH", raw, 0)
    if pid == 0:
        return None
    words = struct.unpack_from("<64H", raw, 8)
    seed, out = chk, []
    for w in words:
        seed = (seed * 0x41C64E6D + 0x6073) & 0xFFFFFFFF
        out.append(w ^ (seed >> 16))
    if sum(out) & 0xFFFF != chk:
        return None
    order = _ORDERS[((pid >> 13) & 31) % 24]
    a, b = order.index("A"), order.index("B")
    species, _item, tid, sid = out[a * 16:a * 16 + 4]
    if not species:
        return None
    egg = bool(out[b * 16 + 9] >> 14 & 1)                # œuf pas encore éclos : il n'est pas encore « attrapé »
    return pid, species, (tid ^ sid ^ (pid >> 16) ^ (pid & 0xFFFF)) < 8 and not egg


def scan_details(path: str = None) -> dict:
    """{"mons": [Pokémon shiny (dict de boxes.decode)], "tid": ID dresseur du joueur} ou {} sans sauvegarde.
    L'ID du joueur = celui le plus fréquent dans l'équipe et les boîtes (les Pokémon échangés ont un autre ID)."""
    from . import boxes
    import collections
    r = boxes.read(path or save_path())
    if not r:
        return {}
    allp = [p for p in list(r.get("party") or []) + [p for b in r.get("boxes") or [] for p in b] if p]
    tids = collections.Counter(p.get("tid") for p in allp if not p.get("egg"))
    return {"mons": [p for p in allp if p.get("shiny") and not p.get("egg") and p.get("sid")],
            "tid": tids.most_common(1)[0][0] if tids else None}


def scan(path: str = None) -> list:
    """[(pid, espèce du tracker)] des Pokémon shiny de la sauvegarde (équipe + boîtes). [] si pas de sauvegarde.
    Lit la copie la plus récente de l'équipe et des boîtes (boxes.read) : avant, tout le fichier était parcouru, y compris l'ancienne
    copie, et un Pokémon envoyé sur la GTS ou relâché comptait encore. Les œufs pas encore éclos ne comptent pas."""
    from . import boxes
    r = boxes.read(path or save_path())
    if not r:
        return []
    found = {}
    for p in list(r.get("party") or []) + [p for b in r.get("boxes") or [] for p in b]:
        if p and p.get("shiny") and not p.get("egg") and p.get("sid"):
            found[p["pid"]] = p["sid"]
    return sorted(found.items())
