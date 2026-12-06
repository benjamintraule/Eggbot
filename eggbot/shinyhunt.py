"""Mode « Chasse shiny légendaire » (rencontre en combat).

Boucle : E, E (lance le combat) -> on guette l'ÉTOILE jaune à côté du nom du Pokémon adverse (zone large en haut à gauche, le nom
n'a aucune importance : ça marche pour n'importe quel légendaire) -> si étoile : le bot s'arrête, combat intact ;
sinon, dès que le menu de combat (bouton rouge ATTAQUE / FIGHT) est affiché sans étoile : RESET_KEY (Ctrl+R), « y », pause, on recommence.
En cas de doute (combat jamais détecté) le bot ne reset JAMAIS : il s'arrête avec une capture dans ./debug/.

Images dans ./templates : legend_star.png (forme de l'étoile de combat, découpée sur une capture du jeu).
Test : python egg_bot.py --shunt-now   (écran de combat affiché).
Les réglages de reset (touche, attente après le reset, vitesse des pauses) sont dans l'onglet Reset du HUD.
"""
import os
import time

import cv2
import numpy as np

from .config import *      # noqa: F401,F403
from .logger import log, notify
from .ui import print, ui_set      # noqa: A004
from .vision import save_debug
from .winio import check_stop
from . import layout, ivcheck, legend, legend_cfg as cfg, testreport


def _yellow(rgb) -> np.ndarray:
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h, s, v = hsv[..., 0].astype(np.int16), hsv[..., 1].astype(np.int16), hsv[..., 2].astype(np.int16)
    return (((h >= 12) & (h <= 34) & (s >= 110) & (v >= 190)) * 255).astype(np.uint8)


def _template():
    tpl = ivcheck._template(SHUNT_STAR_TEMPLATE)
    if tpl is None:
        raise SystemExit(f"Image manquante : {os.path.join(TEMPLATES_DIR, SHUNT_STAR_TEMPLATE)} (fournie avec le mode).")
    return (tpl > 127).astype(np.uint8) * 255


def star_locate(rgb):
    """(confiance 0-1, cadre (x, y, w, h) en pixels de l'image) de la meilleure étoile jaune de shiny dans SHUNT_STAR_REGION
    (forme comparée sur le masque des pixels jaunes). Le cadre est celui de la meilleure correspondance, étoile ou non."""
    tpl = _template()
    mask = _yellow(ivcheck._crop(rgb, SHUNT_STAR_REGION, "left"))        # nom adverse : collé en haut à gauche
    s0 = rgb.shape[0] / 996.0                      # le modèle a été découpé sur une fenêtre de 996 px de haut
    best, box = 0.0, None
    for k in (0.85, 0.92, 1.0, 1.08, 1.17):
        t = cv2.resize(tpl, None, fx=s0 * k, fy=s0 * k, interpolation=cv2.INTER_NEAREST)
        if t.shape[0] < 5 or t.shape[0] >= mask.shape[0] or t.shape[1] >= mask.shape[1]:
            continue
        res = cv2.matchTemplate(mask, t, cv2.TM_CCOEFF_NORMED)
        _, sc, _, loc = cv2.minMaxLoc(np.nan_to_num(res))
        if sc > best:
            ox, oy = layout.box(rgb.shape, SHUNT_STAR_REGION, "left")[:2]
            best, box = float(sc), (int(loc[0]) + ox, int(loc[1]) + oy, int(t.shape[1]), int(t.shape[0]))
    return best, box


def star_score(rgb) -> float:
    """Confiance (0-1) qu'une étoile jaune de shiny est dans SHUNT_STAR_REGION."""
    return star_locate(rgb)[0]


def menu_ratio(rgb) -> float:
    """Part de pixels rouges dans le gros bouton ATTAQUE / FIGHT : ~0,8 quand le menu de combat est affiché, 0 sinon."""
    anchor = _battle_anchor(rgb)
    c = ivcheck._crop(rgb, SHUNT_MENU_REGION, anchor)
    if c.size == 0:
        return 0.0
    hsv = cv2.cvtColor(c, cv2.COLOR_RGB2HSV)
    h, s, v = hsv[..., 0].astype(np.int16), hsv[..., 1].astype(np.int16), hsv[..., 2].astype(np.int16)
    return float((((h <= 8) | (h >= 170)) & (s >= 120) & (v >= 150)).mean())


def _ratio_at(rgb, anchor) -> float:
    c = ivcheck._crop(rgb, SHUNT_MENU_REGION, anchor)
    if c.size == 0:
        return 0.0
    hsv = cv2.cvtColor(c, cv2.COLOR_RGB2HSV)
    h, s, v = hsv[..., 0].astype(np.int16), hsv[..., 1].astype(np.int16), hsv[..., 2].astype(np.int16)
    return float((((h <= 8) | (h >= 170)) & (s >= 120) & (v >= 150)).mean())


_ANCHOR = {"a": None}


def _battle_anchor(rgb) -> str:
    """Bord auquel est collé le menu de combat sur cette fenêtre : appris au premier combat (gros bouton rouge), puis gardé."""
    forced = globals().get("UI_BATTLE_ANCHOR")
    if forced in layout.ANCHORS:
        return forced
    if _ANCHOR["a"] is None:
        shares = {a: _ratio_at(rgb, a) for a in ("right", "center", "left")}
        best = max(shares, key=shares.get)
        if shares[best] >= 0.55:
            _ANCHOR["a"] = best
        return best if shares[best] >= 0.55 else "right"
    return _ANCHOR["a"]


def _watch_battle() -> tuple:
    """Surveille le combat. Renvoie (shiny, meilleur_score, menu_vu). Le menu de combat marque la fin de l'intro : l'étoile (si elle
    existe) est alors forcément affichée. Il faut 2 détections d'étoile pour conclure « shiny »."""
    end = time.perf_counter() + SHUNT_BATTLE_TIMEOUT
    hits, best, ready = 0, 0.0, 0
    while time.perf_counter() < end:
        check_stop()
        rgb = ivcheck._grab()
        sc = star_score(rgb)
        best = max(best, sc)
        if sc >= SHUNT_STAR_CONF:
            hits += 1
            if hits >= 2:
                return True, best, True
        if menu_ratio(rgb) >= SHUNT_MENU_MIN:
            ready += 1
            if ready == 3:                                       # menu stable : dernier contrôle un instant plus tard
                legend._wait(0.3)
                for _i in range(2):
                    sc = star_score(ivcheck._grab())
                    best = max(best, sc)
                    hits += sc >= SHUNT_STAR_CONF
                    legend._wait(0.12)
                return hits >= 2, best, True
        else:
            ready = 0
        legend._wait(SHUNT_POLL)
    return hits >= 2, best, False


def run() -> None:
    """Boucle principale du mode Chasse shiny légendaire."""
    _template()                                                  # échoue tout de suite si l'image manque
    ui_set(state="run", title="Chasse shiny légendaire", label="Rencontres", value=0, total=SHUNT_MAX_RESETS,
           footer="", phase=None, p_total=None, mirror=False, show_count=True, steps_per_egg=1, ivs=None, iv_head=None)
    print(f"Démarrage dans {LEGEND_START_DELAY:.0f} secondes... place-toi devant le légendaire, jeu visible.")
    log(f"Chasse shiny légendaire : reset={RESET_KEY}, étoile >= {SHUNT_STAR_CONF}")
    legend._wait(LEGEND_START_DELAY)
    for attempt in range(1, SHUNT_MAX_RESETS + 1):
        check_stop()
        st = cfg.snapshot()                                      # vitesse des pauses / attente après reset : réglables dans le menu
        print(f"--- Rencontre {attempt} ---")
        ui_set(value=attempt, action=f"Rencontre {attempt} : E, E...", footer=f"Rencontre {attempt}")
        for key, pause in SHUNT_SEQUENCE:
            legend._tap(key, pause * st["scale"])
        ui_set(action=f"Rencontre {attempt} : recherche de l'étoile...")
        shiny, score, ready = _watch_battle()
        print(f"  Étoile : {'OUI' if shiny else 'non'} (confiance max {score:.2f}, seuil {SHUNT_STAR_CONF:.2f})")
        log(f"Rencontre {attempt} : shiny={shiny} ({score:.2f}), menu vu={ready}")
        if shiny:
            try:
                save_debug("shunt_shiny")
            except Exception:
                pass
            from . import tracker
            tracker.on_shiny("wild")            # shiny dex + fin de chasse (espèce lue dans le journal du jeu)
            legend._found(attempt, "SHINY TROUVÉ !")
            return
        if not ready:
            save_debug("shunt_combat_non_detecte")
            notify("alert")
            raise SystemExit("Combat non détecté (menu ATTAQUE jamais vu) : je ne reset pas dans le doute (voir ./debug/).")
        ui_set(action="Pas shiny : reset...")
        legend.press_combo(RESET_KEY)
        legend._wait(RESET_CONFIRM_DELAY * st["scale"])
        legend._tap(RESET_CONFIRM_KEY, st["reset_wait"])
    ui_set(state="done", title="Limite de rencontres atteinte")
    print(f"{SHUNT_MAX_RESETS} rencontres sans shiny : j'arrête.")
    notify("done")


def check_now() -> None:
    """--shunt-now : teste la détection de l'étoile et du menu de combat sur l'écran actuel."""
    print("Analyse dans 3 secondes : affiche un écran de COMBAT (menu ATTAQUE visible).")
    time.sleep(3)
    rgb = ivcheck._grab()
    sc, box = star_locate(rgb)
    mr = menu_ratio(rgb)
    star_yes, menu_yes = sc >= SHUNT_STAR_CONF, mr >= SHUNT_MENU_MIN
    print(f"Étoile shiny : {'OUI' if star_yes else 'non'} (confiance {sc:.2f}, seuil {SHUNT_STAR_CONF:.2f})")
    print(f"Menu de combat : {'OUI' if menu_yes else 'non'} (rouge {mr * 100:.0f} %, seuil {SHUNT_MENU_MIN * 100:.0f} %)")
    zones = [("etoile (nom adverse)", layout.frac_box(rgb.shape, SHUNT_STAR_REGION, "left"), None),
             ("bouton ATTAQUE", layout.frac_box(rgb.shape, SHUNT_MENU_REGION, _battle_anchor(rgb)), (255, 0, 255))]
    hits = [(f"meilleure etoile {sc:.2f} ({'SHINY' if star_yes else 'pas shiny'})", box, testreport.GREEN if star_yes else testreport.ORANGE)]
    if menu_yes:
        mx0, my0, mx1, my1 = layout.box(rgb.shape, SHUNT_MENU_REGION, _battle_anchor(rgb))
        hits.append((f"menu {mr * 100:.0f}%", (mx0, my0, mx1 - mx0, my1 - my0), testreport.GREEN))
    if menu_yes:
        state, text = testreport.OK, f"Combat reconnu (menu ATTAQUE vu) ; étoile shiny : {'OUI' if star_yes else 'non'} (confiance {sc:.2f}, seuil {SHUNT_STAR_CONF:.2f})"
    elif star_yes:
        state, text = testreport.WARN, f"Étoile vue ({sc:.2f}) mais menu ATTAQUE non vu : attends la fin de l'intro du combat, puis relance"
    else:
        state, text = testreport.FAIL, "Combat NON reconnu (menu ATTAQUE non vu) : affiche l'écran de combat avec le menu ; le cadre magenta doit couvrir le gros bouton rouge"
    testreport.annotate(rgb, "shunt_now", zones, hits, state, text)
    testreport.verdict(state, text)
