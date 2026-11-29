"""Rapport lisible des tests (HUD > TEST/OUTILS > Lecture) : un VERDICT clair + une image annotée.

 - verdict(état, texte) écrit la DERNIÈRE ligne du cadre RÉSULTAT : « [OK] ... », « [ECHEC] ... » ou « [A VERIFIER] ... ».
 - annotate(...) enregistre dans ./debug/ la capture avec : en JAUNE les zones où le bot CHERCHE, en VERT (ou orange / rouge si le score est
   trop bas) ce qu'il a TROUVÉ, et un bandeau en haut avec le verdict. On vérifie ainsi d'un coup d'oeil que la recherche se fait au bon endroit.
Aucune dépendance à Windows ni à tkinter : testable partout.
"""
import os
import time
import unicodedata

import cv2
import numpy as np

from .config import DEBUG_DIR
from .ui import print      # noqa: A004

OK, FAIL, WARN = "ok", "fail", "warn"
_TAG = {OK: "[OK]", FAIL: "[ECHEC]", WARN: "[A VERIFIER]"}
_BGR = {OK: (0, 190, 0), FAIL: (0, 0, 230), WARN: (0, 150, 255)}     # couleurs OpenCV (bleu, vert, rouge)
YELLOW, GREEN, ORANGE, CYAN = (0, 230, 255), (0, 220, 0), (0, 150, 255), (255, 220, 0)


def verdict(state: str, text: str) -> None:
    """À appeler EN DERNIER : le cadre RÉSULTAT met sa dernière ligne en évidence."""
    print(f"{_TAG[state]} {text}")


def _ascii(s: str) -> str:
    """cv2.putText ne sait pas écrire les accents."""
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode("ascii")


def match_box(image: np.ndarray, tpl: np.ndarray, scales):
    """(score, échelle, (x, y, w, h)) du meilleur emplacement du modèle dans l'image, pour les échelles données ; (-1, 1.0, None) si rien."""
    best = (-1.0, 1.0, None)
    for s in scales:
        t = cv2.resize(tpl, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        if t.shape[0] < 2 or t.shape[1] < 2 or t.shape[0] >= image.shape[0] or t.shape[1] >= image.shape[1]:
            continue
        res = np.nan_to_num(cv2.matchTemplate(image, t, cv2.TM_CCOEFF_NORMED))
        _, sc, _, loc = cv2.minMaxLoc(res)
        if sc > best[0]:
            best = (float(sc), float(s), (int(loc[0]), int(loc[1]), int(t.shape[1]), int(t.shape[0])))
    return best


def offset(box, ox: int, oy: int):
    return None if box is None else (box[0] + ox, box[1] + oy, box[2], box[3])


def region_origin(shape, region):
    """Coin haut-gauche (en pixels) d'une zone donnée en fractions (gauche, haut, droite, bas) de l'image."""
    h, w = shape[:2]
    return int(region[0] * w), int(region[1] * h)


def _geom_line() -> str:
    """Ligne de diagnostic sur la géométrie de la dernière capture (taille brute, zone de jeu retenue, échelle) : permet de voir si la capture est recadrée."""
    try:
        from . import winio
        return winio.geometry_summary()
    except Exception:
        return ""


def annotate(rgb: np.ndarray, name: str, zones, hits, state: str, headline: str, save_raw: bool = True):
    """Enregistre ./debug/<name>_<date>.png (+ <name>_<date>_brut.png : la MÊME capture sans aucun dessin).
    Le bandeau de verdict est AJOUTÉ AU-DESSUS de la capture (il ne recouvre plus rien : avant, il cachait le haut de l'image, donc le HUD de l'équipe).
    zones = [(libellé, (gauche, haut, droite, bas) en FRACTIONS, couleur BGR ou None)]   -> cadres fins : où le bot cherche
    hits  = [(libellé, (x, y, w, h) en PIXELS, couleur BGR ou None)]                      -> cadres épais : ce qu'il a trouvé
    Retourne le chemin du fichier (ou None si l'écriture échoue)."""
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        base = cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2BGR)
        h, w = base.shape[:2]
        fs = max(0.5, h / 1100.0)
        th = max(1, int(round(h / 700)))
        bar = int(78 * fs)
        img = np.zeros((h + bar, w, 3), np.uint8)
        img[bar:] = base
        oy = bar                                                   # décalage vertical de tout ce qui est dessiné sur la capture
        for label, (x0, y0, x1, y1), col in zones:
            c = col or YELLOW
            p0, p1 = (int(x0 * w), int(y0 * h) + oy), (int(x1 * w), int(y1 * h) + oy)
            cv2.rectangle(img, p0, p1, c, th)
            cv2.putText(img, _ascii("cherche: " + label), (p0[0] + 4, p0[1] + int(18 * fs * 1.6)), cv2.FONT_HERSHEY_SIMPLEX, 0.6 * fs, c, th)
        for label, box, col in hits:
            if box is None:
                continue
            x, y, bw, bh = (int(v) for v in box)
            y += oy
            c = col or GREEN
            cv2.rectangle(img, (x - 2, y - 2), (x + bw + 2, y + bh + 2), c, th * 2 + 1)
            cv2.putText(img, _ascii(label), (x, max(14, y - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.6 * fs, c, th + 1)
        if len(headline) > 95:
            headline = headline[:92].rsplit(" ", 1)[0] + "..."
        cv2.rectangle(img, (0, 0), (w, bar), _BGR[state], -1)
        cv2.putText(img, _ascii(f"{_TAG[state]} {headline}"), (10, int(bar * 0.32)), cv2.FONT_HERSHEY_SIMPLEX, 0.75 * fs, (255, 255, 255), th + 1)
        cv2.putText(img, "cadre JAUNE = zone ou le bot cherche   |   cadre VERT = ce qu'il a trouve", (10, int(bar * 0.60)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55 * fs, (255, 255, 255), th)
        cv2.putText(img, _ascii(f"image {w}x{h} | " + _geom_line())[:190], (10, int(bar * 0.88)), cv2.FONT_HERSHEY_SIMPLEX, 0.45 * fs, (235, 235, 235), 1)
        stamp = time.strftime(f"{name}_%Y%m%d_%H%M%S") + f"_{int(time.time() * 1000) % 1000:03d}"
        path = os.path.join(DEBUG_DIR, stamp + ".png")
        cv2.imwrite(path, img)
        if save_raw:
            cv2.imwrite(os.path.join(DEBUG_DIR, stamp + "_brut.png"), base)
        print(f"Image annotée (jaune = zone de recherche, vert = trouvé) : {path}")
        return path
    except Exception as e:
        print("Image annotée impossible :", e)
        return None
