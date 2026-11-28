"""Le bot doit retrouver tout seul l'échelle réelle du jeu, même quand elle s'écarte de 1 à 5 % de ce que la hauteur de la fenêtre laisse prévoir.
python tests/test_autoscale.py

On simule un jeu dont le zoom n'est PAS exactement proportionnel à la hauteur (cas réel : arrondis, compression vidéo, Windows à 125/150 %),
sur plusieurs résolutions, puis on vérifie : mesure juste, correction appliquée, confiance du Centre Pokémon revenue à ~1.0, aucune fausse correction.
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from eggbot import autoscale  # noqa: E402
from eggbot import framing as F  # noqa: E402
import test_framing_cases as T  # noqa: E402

FAILS = T.FAILS
check = T.check
autoscale.FILE = os.path.join(tempfile.mkdtemp(prefix="autoscale_test_"), "autoscale.json")   # jamais le vrai fichier

PC = cv2.imread(os.path.join(_mocks.ROOT, "templates", "pokecenter.png"), cv2.IMREAD_GRAYSCALE)


def game_at(cw, ch, zoom_error):
    """Capture plein écran d'un jeu dessiné `zoom_error` fois plus grand que ce que la hauteur laisse prévoir (1.02 = 2 % trop grand)."""
    k = ch / 1311 * zoom_error
    sw, sh = int(round(2356 * k)), int(round(1311 * k))
    c = cv2.resize(T.CLIENT, (sw, sh), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    # le personnage reste au centre : on recadre / complète autour du centre
    out = np.zeros((ch, cw, 3), np.uint8)
    sx, sy = (sw - cw) // 2, (sh - ch) // 2
    x0, y0 = max(0, sx), max(0, sy)
    ox, oy = max(0, -sx), max(0, -sy)
    w, h = min(sw - x0, cw - ox), min(sh - y0, ch - oy)
    out[oy:oy + h, ox:ox + w] = c[y0:y0 + h, x0:x0 + w]
    return Image.fromarray(out), (0, 0, cw, ch)


def seen_gray(raw, box, fix=1.0):
    g = F.make_geometry(raw.size, box, fix)
    return np.asarray(F.normalize(raw, g).convert("L")), g


def pc_score(gray):
    return float(cv2.minMaxLoc(np.nan_to_num(cv2.matchTemplate(gray, PC, cv2.TM_CCOEFF_NORMED)))[1])


SIZES = [(1280, 720), (1366, 768), (1920, 1080), (2560, 1440), (3840, 2160), (1920, 1200), (2560, 1080)]
ERRORS = [1.00, 1.01, 0.98, 1.02, 0.96, 1.04, 1.05]

# 1. mesure juste : la taille relative trouvée correspond à l'erreur simulée (à 0.6 % près)
for (cw, ch), err in zip(SIZES, ERRORS):
    raw, box = game_at(cw, ch, err)
    gray, g = seen_gray(raw, box)
    hits = autoscale.probe(gray)
    top = autoscale.decide(hits, 0.90)
    ok = top is not None and abs(top[1] - err) <= 0.006
    check(f"échelle mesurée {cw}x{ch}, jeu à x{err:.2f}", ok, f"{top}" if top else f"rien (hits={hits})")

# 2. correction appliquée : après update(), la confiance du Centre Pokémon revient à ~1
for (cw, ch), err in zip(SIZES, ERRORS):
    autoscale.reset()
    raw, box = game_at(cw, ch, err)
    gray, g = seen_gray(raw, box)
    before = pc_score(gray)
    t = time.time()
    res = autoscale.update(gray, g.cw, g.ch, now=t)
    if res is not None and not res["changed"] and abs(err - 1.0) > 0.004:           # 1re mesure pas encore confirmée : une 2e, plus tard
        res = autoscale.update(gray, g.cw, g.ch, now=t + 2.0)
    fix = autoscale.factor(g.cw, g.ch)
    gray2, _ = seen_gray(raw, box, fix)
    after = pc_score(gray2)
    check(f"confiance du Centre Pokémon {cw}x{ch} (x{err:.2f})", after >= 0.93 and after >= before - 0.005,
          f"avant {before:.2f} -> après {after:.2f}, correction x{fix:.3f}")
    again = autoscale.update(gray2, g.cw, g.ch, now=t + 10.0)
    check(f"correction stable (2e mesure = 1.00) {cw}x{ch}", again is not None and abs(again["scale"] - 1.0) <= 0.006,
          f"{again}")

# 3. aucune fausse correction : à la bonne échelle, ou sans Centre à l'écran, on ne touche à rien
autoscale.reset()
raw, box = game_at(1920, 1080, 1.0)
gray, g = seen_gray(raw, box)
autoscale.update(gray, g.cw, g.ch, now=1000.0)
check("pas de correction quand l'échelle est bonne", autoscale.factor(g.cw, g.ch) == 1.0)
blank = np.zeros_like(gray)
check("écran noir : rien de reconnu, rien de changé", autoscale.update(blank, g.cw, g.ch, now=1100.0) is None and autoscale.factor(g.cw, g.ch) == 1.0)
noise = np.random.RandomState(1).randint(0, 255, gray.shape).astype(np.uint8)
check("bruit : rien de reconnu, rien de changé", autoscale.update(noise, g.cw, g.ch, now=1200.0) is None and autoscale.factor(g.cw, g.ch) == 1.0)
# une seule mesure moyenne (score < 0.965) ne suffit pas : il en faut 2 qui s'accordent
raw, box = game_at(1920, 1080, 1.03)
gray, g = seen_gray(raw, box)
low = [("pokecenter.png", 0.97, 0.93)]
autoscale.probe = lambda *_a, **_k: low                      # mesure « moyenne » imposée
autoscale.update(gray, g.cw, g.ch, now=2000.0)
check("1 mesure moyenne : pas encore appliquée", autoscale.factor(g.cw, g.ch) == 1.0)
autoscale.update(gray, g.cw, g.ch, now=2000.2)
check("2e mesure trop rapprochée (même capture) : toujours pas", autoscale.factor(g.cw, g.ch) == 1.0)
autoscale.update(gray, g.cw, g.ch, now=2003.0)
check("2e mesure d'accord, 3 s plus tard : appliquée", abs(autoscale.factor(g.cw, g.ch) - 1 / 0.97) < 0.002, f"x{autoscale.factor(g.cw, g.ch):.3f}")
# correction absurde refusée
autoscale.reset()
autoscale.probe = lambda *_a, **_k: [("pokecenter.png", 0.5, 0.99)]
autoscale.update(gray, g.cw, g.ch, now=3000.0)
check("correction absurde (x2) refusée", autoscale.factor(g.cw, g.ch) == 1.0)

# 4. mémoire sur disque : la correction survit à un redémarrage, et reset() l'efface
autoscale.reset()
autoscale.apply_measure(1920, 1080, 0.98)
saved = autoscale.factor(1920, 1080)
autoscale._state["loaded"] = False
autoscale._state["factors"] = {}
check("correction relue après redémarrage", abs(autoscale.factor(1920, 1080) - saved) < 1e-6 and saved > 1.0, f"x{saved:.3f}")
check("une autre taille de fenêtre n'est pas touchée", autoscale.factor(1280, 720) == 1.0)
autoscale.reset()
check("reset() efface tout", autoscale.factor(1920, 1080) == 1.0)

# 5. désactivable
autoscale.apply_measure(1920, 1080, 0.98)
autoscale.C.AUTO_SCALE = False
check("AUTO_SCALE = False : aucune correction appliquée", autoscale.factor(1920, 1080) == 1.0)
autoscale.C.AUTO_SCALE = True
autoscale.reset()

print("\nTOUT EST OK" if not FAILS else f"\n{len(FAILS)} ÉCHEC(S) : {FAILS}")
sys.exit(1 if FAILS else 0)
