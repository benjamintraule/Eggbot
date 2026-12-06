"""Vraie carte du jeu, comme Shiny Tracker : les images de la minimap de Platinum Together (dossier minimap\\ du jeu, une image de
256 x 256 pixels par morceau de carte, nommée « X_Y.png », 8 pixels par case). On ne les copie pas dans le bot (57 Mo) : elles sont lues
dans le dossier du jeu (%LOCALAPPDATA%\\PlatinumTogether\\Game, ou GAME_DIR dans config.json).

Pour que zoom et déplacement restent fluides, on prépare une fois des versions réduites de toute la carte (1, 2 et 4 pixels par case),
gardées dans le dossier du bot (cache\\minimap_*.png, refaites si le jeu change ses images). Au-delà de 4 pixels par case, on lit les
images d'origine (8 pixels par case) autour de la vue. Comme Shiny Tracker, les morceaux sans aucune case praticable (mer, montagne)
sont laissés en bleu. Sans le dossier du jeu, la carte dessinée (maprender) prend le relais.
"""
import collections
import json
import math
import os
import threading

from PIL import Image

SEA = (36, 99, 166)
CHUNK = 32                     # cases par morceau
PX = 8                         # pixels par case dans les images du jeu
LEVELS = (1, 2, 4)


def game_minimap_dir():
    try:
        from ..gamelog import game_dir
        d = os.path.join(game_dir(), "minimap")
    except Exception:
        d = os.path.join(os.environ.get("LOCALAPPDATA", ""), "PlatinumTogether", "Game", "minimap")
    return d if os.path.isdir(d) else None


class MiniMap:
    def __init__(self, grid, origin_chunk=(0, 5), folder=None, cache_dir=None):
        """grid : types de cases (maprender), pour savoir quels morceaux dessiner. origin_chunk : 1er morceau de l'image (x, y)."""
        self.folder = folder if folder is not None else game_minimap_dir()
        self.cache_dir = cache_dir
        self.ox, self.oy = origin_chunk
        self.rows, self.cols = grid.shape[0] // CHUNK, grid.shape[1] // CHUNK
        self.used = {(cx, cy) for cy in range(self.rows) for cx in range(self.cols)
                     if grid[cy * CHUNK:(cy + 1) * CHUNK, cx * CHUNK:(cx + 1) * CHUNK].any()}
        self.levels = {}
        self.ready = False
        self.error = None
        self._chunks = collections.OrderedDict()
        self._lock = threading.Lock()
        self._thread = None

    @property
    def available(self) -> bool:
        return bool(self.folder)

    def _file(self, cx, cy):
        return os.path.join(self.folder, f"{cx + self.ox}_{cy + self.oy}.png")

    def _stamp(self) -> str:
        names = sorted(f for f in os.listdir(self.folder) if f.endswith(".png"))
        last = max((os.path.getmtime(os.path.join(self.folder, f)) for f in names), default=0)
        return f"{len(names)}-{int(last)}-{len(self.used)}"

    # ------------------------------------------------------------------ préparation (une fois, en fond)
    def prepare(self, on_ready=None) -> None:
        if not self.available or self._thread is not None:
            return

        def work():
            try:
                self._load_levels()
                self.ready = True
                if on_ready:
                    on_ready()
            except Exception as e:
                self.error = repr(e)
        self._thread = threading.Thread(target=work, name="tracker-minimap", daemon=True)
        self._thread.start()

    def _load_levels(self):
        stamp = self._stamp()
        meta = os.path.join(self.cache_dir, "minimap.json") if self.cache_dir else None
        if meta and os.path.exists(meta):
            try:
                with open(meta, encoding="utf-8") as f:
                    if json.load(f).get("stamp") == stamp:
                        for lv in LEVELS:
                            self.levels[lv] = Image.open(os.path.join(self.cache_dir, f"minimap_{lv}.png")).convert("RGB")
                            self.levels[lv].load()
                        return
            except Exception:
                self.levels.clear()
        W, H = self.cols * CHUNK, self.rows * CHUNK
        big = {lv: Image.new("RGB", (W * lv, H * lv), SEA) for lv in LEVELS}
        for cx, cy in sorted(self.used):
            p = self._file(cx, cy)
            if not os.path.exists(p):
                continue
            im = Image.open(p).convert("RGB")
            for lv in LEVELS:
                s = CHUNK * lv
                big[lv].paste(im.resize((s, s), Image.BOX), (cx * s, cy * s))
        self.levels = big
        if self.cache_dir:
            try:
                os.makedirs(self.cache_dir, exist_ok=True)
                for lv, im in big.items():
                    im.save(os.path.join(self.cache_dir, f"minimap_{lv}.png"), compress_level=1)
                with open(meta, "w", encoding="utf-8") as f:
                    json.dump({"stamp": stamp}, f)
            except OSError:
                pass

    # ------------------------------------------------------------------ rendu
    def _chunk(self, cx, cy):
        key = (cx, cy)
        with self._lock:
            if key in self._chunks:
                self._chunks.move_to_end(key)
                return self._chunks[key]
        im = None
        if key in self.used:
            p = self._file(cx, cy)
            if os.path.exists(p):
                try:
                    im = Image.open(p).convert("RGB")
                    im.load()
                except OSError:
                    im = None
        with self._lock:
            self._chunks[key] = im
            while len(self._chunks) > 120:
                self._chunks.popitem(last=False)
        return im

    def render(self, x0, y0, x1, y1, out_w, out_h):
        """Image out_w x out_h de la zone [x0, x1) x [y0, y1) (en cases), ou None si la carte du jeu n'est pas prête."""
        if not self.ready:
            return None
        z = out_w / max(1e-6, x1 - x0)
        lv = next((lv for lv in LEVELS if lv >= z), None)
        if lv is not None:
            src = self.levels[lv]
            bx0, by0, bx1, by1 = x0 * lv, y0 * lv, x1 * lv, y1 * lv
            W, H = src.size
            if bx0 < 0 or by0 < 0 or bx1 > W or by1 > H:
                # la vue dépasse le bord de la carte : on complète avec de la mer (sinon resize refuse et la carte se fige)
                ix0, iy0 = int(math.floor(bx0)), int(math.floor(by0))
                ix1, iy1 = int(math.ceil(bx1)), int(math.ceil(by1))
                region = Image.new("RGB", (max(1, ix1 - ix0), max(1, iy1 - iy0)), SEA)
                cx0, cy0, cx1, cy1 = max(0, ix0), max(0, iy0), min(W, ix1), min(H, iy1)
                if cx1 > cx0 and cy1 > cy0:
                    region.paste(src.crop((cx0, cy0, cx1, cy1)), (cx0 - ix0, cy0 - iy0))
                src = region
                bx0, by0, bx1, by1 = bx0 - ix0, by0 - iy0, bx1 - ix0, by1 - iy0
            return src.resize((max(1, out_w), max(1, out_h)), Image.BILINEAR if z < lv else Image.NEAREST, box=(bx0, by0, bx1, by1))
        # zoom fort : images d'origine (8 pixels par case) autour de la vue
        cx0, cy0 = int(math.floor(x0 / CHUNK)), int(math.floor(y0 / CHUNK))
        cx1, cy1 = int(math.ceil(x1 / CHUNK)), int(math.ceil(y1 / CHUNK))
        s = CHUNK * PX
        canvas = Image.new("RGB", ((cx1 - cx0) * s, (cy1 - cy0) * s), SEA)
        for cy in range(cy0, cy1):
            for cx in range(cx0, cx1):
                if 0 <= cx < self.cols and 0 <= cy < self.rows:
                    im = self._chunk(cx, cy)
                    if im is not None:
                        canvas.paste(im, ((cx - cx0) * s, (cy - cy0) * s))
        box = ((x0 - cx0 * CHUNK) * PX, (y0 - cy0 * CHUNK) * PX, (x1 - cx0 * CHUNK) * PX, (y1 - cy0 * CHUNK) * PX)
        return canvas.resize((max(1, out_w), max(1, out_h)), Image.NEAREST if z >= PX else Image.BILINEAR, box=box)
