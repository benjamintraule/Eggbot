"""Sprites animés (GIF) pour le compteur, l'écran « Shiny trouvé ! » et la fiche du Pokédex.

D'où viennent les animations, dans l'ordre :
  1. le cache du bot : <DATA_DIR>/cache/anim/<shiny|normal>/<n° national>.gif ;
  2. le cache de Shiny Tracker sur ce PC (%LOCALAPPDATA%/ShinyTracker/sprites/<shiny|normal>/<nom>.img : ce sont des GIF) ;
  3. sinon téléchargées une fois (en fond, sans bloquer l'affichage) depuis le dépôt public PokeAPI/sprites (animations « showdown »),
     puis gardées dans le cache du bot.
Tant qu'une animation n'est pas là (ou sans Internet), le sprite fixe s'affiche : rien ne casse.
"""
import os
import threading
import tkinter as tk
import urllib.request

from . import data

try:
    from PIL import Image, ImageSequence, ImageTk
except Exception:                      # pragma: no cover
    Image = ImageSequence = ImageTk = None

try:
    from ..config import DATA_DIR as _BOT_DATA
except Exception:                      # tests / hors du bot
    _BOT_DATA = os.path.join(os.path.expanduser("~"), ".eggbot")

URL = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/showdown/{shiny}{dex}.gif"
CACHE = os.path.join(_BOT_DATA, "cache", "anim")
_ST = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ShinyTracker", "sprites") if os.environ.get("LOCALAPPDATA") else None
_lock = threading.Lock()
_pending = set()
_failed = set()
MAX_FRAMES = 90


def _cache_path(dex, shiny):
    return os.path.join(CACHE, "shiny" if shiny else "normal", f"{dex}.gif")


def _is_gif(path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"GIF8"
    except OSError:
        return False


def gif_path(sid, shiny=True, fetch=True):
    """Chemin d'un GIF animé de l'espèce, ou None (le téléchargement part alors en fond si fetch)."""
    s = data.species(sid)
    if not s or not s.get("dex"):
        return None
    p = _cache_path(s["dex"], shiny)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        return p
    if _ST:
        q = os.path.join(_ST, "shiny" if shiny else "normal", data.slug_of(s["en"]) + ".img")
        if os.path.exists(q) and _is_gif(q):           # les « .v2.img » de Shiny Tracker (Pokémon modernes) sont des images fixes
            return q
    if fetch:
        _download(s["dex"], shiny)
    return None


def _download(dex, shiny):
    key = (dex, shiny)
    with _lock:
        if key in _pending or key in _failed:
            return
        _pending.add(key)

    def work():
        ok = False
        try:
            dst = _cache_path(dex, shiny)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with urllib.request.urlopen(URL.format(shiny="shiny/" if shiny else "", dex=dex), timeout=15) as r:
                raw = r.read()
            if raw[:4] == b"GIF8":
                tmp = dst + ".part"
                with open(tmp, "wb") as f:
                    f.write(raw)
                os.replace(tmp, dst)
                ok = True
        except Exception:
            ok = False
        with _lock:
            _pending.discard(key)
            if not ok:
                _failed.add(key)
    threading.Thread(target=work, name="tracker-anim", daemon=True).start()


_prefetch = {"on": False}


def prefetch_all(delay: float = 0.15) -> None:
    """Télécharge en fond, une seule fois, les animations de TOUS les Pokémon du jeu (shiny et normaux) : ensuite elles s'affichent
    tout de suite partout. Lent et doux (un fichier à la fois), s'arrête sans bruit sans Internet ; ce qui est déjà là est sauté."""
    if _prefetch["on"]:
        return
    _prefetch["on"] = True

    def work():
        import time as _t
        fails = 0
        for sp in data.load().get("species", []):
            dex = sp.get("dex")
            if not dex:
                continue
            for shiny in (True, False):
                if gif_path(sp["id"], shiny, fetch=False):
                    continue
                dst = _cache_path(dex, shiny)
                try:
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    with urllib.request.urlopen(URL.format(shiny="shiny/" if shiny else "", dex=dex), timeout=20) as r:
                        raw = r.read()
                    if raw[:4] == b"GIF8":
                        with open(dst + ".part", "wb") as f:
                            f.write(raw)
                        os.replace(dst + ".part", dst)
                    fails = 0
                except Exception:
                    fails += 1
                    if fails >= 8:                       # pas d'Internet : on arrête, on réessaiera au prochain lancement
                        return
                _t.sleep(delay)
    threading.Thread(target=work, name="tracker-anim-tout", daemon=True).start()


def solid_alpha(im):
    """Transparence en tout ou rien (pixel visible ou invisible, jamais à moitié). Sous Windows, Tk mélange les pixels à moitié
    transparents avec ce qui est déjà dessiné : au tout premier affichage d'un canvas, rien n'est encore dessiné et le mélange
    donne du NOIR (le carré noir qui cachait l'anneau du compteur). Tout ou rien = pas de mélange, plus de carré noir."""
    a = im.getchannel("A").point(lambda v: 255 if v >= 110 else 0)
    im = im.copy()
    im.putalpha(a)
    return im


def frames(path, size, master=None, solid=False):
    """[(PhotoImage, durée ms)] : toutes les images du GIF, recadrées ensemble et mises à la taille `size` (carré, centrées).
    solid=True : transparence en tout ou rien (voir solid_alpha)."""
    if Image is None:
        return []
    try:
        im = Image.open(path)
        raw = []
        for fr in ImageSequence.Iterator(im):
            rgba = fr.convert("RGBA")
            if rgba.getextrema()[3][0] == 255:            # GIF sans transparence : la couleur du coin devient transparente
                key = rgba.getpixel((0, 0))
                px = rgba.load()
                for yy in range(rgba.height):
                    for xx in range(rgba.width):
                        if px[xx, yy] == key:
                            px[xx, yy] = (0, 0, 0, 0)
            raw.append((rgba, max(30, int(fr.info.get("duration") or im.info.get("duration") or 80))))
            if len(raw) >= MAX_FRAMES:
                break
        if not raw:
            return []
        box = None
        for fr, _d in raw:
            b = fr.getbbox()
            if b:
                box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
        out = []
        for fr, d in raw:
            if box:
                fr = fr.crop(box)
            k = min(size / fr.width, size / fr.height)
            if k > 1:
                k = max(1, int(k)) if k >= 2 else k          # agrandissement net (pixel art) quand c'est possible
            fr = fr.resize((max(1, round(fr.width * k)), max(1, round(fr.height * k))), Image.NEAREST if k >= 1 else Image.LANCZOS)
            sq = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            sq.paste(fr, ((size - fr.width) // 2, (size - fr.height) // 2), fr)
            if solid:
                sq = solid_alpha(sq)
            out.append((ImageTk.PhotoImage(sq, master=master), d))
        return out
    except Exception:
        return []


class Animated:
    """Fait tourner un sprite animé dans un tk.Label. set(espèce) change de Pokémon ; tant que le GIF n'est pas là, image fixe."""

    def __init__(self, label: tk.Label, images, size=64, shiny=True, solid=None):
        if solid is None:                                # sprite posé sur un canvas : transparence en tout ou rien (carré noir)
            solid = isinstance(label, CanvasImage)
        self.l, self.images, self.size, self.shiny, self.solid = label, images, size, shiny, solid
        self.sid, self.fr, self.i, self._job, self._retry = None, [], 0, None, 0
        self._memo = {}

    def set(self, sid, shiny=None):
        if shiny is not None:
            self.shiny = shiny
        if sid == self.sid and (self.fr or self._retry > 6):
            return
        self.sid, self.i = sid, 0
        self._load()

    def _load(self):
        sid = self.sid
        key = (sid, self.shiny)
        fr = self._memo.get(key)
        if fr is None:
            p = gif_path(sid, self.shiny) if sid else None
            fr = frames(p, self.size, getattr(self.l, "cv", self.l), solid=self.solid) if p else []
            if fr:
                self._memo = {key: fr}                   # une seule animation gardée en mémoire par label
        self.fr = fr
        if not fr:
            img = self.images.get(sid, self.size, shiny=self.shiny, solid=self.solid) if sid else None
            try:
                self.l.configure(image=img or "")
                self.l.image = img
            except tk.TclError:
                return
            if sid and self._retry <= 6:                 # le GIF arrive peut-être (téléchargement en fond) : on réessaie un peu plus tard
                self._retry += 1
                self._schedule(2500, self._load)
            return
        self._retry = 0
        self._step()

    def redraw(self):
        """Réaffiche l'image en cours (après que le widget a pris sa vraie taille)."""
        try:
            if self.fr:
                img, _d = self.fr[(self.i - 1) % len(self.fr)]
                self.l.configure(image=img)
            elif self.sid:
                img = self.images.get(self.sid, self.size, shiny=self.shiny, solid=self.solid)
                self.l.configure(image=img or "")
        except tk.TclError:
            pass

    def _schedule(self, ms, fn):
        try:
            if self._job:
                self.l.after_cancel(self._job)
            self._job = self.l.after(ms, fn)
        except tk.TclError:
            self._job = None

    def _step(self):
        if not self.fr:
            return
        try:
            if not self.l.winfo_exists():
                return
            img, d = self.fr[self.i % len(self.fr)]
            self.l.configure(image=img)
            self.l.image = img
        except tk.TclError:
            return
        self.i += 1
        self._schedule(d, self._step)


class CanvasImage:
    """Une image d'un canvas qui se pilote comme un tk.Label (pour réutiliser l'animation des sprites)."""

    def __init__(self, cv, item):
        self.cv, self.item, self.image = cv, item, None

    def configure(self, image=""):
        self.cv.itemconfigure(self.item, image=image)

    def after(self, ms, fn):
        return self.cv.after(ms, fn)

    def after_cancel(self, job):
        self.cv.after_cancel(job)

    def winfo_exists(self):
        return self.cv.winfo_exists()

    def __str__(self):
        return str(self.cv)
