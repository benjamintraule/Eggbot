"""Dessin de la carte de Sinnoh à n'importe quel zoom, case par case (comme Shiny Tracker : à partir des fichiers de carte du jeu).

data/map_types.png : 1 pixel = 1 case de la grande carte (960 x 800), valeur = type de case (constantes ci-dessous), calculé une fois
depuis map_matrix.narc / land_data.narc (comportement de chaque case, collisions, bâtiments). Chaque type a un petit motif de 16 x 16
pixels dessiné ici ; pour un zoom donné on assemble seulement la partie visible (numpy), donc zoom et déplacement restent fluides.
Ne dépend ni de Windows ni de tkinter.
"""
import math
import os
import random

import numpy as np
from PIL import Image, ImageDraw

SEA, GROUND, GRASS, TALL, WATER, SAND, SNOW, TREE, BRIDGE, LEDGE, DOOR, ICE = range(12)
ROOF_RED, ROOF_BLUE, ROOF_GREEN, ROOF_GREY, WALL, SNOWTREE, ROCK, PATH_SNOW, MUD = range(12, 21)
VOID, CAVE_FLOOR, CAVE_WALL, RUIN_FLOOR, CAVE_WATER = range(21, 26)   # vues Grottes / Ruines / Zones à part (fond sombre)
N_TYPES = 26
SNOW_CODES = (0xA1, 0xA2, 0xA3, 0xA8)            # neige (Frimapic, Route 217...) ; 0xA4 / 0xA5 = boue du marais (Route 212 sud)
MUD_CODES = (0xA4, 0xA5)
T = 16                       # taille d'un motif (pixels)

_tex = {}
_grid = {}


def _rng(seed):
    return random.Random(seed)


def _base(color):
    return Image.new("RGB", (T, T), color)


def _textures():
    """Motif 16 x 16 de chaque type de case."""
    if "base" in _tex:
        return _tex["base"]
    tx = [None] * N_TYPES
    # mer : bleu profond, quelques reflets
    im = _base((38, 96, 156))
    d = ImageDraw.Draw(im)
    d.line((2, 5, 6, 5), fill=(58, 120, 182))
    d.line((9, 12, 13, 12), fill=(58, 120, 182))
    tx[SEA] = im
    # sol / chemin : beige moucheté
    im = _base((226, 208, 160))
    d = ImageDraw.Draw(im)
    r = _rng(1)
    for _ in range(9):
        x, y = r.randrange(T), r.randrange(T)
        d.point((x, y), fill=(206, 186, 136))
    tx[GROUND] = im
    # herbe haute : vert vif + touffes
    im = _base((112, 196, 92))
    d = ImageDraw.Draw(im)
    for x, y in ((2, 4), (9, 3), (5, 10), (12, 11)):
        d.line((x, y + 3, x + 1, y), fill=(64, 148, 60))
        d.line((x + 2, y + 3, x + 1, y), fill=(64, 148, 60))
        d.line((x + 3, y + 3, x + 3, y + 1), fill=(150, 220, 120))
    tx[GRASS] = im
    # très hautes herbes : plus sombre
    im = _base((70, 150, 70))
    d = ImageDraw.Draw(im)
    for x in range(1, T, 4):
        d.line((x, 14, x + 1, 2), fill=(40, 110, 50))
        d.line((x + 2, 14, x + 2, 5), fill=(110, 190, 96))
    tx[TALL] = im
    # eau : bleu clair + vaguelettes
    im = _base((86, 160, 226))
    d = ImageDraw.Draw(im)
    for y, x0 in ((4, 1), (11, 7)):
        d.arc((x0, y - 2, x0 + 4, y + 2), 200, 340, fill=(170, 214, 248))
        d.arc((x0 + 4, y - 2, x0 + 8, y + 2), 200, 340, fill=(170, 214, 248))
    tx[WATER] = im
    # sable
    im = _base((240, 222, 166))
    d = ImageDraw.Draw(im)
    r = _rng(2)
    for _ in range(7):
        d.point((r.randrange(T), r.randrange(T)), fill=(214, 190, 130))
    tx[SAND] = im
    # neige
    im = _base((240, 246, 252))
    d = ImageDraw.Draw(im)
    r = _rng(3)
    for _ in range(6):
        d.point((r.randrange(T), r.randrange(T)), fill=(196, 214, 236))
    tx[SNOW] = im
    tx[PATH_SNOW] = _base((214, 226, 240))
    im = _base((132, 104, 70))
    d = ImageDraw.Draw(im)
    d.ellipse((2, 3, 8, 7), fill=(112, 86, 56))
    d.ellipse((8, 10, 14, 14), fill=(112, 86, 56))
    d.point((5, 4), fill=(170, 150, 120))
    tx[MUD] = im
    # arbre : herbe sombre + houppier rond
    im = _base((44, 104, 52))
    d = ImageDraw.Draw(im)
    d.ellipse((1, 1, 14, 13), fill=(58, 136, 62), outline=(30, 80, 40))
    d.ellipse((4, 3, 9, 7), fill=(90, 170, 84))
    d.rectangle((7, 13, 8, 15), fill=(96, 66, 40))
    tx[TREE] = im
    im = _base((206, 222, 236))
    d = ImageDraw.Draw(im)
    d.polygon(((8, 1), (14, 13), (2, 13)), fill=(60, 110, 90), outline=(40, 80, 70))
    d.polygon(((8, 1), (11, 7), (5, 7)), fill=(240, 246, 252))
    d.rectangle((7, 13, 8, 15), fill=(96, 66, 40))
    tx[SNOWTREE] = im
    # rocher / falaise
    im = _base((150, 120, 96))
    d = ImageDraw.Draw(im)
    d.polygon(((1, 14), (5, 4), (9, 9), (12, 3), (15, 14)), fill=(176, 146, 118), outline=(110, 86, 66))
    tx[ROCK] = im
    # pont : planches
    im = _base((176, 128, 82))
    d = ImageDraw.Draw(im)
    for y in range(0, T, 4):
        d.line((0, y, 15, y), fill=(130, 92, 58))
    tx[BRIDGE] = im
    # rebord (saut) : sol + liseré brun en bas
    im = tx[GROUND].copy()
    d = ImageDraw.Draw(im)
    d.rectangle((0, 11, 15, 15), fill=(160, 120, 80))
    d.line((0, 11, 15, 11), fill=(120, 86, 56))
    tx[LEDGE] = im
    # porte
    im = _base((120, 86, 60))
    d = ImageDraw.Draw(im)
    d.rectangle((4, 2, 11, 15), fill=(70, 46, 32))
    tx[DOOR] = im
    tx[ICE] = _base((190, 232, 246))
    # toits (4 couleurs) et murs
    for code, (c1, c2) in ((ROOF_RED, ((206, 82, 74), (236, 122, 104))), (ROOF_BLUE, ((76, 110, 196), (116, 150, 226))),
                           (ROOF_GREEN, ((70, 150, 110), (110, 190, 140))), (ROOF_GREY, ((128, 128, 144), (168, 168, 184)))):
        im = _base(c1)
        d = ImageDraw.Draw(im)
        for y in range(1, T, 4):
            d.line((0, y, 15, y), fill=c2)
        tx[code] = im
    im = _base((236, 228, 210))
    d = ImageDraw.Draw(im)
    d.rectangle((3, 4, 7, 9), fill=(120, 170, 210), outline=(90, 90, 100))
    d.line((0, 15, 15, 15), fill=(150, 140, 120))
    tx[WALL] = im
    # vues Grottes / Ruines : couleurs relevées sur Shiny Tracker
    tx[VOID] = _base((17, 18, 26))

    def tiles(inner, joint):
        im = _base(joint)
        ImageDraw.Draw(im).rectangle((2, 2, 13, 13), fill=inner)          # dalle + joints fins
        return im
    tx[CAVE_FLOOR] = tiles((156, 132, 104), (145, 122, 96))
    tx[RUIN_FLOOR] = tiles((156, 132, 104), (145, 122, 96))
    tx[CAVE_WATER] = tiles((78, 127, 199), (70, 115, 184))
    tx[CAVE_WALL] = _base((52, 46, 44))
    arr = np.stack([np.asarray(t, dtype=np.uint8) for t in tx])           # (types, 16, 16, 3)
    _tex["base"] = arr
    return arr


def textures(size: int) -> np.ndarray:
    """Motifs réduits à size x size pixels (1 à 16)."""
    size = max(1, min(T, int(size)))
    if size not in _tex:
        base = _textures()
        if size == T:
            _tex[size] = base
        else:
            _tex[size] = np.stack([np.asarray(Image.fromarray(t).resize((size, size), Image.BOX), dtype=np.uint8) for t in base])
    return _tex[size]


def type_grid(path: str) -> np.ndarray:
    if path not in _grid:
        _grid[path] = np.asarray(Image.open(path), dtype=np.uint8)
    return _grid[path]


def render(grid: np.ndarray, x0: float, y0: float, x1: float, y1: float, out_w: int, out_h: int, bg: int = SEA) -> Image.Image:
    """Image out_w x out_h de la zone [x0, x1) x [y0, y1) de la carte (en cases). Hors carte = bg (mer, ou vide pour les grottes)."""
    H, W = grid.shape
    px = out_w / max(1e-6, (x1 - x0))                  # pixels par case à l'écran
    s = max(1, min(T, math.ceil(px)))                  # taille des motifs à assembler
    tx = textures(s)
    cx0, cy0 = int(math.floor(x0)), int(math.floor(y0))
    cx1, cy1 = int(math.ceil(x1)), int(math.ceil(y1))
    sub = np.full((cy1 - cy0, cx1 - cx0), bg, dtype=np.uint8)
    gx0, gy0, gx1, gy1 = max(0, cx0), max(0, cy0), min(W, cx1), min(H, cy1)
    if gx1 > gx0 and gy1 > gy0:
        sub[gy0 - cy0:gy1 - cy0, gx0 - cx0:gx1 - cx0] = grid[gy0:gy1, gx0:gx1]
    img = tx[sub]                                      # (h, w, s, s, 3)
    h, w = sub.shape
    img = img.transpose(0, 2, 1, 3, 4).reshape(h * s, w * s, 3)
    pil = Image.fromarray(img)
    # recadrage exact (x0, y0 pas forcément entiers) puis mise à l'échelle de l'écran
    left, top = (x0 - cx0) * s, (y0 - cy0) * s
    right, bottom = left + (x1 - x0) * s, top + (y1 - y0) * s
    pil = pil.resize((max(1, out_w), max(1, out_h)), Image.NEAREST if px >= s else Image.BILINEAR,
                     box=(left, top, right, bottom))
    return pil


# ---------------------------------------------------------------------------------------------- construction (fichiers du jeu)
def build_type_grid(mats: list, lands: list, matrix: int = 0, chunk_rows=(5, 30), boxes: dict = None) -> np.ndarray:
    """Calcule map_types.png depuis les archives du jeu (utilisé une fois, par l'outil de construction des données)."""
    import struct
    m = mats[matrix]
    w, h, has_hdr, has_alt, nl = m[0], m[1], m[2], m[3], m[4]
    o = 5 + nl
    if has_hdr:
        o += 2 * w * h
    if has_alt:
        o += w * h
    land_ids = struct.unpack_from(f"<{w * h}H", m, o)
    r0, r1 = chunk_rows
    out = np.zeros(((r1 - r0) * 32, w * 32), dtype=np.uint8)
    for cy in range(r0, r1):
        for cx in range(w):
            L = land_ids[cy * w + cx]
            if L == 0xFFFF or L >= len(lands):
                continue
            b = lands[L]
            ps, bs = struct.unpack_from("<2I", b, 0)
            perm = struct.unpack_from("<1024H", b, 16)
            if all((v >> 15) and (v & 0xFF) == 0 for v in perm):
                continue                                   # morceau entièrement bloqué : décor (mer, montagne)
            beh = np.array([v & 0xFF for v in perm], dtype=np.int32).reshape(32, 32)
            col = np.array([v >> 15 for v in perm], dtype=np.int32).reshape(32, 32)
            snow = np.isin(beh, SNOW_CODES)
            snowy = int(snow.sum()) > 20
            t = np.full((32, 32), GROUND, dtype=np.uint8)
            t[beh == 2] = GRASS
            t[beh == 3] = TALL
            t[((beh >= 0x10) & (beh <= 0x19)) | (beh == 0x22) | (beh == 0x23)] = WATER
            t[beh == 0x21] = SAND
            t[snow] = SNOW
            t[np.isin(beh, MUD_CODES)] = MUD
            t[(beh >= 0x70) & (beh <= 0x7F)] = BRIDGE
            t[(beh >= 0x38) & (beh <= 0x3B)] = LEDGE
            t[beh == 0x20] = ICE
            blocked = (col == 1) & (t == GROUND)
            t[blocked] = SNOWTREE if snowy else TREE
            t[beh == 0x69] = DOOR
            if snowy:
                t[(t == GROUND)] = PATH_SNOW
            # bâtiments : boîte du modèle 3D (build_model.narc) posée à la position de l'objet ; les cases bloquées dedans = toit,
            # la rangée du bas = mur. Les petits objets (panneaux, boîtes aux lettres, arbres isolés) sont ignorés.
            for j in range(bs // 0x30):
                e = struct.unpack_from("<I3i3i", b, 16 + ps + j * 0x30)
                box = (boxes or {}).get(e[0])
                if not box:
                    continue
                bx0, _by, bz0, bw, bh, bd = box
                if bw < 24 or bd < 16 or bh < 20:                      # moins de 1,5 x 1 case : petit objet
                    continue
                if abs(e[5]) % (4096 * 180) not in (0,):                 # tourné de 90° : largeur et profondeur s'échangent
                    bx0, bz0, bw, bd = bz0, bx0, bd, bw
                px, pz = e[1] / 4096, e[3] / 4096
                tx0 = int(math.floor((px + bx0) / 16 + 16))
                tx1 = int(math.ceil((px + bx0 + bw) / 16 + 16))
                tz1 = int(math.ceil((pz + bz0 + bd) / 16 + 16))
                tz0 = int(math.floor((pz + bz0) / 16 + 16)) - max(1, int(bh / 16 / 2))   # le toit déborde vers le haut (vue de face)
                cells = [(x, y) for y in range(max(0, tz0), min(32, tz1)) for x in range(max(0, tx0), min(32, tx1))
                         if col[y, x] and beh[y, x] in (0, 0x69)]
                if len(cells) < 4:
                    continue
                cs = set(cells)
                roof = (ROOF_RED, ROOF_BLUE, ROOF_GREEN, ROOF_GREY)[e[0] % 4]
                for x, y in cells:
                    t[y, x] = roof if (x, y + 1) in cs else WALL
            out[(cy - r0) * 32:(cy - r0 + 1) * 32, cx * 32:(cx + 1) * 32] = t
    return out


def matrix_tiles(mats: list, lands: list, m: int):
    """(comportement, collision) de toutes les cases d'une carte du jeu (matrice m) : 2 tableaux (h*32, w*32)."""
    import struct
    b = mats[m]
    w, h, has_hdr, has_alt, nl = b[0], b[1], b[2], b[3], b[4]
    o = 5 + nl + (2 * w * h if has_hdr else 0) + (w * h if has_alt else 0)
    land_ids = struct.unpack_from(f"<{w * h}H", b, o)
    beh = np.zeros((h * 32, w * 32), dtype=np.int32)
    col = np.ones((h * 32, w * 32), dtype=np.int32)
    for cy in range(h):
        for cx in range(w):
            L = land_ids[cy * w + cx]
            if L == 0xFFFF or L >= len(lands):
                continue
            perm = np.array(struct.unpack_from("<1024H", lands[L], 16), dtype=np.int32).reshape(32, 32)
            beh[cy * 32:(cy + 1) * 32, cx * 32:(cx + 1) * 32] = perm & 0xFF
            col[cy * 32:(cy + 1) * 32, cx * 32:(cx + 1) * 32] = perm >> 15
    return beh, col


def classify(beh, col, style: str) -> np.ndarray:
    """Types de cases pour une vue : "cave" / "ruins" (sol de pierre, murs, fond vide) ou "side" (dehors : arbres, herbe...)."""
    t = np.full(beh.shape, GROUND, dtype=np.uint8)
    snow = np.isin(beh, SNOW_CODES)
    t[beh == 2] = GRASS
    t[beh == 3] = TALL
    t[((beh >= 0x10) & (beh <= 0x19)) | (beh == 0x22) | (beh == 0x23)] = WATER
    t[beh == 0x21] = SAND
    t[snow] = SNOW
    t[np.isin(beh, MUD_CODES)] = MUD
    t[(beh >= 0x70) & (beh <= 0x7F)] = BRIDGE
    t[(beh >= 0x38) & (beh <= 0x3B)] = LEDGE
    t[beh == 0x20] = ICE
    blocked = (col == 1) & (t == GROUND)
    if style == "side":
        t[blocked] = SNOWTREE if snow.sum() > 20 else TREE
        return t
    t[t == GROUND] = CAVE_FLOOR if style == "cave" else RUIN_FLOOR
    t[t == WATER] = CAVE_WATER
    walk = ~blocked
    near = np.zeros_like(walk)
    H, W = walk.shape
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            sh = np.zeros_like(walk)
            sh[max(0, dy):H + min(0, dy), max(0, dx):W + min(0, dx)] = walk[max(0, -dy):H - max(0, dy), max(0, -dx):W - max(0, dx)]
            near |= sh
    t[blocked & near] = CAVE_WALL
    t[blocked & ~near] = VOID
    return t


def save_grid(grid: np.ndarray, path: str) -> None:
    Image.fromarray(grid, mode="L").save(path, optimize=True)


def preview(grid: np.ndarray, px: int = 4) -> Image.Image:
    H, W = grid.shape
    return render(grid, 0, 0, W, H, W * px, H * px)


if __name__ == "__main__":          # aperçu : python -m eggbot.tracker.maprender
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    g = type_grid(os.path.join(here, "map_types.png"))
    preview(g, 2).save("map_preview.png")
