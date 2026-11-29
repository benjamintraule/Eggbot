"""Diagnostic de l'échelle : python egg_bot.py --scale-check  (ou EggBot_Console.exe --scale-check)

Le bot ramène chaque capture à une taille de référence (framing.py). Ici on vérifie que ça a marché : on cherche des éléments connus du jeu (le Centre
Pokémon, le monsieur de la pension) dans l'image à plusieurs tailles et on regarde à quelle taille ils correspondent le mieux. Au bon réglage c'est
1.00. Si le jeu n'affiche pas ses éléments proportionnellement à la hauteur de la fenêtre (rare), le diagnostic propose FRAME_SCALE_FIX.
Place-toi devant le Centre Pokémon (ou près du monsieur) avant de lancer.
"""
import os

import cv2
import numpy as np

from . import autoscale, framing
from .config import TEMPLATES_DIR
from .winio import current_geometry, grab_window

CANDIDATES = ("pokecenter.png", "daycare_man.png", "daycare_man_normal.png", "daycare_man_aside.png")
SCALES = [round(0.60 + 0.02 * i, 2) for i in range(0, 51)]        # 0.60 .. 1.60
SEARCH_DOWN = 0.5                                                  # on cherche sur une image réduite de moitié (rapide)


def best_scale(gray: np.ndarray, template: np.ndarray):
    """(échelle du gabarit qui correspond le mieux, score) dans l'image `gray`."""
    small = cv2.resize(gray, None, fx=SEARCH_DOWN, fy=SEARCH_DOWN, interpolation=cv2.INTER_AREA)
    best = (None, -1.0)
    for sc in SCALES:
        t = cv2.resize(template, None, fx=sc * SEARCH_DOWN, fy=sc * SEARCH_DOWN, interpolation=cv2.INTER_AREA)
        if t.shape[0] < 12 or t.shape[1] < 12 or t.shape[0] >= small.shape[0] or t.shape[1] >= small.shape[1]:
            continue
        score = float(cv2.minMaxLoc(cv2.matchTemplate(small, t, cv2.TM_CCOEFF_NORMED))[1])
        if score > best[1]:
            best = (sc, score)
    return best


def analyse(gray: np.ndarray, folder: str = TEMPLATES_DIR):
    """[(nom du gabarit, échelle, score)] pour chaque gabarit présent."""
    out = []
    for name in CANDIDATES:
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            continue
        tpl = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if tpl is None:
            continue
        sc, score = best_scale(gray, tpl)
        if sc is not None:
            out.append((name, sc, score))
    return out


def run() -> None:
    from . import testreport
    g = current_geometry()
    print("Fenêtre du jeu : " + framing.describe(g))
    for msg in framing.warnings(g):
        print("ATTENTION : " + msg)
    img = grab_window()
    gray = np.asarray(img.convert("L"))
    results = analyse(gray)
    good = [r for r in results if r[2] >= 0.80]            # en dessous : fausse correspondance (l'élément n'est pas à l'écran)
    if not good:
        print("\nAucun élément connu reconnu (Centre Pokémon, monsieur). Place-toi devant le Centre Pokémon, sans menu ouvert, et relance.")
        testreport.annotate(np.asarray(img.convert("RGB")), "scale_check", [], [], testreport.FAIL, "Aucun element connu reconnu")
        testreport.verdict(testreport.FAIL, "Aucun élément connu reconnu : place-toi devant le Centre Pokémon, sans menu ouvert, puis relance.")
        return
    for name, sc, score in results:
        print(f"  {name:26s} taille relative {sc:.2f}  (confiance {score:.2f})")
    top = max(good, key=lambda r: r[2])
    print(f"\nMeilleure correspondance : {top[0]} à l'échelle {top[1]:.2f}.")
    hits = []
    tpl = cv2.imread(os.path.join(TEMPLATES_DIR, top[0]), cv2.IMREAD_GRAYSCALE)
    sc_, _s, box = testreport.match_box(gray, tpl, [top[1]])
    hits.append((f"{top[0]} x{top[1]:.2f} ({sc_:.2f})", box, testreport.GREEN))
    # mesure fine (pas de 0.25 %) : la grille ci-dessus (2 %) ne suffit pas, 2 % d'écart font déjà perdre ~20 points de confiance
    fine_sc, fine_score = autoscale.measure_template(gray, tpl, 0.80, 1.25)
    if fine_sc is not None and fine_score >= top[2] - 0.02:
        top = (top[0], fine_sc, max(top[2], fine_score))
        print(f"Mesure fine : échelle {fine_sc:.3f} (confiance {fine_score:.2f}).")
    gc = current_geometry()
    if abs(top[1] - 1.0) <= autoscale.DEAD_BAND:
        state, text = testreport.OK, f"Échelle correcte : {top[0]} reconnu à l'échelle {top[1]:.3f} (confiance {top[2]:.2f}). Rien à régler."
    elif autoscale.enabled() and top[2] >= 0.85:
        new = autoscale.apply_measure(gc.cw, gc.ch, top[1])
        print(f"=> Écart d'échelle de {abs(top[1] - 1.0) * 100:.1f} % : corrigé automatiquement (correction x{new:.3f}, mémorisée dans autoscale.json). Relance ce test pour vérifier : il doit afficher 1.00.")
        state, text = testreport.OK, f"Échelle {top[1]:.3f} corrigée automatiquement (x{new:.3f}). Relance le test : 1.00 attendu."
    else:
        fix = 1.0 / top[1]
        print(f"=> Le jeu n'est pas affiché à la taille attendue. Ajoute dans config.json :  {{\"FRAME_SCALE_FIX\": {fix:.3f}}}  puis relance cette commande.")
        state, text = testreport.WARN, f"Échelle {top[1]:.2f} au lieu de 1.00 : mets FRAME_SCALE_FIX = {fix:.3f} dans config.json puis relance"
    testreport.annotate(np.asarray(img.convert("RGB")), "scale_check", [], hits, state, text[:90])
    testreport.verdict(state, text)
