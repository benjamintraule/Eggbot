"""Équipe et boîtes du PC, lues dans la sauvegarde du jeu (save.bin, LECTURE SEULE : jamais modifiée).

Format des Pokémon de Platine (136 octets chiffrés, 4 blocs mélangés selon le PID ; 236 octets dans l'équipe, avec les stats).
Dans la sauvegarde de Platinum Together (2 copies : on prend la plus récente, compteur à +0xCF2C) :
  équipe        +0xAC, 6 x 236 octets
  boîtes 1-18   +0xCF48, 18 x 30 x 136 octets (comme Platine)
  boîtes 19-28  +0x2C010, 10 x 30 x 136 octets (ajoutées par Platinum Together)
  boîtes 29-36  +0x37010, 8 x 30 x 136 octets (ajoutées aussi ; Shiny Tracker ne les lit pas)
Noms (objets, attaques, talents, lieux, natures) : ceux du jeu (lang/names/<langue>.tsv), copie française dans data/.
"""
import json
import os
import struct
import time

from . import data
from .savescan import _ORDERS, save_path

PARTY_AT, PARTY_SIZE = 0xAC, 236
BOXES = ((0xCF48, 18), (0x2C010, 10), (0x37010, 8))   # (début, nombre de boîtes) : 36 boîtes en tout
HALF = 0x40000
STAT_KEYS = ("PV", "Attaque", "Défense", "Atq. Spé.", "Déf. Spé.", "Vitesse")
TYPES_HP = ("Combat", "Vol", "Poison", "Sol", "Roche", "Insecte", "Spectre", "Acier", "Feu", "Eau", "Plante", "Électrik",
            "Psy", "Glace", "Dragon", "Ténèbres")
_names = {}


def names() -> dict:
    """{banque: {n: nom}} : 647 attaques, 392 objets, 433 lieux, 610 talents, 202 natures."""
    if not _names:
        src = None
        try:
            from ..gamelog import game_dir
            from .. import config
            lang = getattr(config, "GAME_LANG", "fr") or "fr"
            p = os.path.join(game_dir(), "lang", "names", f"{lang}.tsv")
            if os.path.exists(p):
                out = {}
                with open(p, encoding="utf-8") as f:
                    for line in f:
                        q = line.rstrip("\n").split("\t")
                        if len(q) >= 3 and q[0] in ("647", "392", "433", "610", "202") and q[1].isdigit():
                            out.setdefault(q[0], {})[q[1]] = q[2]
                if out.get("647"):
                    src = out
        except Exception:
            src = None
        if src is None:
            with open(os.path.join(data.DATA_DIR, "game_names_fr.json"), encoding="utf-8") as f:
                src = json.load(f)
        _names.update(src)
    return _names


def nm(bank, n, fallback=None):
    v = names().get(str(bank), {}).get(str(n))
    return v if v else (fallback if fallback is not None else f"n°{n}")


# ---------------------------------------------------------------- texte du jeu (noms, dresseur)
def _char(c):
    if 0x121 <= c <= 0x12A:
        return chr(ord("0") + c - 0x121)
    if 0x12B <= c <= 0x144:
        return chr(ord("A") + c - 0x12B)
    if 0x145 <= c <= 0x15E:
        return chr(ord("a") + c - 0x145)
    return {0x1DE: " ", 0x1AB: "!", 0x1AC: "?", 0x1AD: ",", 0x1AE: ".", 0x1BE: "-", 0x1BB: "♂", 0x1BC: "♀", 0x1B3: "'",
            0x188: "À", 0x18C: "Ç", 0x18D: "È", 0x18E: "É", 0x18F: "Ê", 0x1A0: "à", 0x1A3: "ä", 0x1A4: "ç", 0x1A5: "è",
            0x1A6: "é", 0x1A7: "ê", 0x1A8: "ë", 0x1AA: "î", 0x1B0: "ô"}.get(c, "")


def text(words):
    out = []
    for c in words:
        if c == 0xFFFF:
            break
        out.append(_char(c))
    return "".join(out)


# ---------------------------------------------------------------- expérience -> niveau
def _exp(growth, n):
    if growth == "fast":
        return 4 * n ** 3 // 5
    if growth == "medium-slow":
        return 6 * n ** 3 // 5 - 15 * n ** 2 + 100 * n - 140
    if growth == "slow":
        return 5 * n ** 3 // 4
    if growth == "slow-then-very-fast":              # erratique
        if n <= 50:
            return n ** 3 * (100 - n) // 50
        if n <= 68:
            return n ** 3 * (150 - n) // 100
        if n <= 98:
            return n ** 3 * ((1911 - 10 * n) // 3) // 500
        return n ** 3 * (160 - n) // 100
    if growth == "fast-then-very-slow":              # fluctuante
        if n <= 15:
            return n ** 3 * ((n + 1) // 3 + 24) // 50
        if n <= 36:
            return n ** 3 * (n + 14) // 50
        return n ** 3 * (n // 2 + 32) // 50
    return n ** 3


def level_of(sid, exp):
    g = (data_dex(sid) or {}).get("growth") or "medium"
    lv = 1
    for n in range(2, 101):
        if _exp(g, n) <= exp:
            lv = n
        else:
            break
    return lv


def data_dex(sid):
    from . import dexinfo
    try:
        return dexinfo.info(sid)
    except Exception:
        return None


# ---------------------------------------------------------------- un Pokémon
def _crypt(words, seed):
    out = []
    for w in words:
        seed = (seed * 0x41C64E6D + 0x6073) & 0xFFFFFFFF
        out.append(w ^ (seed >> 16))
    return out


def decode(raw: bytes):
    """Dict du Pokémon, ou None (case vide / données invalides)."""
    if len(raw) < 136:
        return None
    pid, _f, chk = struct.unpack_from("<IHH", raw, 0)
    words = _crypt(struct.unpack_from("<64H", raw, 8), chk)
    if sum(words) & 0xFFFF != chk:
        return None
    order = _ORDERS[((pid >> 13) & 31) % 24]
    blk = {order[i]: struct.pack("<16H", *words[i * 16:(i + 1) * 16]) for i in range(4)}
    A, B, C, D = blk["A"], blk["B"], blk["C"], blk["D"]
    species, item, tid, sid_ot, exp = struct.unpack_from("<HHHHI", A, 0)
    if not species:
        return None
    sid = data.from_internal(species)
    iv = struct.unpack_from("<I", B, 16)[0]
    ivs = [(iv >> (5 * k)) & 31 for k in range(6)]          # PV, Atq, Déf, Vit, Atq.Spé, Déf.Spé (ordre de la sauvegarde)
    evs = list(A[16:22])
    flags = B[24]
    met_lv = D[28] & 0x7F
    p = {
        "pid": pid, "species": species, "sid": sid, "item": item, "tid": tid, "tsid": sid_ot, "exp": exp,
        "friendship": A[12], "ability": A[13],
        "ivs": [ivs[0], ivs[1], ivs[2], ivs[4], ivs[5], ivs[3]],          # -> PV, Atq, Déf, Atq.Spé, Déf.Spé, Vit
        "evs": [evs[0], evs[1], evs[2], evs[4], evs[5], evs[3]],
        "moves": list(struct.unpack_from("<4H", B, 0)), "pp": list(B[8:12]),
        "egg": bool(iv >> 30 & 1), "nicknamed": bool(iv >> 31 & 1),
        "female": bool(flags & 2), "genderless": bool(flags & 4), "form": flags >> 3,
        "nickname": text(struct.unpack_from("<11H", C, 0)), "ot": text(struct.unpack_from("<8H", D, 0)),
        "met_loc": struct.unpack_from("<H", B, 30)[0] or struct.unpack_from("<H", D, 24)[0],
        "egg_loc": struct.unpack_from("<H", B, 28)[0] or struct.unpack_from("<H", D, 22)[0],
        "met_date": tuple(D[19:22]), "egg_date": tuple(D[16:19]), "met_level": met_lv,
        "ball": D[27] or D[30], "pokerus": D[26],
        "shiny": (tid ^ sid_ot ^ (pid >> 16) ^ (pid & 0xFFFF)) < 8,
        "nature": pid % 25,
        "egg_cycles": A[12] if iv >> 30 & 1 else 0,       # pour un œuf, le « bonheur » compte les cycles avant l'éclosion
    }
    p["level"] = level_of(sid, exp) if sid else 1
    if len(raw) >= 236:                                   # équipe : niveau et stats écrits par le jeu
        ext = struct.pack("<50H", *_crypt(struct.unpack_from("<50H", raw, 136), pid))
        lvl = ext[4]
        if 1 <= lvl <= 100:
            p["level"] = lvl
            hp, mhp, atk, df, spe, spa, spd = struct.unpack_from("<7H", ext, 6)
            p["stats_game"] = [mhp, atk, df, spa, spd, spe]
            p["hp"] = hp
    p["stats"] = p.get("stats_game") or calc_stats(p)
    p["mint"] = None
    if p.get("stats_game") and calc_stats(p)[1:] != p["stats_game"][1:]:      # stats de l'équipe ≠ nature : une Aromate (menthe)
        for n in range(25):
            if calc_stats({**p, "nature": n})[1:] == p["stats_game"][1:]:
                p["mint"] = n
                break
    return p


def calc_stats(p):
    """Stats au niveau du Pokémon (base, IV, EV, nature) : pour ceux des boîtes, dont la sauvegarde ne garde pas les stats."""
    base = (data_dex(p["sid"]) or {}).get("stats") or [0] * 6          # PV, Atq, Déf, Atq.Spé, Déf.Spé, Vit
    lv = p["level"]
    out = []
    up, down = nature_effect(p["nature"])
    for k in range(6):
        v = (2 * base[k] + p["ivs"][k] + p["evs"][k] // 4) * lv // 100
        if k == 0:
            out.append(v + lv + 10 if base[0] != 1 else 1)
        else:
            v += 5
            if k == up and up != down:
                v = v * 110 // 100
            elif k == down and up != down:
                v = v * 90 // 100
            out.append(v)
    return out


def nature_effect(n):
    """(stat augmentée, stat baissée) dans l'ordre PV, Atq, Déf, Atq.Spé, Déf.Spé, Vit (index 0 = aucune)."""
    order = (1, 2, 5, 3, 4)                   # le jeu compte Atq, Déf, Vit, Atq.Spé, Déf.Spé
    return order[n // 5], order[n % 5]


def hidden_power(ivs):
    hp, atk, df, spa, spd, spe = ivs
    bits = (hp, atk, df, spe, spa, spd)
    t = sum((v & 1) << i for i, v in enumerate(bits)) * 15 // 63
    pw = sum(((v >> 1) & 1) << i for i, v in enumerate(bits)) * 40 // 63 + 30
    return TYPES_HP[t], pw


def place(n):
    if n == 0:
        return ""
    special = {2000: "Pension", 2001: "Pension (Œuf)", 2002: "Échange", 2003: "Événement", 3002: "Échange", 55: "Pension"}
    return nm(433, n, special.get(n, f"Lieu n°{n}"))


# ---------------------------------------------------------------- la sauvegarde
STORAGE_COUNTER = 0x1F118      # compteur de sauvegarde du bloc « boîtes du PC » (le jeu l'enregistre à part de l'équipe)


def _counter(d, off):
    v = struct.unpack_from("<I", d, off)[0]
    return -1 if v == 0xFFFFFFFF else v


def _halves(d):
    """La sauvegarde contient DEUX copies qui alternent. L'équipe (bloc général) et les boîtes (bloc PC) ont chacune leur compteur :
    on prend pour chacune la copie la plus récente. Avant, les boîtes suivaient le compteur de l'équipe : un Pokémon envoyé sur la
    GTS (ou relâché) restait visible depuis l'ancienne copie."""
    if len(d) < 2 * HALF:
        return 0, 0
    g0, g1 = _counter(d, 0xCF2C), _counter(d, HALF + 0xCF2C)
    b0, b1 = _counter(d, STORAGE_COUNTER), _counter(d, HALF + STORAGE_COUNTER)
    half = HALF if g1 > g0 else 0
    bhalf = HALF if b1 > b0 else (0 if b0 > b1 else half)
    return half, bhalf


def read(path: str = None) -> dict:
    """{"party": [Pokémon], "boxes": [[Pokémon ou None] x 30] x 36, "saved": horodatage, "count": nb en boîtes} ou {} sans
    sauvegarde."""
    path = path or save_path()
    try:
        with open(path, "rb") as f:
            d = f.read()
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    half, bhalf = _halves(d)
    party = []
    for k in range(6):
        o = half + PARTY_AT + k * PARTY_SIZE
        p = decode(d[o:o + PARTY_SIZE])
        if p:
            party.append(p)
    boxes = []
    for start, n in BOXES:
        for b in range(n):
            row = []
            for s in range(30):
                o = bhalf + start + (b * 30 + s) * 136
                row.append(decode(d[o:o + 136]) if o + 136 <= len(d) else None)
            boxes.append(row)
    return {"party": party, "boxes": boxes, "saved": mtime, "count": sum(1 for b in boxes for p in b if p), "read": time.time()}
