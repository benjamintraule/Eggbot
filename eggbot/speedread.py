"""Lecture de la VITESSE DU JEU : le petit badge bleu « >> 4x » affiché juste sous l'équipe (en haut à gauche).

Principe (tout en coordonnées relatives : marche à n'importe quelle taille de fenêtre, comme hudshiny.py) :
  1. on cherche le badge dans une bande sous le cadre de l'équipe : une tache de la couleur bleue exacte du badge, de forme rectangulaire
     (largeur ~2,9 x la hauteur) ; la zone est ancrée à GAUCHE et mesurée en fraction de la HAUTEUR de la fenêtre (layout.py) ;
  2. dans ce badge, on isole le chiffre (premier groupe de pixels blancs à droite de la flèche) et on le ramène à 10x14 pixels :
     la comparaison avec les chiffres connus (2, 3, 4) ne dépend donc pas de la taille de la fenêtre ;
  3. PAS de badge alors que l'équipe est bien visible = jeu en x1 (le jeu n'affiche rien en vitesse normale).
     Pas de badge ET pas d'équipe visible (menu, dialogue, combat...) = on ne sait pas : read() renvoie None, jamais un x1 inventé.

Test : python egg_bot.py --speed-now   (ou onglet TEST/OUTILS > « Vitesse du jeu »). Enregistre ./debug/vitesse_*.png :
cadre JAUNE = zone où le bot cherche le badge, VERT = badge trouvé, CYAN = chiffre lu (+ une image zoomée de la zone : vitesse_zoom_*.png).
"""
import os
import threading
import time
from collections import Counter

import cv2
import numpy as np

from .config import *      # noqa: F401,F403
from .logger import log
from .winio import _pause_flag, check_stop, grab_native, stop_requested
from . import hudshiny, layout, testreport

# Réglages (modifiables dans config.py : SPEED_READ_*). Mesurés sur une capture 2358x1343, badge de 115 x 40 px.
_ZONE = globals().get("SPEED_READ_ZONE", (0.000, 0.080, 0.095, 0.230))          # (gauche, haut, droite, bas), ancre « left »
_BLUE = np.array(globals().get("SPEED_READ_BADGE_RGB", (64, 128, 216)))         # bleu du badge
_BLUE_TOL = int(globals().get("SPEED_READ_COLOR_TOL", 18))
_BADGE_AREA = 3231 / (1343.0 * 1343.0)                                          # surface bleue du badge, en fraction de la hauteur² de la fenêtre
_BADGE_ASPECT = (2.0, 4.0)                                                      # largeur / hauteur du badge (mesuré : 2,9)
_GW, _GH = 10, 14                                                               # taille normalisée d'un chiffre

# Chiffres du badge, ramenés à 10x14 (# = blanc). Extraits de captures réelles x2, x3, x4.
_GLYPHS = {
    2: ("..######..", ".########.", "##########", "###....###", "###....###", "###....###", ".....#####",
        ".....#####", "...#####..", "..#####...", "..#####...", "##########", "##########", "##########"),
    3: ("..######..", ".########.", "##########", "###....###", "###....###", ".......###", "...#####..",
        "...#####..", ".......###", "###....###", "###....###", "##########", ".########.", "..######.."),
    4: ("...#####..", "...#####..", "..######..", "..######..", ".#######..", "###..###..", "###..###..",
        "###..###..", "##########", "##########", "##########", ".....###..", ".....###..", ".....###.."),
}
_REF = {d: np.array([[c == "#" for c in row] for row in rows], bool) for d, rows in _GLYPHS.items()}
_MIN_MATCH = 0.80          # part de pixels identiques (sur 10x14) sous laquelle le chiffre est jugé illisible


def zone_box(shape) -> tuple:
    """Zone de recherche en pixels (x0, y0, x1, y1) de CETTE image."""
    return layout.box(shape, _ZONE, "left")


def zone_frac(shape) -> tuple:
    """La même zone en fractions de la vraie image (pour dessiner le cadre jaune du test)."""
    return layout.frac_box(shape, _ZONE, "left")


def find_badge(rgb: np.ndarray):
    """(x, y, w, h) en pixels du badge bleu, ou None s'il n'y en a pas (jeu en x1, ou badge masqué)."""
    h = rgb.shape[0]
    x0, y0, x1, y1 = zone_box(rgb.shape)
    sub = rgb[y0:y1, x0:x1]
    if sub.size == 0:
        return None
    m = (np.abs(sub.astype(np.int16) - _BLUE).max(axis=2) <= _BLUE_TOL).astype(np.uint8)
    n, _lab, stats, _c = cv2.connectedComponentsWithStats(m, connectivity=8)
    need = 0.4 * _BADGE_AREA * h * h
    best = None
    for i in range(1, n):
        bw, bh, area = int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT]), int(stats[i, cv2.CC_STAT_AREA])
        if area < need or bh < 6:
            continue
        if not (_BADGE_ASPECT[0] <= bw / bh <= _BADGE_ASPECT[1]) or area / float(bw * bh) < 0.45:
            continue                                                       # pas un rectangle plein : autre chose de bleu (mur, ciel...)
        if best is None or area > best[4]:
            best = (x0 + int(stats[i, cv2.CC_STAT_LEFT]), y0 + int(stats[i, cv2.CC_STAT_TOP]), bw, bh, area)
    return None if best is None else best[:4]


def _digit(rgb: np.ndarray, badge):
    """(chiffre lu ou None, score 0..1, (x, y, w, h) du chiffre ou None) dans le badge."""
    x, y, w, h = badge
    crop = rgb[y:y + h, x:x + w]
    up = max(1, int(np.ceil(120.0 / max(h, 1))))                            # petite fenêtre : badge agrandi avant de chercher le blanc (traits du chiffre moins déformés)
    if up > 1:
        crop = cv2.resize(crop, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
    sub = crop.astype(np.int16)
    h, w = sub.shape[:2]
    # blanc = clair ET sans teinte (écarte le liseré bleu clair du haut du badge et le bleu du fond)
    white = ((sub.min(axis=2) >= 165) & ((sub.max(axis=2) - sub.min(axis=2)) <= 45)).astype(np.uint8)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(white, connectivity=8)
    comps = [i for i in range(1, n) if cent[i][0] > 0.45 * w and stats[i, cv2.CC_STAT_HEIGHT] >= 0.3 * h]
    if not comps:
        return None, 0.0, None
    i = min(comps, key=lambda k: cent[k][0])                               # le chiffre est à gauche du « x »
    gx, gy, gw, gh = (int(stats[i, cv2.CC_STAT_LEFT]), int(stats[i, cv2.CC_STAT_TOP]), int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT]))
    g = (lab[gy:gy + gh, gx:gx + gw] == i).astype(np.uint8) * 255
    g = cv2.resize(g, (_GW, _GH), interpolation=cv2.INTER_AREA) >= 128
    scores = {d: float((g == ref).mean()) for d, ref in _REF.items()}
    d, sc = max(scores.items(), key=lambda kv: kv[1])
    box = (x + int(gx / up), y + int(gy / up), max(1, int(round(gw / up))), max(1, int(round(gh / up))))
    others = sorted(scores.values())[:-1]
    if sc < _MIN_MATCH or (others and sc - others[-1] < 0.05):             # trop loin d'un chiffre connu, ou deux chiffres à égalité
        return None, sc, box
    return d, sc, box


def detect(rgb: np.ndarray) -> dict:
    """Une capture -> {"speed": 1..4 ou None, "state": "badge" | "x1" | "hud" | "unreadable", "badge": box|None, "digit": box|None, "score": float, "slots": n}.
      badge      : badge trouvé, chiffre lu (speed renseigné)
      unreadable : badge trouvé mais chiffre non reconnu (autre vitesse que 2, 3, 4 ?)
      x1         : aucun badge alors que l'équipe est visible -> vitesse normale
      hud        : aucun badge et équipe non visible -> on ne peut pas savoir (menu, dialogue, combat...)"""
    badge = find_badge(rgb)
    if badge is not None:
        d, sc, dbox = _digit(rgb, badge)
        return {"speed": d, "state": "badge" if d else "unreadable", "badge": badge, "digit": dbox, "score": sc, "slots": 0}
    slots = hudshiny.scan(rgb)["slots"]
    if slots >= 1:
        return {"speed": 1, "state": "x1", "badge": None, "digit": None, "score": 1.0, "slots": slots}
    return {"speed": None, "state": "hud", "badge": None, "digit": None, "score": 0.0, "slots": 0}


def read(samples: int = 3, interval: float = 0.15):
    """Vitesse du jeu (1..4) lue à l'écran, ou None si on ne peut pas la lire. Plusieurs captures, vote à la majorité (le badge peut clignoter / être masqué un instant)."""
    votes = Counter()
    for k in range(max(1, int(samples))):
        check_stop()
        info = detect(np.array(grab_native().convert("RGB")))
        if info["speed"] is not None:
            votes[info["speed"]] += 1
        if k < samples - 1:
            time.sleep(interval)
    if not votes:
        return None
    speed = votes.most_common(1)[0][0]
    log(f"Vitesse du jeu lue à l'écran : x{speed}")
    return speed


def _save_zoom(rgb: np.ndarray, info: dict, stamp: str):
    """Image zoomée (x4) de la zone de recherche, avec les cadres : on voit d'un coup d'oeil si la zone tombe bien sur le badge."""
    try:
        x0, y0, x1, y1 = zone_box(rgb.shape)
        pad = int(0.03 * rgb.shape[0])
        cx0, cy0, cx1, cy1 = max(0, x0 - pad), max(0, y0 - pad), min(rgb.shape[1], x1 + pad), min(rgb.shape[0], y1 + pad)
        crop = cv2.cvtColor(np.ascontiguousarray(rgb[cy0:cy1, cx0:cx1]), cv2.COLOR_RGB2BGR)
        k = max(2, int(round(480.0 / max(1, crop.shape[0]))))
        big = cv2.resize(crop, None, fx=k, fy=k, interpolation=cv2.INTER_NEAREST)
        cv2.rectangle(big, ((x0 - cx0) * k, (y0 - cy0) * k), ((x1 - cx0) * k, (y1 - cy0) * k), testreport.YELLOW, 2)
        for box, col in ((info["badge"], testreport.GREEN), (info["digit"], testreport.CYAN)):
            if box:
                bx, by, bw, bh = box
                cv2.rectangle(big, ((bx - cx0) * k, (by - cy0) * k), ((bx + bw - cx0) * k, (by + bh - cy0) * k), col, 2)
        path = os.path.join(DEBUG_DIR, f"vitesse_zoom_{stamp}.png")
        cv2.imwrite(path, big)
        print(f"Zoom sur la zone de recherche : {path}")
    except Exception as e:
        print("Zoom impossible :", e)


def analyse(rgb: np.ndarray, save: bool = True) -> tuple:
    """Lit la vitesse sur UNE capture et (save=True) enregistre l'image debug. Retourne (état du testreport, texte, info). Sans fenêtre ni Windows : testable partout."""
    info = detect(rgb)
    st = info["state"]
    if st == "badge":
        state, text = testreport.OK, f"Vitesse du jeu lue : x{info['speed']} (badge trouvé, chiffre reconnu à {info['score']:.0%})"
    elif st == "x1":
        state, text = testreport.OK, f"Pas de badge de vitesse, équipe visible ({info['slots']} emplacement(s)) : le jeu est en x1"
    elif st == "unreadable":
        state, text = testreport.WARN, f"Badge trouvé mais chiffre non reconnu (meilleur score {info['score']:.0%}, chiffres connus : 2, 3, 4) : vois ./debug/vitesse_zoom_*.png"
    else:
        state, text = testreport.FAIL, "Ni badge ni équipe visibles : affiche la carte en jeu (sans menu ni dialogue) avec l'équipe en haut à gauche"
    if save:
        hits = []
        if info["badge"]:
            hits.append(("badge", info["badge"], testreport.GREEN))
        if info["digit"]:
            hits.append((f"chiffre {info['speed'] or '?'}", info["digit"], testreport.CYAN if info["speed"] else testreport.ORANGE))
        zones = [("badge de vitesse (sous l'equipe)", zone_frac(rgb.shape), None)]
        path = testreport.annotate(rgb, "vitesse", zones, hits, state, text)
        if path:
            _save_zoom(rgb, info, os.path.basename(path)[len("vitesse_"):-len(".png")])
    return state, text, info


def check_now() -> None:
    print("Mesure dans 3 secondes : jeu visible, carte affichée, équipe en haut à gauche...")
    time.sleep(3)
    rgb = np.array(grab_native().convert("RGB"))
    print(f"Capture : {rgb.shape[1]}x{rgb.shape[0]}")
    state, text, _info = analyse(rgb)
    testreport.verdict(state, text)


def sync(announce=None) -> "int | None":
    """Lit la vitesse à l'écran et, si elle diffère du sélecteur x1..x4 du HUD, règle le sélecteur dessus (trajets et pauses recalculés, comme un clic sur x1..x4).
    Retourne la vitesse lue, ou None si elle n'est pas lisible (carte non visible...) : le réglage actuel est alors gardé tel quel.
    `announce(texte)` : fonction appelée avec un court message (statut du HUD)."""
    from . import settings
    say = announce or (lambda _m: None)
    cur = settings.speed()
    try:
        speed = read()
    except SystemExit:
        raise
    except Exception as e:                                                  # une lecture ratée ne doit jamais bloquer le bot
        log(f"Lecture de la vitesse impossible : {e!r}")
        speed = None
    if speed is None:
        msg = f"Vitesse non lue (équipe masquée ?) : je garde x{cur}"
    elif speed == cur:
        msg = f"Vitesse lue : x{speed} (déjà réglée)"
    else:
        settings.set_speed(speed)
        msg = f"Vitesse lue : x{speed} (le réglage x{cur} est corrigé)"
    print(msg)
    log(msg)
    set_note(msg)
    say(msg)
    return speed


# ------------------------------------------------------------------ message affiché par le HUD (à côté du sélecteur de vitesse)
_NOTE = {"text": "", "until": 0.0}


def set_note(text: str, seconds: float = 6.0) -> None:
    _NOTE["text"], _NOTE["until"] = text, time.time() + seconds


def current_note() -> str:
    return _NOTE["text"] if time.time() < _NOTE["until"] else ""


# ------------------------------------------------------------------ surveillance PENDANT un mode
# Le jeu démarre toujours en x1 : l'utilisateur change la vitesse quand il veut, y compris en plein mode. Un petit fil de fond relit donc le badge
# toutes les SPEED_WATCH_INTERVAL secondes et recale le sélecteur (trajets + pauses) quand la vitesse du jeu a vraiment changé.
# Anti-faux positifs : même lecture 2 fois de suite (3 fois pour « x1 », qui est une absence de badge) ; illisible (menu, combat...) = on ne touche à rien.
_WATCH = {"thread": None, "stop": None, "last": "", "dbg": 0, "dbg_t": 0.0, "logged": None}


def watch_status() -> str:
    """Ce que la surveillance voit en ce moment (affiché par le HUD à côté du sélecteur) : « jeu x4 », « jeu : non lu » ; vide si elle ne tourne pas."""
    th = _WATCH["thread"]
    return _WATCH["last"] if th is not None and th.is_alive() else ""


def _watch_tick(rgb, state: dict) -> None:
    from . import settings
    info = detect(rgb)
    speed = info["speed"]
    _WATCH["last"] = f"jeu x{speed}" if speed else "jeu : non lu"
    key = (info["state"], speed)
    if key != _WATCH["logged"]:                                             # une ligne de journal à chaque CHANGEMENT de lecture (pas à chaque tour)
        _WATCH["logged"] = key
        log(f"Surveillance vitesse : {info['state']} -> {speed} (score {info['score']:.2f}, badge {info['badge']})")
    if speed is None:                                                       # badge caché (combat, menu...) : normal, on ne touche à rien.
        state["pending"], state["count"] = None, 0                         # Pas d'image debug ici (elles s'accumulaient à chaque combat) :
        return                                                              # le test « Vitesse du jeu » d'Outils en enregistre une à la demande.
    if speed == settings.speed():
        state["pending"], state["count"] = None, 0
        return
    state["count"] = state["count"] + 1 if speed == state["pending"] else 1
    state["pending"] = speed
    if state["count"] >= (3 if speed == 1 else 2):
        cur = settings.speed()
        settings.set_speed(speed)
        msg = f"Vitesse du jeu changée : x{cur} -> x{speed} (réglage recalé)"
        print(msg)
        log(msg)
        set_note(msg, 8.0)
        state["pending"], state["count"] = None, 0


def _watch_loop(stop: threading.Event, interval: float) -> None:
    log("Surveillance de la vitesse du jeu : démarrée")
    state = {"pending": None, "count": 0}
    try:
        while not stop.wait(interval):
            if stop_requested() or _pause_flag.is_set():
                state["pending"], state["count"] = None, 0
                continue
            try:
                _watch_tick(np.array(grab_native().convert("RGB")), state)
            except BaseException as e:                                      # une erreur (SystemExit « fenêtre introuvable » compris) ne doit JAMAIS tuer la surveillance : on réessaie au tour suivant
                _WATCH["last"] = "jeu : erreur"
                state["pending"], state["count"] = None, 0
                if _WATCH["logged"] != ("err", repr(e)):
                    _WATCH["logged"] = ("err", repr(e))
                    log(f"Surveillance de la vitesse : erreur {e!r}")
    finally:
        log("Surveillance de la vitesse du jeu : arrêtée")


def start_watch(interval: float = None) -> None:
    """Lance la surveillance (sans effet si elle tourne déjà)."""
    th = _WATCH["thread"]
    if th is not None and th.is_alive():
        return
    stop = threading.Event()
    th = threading.Thread(target=_watch_loop, args=(stop, float(interval or globals().get("SPEED_WATCH_INTERVAL", 4.0))), daemon=True, name="speed-watch")
    _WATCH["thread"], _WATCH["stop"] = th, stop
    th.start()


def stop_watch() -> None:
    stop = _WATCH["stop"]
    if stop is not None:
        stop.set()
    _WATCH["thread"] = _WATCH["stop"] = None
    _WATCH["last"], _WATCH["dbg"], _WATCH["logged"] = "", 0, None
