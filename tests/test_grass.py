"""Détection des herbes à étincelles : scènes synthétiques calquées sur une vraie capture (2358x1343, case = 95 px, croix de ~34 px,
4 croix par case). Sans jeu ni Windows.   Lancer :  python tests/test_grass.py

Vérifie CASE PAR CASE que le bot n'autorise un pas que vers une case réellement couverte d'étincelles (jamais vers une herbe normale d'à côté),
sous plusieurs éclairages, avec une grille décalée, des croix qui clignotent, du bruit (route beige, textes jaunes du HUD) et la mémoire entre captures."""
import importlib
import os
import random
import sys
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
for name in ("winsound", "keyboard", "pyautogui", "pydirectinput", "pygetwindow", "win32api", "win32con", "win32gui", "win32ui"):
    try:
        importlib.import_module(name)
    except Exception:
        sys.modules[name] = mock.MagicMock()

import numpy as np                                    # noqa: E402
from eggbot import grasshunt as G                     # noqa: E402

W, H, TILE = 2358, 1343, 95
PX, PY = 0.50 * W, 0.51 * H
FAILS = []
DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


def check(cond, msg):
    print(("  ok   " if cond else "  ECHEC ") + msg)
    if not cond:
        FAILS.append(msg)


def cross(img, cx, cy, color, arm=17, th=6):
    img[cy - th // 2:cy + th // 2, cx - arm:cx + arm] = color
    img[cy - arm:cy + arm, cx - th // 2:cx + th // 2] = color


def scene(patch, off=(0, 0), keep=1.0, color=(231, 226, 164), seed=1, noise=True, light=(1, 1, 1), key_off=(0, 0)):
    """patch : cases (colonne, ligne) relatives au perso couvertes d'étincelles ; off : décalage de la grille (px) ;
    keep : part des croix visibles (elles clignotent) ; light : multiplicateurs (R, G, B) de l'éclairage ;
    key_off : la position / présence de chaque croix dépend de (case - key_off), pour comparer deux scènes qui ne diffèrent que par une translation."""
    rnd = random.Random(seed)
    rs = np.random.RandomState(seed)
    img = np.empty((H, W, 3), np.uint8)
    img[:] = (30, 100, 35)
    img = np.clip(img.astype(np.int16) + rs.randint(-12, 12, (H, W, 1)), 0, 255).astype(np.uint8)
    for gx in range(-9, 3):                                 # buissons clairs sur des cases SANS étincelles (vert vif, saturé)
        for gy in range(-5, 6):
            if (gx, gy) not in patch and (gx + gy) % 2 == 0:
                x, y = int(PX + gx * TILE + off[0]), int(PY + gy * TILE + off[1])
                img[y - 30:y + 30, x - 30:x + 30] = (60, 150, 40)
    if noise:
        img[300:1250, 120:190] = (222, 214, 198)            # bande de route claire
        for _ in range(250):                                # points jaunes isolés (textes du HUD)
            img[rnd.randint(380, 1000), rnd.randint(1975, 2025)] = (228, 201, 148)
    for (cx_, cy_) in patch:
        x, y = int(PX + cx_ * TILE + off[0]), int(PY + cy_ * TILE + off[1])
        for sx in (-22, 22):
            for sy in (-22, 22):
                kr = random.Random(f"{seed}:{cx_ - key_off[0]}:{cy_ - key_off[1]}:{sx}:{sy}")
                if kr.random() <= keep:
                    cross(img, x + sx + kr.randint(-5, 5), y + sy + kr.randint(-5, 5), color)
    f = img.astype(np.float32) * np.array(light, np.float32)
    return np.clip(f, 0, 255).astype(np.uint8)


C = G._cfg(); C["sprite"] = None      # ces scènes synthétiques n'ont pas de sprite de perso
PATCH = {(-2, -1), (-1, -1), (-2, 0), (-1, 0), (-1, 1), (-2, 1)}

print("1. Cases voisines : vérité terrain contre décision du bot (perso placé sur 49 positions autour du nuage)")
bad, total, expect_inside = [], 0, 0
for a in range(-3, 4):
    for b in range(-3, 4):
        shifted = {(x - a, y - b) for (x, y) in PATCH}            # le perso est en (a, b) par rapport au nuage d'origine
        info = G.sparkle_analysis(scene(shifted, seed=a * 10 + b + 50), C)
        truth_inside = (0, 0) in shifted
        if info["box"] is None:
            bad.append((a, b, "nuage non vu"))
            continue
        total += 1
        if info["inside"] != truth_inside:
            bad.append((a, b, f"inside={info['inside']} attendu {truth_inside}"))
        for d, (dx, dy) in DIRS.items():
            if info["neigh"][d] != ((dx, dy) in shifted):
                bad.append((a, b, f"{d}: {info['neigh'][d]} attendu {(dx, dy) in shifted} ({info['share'][d] * 100:.1f} %)"))
check(not bad and total == 49, f"49 positions : toutes les décisions sont exactes {bad[:4]}")

print("2. Éclairage")
for name, light in (("jour", (1, 1, 1)), ("jour fort", (1.15,) * 3), ("ombre", (0.8,) * 3), ("soirée orangée", (1.10, 0.95, 0.70)), ("brouillard", (0.9, 0.95, 1.0))):
    info = G.sparkle_analysis(scene({(-1, 0), (-2, 0), (-1, 1)}, light=light), C)
    got = sorted(d for d, v in info["neigh"].items() if v)
    check(got == ["left"], f"{name:<15} cases autorisées : {got} (attendu : seulement la gauche)")

print("3. Grille décalée de ±16 px (le centre du perso n'est connu qu'à ~1/6 de case près)")
bad = []
for off in ((16, 0), (-16, 0), (0, 16), (0, -16), (14, 14), (-14, -14)):
    for a, b in ((0, 0), (1, 0), (0, 1), (2, 1)):
        shifted = {(x - a, y - b) for (x, y) in PATCH}
        info = G.sparkle_analysis(scene(shifted, off=off, seed=7), C)
        for d, (dx, dy) in DIRS.items():
            if info["neigh"][d] != ((dx, dy) in shifted):
                bad.append((off, (a, b), d, round(info["share"][d] * 100, 1)))
check(not bad, f"aucune erreur sur 24 scènes décalées {bad[:5]}")

print("4. Sans étincelles : buissons clairs, route beige, textes jaunes du HUD")
info = G.sparkle_analysis(scene(set()), C)
check(info["box"] is None and not any(info["neigh"].values()) and G._choose(info, C, None, set())[0] is None, "aucun nuage, aucune case autorisée, le bot ne bouge pas")

print("5. Croix qui clignotent (60 % visibles à chaque capture)")
single_ok = mem_ok = 0
heat = G.Heat()
for k in range(12):
    img = scene({(-1, 0), (-2, 0), (-1, 1), (-2, 1)}, keep=0.6, seed=100 + k)
    single = G.sparkle_analysis(img, C)
    mem = G.sparkle_analysis(img, C, heat)
    if k >= 3:
        single_ok += single["neigh"]["left"] and not (single["neigh"]["up"] or single["neigh"]["right"])
        mem_ok += mem["neigh"]["left"] and not (mem["neigh"]["up"] or mem["neigh"]["right"])
check(mem_ok == 9, f"avec la mémoire : décision exacte sur 9/9 captures (sans mémoire : {single_ok}/9)")
check(mem_ok >= single_ok, "la mémoire n'est jamais pire que la capture seule")

print("6. Défilement : après un pas, la mémoire suit le décor")
heat = G.Heat()
before = {(-1, 0), (-2, 0), (-3, 0)}
G.sparkle_analysis(scene(before, seed=3), C, heat)
heat.shift(+TILE, 0)                                      # le perso fait un pas à GAUCHE : le décor défile d'une case vers la droite
after_patch = {(x + 1, y) for (x, y) in before}           # = {(0,0), (-1,0), (-2,0)} : le perso est maintenant DANS le nuage
after = G.sparkle_mask(scene(after_patch, seed=3, key_off=(1, 0)), C) > 0     # mêmes positions de croix : seule la translation change
mem = heat.map >= 0.3
inter = int((mem & after).sum())
check(inter > 0.9 * int(after.sum()), f"la mémoire décalée recouvre {100 * inter / max(1, int(after.sum())):.0f} % des croix de la nouvelle capture (sens du décalage correct)")
info = G.sparkle_analysis(scene(after_patch, keep=0.3, seed=9), C, heat)
check(info["inside"] and info["neigh"]["left"] and not info["neigh"]["right"],
      f"avec seulement 30 % des croix visibles juste après le pas : perso dans le nuage={info['inside']}, gauche={info['neigh']['left']}, droite={info['neigh']['right']}")
info0 = G.sparkle_analysis(scene(after_patch, keep=0.3, seed=9), C)
print(f"       (sans mémoire, la même image donne : dans le nuage={info0['inside']}, gauche={info0['neigh']['left']})")

print("7. Vitesse")
import time
img = scene(PATCH, seed=2)
t0 = time.perf_counter()
for _ in range(10):
    G.sparkle_analysis(img, C)
dt = (time.perf_counter() - t0) / 10 * 1000
check(dt < 150, f"analyse d'une image 2358x1343 : {dt:.0f} ms (un pas dure ~350 ms : pas de ralentissement sensible)")

print()
print("RÉSULTAT :", "tout est bon" if not FAILS else f"{len(FAILS)} échec(s)")
if __name__ == "__main__":
    sys.exit(1 if FAILS else 0)
