"""Reconnaissance d'image : texte "Oh !", monsieur de la pension, positions cibles."""
import json
import os
import threading
import time

import cv2
import numpy as np
import pyautogui

from .config import *      # noqa: F401,F403
from .logger import log
from .ui import print      # noqa: A004 - print affiche aussi dans la surcouche
from . import framing, layout
from .winio import check_stop, current_geometry, frame_size, grab_window, game_window, screenshot_game

_STATE_EDGES_CACHE = {}
ROI_MARGIN_PX = 250

# ---------------------------------------------------------------- templates (cache + zone apprise)
_TPL_CACHE = {}              # nom -> (mtime, image grise)
_tpl_lock = threading.Lock()
_LEARNED_FILE = os.path.join(SCRIPT_DIR, "learned.json")
_learned = None              # {template: {"roi": [x0, y0, x1, y1], "win": [w, h]}}
_see_calls = {}


def load_template(name: str):
    """Charge un template (une seule lecture disque tant que le fichier ne change pas)."""
    path = os.path.join(TEMPLATES_DIR, name)
    if not os.path.exists(path):
        raise SystemExit(f"Image introuvable : {path}\n"
                         f"Crée le dossier 'templates' à côté du script et ajoute {name}.")
    mtime = os.path.getmtime(path)
    with _tpl_lock:
        hit = _TPL_CACHE.get(name)
        if hit is None or hit[0] != mtime:
            img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
            if img is None:
                raise SystemExit(f"Image illisible : {path}")
            hit = _TPL_CACHE[name] = (mtime, img)
        return hit[1]


def _learned_data() -> dict:
    global _learned
    if _learned is None:
        try:
            with open(_LEARNED_FILE, encoding="utf-8") as f:
                _learned = json.load(f)
        except (OSError, ValueError):
            _learned = {}
    return _learned


def _remember_roi(name: str, box, win_size) -> None:
    data = _learned_data()
    data[name] = {"roi": [int(v) for v in box], "win": [int(win_size[0]), int(win_size[1])]}
    try:
        with open(_LEARNED_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
    except OSError:
        pass


def _roi_for(name: str, win_size):
    """Zone où chercher : celle apprise lors d'une détection précédente (si la fenêtre n'a pas changé de taille)."""
    entry = _learned_data().get(name)
    if entry and entry.get("win") == [int(win_size[0]), int(win_size[1])]:
        return entry["roi"]
    return None


def best_match(name: str, shot_gray: np.ndarray = None, roi=None):
    """(score, (x, y) coin haut-gauche) du meilleur emplacement du template dans la capture."""
    tpl = load_template(name)
    if shot_gray is None:
        shot_gray = np.array(grab_window().convert("L"))
    ox, oy = 0, 0
    if roi is not None:
        x0, y0, x1, y1 = [max(0, int(v)) for v in roi]
        shot_gray = shot_gray[y0:y1, x0:x1]
        ox, oy = x0, y0
    if shot_gray.shape[0] < tpl.shape[0] or shot_gray.shape[1] < tpl.shape[1]:
        return -1.0, (0, 0)
    res = np.nan_to_num(cv2.matchTemplate(shot_gray, tpl, cv2.TM_CCOEFF_NORMED))
    _, score, _, loc = cv2.minMaxLoc(res)
    return float(score), (loc[0] + ox, loc[1] + oy)


def see(template: str, conf: float = None) -> bool:
    """True si le template est visible dans la fenêtre du jeu.
    Après une première détection, la recherche se limite à la zone apprise (plus rapide, moins de faux positifs) ;
    une recherche sur toute la fenêtre est refaite régulièrement par sécurité."""
    conf = conf or TEMPLATE_CONF.get(template, CONFIDENCE)
    img = grab_window()
    shot = np.array(img.convert("L"))
    tpl = load_template(template)
    n = _see_calls[template] = _see_calls.get(template, 0) + 1
    roi = None if n % SEE_FULL_SCAN_EVERY == 0 else _roi_for(template, img.size)
    score, (x, y) = best_match(template, shot, roi)
    if score < conf and roi is not None:
        return False
    if score >= conf:
        if roi is None:         # détection sur toute la fenêtre : on (re)apprend la zone
            h, w = tpl.shape
            box = (x - SEE_ROI_PAD, y - SEE_ROI_PAD, x + w + SEE_ROI_PAD, y + h + SEE_ROI_PAD)
            known = _learned_data().get(template, {}).get("roi")
            if known != [int(v) for v in box]:
                _remember_roi(template, box, img.size)
        return True
    return False


# ---------------------------------------------------------------- santé de la capture / calibrage
def capture_health():
    """(ok, message) : la capture de la fenêtre est-elle exploitable (ni noire ni vide) ?"""
    for attempt in range(3):
        img = grab_window()
        arr = np.array(img.convert("L"))
        if float(arr.mean()) > 4 and float(arr.std()) > 2:
            return True, f"capture OK ({img.size[0]}x{img.size[1]})"
        time.sleep(0.5)
    return False, ("la capture de la fenêtre est noire/vide (jeu réduit, écran de chargement, ou jeu non lisible en "
                   "arrière-plan). Remets la fenêtre du jeu à l'écran, ou mets BACKGROUND_MODE = false.")


_META_FILE = os.path.join(SCRIPT_DIR, "calibration_meta.json")


def save_window_meta() -> None:
    try:
        with open(_META_FILE, "w", encoding="utf-8") as f:
            json.dump({"window": list(frame_size()), "reference": list(framing.REF_WINDOW)}, f)
    except OSError:
        pass


def check_window_size() -> None:
    """Affiche comment la fenêtre du jeu est ramenée au repère de référence, et prévient si sa taille ou son format posent problème.
    (Plus d'avertissement « refais tes calibrations » : les calibrations sont dans le repère de référence, valables à toutes les tailles.)"""
    g = current_geometry()
    print("Fenêtre du jeu : " + framing.describe(g))
    for msg in framing.warnings(g, FRAME_MIN_HEIGHT, FRAME_ASPECT_WARN):
        print("ATTENTION : " + msg)
    msg = narrow_window_warning(g.rw, g.rh if hasattr(g, "rh") else framing.REF_CLIENT[1])
    if msg:
        print("ATTENTION : " + msg)


def min_width_needed(margin: float = 60.0) -> float:
    """Largeur d'image (px de référence) qu'il faut pour que le monsieur de la pension reste VISIBLE à ses positions calibrées (centrées sur le personnage :
    l'écran est symétrique autour de lui). Une fenêtre plus étroite coupe le monsieur : le bot ne peut plus le retrouver."""
    cx = framing.REF_CLIENT[0] / 2.0
    xs = [abs(float(v["x"]) - cx) for k, v in load_targets_raw().items() if k in ("egg", "ride", "ride_aside") and isinstance(v, dict) and "x" in v]
    return 2.0 * (max(xs) + margin) if xs else 0.0


def narrow_window_warning(width: float, height: float = None):
    """Message si la fenêtre est trop ÉTROITE pour voir le monsieur (None si tout va bien). Les fenêtres larges ne posent aucun problème."""
    need = min_width_needed()
    if need and width < need:
        ratio = need / float(framing.REF_CLIENT[1])
        return (f"la fenêtre est trop étroite : le monsieur de la pension sort de l'image. Il faut un format d'au moins {ratio:.2f}:1 "
                f"(environ {ratio * 9:.0f}:9, ex. 4:3 = 1.33 convient) ; élargis la fenêtre du jeu.")
    return None


def _is_sprite_template(path: str, max_side: int = 400) -> bool:
    """Un gabarit de monsieur est un petit sprite (~75 x 105 px). Une image bien plus grande (capture d'écran entière rangée par erreur dans
    templates/ sous un nom daycare_man*.png) donnerait des correspondances absurdes et fait planter matchTemplate dès que la fenêtre est plus petite."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            return max(im.size) <= max_side
    except Exception:
        return False


def locate_man(with_score: bool = False):
    """Centre (x, y) du monsieur dans la fenêtre du jeu."""
    folder = TEMPLATES_DIR
    files = sorted(f for f in os.listdir(folder)
                   if f.startswith("daycare_man") and f.lower().endswith(".png")) \
        if os.path.isdir(folder) else []
    files = [f for f in files if _is_sprite_template(os.path.join(folder, f))]
    if not files:
        raise SystemExit(f"Aucune image 'daycare_man*.png' dans {folder}")

    def edges(gray):
        g = gray.astype(np.float32)
        return cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3),
                             cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))

    shot = edges(np.array(screenshot_game().convert("L")))
    score, pos = -1.0, (0, 0)
    for name in files:
        base = cv2.imread(os.path.join(folder, name), cv2.IMREAD_GRAYSCALE)
        for template in (edges(base), edges(cv2.flip(base, 1))):
            if shot.shape[0] < template.shape[0] or shot.shape[1] < template.shape[1]:
                continue
            result = cv2.matchTemplate(shot, template, cv2.TM_CCOEFF_NORMED)
            _, s, _, loc = cv2.minMaxLoc(result)
            if s > score:
                score = s
                pos = (loc[0] + template.shape[1] / 2, loc[1] + template.shape[0] / 2)
    if with_score:
        return pos, score
    return pos if score >= MAN_CONF else None


def locate_man_aside(with_score: bool = False, box=None):
    """Centre (x, y) du monsieur « de côté » (avec un oeuf), avec la MÊME détection que la surveillance en roulant : templates « de côté »
    uniquement (pas de miroirs, donc pas de fausses détections à l'autre bout de l'écran), image réduite à EGG_RIDE_SCALE.
    Même convention que locate_man() (centre du motif) et même échelle de score que EGG_RIDE_STATE_MIN.
    box = (x0, y0, x1, y1) : bornes (px de référence) du CENTRE du monsieur. Sans elle, le meilleur score sur TOUT l'écran gagne, et le toit / l'enseigne
    de la pension (visible dès qu'on est arrêté au-dessus du monsieur) peut battre le vrai monsieur en pleine marche ; avec elle, on ne cherche que là où il peut être."""
    scale = EGG_RIDE_SCALE
    gray = np.array(screenshot_game().convert("L"))
    if scale != 1.0:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        tpls = _state_edges_scaled(scale)["aside"]
    else:
        tpls = _state_edges()["aside"]
    shot = _edges(gray)
    score, pos = -1.0, (0, 0)
    for tpl in tpls:
        if shot.shape[0] < tpl.shape[0] or shot.shape[1] < tpl.shape[1]:
            continue
        result = np.nan_to_num(cv2.matchTemplate(shot, tpl, cv2.TM_CCOEFF_NORMED))
        ox = oy = 0
        if box is not None:
            th_, tw_ = tpl.shape
            lx0, lx1 = max(0, int(box[0] * scale - tw_ / 2)), min(result.shape[1], int(box[2] * scale - tw_ / 2) + 1)
            ly0, ly1 = max(0, int(box[1] * scale - th_ / 2)), min(result.shape[0], int(box[3] * scale - th_ / 2) + 1)
            if lx1 <= lx0 or ly1 <= ly0:
                continue
            result, ox, oy = result[ly0:ly1, lx0:lx1], lx0, ly0
        _, sc, _, loc = cv2.minMaxLoc(result)
        if sc > score:
            score = float(sc)
            pos = ((loc[0] + ox + tpl.shape[1] / 2) / scale, (loc[1] + oy + tpl.shape[0] / 2) / scale)
    if with_score:
        return pos, score
    return pos if score >= EGG_RIDE_STATE_MIN else None


def center_shift() -> float:
    """Décalage horizontal (px de référence) entre le CENTRE de l'image actuelle et celui du repère de référence.
    Le personnage est toujours au centre de l'écran : quand le format de la fenêtre change (plus large / plus étroite que 16:9), tout ce qui est
    mesuré « à partir du personnage » (le monsieur, le toit du Centre...) se décale de la moitié de la différence de largeur. 0 au format de référence."""
    try:
        g = current_geometry()
    except SystemExit:                       # fenêtre du jeu absente : pas de correction
        return 0.0
    return (g.rw - framing.REF_CLIENT[0]) / 2.0


# entrées de targets.json déjà mesurées PAR RAPPORT AU CENTRE de l'écran (donc indépendantes du format de la fenêtre) : jamais décalées
CENTER_RELATIVE = ()


def load_targets_raw() -> dict:
    """targets.json tel qu'écrit, dans le repère de référence (sans correction de format)."""
    if os.path.exists(TARGETS_FILE):
        with open(TARGETS_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def load_targets() -> dict:
    """Positions calibrées, exprimées dans le repère de l'image ACTUELLE (corrigées du décalage de centre si le format de la fenêtre diffère)."""
    data = load_targets_raw()
    dx = center_shift()
    if abs(dx) < 0.5:
        return data
    return {k: ({**v, "x": v["x"] + dx} if isinstance(v, dict) and "x" in v and k not in CENTER_RELATIVE else v) for k, v in data.items()}


def save_target(name: str, entry: dict) -> None:
    """Enregistre une position mesurée sur l'image actuelle ; elle est stockée dans le repère de référence (valable à toutes les tailles)."""
    data = load_targets_raw()
    entry = dict(entry)
    if "x" in entry and name not in CENTER_RELATIVE:
        entry["x"] = float(entry["x"]) - center_shift()
    data[name] = entry
    with open(TARGETS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)


def calibrate(name: str, face: str = None) -> None:
    """Mémorise une position cible à l'écran."""
    what = "le monsieur"
    print(f"Calibration '{name}' : place-toi EXACTEMENT au bon endroit.")
    print(f"Capture dans 5 secondes, ne bouge plus et laisse {what} visible...")
    time.sleep(5)
    extra = {}
    pos, score = locate_man(with_score=True)
    conf = MAN_CONF
    debug = os.path.join(SCRIPT_DIR, "calibration_debug.png")
    try:
        screenshot_game().save(debug)
        print(f"Capture de contrôle : {debug}")
    except Exception as e:
        print("Capture de contrôle impossible :", e)
    print(f"Meilleure correspondance : {score:.2f} (il faut au moins {conf:.2f}) "
          f"en x={pos[0]:.0f}, y={pos[1]:.0f}" + (f", taille {extra['scale']:.3f}" if extra else ""))
    if score < conf:
        raise SystemExit(f"{what.capitalize()} non reconnu : il n'est pas entièrement visible à l'écran.")
    save_target(name, {"x": pos[0], "y": pos[1], "face": face, **extra})
    save_window_meta()
    print(f"OK : '{name}' enregistré (x={pos[0]:.0f}, y={pos[1]:.0f}, direction={face}).")


def _edges(gray):
    g = gray.astype(np.float32)
    return cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3),
                         cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))


def _state_templates() -> dict:
    folder = TEMPLATES_DIR
    out = {"normal": [], "aside": []}
    if os.path.isdir(folder):
        for f in sorted(os.listdir(folder)):
            low = f.lower()
            if low.endswith(".png") and _is_sprite_template(os.path.join(folder, f)):
                if low.startswith("daycare_man_aside"):
                    out["aside"].append(f)
                elif low.startswith("daycare_man_normal"):
                    out["normal"].append(f)
    return out


def aside_enabled() -> bool:
    t = _state_templates()
    return bool(t["normal"] and t["aside"])


def _state_edges() -> dict:
    folder = TEMPLATES_DIR
    t = _state_templates()
    key = (tuple(t["normal"]), tuple(t["aside"]))
    if key not in _STATE_EDGES_CACHE:
        out = {"normal": [], "aside": []}
        for state in ("normal", "aside"):
            for name in t[state]:
                base = cv2.imread(os.path.join(folder, name), cv2.IMREAD_GRAYSCALE)
                if base is not None:
                    out[state].append(_edges(base))
        _STATE_EDGES_CACHE.clear()
        _STATE_EDGES_CACHE[key] = out
    return _STATE_EDGES_CACHE[key]


_STATE_EDGES_SCALED = {}
LAST_LOC = {}      # état -> (x, y) du meilleur emplacement du monsieur dans la dernière zone analysée (par man_scores_gray)


def _state_edges_scaled(scale: float) -> dict:
    """Comme _state_edges() mais sur des templates réduits (comparaison plus rapide)."""
    folder = TEMPLATES_DIR
    t = _state_templates()
    key = (scale, tuple(t["normal"]), tuple(t["aside"]))
    if key not in _STATE_EDGES_SCALED:
        out = {"normal": [], "aside": []}
        for state in ("normal", "aside"):
            for name in t[state]:
                base = cv2.imread(os.path.join(folder, name), cv2.IMREAD_GRAYSCALE)
                if base is not None:
                    out[state].append(_edges(cv2.resize(base, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)))
        _STATE_EDGES_SCALED.clear()
        _STATE_EDGES_SCALED[key] = out
    return _STATE_EDGES_SCALED[key]


def man_scores_gray(gray, aside_min=None, scale: float = 1.0):
    """Scores (normal, de côté) du monsieur dans une image grise DÉJÀ capturée (zone recadrée). scale < 1 : on réduit l'image
    et les templates (beaucoup plus rapide). Si aside_min est donné et que « de côté » est en dessous, « normal » n'est pas calculé."""
    if scale != 1.0:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        edges = _state_edges_scaled(scale)
    else:
        edges = _state_edges()
    shot = _edges(gray)
    out = {}
    for state in ("aside", "normal"):
        best = -1.0
        for tpl in edges[state]:
            if shot.shape[0] < tpl.shape[0] or shot.shape[1] < tpl.shape[1]:
                continue
            result = np.nan_to_num(cv2.matchTemplate(shot, tpl, cv2.TM_CCOEFF_NORMED))
            _, sc, _, loc = cv2.minMaxLoc(result)
            if sc > best:
                best = float(sc)
                LAST_LOC[state] = ((loc[0] + tpl.shape[1] / 2) / scale, (loc[1] + tpl.shape[0] / 2) / scale)
        out[state] = best
        if state == "aside" and aside_min is not None and best < aside_min:
            return -1.0, best
    return out["normal"], out["aside"]


def see_shot(template: str, img, conf: float = None, gray=None) -> bool:
    """Comme see() en mode arrière-plan, mais sur une capture DÉJÀ prise (image PIL de la fenêtre entière)."""
    conf = conf or TEMPLATE_CONF.get(template, CONFIDENCE)
    shot = gray if gray is not None else np.array(img.convert("L"))
    tpl = load_template(template)
    n = _see_calls[template] = _see_calls.get(template, 0) + 1
    roi = None if n % SEE_FULL_SCAN_EVERY == 0 else _roi_for(template, img.size)
    score, (x, y) = best_match(template, shot, roi)
    if score < conf and roi is not None:
        return False
    if score >= conf:
        if roi is None:
            h, w = tpl.shape
            box = (x - SEE_ROI_PAD, y - SEE_ROI_PAD, x + w + SEE_ROI_PAD, y + h + SEE_ROI_PAD)
            known = _learned_data().get(template, {}).get("roi")
            if known != [int(v) for v in box]:
                _remember_roi(template, box, img.size)
        return True
    return False


def _man_roi(full_height: bool = False, margin: int = None):
    mg = ROI_MARGIN_PX if margin is None else margin
    targets = load_targets()
    pts = [(targets[n]["x"], targets[n]["y"]) for n in ("ride", "ride_aside") if n in targets]
    edges = _state_edges()
    tpls = edges["normal"] + edges["aside"]
    if not pts or not tpls:
        return None
    th = max(t.shape[0] for t in tpls)
    tw = max(t.shape[1] for t in tpls)
    fw, fh = frame_size()                       # taille de l'image du bot (repère de référence), pas celle de la fenêtre réelle
    x0 = int(max(0, min(p[0] for p in pts) - tw / 2 - mg))
    y0 = int(max(0, min(p[1] for p in pts) - th / 2 - mg))
    x1 = int(min(fw, max(p[0] for p in pts) + tw / 2 + mg))
    y1 = int(min(fh, max(p[1] for p in pts) + th / 2 + mg))
    if full_height:
        y0, y1 = 0, int(fh)
    if x1 - x0 <= tw or y1 - y0 <= th:
        return None
    return x0, y0, x1 - x0, y1 - y0


def man_state_scores(roi=None, aside_min=None):
    """Scores (normal, de côté) du monsieur. Si aside_min est donné et que le score « de côté » est en dessous, on ne calcule
    PAS le score « normal » (il ne pourrait de toute façon pas déclencher) : deux fois plus de captures par seconde en roulant."""
    edges = _state_edges()
    img = grab_window(roi) if roi else screenshot_game()
    shot = _edges(np.array(img.convert("L")))
    out = {}
    for state in ("aside", "normal"):
        best = -1.0
        for tpl in edges[state]:
            if shot.shape[0] < tpl.shape[0] or shot.shape[1] < tpl.shape[1]:
                continue
            result = cv2.matchTemplate(shot, tpl, cv2.TM_CCOEFF_NORMED)
            best = max(best, float(np.nan_to_num(result).max()))
        out[state] = best
        if state == "aside" and aside_min is not None and best < aside_min:
            return -1.0, best
    return out["normal"], out["aside"]


def man_quick_error():
    targets = load_targets()
    refs = [(targets[n]["x"], targets[n]["y"]) for n in ("ride", "ride_aside") if n in targets]
    roi = _man_roi(full_height=True)
    if not refs or roi is None:
        return None
    edges = _state_edges()
    img = grab_window(roi)
    shot = _edges(np.array(img.convert("L")))

    def best_match(tpl):
        if shot.shape[0] < tpl.shape[0] or shot.shape[1] < tpl.shape[1]:
            return -1.0, (0, 0)
        res = np.nan_to_num(cv2.matchTemplate(shot, tpl, cv2.TM_CCOEFF_NORMED))
        _, s, _, loc = cv2.minMaxLoc(res)
        return float(s), loc

    full_s, full_pos = -1.0, None
    part_s, part_pos = -1.0, None
    for tpl in edges["normal"] + edges["aside"]:
        h, w = tpl.shape
        s, loc = best_match(tpl)
        if s > full_s:
            full_s, full_pos = s, (roi[0] + loc[0] + w / 2, roi[1] + loc[1] + h / 2)
        for piece, offset in ((tpl[:h // 2], 0), (tpl[h // 2:], h // 2)):
            s, loc = best_match(piece)
            if s > part_s:
                part_s, part_pos = s, (roi[0] + loc[0] + w / 2, roi[1] + loc[1] - offset + h / 2)
    if full_pos is None:
        return None
    if full_s >= MAN_CONF or part_s < MAN_PARTIAL_MIN or part_s <= full_s:
        score, pos = full_s, full_pos
    else:
        score, pos = part_s, part_pos
    ref = min(refs, key=lambda r: max(abs(pos[0] - r[0]), abs(pos[1] - r[1])))
    err = max(abs(pos[0] - ref[0]), abs(pos[1] - ref[1]))
    hint = None
    if score >= (MAN_CONF if pos is full_pos else MAN_PARTIAL_MIN):
        if pos[1] > ref[1] + 40:
            hint = "down"
        elif pos[1] < ref[1] - 40:
            hint = "up"
    return score, err, hint


def egg_waiting() -> bool:
    if not aside_enabled():
        return False
    roi = _man_roi()
    votes, n = 0, 0
    normal_since = None
    best_n, best_a = -1.0, -1.0
    t0 = time.time()
    end = t0 + EGG_CHECK_WINDOW
    while time.time() < end:
        check_stop()
        s_normal, s_aside = man_state_scores(roi)
        n += 1
        best_n, best_a = max(best_n, s_normal), max(best_a, s_aside)
        if s_aside >= EGG_STATE_MIN and s_aside > s_normal + EGG_STATE_MARGIN:
            votes += 1
            normal_since = None
            if votes >= EGG_VOTES_NEEDED:
                break
        elif s_normal >= EGG_STATE_MIN and s_normal > s_aside + EGG_STATE_MARGIN:
            if normal_since is None:
                normal_since = time.time()
            elif time.time() - normal_since >= EGG_NORMAL_CONFIRM_SECONDS:
                break
        else:
            normal_since = None
        time.sleep(EGG_SAMPLE_DELAY)
    waiting = votes >= EGG_VOTES_NEEDED
    dt = max(time.time() - t0, 0.001)
    print(f"  [oeuf ?] {n} captures en {dt:.1f}s ({n / dt:.0f}/s) ; "
          f"meilleur score normal={best_n:.2f} / de côté={best_a:.2f} "
          f"-> {'DE CÔTÉ : oeuf à prendre' if waiting else 'à sa place normale'}")
    return waiting



# ---------------------------------------------------------------- dialogue du monsieur : combien d'oeufs donne-t-il ?
# Trois dialogues possibles : 1 oeuf (texte anglais « We were raising your Pokémon... », sans chiffre), 2 oeufs
# (« ... J'ai 2 Oeufs pour toi ») et 3 oeufs (« ... J'ai 3 Oeufs pour toi »). Le HUD de l'équipe ne se met à jour qu'APRÈS la prise,
# donc on lit le dialogue. Gabarits (binaires, largeur de référence 1456 px) : templates/egg_dialog_{one,jai,digit_2,digit_3}.png
_DLG_REF_W = 1456
_DLG_REF_ASPECT = framing.REF_WINDOW[0] / framing.REF_WINDOW[1]


def _dlg_base(height: int) -> float:
    """Échelle de base du texte du dialogue : proportionnelle à la HAUTEUR de l'image (pas à sa largeur, qui change avec le format de la fenêtre).
    Au repère de référence (2372 x 1350) c'est exactement l'ancienne valeur 1456 / largeur."""
    return _DLG_REF_W / (height * _DLG_REF_ASPECT)
_DLG_FILES = {"one": "egg_dialog_one.png", "jai": "egg_dialog_jai.png",
              "d2": "egg_dialog_digit_2.png", "d3": "egg_dialog_digit_3.png",
              "first": "egg_dialog_first_one.png",
              "pc": "egg_dialog_pc.png",
              "arrow": "egg_dialog_arrow.png",
              "received": "egg_dialog_received.png"}      # « ... received the Egg from the Day-Care Man. » (2e ligne, sans le nom du joueur) : message SANS flèche ▼ qui demande une pause plus longue      # flèche ▼ en bas à droite de la boîte : le texte a fini de s'écrire, E fait passer à la page suivante              # « L'Oeuf a été envoyé au PC. » : équipe pleine, message à valider      # « Ah, it's you! » : 1re page quand il n'y a QU'UN oeuf (pas de chiffre)
_DLG_OPTIONAL = ("first", "pc", "arrow", "received")
_DLG_F = {"f": None}                    # échelle qui a marché la dernière fois (on la réessaie en premier : lecture plus rapide)
_DLG_TPL = {}
_DLG_JAI_TO_DIGIT = (449 - 352, 4)     # décalage (x, y) du chiffre par rapport au coin haut-gauche du gabarit « J'ai »



# ---- zones du dialogue : la boîte est collée en bas, son texte à GAUCHE et sa flèche ▼ à DROITE, quelle que soit la largeur de la fenêtre (layout.py)
def _dlg_text_area(g):
    """Bas de l'écran, depuis le bord gauche : là où s'écrit le texte de la boîte de dialogue."""
    h, w = g.shape[:2]
    return g[int(h * 0.65):, :max(1, min(w, int(0.80 * layout.ref_width(h))))]


def _dlg_arrow_area(g):
    """Coin bas-droit de la boîte (flèche ▼), depuis le bord droit."""
    h, w = g.shape[:2]
    return g[int(h * 0.80):, max(0, w - int(0.18 * layout.ref_width(h))):]


def _dlg_dark_area(g):
    """Milieu de la boîte (grand rectangle sombre) : bande centrée, de largeur fixe (relative à la hauteur)."""
    h, w = g.shape[:2]
    x0, _y0, x1, _y1 = layout.box(g.shape, (0.15, 0.0, 0.85, 1.0), "center")
    return g[int(h * 0.84):int(h * 0.94), x0:x1]


def egg_dialog_enabled() -> bool:
    return _dlg_templates() is not None


def _dlg_templates():
    if "t" in _DLG_TPL:
        return _DLG_TPL["t"]
    folder = TEMPLATES_DIR
    out = {}
    missing = []
    for k, f in _DLG_FILES.items():
        img = cv2.imread(os.path.join(folder, f), cv2.IMREAD_GRAYSCALE)
        if img is None:
            missing.append(f)
            if k in _DLG_OPTIONAL:
                continue
            out = None
        elif out is not None:
            out[k] = img
    _DLG_TPL["t"] = out
    _DLG_TPL["where"] = f"dossier {folder} ; fichier(s) introuvable(s) : {', '.join(missing)}" if missing else ""
    return out


def egg_dialog_where() -> str:
    """Où le bot cherche les gabarits du dialogue et lesquels manquent (pour le message d'erreur)."""
    _dlg_templates()
    return _DLG_TPL.get("where", "")


_DLG_LAST = {}
_DLG_SCALES = (1.0, 0.98, 1.02, 0.96, 1.04, 0.94, 1.06, 0.9, 1.1, 0.8, 1.2, 0.7, 1.35, 0.6, 1.5)   # pas fins près de 1.0 : le texte binaire ne tolère pas 2 % d'écart (scale-check donne ~0.98 sur la nouvelle fenêtre)


def egg_dialog_once():
    """Lit le dialogue à l'écran : 1, 2 ou 3 (nombre d'oeufs donnés), ou None si aucun dialogue reconnu (encore en train de s'écrire...).
    Tolérant : essaie plusieurs échelles (la taille du texte dépend de la fenêtre) et garde les scores dans _DLG_LAST pour le diagnostic."""
    t = _dlg_templates()
    if t is None:
        return None
    g = np.asarray(grab_window().convert("L"))
    low = _dlg_text_area(g)            # bas de l'écran : la boîte de dialogue
    base = _dlg_base(g.shape[0])
    mn = float(globals().get("EGG_DIALOG_MIN", 0.80))
    th = int(globals().get("EGG_DIALOG_THRESH", 150))
    best = {"one": (-1.0, 1.0), "jai": (-1.0, 1.0)}
    jai_hit = None
    one_keys = [k for k in ("first", "one") if k in t]            # les deux pages possibles du dialogue « 1 oeuf »
    cached = _DLG_F["f"]
    # Le texte binaire est TRÈS sensible à l'échelle (0.97 à x0.99 mais 0.72 à x1.00) : on cherche d'abord large (ou autour de la dernière échelle
    # qui a marché), puis, si rien n'est reconnu, on affine par pas de 0.005 autour des meilleures échelles trouvées.
    coarse = tuple(round(cached + d, 3) for d in (0, -0.005, 0.005, -0.01, 0.01, -0.015, 0.015, -0.02, 0.02)) if cached else _DLG_SCALES
    state = {"hit": None}

    def scan(scales):
        nonlocal jai_hit
        for f in scales:
            a = cv2.resize(low, None, fx=base * f, fy=base * f, interpolation=cv2.INTER_AREA)
            reg = (a > th).astype(np.uint8) * 255
            if reg.shape[0] < t["one"].shape[0] or reg.shape[1] < t["one"].shape[1]:
                continue
            s_one = max(float(cv2.minMaxLoc(cv2.matchTemplate(reg, t[k], cv2.TM_CCOEFF_NORMED))[1]) for k in one_keys)
            _, s_jai, _, loc = cv2.minMaxLoc(cv2.matchTemplate(reg, t["jai"], cv2.TM_CCOEFF_NORMED))
            s_jai = float(s_jai)
            if s_one > best["one"][0]:
                best["one"] = (s_one, f)
            if s_jai > best["jai"][0]:
                best["jai"] = (s_jai, f)
                jai_hit = (reg, loc)
            if s_one >= mn:
                _DLG_LAST.update(one=s_one, jai=best["jai"][0], f=f)
                _DLG_F["f"] = f
                state["hit"] = 1
                return
            if s_jai >= mn:
                _DLG_F["f"] = f
                state["hit"] = 2
                return

    def peak(kind):
        """Reconnu de justesse (le texte binaire a un pic d'échelle très étroit) : on cherche le meilleur pas fin autour, et on le mémorise."""
        nonlocal jai_hit
        f0 = best[kind][1]
        for d in (-0.01, -0.005, 0.005, 0.01):
            f = round(f0 + d, 3)
            a = cv2.resize(low, None, fx=base * f, fy=base * f, interpolation=cv2.INTER_AREA)
            reg = (a > th).astype(np.uint8) * 255
            if reg.shape[0] < t["one"].shape[0] or reg.shape[1] < t["one"].shape[1]:
                continue
            if kind == "one":
                sc = max(float(cv2.minMaxLoc(cv2.matchTemplate(reg, t[k], cv2.TM_CCOEFF_NORMED))[1]) for k in one_keys)
            else:
                _, sc, _, loc = cv2.minMaxLoc(cv2.matchTemplate(reg, t["jai"], cv2.TM_CCOEFF_NORMED))
                sc = float(sc)
            if sc > best[kind][0]:
                best[kind] = (sc, f)
                if kind == "jai":
                    jai_hit = (reg, loc)
        _DLG_F["f"] = best[kind][1]

    scan(coarse)
    if state["hit"] is None:
        fine = []
        for key in ("one", "jai"):
            c = best[key][1]
            fine += [round(c + d, 3) for d in (-0.02, -0.015, -0.01, -0.005, 0.005, 0.01, 0.015, 0.02)]
        scan([f for f in dict.fromkeys(fine) if f not in coarse])
    if state["hit"] is None and cached:        # l'échelle mémorisée ne marche plus (fenêtre redimensionnée...) : on repart de la recherche large
        _DLG_F["f"] = None
        return egg_dialog_once()
    if state["hit"] == 1:
        peak("one")
        _DLG_LAST.update(one=best["one"][0], f=best["one"][1])
        return 1
    if state["hit"] == 2:
        peak("jai")
    _DLG_LAST.update(one=best["one"][0], jai=best["jai"][0], f=best["jai"][1], s2=None, s3=None)
    if jai_hit is None or best["jai"][0] < mn:
        return None
    reg, loc = jai_hit
    x0, y0 = max(0, loc[0] + _DLG_JAI_TO_DIGIT[0] - 12), max(0, loc[1] + _DLG_JAI_TO_DIGIT[1] - 12)
    sub = reg[y0:y0 + t["d2"].shape[0] + 24, x0:x0 + t["d2"].shape[1] + 24]
    if sub.shape[0] < t["d2"].shape[0] or sub.shape[1] < t["d2"].shape[1]:
        return None
    s2 = float(cv2.matchTemplate(sub, t["d2"], cv2.TM_CCOEFF_NORMED).max())
    s3 = float(cv2.matchTemplate(sub, t["d3"], cv2.TM_CCOEFF_NORMED).max())
    _DLG_LAST.update(s2=s2, s3=s3)
    if max(s2, s3) >= mn and abs(s2 - s3) >= 0.10:
        n = 2 if s2 > s3 else 3
        _DLG_LAST["sure"] = max(s2, s3) >= 0.92 and best["jai"][0] >= 0.92 and abs(s2 - s3) >= 0.25
        return n
    return None


def pc_message_visible() -> bool:
    """True si le message « L'Oeuf a été envoyé au PC. » (texte complet) est affiché."""
    t = _dlg_templates()
    if not t or "pc" not in t:
        return False
    g = np.asarray(grab_window().convert("L"))
    low = _dlg_text_area(g)
    base = _dlg_base(g.shape[0])
    mn = float(globals().get("EGG_DIALOG_MIN", 0.80))
    th = int(globals().get("EGG_DIALOG_THRESH", 150))
    for f in ((_DLG_F["f"],) if _DLG_F["f"] else _DLG_SCALES[:9]):
        a = cv2.resize(low, None, fx=base * f, fy=base * f, interpolation=cv2.INTER_AREA)
        reg = (a > th).astype(np.uint8) * 255
        if reg.shape[0] < t["pc"].shape[0] or reg.shape[1] < t["pc"].shape[1]:
            continue
        if float(cv2.matchTemplate(reg, t["pc"], cv2.TM_CCOEFF_NORMED).max()) >= mn:
            return True
    return False


def received_message_visible() -> bool:
    """True si le message « ... received the Egg from the Day-Care Man. » (l'oeuf vient d'être reçu) est affiché. Ce message n'a pas de flèche ▼ et
    le jeu joue un jingle derrière : il faut lui laisser plus de temps avant l'appui suivant sur E."""
    t = _dlg_templates()
    if not t or "received" not in t:
        return False
    g = np.asarray(grab_window().convert("L"))
    low = _dlg_text_area(g)
    base = _dlg_base(g.shape[0])
    mn = float(globals().get("EGG_DIALOG_MIN", 0.80))
    th = int(globals().get("EGG_DIALOG_THRESH", 150))
    for f in ((_DLG_F["f"],) if _DLG_F["f"] else _DLG_SCALES[:9]):
        a = cv2.resize(low, None, fx=base * f, fy=base * f, interpolation=cv2.INTER_AREA)
        reg = (a > th).astype(np.uint8) * 255
        if reg.shape[0] < t["received"].shape[0] or reg.shape[1] < t["received"].shape[1]:
            continue
        if float(cv2.matchTemplate(reg, t["received"], cv2.TM_CCOEFF_NORMED).max()) >= mn:
            return True
    return False


def _gray_now():
    return np.asarray(grab_window().convert("L"))


def arrow_visible(g=None) -> bool:
    """True si la flèche ▼ de fin de page est affichée en bas à droite de la boîte de dialogue."""
    t = _dlg_templates()
    if not t or "arrow" not in t:
        return False
    g = _gray_now() if g is None else g
    h, w = g.shape
    low = _dlg_arrow_area(g)
    base = _dlg_base(h)
    th = int(globals().get("EGG_DIALOG_THRESH", 150))
    for f in ((_DLG_F["f"],) if _DLG_F["f"] else _DLG_SCALES[:9]):
        a = cv2.resize(low, None, fx=base * f, fy=base * f, interpolation=cv2.INTER_AREA)
        reg = (a > th).astype(np.uint8) * 255
        if reg.shape[0] < t["arrow"].shape[0] or reg.shape[1] < t["arrow"].shape[1]:
            continue
        if float(cv2.matchTemplate(reg, t["arrow"], cv2.TM_CCOEFF_NORMED).max()) >= 0.75:
            return True
    return False


def wait_dialog_ready(max_s: float = 1.2, min_s: float = 0.25, new_page: bool = True, poll: float = 0.03, still_s: float = 0.3) -> str:
    """Attend que la page de dialogue en cours soit TERMINÉE (flèche ▼ affichée) : un E pressé pendant l'écriture est mangé.
    new_page=True : on vient d'appuyer sur E ; on laisse d'abord (min_s au plus) l'ancienne page disparaître (sa flèche s'éteint),
    sinon on croirait la nouvelle page déjà finie. Sans flèche reconnue (dernière page, autre langue...), on se rabat sur
    « l'image ne bouge plus depuis still_s ». Retourne "arrow" (flèche vue), "closed" (boîte fermée), "still" (page sans flèche,
    image immobile) ou "timeout"."""
    t0 = time.time()
    if new_page:
        while time.time() - t0 < min_s:
            check_stop()
            if not arrow_visible():
                break
            time.sleep(poll)
    prev, still_since = None, None
    while time.time() - t0 < max_s:
        check_stop()
        g = _gray_now()
        h, w = g.shape
        if float(np.mean(_dlg_dark_area(g) < 60)) < 0.80:
            return "closed"                                     # plus de boîte de dialogue
        if arrow_visible(g):
            return "arrow"
        reg = cv2.resize(g[int(h * 0.84):int(h * 0.94), int(0.04 * layout.ref_width(h)):max(int(0.04 * layout.ref_width(h)) + 8, min(w, int(0.80 * layout.ref_width(h))))], None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
        if prev is not None and prev.shape == reg.shape and int(np.count_nonzero(cv2.absdiff(prev, reg) > 25)) <= 3:
            still_since = still_since or time.time()
            if time.time() - still_since >= still_s:
                return "still"
        else:
            still_since = None
        prev = reg
        time.sleep(poll)
    return "timeout"


def dialog_box_open() -> bool:
    """True si une boîte de dialogue est affichée en bas de l'écran (grand rectangle sombre uniforme avec un peu de texte clair)."""
    g = np.asarray(grab_window().convert("L"))
    return float(np.mean(_dlg_dark_area(g) < 60)) >= 0.80


def egg_dialog_count():
    """Attend (EGG_DIALOG_WAIT s max) que le dialogue du monsieur soit lisible, puis retourne 1, 2 ou 3 (None si non reconnu).
    Il faut deux lectures identiques d'affilée (le texte s'écrit lettre par lettre).
    En cas d'échec : affiche les meilleurs scores et enregistre une capture dans ./debug/ (tag dialogue_monsieur)."""
    if not egg_dialog_enabled():
        return None
    end = time.time() + float(globals().get("EGG_DIALOG_WAIT", 3.0))
    last = None
    while time.time() < end:
        check_stop()
        _DLG_LAST["sure"] = False
        n = egg_dialog_once()
        if n is not None and (n == last or n == 1 or _DLG_LAST.get("sure")):      # 1 oeuf ou lecture très sûre : pas besoin de confirmer
            return n
        last = n
        time.sleep(float(globals().get("EGG_DIALOG_POLL", 0.1)))
    _DLG_F["f"] = None
    d = _DLG_LAST
    f2 = lambda v: "-" if v is None else f"{v:.2f}"
    print(f"  [dialogue ?] scores : 1 oeuf={f2(d.get('one'))}, 'J'ai'={f2(d.get('jai'))} (échelle x{d.get('f', 0):.2f}), "
          f"chiffre 2={f2(d.get('s2'))}, chiffre 3={f2(d.get('s3'))}")
    save_debug("dialogue_monsieur")
    return None


def capture_man(state: str) -> None:
    if state not in ("normal", "aside"):
        raise SystemExit("Utilisation : --capture-man normal   ou   --capture-man aside")
    etat = "SANS oeuf (à sa place normale)" if state == "normal" else "AVEC un oeuf à donner (de côté)"
    print(f"Mets-toi au point de départ, monsieur {etat}.")
    print("Capture dans 5 secondes, ne bouge plus et laisse le jeu visible...")
    time.sleep(5)
    pos, score = locate_man(with_score=True)
    if score < MAN_CONF:
        raise SystemExit(f"Monsieur non reconnu (score {score:.2f}).")
    from PIL import Image
    folder = TEMPLATES_DIR
    size = (110, 150)
    for f in sorted(os.listdir(folder)):
        if f.lower().startswith("daycare_man") and f.lower().endswith(".png") \
                and not f.lower().startswith(("daycare_man_normal", "daycare_man_aside")):
            size = Image.open(os.path.join(folder, f)).size
            break
    w, h = size
    box = (int(pos[0] - w / 2), int(pos[1] - h / 2), int(pos[0] + w / 2), int(pos[1] + h / 2))
    out = os.path.join(folder, f"daycare_man_{state}.png")
    screenshot_game().crop(box).save(out)
    print(f"Image enregistrée : {out} ({w}x{h}, monsieur reconnu à {score:.2f}).")


def save_debug(tag: str) -> None:
    """Sauvegarde ce que voit le bot dans ./debug/ (nom horodaté)."""
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        path = os.path.join(DEBUG_DIR, time.strftime(f"{tag}_%Y%m%d_%H%M%S.png"))
        screenshot_game().save(path)
        print(f"  (capture de ce que voit le bot : {path})")
        log(f"debug : {path}")
    except Exception as e:
        print("  capture de debug impossible :", e)



def hatch_now() -> None:
    """Test « Oh ? » (HUD > TEST/OUTILS > Lecture) : affiche la boîte « Oh ? » d'une éclosion, puis le bot dit s'il la voit."""
    from . import testreport
    print("Analyse dans 3 secondes : affiche la boîte de dialogue « Oh ? » (oeuf qui éclot).")
    time.sleep(3)
    img = grab_window()
    rgb = np.array(img.convert("RGB"))
    shot = np.array(img.convert("L"))
    ok, hits = False, []
    for name in (HATCH_TEMPLATE, "hatch_text.png"):
        try:
            score, (px, py) = best_match(name, shot)
            th, tw = load_template(name).shape[:2]
        except SystemExit:
            continue
        need = TEMPLATE_CONF.get(name, CONFIDENCE)
        seen = score >= need
        ok = ok or (seen and name == HATCH_TEMPLATE)
        print(f"{name} : confiance {score:.2f} (seuil {need:.2f}) -> {'vu' if seen else 'pas vu'}")
        hits.append((f"{name} {score:.2f}/{need:.2f}", (px, py, tw, th), testreport.GREEN if seen else testreport.ORANGE))
    if ok:
        text = "« Oh ? » DÉTECTÉ : le bot réagira à l'éclosion."
    else:
        text = "« Oh ? » NON détecté. Si la boîte était bien affichée : lance « Échelle de l'écran » ; sinon ce résultat est normal."
        print("Si la boîte était bien affichée : le jeu est peut-être mal vu (lance « Échelle de l'écran »), regarde où le cadre orange est tombé.")
    state = testreport.OK if ok else testreport.FAIL
    testreport.annotate(rgb, "oh_test", [], hits, state, "« Oh ? » détecté" if ok else "« Oh ? » NON détecté (cadre orange = meilleur candidat)")
    testreport.verdict(state, text)
