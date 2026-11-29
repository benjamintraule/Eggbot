"""Réglages modifiables PENDANT que le bot tourne (depuis la page de chaque mode du HUD), sans éditer config.py ni relancer.

Fonctionnement
  - Chaque réglage (P) pointe vers une constante de config.py. Quand tu le changes dans le HUD, la valeur est :
      1. écrite dans eggbot.config ET dans tous les modules eggbot déjà chargés (ils ont copié la constante avec « from .config import * »),
         donc le bot la lit à sa prochaine utilisation ;
      2. enregistrée dans live_settings.json (relue par config.py au lancement suivant).
  - Préfixes spéciaux :  "rt:xxx" = interrupteur RUNTIME (non enregistré, comme avant) ;  "lc:xxx" = réglage du Reset légendaire (legend_settings.json).
  - restart=True : la valeur est enregistrée mais ne s'applique qu'au prochain lancement.
  - scaled=True  : durée calculée à partir de la vitesse du jeu. Si tu changes la vitesse, ces réglages manuels sont effacés pour retrouver l'échelle.

VITESSE DU JEU (set_speed, sélecteur x1..x4 en haut du HUD) : applicable en direct.
  - Déplacements : les 20 durées de config.py qui dépendent de TIME_K (= BASE_SPEED / vitesse) sont recalculées à partir du code même de config.py.
  - Pauses d'attente fixes (dialogues, menus du PC, reset...) : réglées pour REF_SPEED (x4) ; multipliées par REF_SPEED / vitesse (x2 : double ; x4 : inchangées).
    Les valeurs affichées / enregistrées restent celles de x4 (« référence ») ; le bot reçoit la valeur adaptée.

Ce module ne dépend d'aucune fenêtre : il se teste seul.
"""
import ast
import json
import os
import sys
import threading

from . import config as C
from . import legend_cfg

FILE = os.path.join(C.SCRIPT_DIR, "live_settings.json")
_lock = threading.RLock()
_version = 0                       # +1 à chaque changement : le HUD ne se redessine que si ça bouge


class P:
    """Un réglage : clé, libellé, type (int / float / bool / choice / stats), bornes, pas, aide courte."""
    __slots__ = ("key", "label", "kind", "lo", "hi", "step", "hint", "restart", "scaled")

    def __init__(self, key, label, kind="float", lo=0, hi=1, step=1, hint="", restart=False, scaled=False):
        self.key, self.label, self.kind, self.lo, self.hi, self.step = key, label, kind, lo, hi, step
        self.hint, self.restart, self.scaled = hint, restart, scaled

    @property
    def decimals(self) -> int:
        s = f"{self.step:.4f}".rstrip("0")
        return len(s.split(".")[1]) if "." in s else 0


def _b(key, label, hint="", **kw):
    return P(key, label, "bool", hint=hint, **kw)


def _i(key, label, lo, hi, step=1, hint="", **kw):
    return P(key, label, "int", lo, hi, step, hint, **kw)


def _f(key, label, lo, hi, step, hint="", **kw):
    return P(key, label, "float", lo, hi, step, hint, **kw)


# ------------------------------------------------------------------ catalogue : sous-onglet -> (titre court, réglages)
SUBTABS = {
    # ---------- élevage
    "eggs": ("Équipe", (
        _i("EGGS_TARGET", "Oeufs gardés dans l'équipe", 1, 5, hint="plafonné par la taille de l'équipe"),
        _i("EGGS_PER_BATCH", "Oeufs par lot", 1, 30, hint="éclosions avant la pause / le contrôle", restart=True),
        _i("PARTY_OTHER_MONS", "Pokémon fixes dans l'équipe", 0, 5, hint="ton Pokémon Corps Ardent, etc."),
        _i("MAX_BATCHES", "Nombre de lots maximum", 1, 999, 1, "arrêt de sécurité"),
        _i("COLLECT_MAX_TRIPS", "Allers-retours max (prise)", 10, 999, 10, "mode Prendre les oeufs"),
    )),
    "ride": ("Trajets", (
        _i("GAME_SPEED", "Vitesse du jeu", 1, 8, hint="ou sélecteur x1-x4 en haut du HUD"),
        _b("SPEED_SCALE_PAUSES", "Adapter aussi les pauses", "dialogues, menus, reset : × (x4 / vitesse)"),
        _f("RIDE_SECONDS", "Durée d'un trajet", 0.5, 6.0, 0.05, "aller OU retour, en secondes", scaled=True),
        _f("RIDE_SETTLE_SECONDS", "Arrêt après un aller-retour", 0.0, 2.0, 0.05, "avant de regarder le monsieur", scaled=True),
        _f("RIDE_PAUSE_SECONDS", "Pause à chaque bout", 0.0, 1.0, 0.05, "0 = aucune", scaled=True),
        _f("RIDE_UP_EXTRA_SECONDS", "Remontée en plus", 0.0, 1.0, 0.05, "compense la dérive vers le sud"),
    )),
    "watch": ("Détection", (
        _b("EGG_WATCH_WHILE_RIDING", "Surveiller en roulant", "sinon : arrêt avant chaque trajet"),
        _b("EGG_TAKE_IMMEDIATELY", "Prendre l'oeuf tout de suite", "dès que le monsieur est vu de côté"),
        _b("EGG_CHECK_AT_START", "Regarder au démarrage", "prend un oeuf avant le 1er trajet"),
        _b("EGG_ARM_ON_NORMAL", "Armer sur « monsieur normal »", "plus rapide après un oeuf pris"),
        _i("EGG_RIDE_HITS", "Captures pour déclencher", 1, 5, hint="plus haut = moins de fausses alertes"),
        _f("EGG_RIDE_STRONG_MIN", "Seuil de déclenchement direct", 0.50, 1.00, 0.05, "1.0 = désactivé"),
        _f("MAN_CONF", "Confiance : monsieur", 0.40, 0.90, 0.01, "reconnaissance du monsieur"),
    )),
    "talk": ("Dialogue", (
        _f("EGG_TALK_DELAY", "Pause entre deux E", 0.1, 1.5, 0.05, "pendant la discussion"),
        _f("EGG_AFTER_TALK_SECONDS", "Pause après la discussion", 0.0, 1.5, 0.05),
        _f("EGG_RECEIVED_EXTRA", "Pause « oeuf reçu »", 0.0, 3.0, 0.1, "monte si un E est mangé"),
        _f("EGG_TALK_NOARROW_EXTRA", "Pause page sans flèche", 0.0, 1.0, 0.05),
        _f("EGG_PC_MSG_PAUSE_BEFORE", "Pause avant « envoyé au PC »", 0.0, 3.0, 0.1),
        _f("EGG_PC_MSG_PAUSE_AFTER", "Pause après « envoyé au PC »", 0.0, 3.0, 0.1),
        _f("EGG_DIALOG_WAIT", "Attente max du dialogue", 1.0, 8.0, 0.5),
    )),
    "hatch": ("Éclosion", (
        _i("HATCH_BACK_PRESSES", "Appuis sur Retour", 1, 8, hint="après « Oh ! »"),
        _f("HATCH_BACK_DELAY", "Pause entre deux Retour", 0.1, 1.5, 0.05, scaled=True),
        _f("HATCH_QUESTION_DELAY", "Attente de la question", 0.2, 3.0, 0.1, "« Voulez-vous le renommer ? »"),
        _f("HATCH_FIRST_GAP", "Écart 1er / 2e appui", 0.2, 2.0, 0.1, "monte si un appui est mangé"),
        _f("HATCH_END_DELAY", "Pause de fin", 0.0, 2.0, 0.1),
        _f("HATCH_VERIFY_SECONDS", "Vérification finale", 0.2, 3.0, 0.1, "aucun dialogue ne doit revenir"),
        _b("HATCH_SMART", "Attente intelligente", "attend que l'écran soit immobile"),
    )),
    "happy": ("Bonheur", (
        _i("HAPPINESS_START", "Bonheur de départ", 0, 255, 5, "120 = Pokémon tout juste éclos"),
        _i("HAPPINESS_POINTS_PER_COUNT", "Points par unité du compteur", 1, 50, 1),
        _b("HAPPINESS_SAFE", "Marge de sécurité (95 %)", "sinon : durée moyenne"),
        _i("HAPPINESS_STEPS_PER_TRIP", "Pas par aller-retour", 0, 400, 1, "0 = mesure automatique"),
        _i("HAPPINESS_RECAL_EVERY", "Remesure tous les N trajets", 0, 500, 10, "0 = seulement au début"),
        _i("HAPPINESS_MAX_TRIPS", "Limite de trajets (calibrage)", 0, 999, 1, "0 = pas de limite"),
    )),
    # ---------- IV / centre
    "iv": ("Lecture IV", (
        _i("IV_CHECK_COUNT", "Pokémon contrôlés", 1, 6),
        _b("IV_READ_GENDER", "Lire le sexe"),
        _b("IV_GENDER_ALL", "Sexe de chaque Pokémon", "sinon : seulement le 1er"),
        _b("IV_CHECK_SHINY", "Lire l'étoile shiny"),
        _b("rt:fly_menu", "Pokémon avec Vol", "Résumé = 2e entrée du menu"),
        _f("IV_KEY_DELAY", "Pause après chaque touche", 0.1, 1.5, 0.05, "menus qui s'animent"),
        _f("IV_PAGE_CONF", "Confiance : page IV", 0.5, 0.95, 0.01),
        _f("IV_MATCH_CONF", "Confiance : « Parfait »", 0.5, 0.95, 0.01),
    )),
    "shinyhud": ("Shiny HUD", (
        _i("HUD_SHINY_SKIP_SLOTS", "Emplacements ignorés", 0, 5, hint="1 = ton Pokémon de tête"),
        _i("HUD_SHINY_SAMPLES", "Captures avant « pas shiny »", 1, 10),
        _f("HUD_SHINY_INTERVAL", "Pause entre captures", 0.05, 1.0, 0.05),
    )),
    # ---------- chasse : reset
    "legstop": ("Arrêt", (
        P("lc:shiny", "S'arrêter sur un shiny", "bool"),
        P("lc:iv", "Contrôler aussi les IV", "bool"),
        P("lc:stats", "Stats à 31 voulues", "stats"),
        P("lc:min", "Minimum de stats à 31", "int", 0, 6, 1, "si aucune stat cochée (6 = 6 IV)"),
    )),
    "reset": ("Reset", (
        P("lc:scale", "Vitesse des pauses", "float", 0.3, 3.0, 0.1, "× séquence (0.5 = 2x plus vite)"),
        P("lc:reset_wait", "Attente après le reset", "float", 0.5, 60.0, 0.5, "redémarrage du jeu"),
        P("RESET_INPUT", "Envoi de Ctrl+R", "choice", ("real", "attach", "post"), hint="real = le plus fiable"),
        _f("RESET_PRESS_HOLD", "Durée de l'appui", 0.02, 0.30, 0.02, "monte si le reset est raté"),
        _f("RESET_FOCUS_SETTLE", "Pause après focus", 0.0, 0.40, 0.05),
        _b("RESET_RESTORE_FOCUS", "Rendre le focus après"),
        _f("RESET_CONFIRM_DELAY", "Pause avant « y »", 0.2, 3.0, 0.1),
    )),
    "legtune": ("Séquence", (
        _f("LEGEND_START_DELAY", "Délai avant départ", 0.0, 10.0, 1.0),
        _i("LEGEND_MAX_RESETS", "Tentatives maximum", 100, 99999, 100, "arrêt de sécurité"),
        _f("LEGEND_BACK_HOLD", "Durée d'un Retour", 0.0, 0.50, 0.05, "monte si des Retour sont ratés"),
        _i("LEGEND_BACK_RETRIES", "Nouveaux essais d'un Retour", 0, 4),
        _f("LEGEND_QUESTION_WAIT", "Attente de la question", 0.0, 10.0, 0.5, "surnom : 0 = désactivé"),
        _f("LEGEND_SHINY_CONF", "Confiance : étoile shiny", 0.5, 0.95, 0.01),
    )),
    # ---------- chasse : combat / herbes
    "shunt": ("Combat", (
        _f("SHUNT_STAR_CONF", "Confiance : étoile", 0.5, 0.95, 0.01, "sans étoile ≈ 0.5, avec ≈ 0.9"),
        _f("SHUNT_MENU_MIN", "Part de rouge du menu", 0.10, 0.80, 0.05, "détecte la fin de l'intro"),
        _f("SHUNT_BATTLE_TIMEOUT", "Attente max du combat", 5.0, 60.0, 1.0, "sinon : arrêt sans reset"),
        _f("SHUNT_POLL", "Intervalle de contrôle", 0.05, 0.50, 0.05),
        _i("SHUNT_MAX_RESETS", "Rencontres maximum", 100, 99999, 100, "arrêt de sécurité"),
    )),
    "grass": ("Marche", (
        _f("GRASS_TAP", "Appui d'un pas", 0.02, 0.20, 0.01, "voir --grass-step-test"),
        _f("GRASS_STEP_WAIT", "Pause après un pas", 0.10, 1.00, 0.05),
        _f("GRASS_START_DELAY", "Délai avant départ", 0.0, 10.0, 1.0),
        _i("GRASS_LOST_LIMIT", "Contrôles sans herbe", 1, 60, 1, "avant l'arrêt"),
        _i("GRASS_MAX_ENCOUNTERS", "Rencontres maximum", 100, 99999, 100),
        _f("GRASS_FLEE_TIMEOUT", "Attente max après fuite", 5.0, 40.0, 1.0),
        _f("GRASS_DISMISS_EVERY", "E toutes les", 0.5, 3.0, 0.5, "messages de fuite"),
        _i("GRASS_STAR_SAMPLES", "Captures pour l'étoile", 1, 8),
    )),
    "honey": ("Miel", (
        _f("HONEY_PAUSE_I", "Pause après I", 0.10, 2.00, 0.05, "ouverture de l'inventaire"),
        _f("HONEY_PAUSE_E1", "Pause après le 1er E", 0.10, 2.00, 0.05, "choix du miel"),
        _f("HONEY_PAUSE_E2", "Pause après le 2e E", 0.10, 2.00, 0.05, "confirmation"),
        _f("HONEY_BATTLE_WAIT", "Attente max du combat", 3.0, 40.0, 1.0, "sinon on recommence I, E, E"),
        _i("HONEY_RESET_EVERY", "Reset tous les N essais", 0, 9999, 10, "0 = jamais ; rend le miel"),
        _i("HONEY_MAX_MISSES", "Séquences sans combat", 1, 20, 1, "avant l'arrêt"),
        _f("HONEY_START_DELAY", "Délai avant départ", 0.0, 10.0, 1.0),
        _i("HONEY_MAX_ENCOUNTERS", "Rencontres maximum", 100, 99999, 100),
    )),
    "honeyflee": ("Étoile / fuite", (                        # séparé de « Miel » : 8 réglages au maximum par sous-onglet (hauteur du HUD)
        _i("HONEY_STAR_SAMPLES", "Captures pour l'étoile", 1, 8),
        _f("HONEY_STAR_WINDOW", "Durée mini de l'étoile", 0.2, 2.0, 0.1, "ne pas baisser : un shiny raté est perdu"),
        _f("GRASS_FLEE_TIMEOUT", "Attente max après fuite", 5.0, 40.0, 1.0),
        _f("GRASS_DISMISS_EVERY", "E toutes les", 0.5, 3.0, 0.5, "messages de fuite"),
    )),
    "buyhoney": ("Achat", (
        _f("BUYHONEY_PAUSE_E1", "Pause après le 1er E", 0.05, 3.00, 0.05, "1re touche E"),
        _f("BUYHONEY_PAUSE_DOWN", "Pause après Bas", 0.05, 3.00, 0.05),
        _f("BUYHONEY_PAUSE_E2", "Pause après le 2e E", 0.05, 3.00, 0.05),
        _f("BUYHONEY_PAUSE_E3", "Pause après le 3e E", 0.05, 3.00, 0.05, "dernière touche"),
        _f("BUYHONEY_PAUSE_LOOP", "Pause entre 2 séquences", 0.0, 10.0, 0.1, "avant de recommencer"),
        _f("BUYHONEY_START_DELAY", "Délai avant départ", 0.0, 10.0, 1.0),
        _i("BUYHONEY_MAX_CYCLES", "Séquences maximum", 0, 99999, 10, "0 = illimité"),
    )),
    "grassdet": ("Herbes", (
        _f("GRASS_TILE_MIN_PCT", "Seuil d'une case (%)", 1.0, 30.0, 0.5, "monte : plus strict (herbes d'à côté)"),
        _f("GRASS_TILE_CORE", "Zone mesurée dans la case", 0.15, 0.45, 0.05, "±N case autour du centre"),
        _f("GRASS_MEMORY", "Mémoire entre captures", 0.0, 0.99, 0.05, "les croix clignotent"),
        _i("GRASS_SPARKLE_MIN_COUNT", "Croix minimum du nuage", 2, 30),
        _f("GRASS_MOVE_THRESH", "Seuil de mouvement", 0.5, 8.0, 0.5, "détection d'obstacle"),
    )),
    "grasscol": ("Couleur", (
        _i("GRASS_SPARKLE_VMIN", "Luminosité minimale", 60, 230, 5, "baisse-la si rien n'est vu"),
        _i("GRASS_SPARKLE_CONTRAST", "Contraste minimal", 10, 120, 5, "croix vs herbe autour"),
        _i("GRASS_HUE_MIN", "Teinte min", 0, 60, 1, "jaune pâle ≈ 28"),
        _i("GRASS_HUE_MAX", "Teinte max", 10, 90, 1),
        _i("GRASS_SAT_MIN", "Saturation min", 0, 200, 5, "exclut le blanc / beige"),
        _i("GRASS_SAT_MAX", "Saturation max", 50, 255, 5, "exclut le jaune vif"),
    )),
}

_BY_KEY = {p.key: p for _t, ps in SUBTABS.values() for p in ps}
_SAVED = {}                      # valeurs enregistrées (clé config -> valeur)


# ------------------------------------------------------------------ vitesse du jeu
# Pauses d'attente FIXES (réglées pour REF_SPEED). Les déplacements (TIME_K) sont gérés à part. RESET_CONFIRM_DELAY n'y est pas : legend_cfg lui applique déjà le facteur.
PAUSE_KEYS = ("EGG_TURN_SECONDS", "EGG_TALK_DELAY", "EGG_AFTER_TALK_SECONDS", "EGG_TALK_MAX_DELAY", "EGG_TALK_NOARROW_EXTRA", "EGG_PC_MSG_PAUSE_BEFORE",
              "EGG_PC_MSG_PAUSE_AFTER", "EGG_RECEIVED_EXTRA", "EGG_PC_MSG_WAIT", "EGG_DIALOG_WAIT", "RIDE_ARRIVAL_CHECK_SECONDS", "HATCH_QUESTION_DELAY",
              "HATCH_END_DELAY", "HATCH_FIRST_GAP", "HATCH_PRESS_MIN_GAP", "HATCH_QUESTION_WAIT", "HATCH_VERIFY_SECONDS", "HATCH_READY_MAX", "IV_KEY_DELAY",
              "IV_CLOSE_DELAY", "IV_MAX_WAIT", "IV_NOCHANGE_WAIT", "SHUNT_BATTLE_TIMEOUT", "GRASS_STEP_WAIT",
              "GRASS_FLEE_TIMEOUT", "HONEY_PAUSE_I", "HONEY_PAUSE_E1", "HONEY_PAUSE_E2", "HONEY_BATTLE_WAIT",
              "BUYHONEY_PAUSE_E1", "BUYHONEY_PAUSE_DOWN", "BUYHONEY_PAUSE_E2", "BUYHONEY_PAUSE_E3", "BUYHONEY_PAUSE_LOOP")
PAUSE_SEQS = ()   # [(touche, pause), ...]
_PAUSE_REF = {k: getattr(C, k) for k in PAUSE_KEYS if hasattr(C, k)}                  # valeurs « à REF_SPEED » (celles que tu règles et vois)
_SEQ_REF = {k: [tuple(x) for x in getattr(C, k)] for k in PAUSE_SEQS if hasattr(C, k)}
_derived_cache = []


def _derived():
    """Affectations de config.py qui dépendent de TIME_K (directement ou par chaîne), lues dans le code source de config.py :
    on les ré-évalue avec la nouvelle vitesse, donc aucune formule n'est dupliquée ici."""
    if not _derived_cache:
        try:
            with open(getattr(C, "SOURCE_FILE", C.__file__), encoding="utf-8") as f:      # dans l'exe : copie du source embarquée (voir EggBot.spec)
                tree = ast.parse(f.read())
        except (OSError, SyntaxError, AttributeError):
            return _derived_cache
        names = {"TIME_K"}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                if {n.id for n in ast.walk(node.value) if isinstance(n, ast.Name)} & names:
                    names.add(node.targets[0].id)
                    _derived_cache.append((node.targets[0].id, compile(ast.Expression(node.value), "<config>", "eval")))
    return _derived_cache


_tv_cache = {}


def _time_values(speed: int) -> dict:
    """Valeurs des durées de déplacement pour cette vitesse (sans les surcharges de config.json). Mis en cache par (vitesse, BASE_SPEED)."""
    ck = (speed, C.BASE_SPEED)
    if ck not in _tv_cache:
        _tv_cache[ck] = _compute_time_values(speed)
    return dict(_tv_cache[ck])


def _compute_time_values(speed: int) -> dict:
    ns = dict(vars(C))
    ns["GAME_SPEED"] = speed
    ns["TIME_K"] = ns["BASE_SPEED"] / speed
    vals = {"TIME_K": ns["TIME_K"]}
    for name, code in _derived():
        ns[name] = vals[name] = eval(code, ns)
    return vals


def speed() -> int:
    return int(C.GAME_SPEED)


def pause_factor() -> float:
    """x4 -> 1.0 ; x2 -> 2.0 ; x1 -> 4.0 (0 = option désactivée : 1.0)."""
    return float(C.REF_SPEED) / max(1, speed()) if getattr(C, "SPEED_SCALE_PAUSES", True) else 1.0


def apply_pauses() -> None:
    """Envoie au bot les pauses fixes adaptées à la vitesse actuelle (référence x facteur)."""
    f = pause_factor()
    for k, ref in _PAUSE_REF.items():
        _propagate(k, round(ref * f, 4))
    for k, seq in _SEQ_REF.items():
        _propagate(k, [(key, round(p * f, 4)) for key, p in seq])
    legend_cfg.set_factor(f)


def set_speed(n: int) -> None:
    """Change la vitesse du jeu EN DIRECT : durées de déplacement recalculées, pauses adaptées, réglage enregistré."""
    n = max(1, min(8, int(n)))
    with _lock:
        vals = _time_values(n)
        over = C._read_json("config.json")                       # un réglage écrit à la main dans config.json garde sa valeur
        for k in list(vals):
            if k in over:
                vals[k] = over[k]
        for k, v in vals.items():
            _propagate(k, v)
        _propagate("GAME_SPEED", n)
        _apply_saved("GAME_SPEED", n)
        for k in [k for k in _SAVED if k in _BY_KEY and _BY_KEY[k].scaled]:   # durées réglées à la main pour l'ancienne vitesse
            _SAVED.pop(k, None)
        _save_file()
        apply_pauses()
        _bump_version()


# ------------------------------------------------------------------ valeurs par défaut
_LITERAL_DEFAULTS = {"GAME_SPEED": 4, "EGGS_PER_BATCH": 5}      # lus tôt dans config.py à travers config.json : on connaît le vrai défaut
_RT_DEFAULTS = {"fly_menu": False}                               # interrupteurs RUNTIME : tout le reste vaut True par défaut


def _default_of(key):
    v = _raw_default(key)
    return round(v, 4) if isinstance(v, float) else v      # 0.6 * 0.75 = 0.44999999... : même arrondi que les valeurs saisies


def _raw_default(key):
    if _BY_KEY[key].scaled and key not in ("lc:scale",):
        tv = _time_values(speed())
        if key in tv:
            return tv[key]
    if key.startswith("lc:"):
        return legend_cfg._defaults()[_name(key)]
    if key.startswith("rt:"):
        return _RT_DEFAULTS.get(_name(key), True)
    return _LITERAL_DEFAULTS.get(key, getattr(C, "DEFAULTS", {}).get(key, getattr(C, key, None)))


def _name(key: str) -> str:
    return key.split(":", 1)[1] if ":" in key else key


def spec(key: str) -> P:
    return _BY_KEY[key]


def version() -> int:
    return _version


def _bump_version() -> None:
    global _version
    _version += 1


# ------------------------------------------------------------------ lecture
def get(key: str):
    v = _get(key)
    return round(v, 4) if isinstance(v, float) else v


def _get(key: str):
    if key in _PAUSE_REF:
        return _PAUSE_REF[key]                                   # valeur « à x4 » (le bot reçoit celle multipliée par le facteur)
    if key.startswith("rt:"):
        n = _name(key)
        return bool(C.RUNTIME.get(n, _default_of(key)))
    if key.startswith("lc:"):
        return legend_cfg.snapshot(raw=True)[_name(key)]
    if _BY_KEY[key].restart and key in _SAVED:
        return _SAVED[key]                                      # valeur en attente du prochain lancement
    return getattr(C, key)


def default(key: str):
    return _default_of(key)


def is_modified(key: str) -> bool:
    if key.endswith(":stats"):
        return bool(legend_cfg.snapshot()["stats"])
    return get(key) != default(key)


def pending_restart(key: str) -> bool:
    p = _BY_KEY.get(key)
    return bool(p and p.restart and key in _SAVED and _SAVED[key] != getattr(C, key, None))


def fmt(key: str) -> str:
    p, v = _BY_KEY[key], get(key)
    if p.kind == "bool":
        return "oui" if v else "non"
    if p.kind == "float":
        return f"{v:.{p.decimals}f}"
    return str(v)


# ------------------------------------------------------------------ écriture
def _propagate(key: str, val) -> None:
    """Écrit la valeur dans config ET dans chaque module eggbot qui l'a copiée à l'import."""
    setattr(C, key, val)
    for name, mod in list(sys.modules.items()):
        if mod is None or not (name.startswith("eggbot") or name in ("__main__", "egg_bot")):
            continue
        d = getattr(mod, "__dict__", None)
        if d is not None and key in d:
            d[key] = val


def _save_file() -> None:
    try:
        tmp = FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_SAVED, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, FILE)
    except OSError:
        pass


def _clamp(p: P, v):
    if p.kind == "bool":
        return bool(v)
    if p.kind == "choice":
        return v if v in p.lo else p.lo[0]
    v = max(p.lo, min(p.hi, v))
    return int(round(v)) if p.kind == "int" else round(float(v), 4)


def set_value(key: str, value) -> None:
    p = _BY_KEY[key]
    with _lock:
        val = _clamp(p, value)
        if key == "GAME_SPEED":
            set_speed(val)
            return
        if key.startswith("rt:"):
            C.RUNTIME[_name(key)] = val
        elif key.startswith("lc:"):
            legend_cfg.set_value(_name(key), val)
        elif p.restart:
            _apply_saved(key, val)
        elif key in _PAUSE_REF:                                  # pause fixe : on garde la valeur « x4 », le bot reçoit valeur x facteur
            _PAUSE_REF[key] = val
            _propagate(key, round(val * pause_factor(), 4))
            _apply_saved(key, val)
        else:
            _propagate(key, val)
            _apply_saved(key, val)
            if key == "SPEED_SCALE_PAUSES":
                apply_pauses()
        _bump_version()


def _apply_saved(key: str, val) -> None:
    if val == _default_of(key):
        _SAVED.pop(key, None)
    else:
        _SAVED[key] = val
    _save_file()


def bump(key: str, direction: int, mult: int = 1) -> None:
    p = _BY_KEY[key]
    if p.kind in ("int", "float"):
        set_value(key, get(key) + direction * p.step * mult)


def toggle(key: str) -> None:
    set_value(key, not get(key))


def cycle(key: str) -> None:
    p = _BY_KEY[key]
    if p.kind == "choice":
        opts = list(p.lo)
        cur = get(key)
        set_value(key, opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else opts[0])


def reset(key: str) -> None:
    if key.endswith(":stats"):
        legend_cfg.clear_stats()
        _bump_version()
        return
    set_value(key, _default_of(key))


def reset_tab(tab: str) -> None:
    for p in SUBTABS[tab][1]:
        reset(p.key)


def reset_all() -> None:
    for p in list(_BY_KEY.values()):
        if not p.key.startswith("rt:"):
            reset(p.key)
    _SAVED.clear()
    _save_file()
    _bump_version()


def keys_for(tabs) -> list:
    return [p.key for t in tabs for p in SUBTABS[t][1]]


def _load_saved() -> None:
    try:
        with open(FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            _SAVED.update({k: v for k, v in data.items() if k in _BY_KEY and not k.startswith(("rt:", "lc:"))})
    except (OSError, ValueError):
        pass


_load_saved()
apply_pauses()
