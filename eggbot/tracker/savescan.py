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


def scan(path: str = None) -> list:
    """[(pid, espèce du tracker)] des Pokémon shiny de la sauvegarde (équipe + boîtes). [] si pas de sauvegarde."""
    path = path or save_path()
    try:
        with open(path, "rb") as f:
            d = f.read()
    except OSError:
        return []
    found, i, n = {}, 0, len(d) - _SIZE
    while i < n:
        r = _decode(d[i:i + _SIZE])
        if r and r[1] < 1200:
            pid, species, shiny = r
            if shiny:
                sid = data.from_internal(species)
                if sid:
                    found[pid] = sid
            i += _SIZE
        else:
            i += 4
    return sorted(found.items())
