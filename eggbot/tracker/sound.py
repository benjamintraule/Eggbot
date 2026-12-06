"""Musique du shiny trouvé : 5 petits sons originaux doux et graves (eggbot/tracker/data/sounds), ou un .wav à soi, avec un volume.

Réglages gardés dans tracker.json (st.s["settings"]) : "sound" (nom d'un son, "perso", ou "aucun"), "sound_file" (son perso .wav ou .mp3, copié dans cache/),
"volume" (0 à 100). Le son ne joue qu'une fois par shiny même si plusieurs parties du bot le demandent en même temps.
"""
import io
import os
import threading
import time
import wave

from . import data

SOUNDS = (  # (clé, nom affiché, famille) : les sons doux et graves (les autres ont été retirés, trop aigus)
    ("velours", "Velours", "grave"), ("nuage", "Nuage", "grave"), ("miel", "Miel", "grave"), ("coton", "Coton", "grave"),
    ("lagon", "Lagon", "grave"),
    # sons « récompense » du profil de chasseur : effets sonores façon mèmes, 100 % synthétisés (aucun extrait copié),
    # débloqués par le niveau (REWARD_LEVEL)
    ("meme_piece", "Pièce 8-bit", "recompense"), ("meme_bonk", "Bonk + boing", "recompense"),
    ("meme_grillons", "Grillons (silence gênant)", "recompense"), ("meme_ding", "Jackpot du casino", "recompense"),
    ("meme_levelup", "Level up 8-bit", "recompense"), ("meme_whoosh", "Scratch de disque", "recompense"),
    ("meme_tada", "Ta-da !", "recompense"), ("meme_gameover", "Game over 8-bit", "recompense"),
    ("meme_boum", "Boom grave", "recompense"), ("meme_sirene", "Sirène wiu-wiu", "recompense"),
    ("meme_klaxon", "Corne de brume MLG", "recompense"), ("meme_trombone", "Trombone triste", "recompense"),
    ("meme_roulement", "Roulement + ba-dum-tss", "recompense"), ("meme_foule", "Foule en délire", "recompense"),
    ("meme_victoire", "Fanfare de victoire", "recompense"), ("meme_epique", "Dun dun DUUUN", "recompense"),
)
REWARD_LEVEL = {"meme_piece": 5, "meme_bonk": 12, "meme_grillons": 20, "meme_ding": 30, "meme_levelup": 45, "meme_whoosh": 60,
                "meme_tada": 80, "meme_gameover": 100, "meme_boum": 140, "meme_sirene": 180, "meme_klaxon": 220, "meme_trombone": 280,
                "meme_roulement": 340, "meme_foule": 420, "meme_victoire": 520, "meme_epique": 650}
DEFAULT = "lagon"
DIR = os.path.join(data.DATA_DIR, "sounds")
_last = {"t": 0.0}
_play_lock = threading.Lock()


def settings(st) -> dict:
    s = st.s.setdefault("settings", {})
    s.setdefault("sound", DEFAULT)
    s.setdefault("volume", 70)
    s.setdefault("sound_file", "")
    return s


def import_file(src) -> str:
    """Copie le son choisi (.wav ou .mp3) dans le cache du bot : il marche même si le fichier d'origine est déplacé."""
    import shutil
    ext = os.path.splitext(src)[1].lower()
    if ext not in (".wav", ".mp3"):
        raise ValueError("il faut un .wav ou un .mp3")
    try:
        from ..config import DATA_DIR
    except Exception:
        DATA_DIR = os.path.expanduser("~")
    d = os.path.join(DATA_DIR, "cache")
    os.makedirs(d, exist_ok=True)
    for old in ("son_shiny_perso.wav", "son_shiny_perso.mp3"):
        try:
            os.remove(os.path.join(d, old))
        except OSError:
            pass
    dst = os.path.join(d, "son_shiny_perso" + ext)
    shutil.copyfile(src, dst)
    return dst


_MCI = "eggbotshiny"


def _mci(cmd):
    import ctypes
    return ctypes.windll.winmm.mciSendStringW(cmd, None, 0, None)


def stop() -> None:
    """Coupe le son en cours (avant d'en jouer un autre : jamais deux en même temps)."""
    try:
        import winsound
        winsound.PlaySound(None, winsound.SND_PURGE)
    except Exception:
        pass
    try:
        _mci(f"close {_MCI}")
    except Exception:
        pass


def _play_mci(path, volume):
    """MP3 (ou WAV exotique) avec le lecteur intégré à Windows (MCI) : volume réglable, rien à installer. Ne bloque pas."""
    _mci(f"close {_MCI}")
    if _mci(f'open "{path}" type mpegvideo alias {_MCI}') != 0:
        return
    _mci(f"setaudio {_MCI} volume to {max(0, min(1000, int(volume * 10)))}")
    _mci(f"play {_MCI}")


def _play_wav(path, volume):
    """WAV au bon volume, joué en fond par Windows : un nouveau son remplace celui en cours."""
    import winsound
    try:
        from ..config import DATA_DIR
    except Exception:
        DATA_DIR = os.path.expanduser("~")
    d = os.path.join(DATA_DIR, "cache")
    os.makedirs(d, exist_ok=True)
    _last["n"] = (_last.get("n", 0) + 1) % 2                # 2 fichiers en alternance : jamais celui qui est en train de jouer
    tmp = os.path.join(d, f"son_shiny_joue_{_last['n']}.wav")
    with open(tmp, "wb") as f:
        f.write(_scaled(path, int(volume)))
    winsound.PlaySound(tmp, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)


def path_of(key, custom=""):
    if key == "aucun":
        return None
    if key == "perso":
        return custom if custom and os.path.exists(custom) else None
    p = os.path.join(DIR, f"{key}.wav")
    return p if os.path.exists(p) else os.path.join(DIR, f"{DEFAULT}.wav")


def _scaled(path, volume) -> bytes:
    """Le .wav à `volume` % (Windows ne règle pas le volume d'un son joué : on baisse les échantillons)."""
    with wave.open(path, "rb") as w:
        p = w.getparams()
        raw = w.readframes(p.nframes)
    if volume < 100 and p.sampwidth == 2:
        import array
        a = array.array("h", raw)
        k = max(0.0, volume / 100.0) ** 1.6          # courbe proche de l'oreille : 50 % sonne vraiment moitié moins fort
        a = array.array("h", (int(v * k) for v in a))
        raw = a.tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as o:
        o.setparams(p)
        o.writeframes(raw)
    return buf.getvalue()


def play(key=None, volume=None, custom="", force=False) -> bool:
    """Joue un son (en fond). key/volume None : réglages du tracker. force=False : pas deux fois en 4 s (un seul son par shiny)."""
    now = time.time()
    if not force and now - _last["t"] < 4:
        return False
    if key is None or volume is None:
        try:
            from .. import tracker
            s = settings(tracker.store())
        except Exception:
            s = {"sound": DEFAULT, "volume": 70, "sound_file": ""}
        key = s["sound"] if key is None else key
        volume = s["volume"] if volume is None else volume
        custom = custom or s.get("sound_file", "")
    p = path_of(key, custom)
    if not p or volume <= 0:
        return False
    _last["t"] = now

    def work():
        with _play_lock:
            stop()
            try:
                if p.lower().endswith(".mp3"):
                    _play_mci(p, int(volume))
                    return
                try:
                    _play_wav(p, int(volume))
                except Exception:                    # .wav dans un format que winsound ne lit pas : le lecteur de Windows
                    _play_mci(p, int(volume))
            except Exception:
                pass
    threading.Thread(target=work, name="tracker-son", daemon=True).start()
    return True
