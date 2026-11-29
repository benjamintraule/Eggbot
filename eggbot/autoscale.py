"""Réglage AUTOMATIQUE de l'échelle : le bot mesure lui-même, avec des éléments connus du jeu, à quelle taille il voit l'écran, et se corrige.

Pourquoi : framing.py ramène chaque capture à la taille de référence d'après la HAUTEUR de la zone d'affichage. C'est exact si le jeu dessine tout
proportionnellement à cette hauteur. En pratique il reste souvent 1 à 3 % d'écart (arrondi de la taille de la fenêtre, compression vidéo type Parsec,
mise à l'échelle de Windows, jeu qui arrondit son zoom...). Or une image de référence ne tolère pas cet écart : le Centre Pokémon passe de 1.00 à 0.80 de
confiance pour 2 % d'écart. Avant, il fallait lancer --scale-check puis recopier FRAME_SCALE_FIX à la main. Maintenant :

  1. de temps en temps (en arrière-plan, sans jamais retarder une touche) on cherche des éléments connus (le Centre Pokémon...) à plusieurs tailles ;
  2. si le meilleur score est sûr (>= AUTO_SCALE_MIN_SCORE) mais PAS à la taille 1.00, on en déduit la correction ;
  3. la correction est mémorisée (autoscale.json, une par taille de fenêtre) et appliquée à toutes les captures suivantes ;
  4. chaque nouvelle mesure vérifie que la correction tient (taille 1.00 = rien à faire).

Sécurités : une correction n'est appliquée que si l'élément est reconnu avec un score élevé, que l'écart est plausible (AUTO_SCALE_RANGE) et que la mesure
est confirmée par une 2e capture (sauf score quasi parfait). Désactivable : AUTO_SCALE = false dans config.json. Remise à zéro : python egg_bot.py --scale-reset.

Ce module ne dépend ni de Windows ni de tkinter : il se teste partout (tests/test_autoscale.py).
"""
import json
import os
import threading
import time
from typing import List, Optional, Tuple

import cv2
import numpy as np

from . import config as C

# Éléments connus du jeu, lisibles à l'échelle de référence : (gabarit, ...). Gros et très reconnaissables : ce sont les plus précis.
PROBE_TEMPLATES = ("pokecenter.png", "hatch_oh.png")

FILE = os.path.join(C.SCRIPT_DIR, "autoscale.json")
COARSE_STEP = 0.01          # pas de la recherche grossière
FINE_STEP = 0.0025          # pas de la recherche fine (autour du meilleur)
DEAD_BAND = 0.004           # écart d'échelle sous lequel on ne touche à rien (évite de « trembler » autour de 1.00)
STRONG_SCORE = 0.965        # score à partir duquel une seule mesure suffit
VOTE_TOL = 0.006            # 2 mesures sont « d'accord » si elles diffèrent de moins que ça
VOTE_GAP_S = 1.0            # 2 mesures doivent venir de 2 captures différentes (au moins cet écart de temps)
SEARCH_DOWN = 0.5           # recherche grossière sur une image réduite de moitié (rapide)

_lock = threading.Lock()
_state = {"loaded": False, "factors": {}, "votes": [], "last_probe": 0.0, "busy": False, "next_in": 0.0, "last": None}


def _cfg(name: str, default):
    return getattr(C, name, default)


def enabled() -> bool:
    return bool(_cfg("AUTO_SCALE", True))


def _key(cw: int, ch: int) -> str:
    return f"{int(cw)}x{int(ch)}"


# ---------------------------------------------------------------- mémoire des corrections
def _load() -> None:
    if _state["loaded"]:
        return
    _state["loaded"] = True
    try:
        with open(FILE, encoding="utf-8") as f:
            data = json.load(f)
        _state["factors"] = {str(k): float(v) for k, v in data.get("factors", {}).items() if 0.5 < float(v) < 2.0}
    except (OSError, ValueError, TypeError, AttributeError):
        _state["factors"] = {}


def _save() -> None:
    try:
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump({"factors": _state["factors"]}, f, indent=1)
    except OSError:
        pass


def factor(cw: int, ch: int) -> float:
    """Correction à appliquer (en plus de FRAME_SCALE_FIX) pour une zone d'affichage cw x ch. 1.0 = aucune."""
    if not enabled():
        return 1.0
    with _lock:
        _load()
        return _state["factors"].get(_key(cw, ch), 1.0)


def reset(cw: Optional[int] = None, ch: Optional[int] = None) -> None:
    """Oublie la correction d'une taille de fenêtre (ou toutes)."""
    with _lock:
        _load()
        if cw is None or ch is None:
            _state["factors"] = {}
        else:
            _state["factors"].pop(_key(cw, ch), None)
        _state["votes"] = []
        _save()


def last_result():
    """Dernière mesure (pour l'affichage) : {"name", "scale", "score", "factor"} ou None."""
    return _state["last"]


# ---------------------------------------------------------------- mesure
def _tpl(name: str) -> Optional[np.ndarray]:
    path = os.path.join(C.TEMPLATES_DIR, name)
    return cv2.imread(path, cv2.IMREAD_GRAYSCALE) if os.path.exists(path) else None


def _match(img: np.ndarray, tpl: np.ndarray, sc: float):
    """(score, (x, y)) du gabarit mis à l'échelle sc dans img ; (-1, None) s'il ne rentre pas."""
    t = cv2.resize(tpl, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA if sc < 1.0 else cv2.INTER_CUBIC)
    if t.shape[0] < 10 or t.shape[1] < 10 or t.shape[0] >= img.shape[0] or t.shape[1] >= img.shape[1]:
        return -1.0, None
    r = np.nan_to_num(cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED))
    _, s, _, loc = cv2.minMaxLoc(r)
    return float(s), loc


def measure_template(gray: np.ndarray, tpl: np.ndarray, lo: float, hi: float) -> Tuple[Optional[float], float]:
    """(taille relative du gabarit qui correspond le mieux, score). Taille 1.0 = le gabarit tel quel ; 0.98 = le jeu est dessiné 2 % plus petit.
    Recherche grossière sur image réduite, puis fine à pleine taille autour du meilleur emplacement."""
    small = cv2.resize(gray, None, fx=SEARCH_DOWN, fy=SEARCH_DOWN, interpolation=cv2.INTER_AREA)
    best_sc, best_s = None, -1.0
    sc = lo
    while sc <= hi + 1e-9:
        s, _ = _match(small, tpl, sc * SEARCH_DOWN)
        if s > best_s:
            best_sc, best_s = sc, s
        sc += COARSE_STEP
    if best_sc is None or best_s < 0.35:
        return None, best_s
    _, loc = _match(small, tpl, best_sc * SEARCH_DOWN)
    if loc is None:
        return best_sc, best_s
    # affinage à pleine résolution, dans une zone autour de l'emplacement trouvé
    th, tw = tpl.shape
    cx, cy = int(loc[0] / SEARCH_DOWN), int(loc[1] / SEARCH_DOWN)
    pad = int(max(th, tw) * 0.25) + 40
    x0, y0 = max(0, cx - pad), max(0, cy - pad)
    x1, y1 = min(gray.shape[1], cx + int(tw * best_sc) + pad), min(gray.shape[0], cy + int(th * best_sc) + pad)
    roi = gray[y0:y1, x0:x1]
    fine_sc, fine_s = best_sc, -1.0
    sc = best_sc - 1.5 * COARSE_STEP
    while sc <= best_sc + 1.5 * COARSE_STEP + 1e-9:
        s, _ = _match(roi, tpl, sc)
        if s > fine_s:
            fine_sc, fine_s = sc, s
        sc += FINE_STEP
    return (fine_sc, fine_s) if fine_s >= 0 else (best_sc, best_s)


def probe(gray: np.ndarray, names=PROBE_TEMPLATES) -> List[Tuple[str, float, float]]:
    """[(gabarit, taille relative, score)] pour chaque élément connu retrouvé avec un score exploitable (>= 0.60)."""
    lo, hi = _cfg("AUTO_SCALE_RANGE", (0.80, 1.25))
    out = []
    for name in names:
        tpl = _tpl(name)
        if tpl is None:
            continue
        # contrôle rapide : déjà à la bonne taille ? (1 seule recherche, la plus fréquente)
        s1, _ = _match(gray, tpl, 1.0)
        if s1 >= STRONG_SCORE:
            out.append((name, 1.0, s1))
            continue
        sc, s = measure_template(gray, tpl, float(lo), float(hi))
        if sc is not None and s >= 0.60:
            out.append((name, float(sc), float(s)))
    return out


def decide(hits, min_score: float) -> Optional[Tuple[str, float, float]]:
    """La meilleure mesure fiable parmi les éléments reconnus (None si aucune)."""
    good = [h for h in hits if h[2] >= min_score]
    return max(good, key=lambda h: h[2]) if good else None


def update(gray: np.ndarray, cw: int, ch: int, now: Optional[float] = None) -> Optional[dict]:
    """Une mesure complète sur la capture `gray` (déjà ramenée à la taille de référence, avec la correction actuelle appliquée).
    Met à jour la correction mémorisée si besoin. Retourne un résumé {"name", "scale", "score", "factor", "changed"} ou None si rien de fiable n'a été vu."""
    now = time.time() if now is None else now
    min_score = float(_cfg("AUTO_SCALE_MIN_SCORE", 0.90))
    lo, hi = _cfg("AUTO_SCALE_RANGE", (0.80, 1.25))
    hit = decide(probe(gray), min_score)
    if hit is None:
        return None
    name, sc, score = hit
    changed = False
    with _lock:
        _load()
        cur = _state["factors"].get(_key(cw, ch), 1.0)
        if abs(sc - 1.0) <= DEAD_BAND:                       # à la bonne taille : la correction actuelle est bonne
            _state["votes"] = []
            res = {"name": name, "scale": sc, "score": score, "factor": cur, "changed": False}
            _state["last"] = res
            return res
        new = cur / sc
        if not (float(lo) <= new <= float(hi)):              # correction absurde : on ne s'y fie pas
            return None
        agreed = score >= STRONG_SCORE
        if not agreed:
            for t, v in _state["votes"]:
                if abs(v - new) <= VOTE_TOL and now - t >= VOTE_GAP_S:
                    agreed = True
                    break
        if agreed:
            _state["factors"][_key(cw, ch)] = round(new, 4)
            _state["votes"] = []
            _save()
            cur, changed = new, True
        else:
            _state["votes"] = [(t, v) for t, v in _state["votes"] if now - t < 120][-4:] + [(now, new)]
        res = {"name": name, "scale": sc, "score": score, "factor": cur, "changed": changed}
        _state["last"] = res
        return res


def apply_measure(cw: int, ch: int, scale: float) -> float:
    """Applique directement une mesure d'échelle (ex. celle de --scale-check) : retourne la nouvelle correction."""
    with _lock:
        _load()
        cur = _state["factors"].get(_key(cw, ch), 1.0)
        if abs(scale - 1.0) <= DEAD_BAND:
            return cur
        lo, hi = _cfg("AUTO_SCALE_RANGE", (0.80, 1.25))
        new = cur / scale
        if float(lo) <= new <= float(hi):
            _state["factors"][_key(cw, ch)] = round(new, 4)
            _state["votes"] = []
            _save()
            return new
        return cur


# ---------------------------------------------------------------- appel depuis la capture (arrière-plan, jamais bloquant)
def feed(gray_provider, cw: int, ch: int) -> None:
    """À appeler à chaque capture : ne fait presque rien (un test d'horloge) sauf quand une mesure est due ; elle tourne alors dans un thread
    à part, donc ne retarde jamais une touche. gray_provider() retourne l'image grise ramenée à la taille de référence (appelé seulement si une
    mesure est due)."""
    if not enabled():
        return
    now = time.time()
    if _state["busy"] or now < _state["last_probe"] + _state["next_in"]:
        return
    _state["busy"] = True
    _state["last_probe"] = now

    def work():
        try:
            gray = gray_provider()                           # (la mise à l'échelle de la capture se fait ici aussi : hors du fil principal)
            res = update(gray, cw, ch)
            # rien de reconnu : on réessaie bientôt (le Centre n'est pas à l'écran) ; confirmé à 1.00 : on se repose longtemps
            if res is None:
                _state["next_in"] = float(_cfg("AUTO_SCALE_RETRY_S", 6.0))
            elif res["changed"] or abs(res["scale"] - 1.0) > DEAD_BAND:
                _state["next_in"] = 2.0                      # on vérifie vite que la nouvelle correction tient / on confirme la mesure
            else:
                _state["next_in"] = float(_cfg("AUTO_SCALE_EVERY_S", 45.0))
        except Exception:
            _state["next_in"] = 30.0
        finally:
            _state["busy"] = False

    threading.Thread(target=work, name="autoscale", daemon=True).start()
