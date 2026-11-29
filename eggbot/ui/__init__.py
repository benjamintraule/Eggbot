"""Interface : UN SEUL bloc « BREED HUB », organisé en GROUPES colorés (ÉLEVAGE · CHASSE · IV · SYSTÈME).

  - En haut, toujours visible : état, chrono, et une carte qui dépend du mode : progression + rangée des OEUFS pour l'élevage,
    gros compteur de RENCONTRES pour les chasses (aucun oeuf), progression simple pour le reste.
  - Onglets de groupes -> liste des modes -> clic sur un mode = page de ses RÉGLAGES (sous-onglets), modifiables pendant que le bot tourne.
  - En bas, toujours visible : Pause / Stop / Quitter.

Fichiers :  theme.py (couleurs) · draw.py (dessin) · hub.py (données + fenêtre) · view.py (en-tête, cartes, clics) · pages.py (pages).
La fenêtre ne prend jamais le focus du jeu. Glisse l'en-tête pour la déplacer (position mémorisée, double-clic = retour au coin d'origine).
Compatibilité : mêmes fonctions qu'avant pour le reste du bot (ui_set, ui_eggs, ui_party, print, ModeMenu(...).choose()).
"""
import sys
import time

from ..config import *      # noqa: F401,F403
from ..logger import log
from ..winio import PAUSE_KEY, _pause_listeners, is_paused
from .. import modes, settings
from .hub import Hub

_print = print

RUNTIME.setdefault("auto_iv", True)
RUNTIME.setdefault("egg_screen", globals().get("EGG_COUNT_SCREEN", True))
RUNTIME.setdefault("fly_menu", globals().get("IV_FLY_MENU", False))   # Pokémon qui connaît Vol : « Résumé » est la 2e entrée du menu


# ------------------------------------------------------------------ compatibilité : l'ancien menu
class ModeMenu:
    """Ancienne API du menu : le choix des modes se fait maintenant depuis le HUD. choose() attend un clic sur un mode."""
    W = Hub.W
    MODES = modes.MODES

    def __init__(self, default_count: int):
        if _hub is None:
            raise RuntimeError("HUD indisponible")
        _hub.count = max(1, int(default_count))

    @property
    def _busy(self):
        return _hub._busy

    @_busy.setter
    def _busy(self, val):
        _hub._busy = val

    @property
    def _status(self):
        return _hub._status

    @_status.setter
    def _status(self, val):
        _hub._status = val

    def choose(self):
        return _hub.choose()


# ------------------------------------------------------------------ API globale
_hub = None
if OVERLAY_ENABLED or MENU_ENABLED:
    try:
        _hub = Hub(alpha=OVERLAY_ALPHA, anchor_title=WINDOW_TITLE if OVERLAY_ANCHOR_TO_GAME else None, corner=OVERLAY_CORNER,
                   margin=OVERLAY_MARGIN, y_offset=OVERLAY_Y_OFFSET, pos=OVERLAY_POS, default_count=HATCH_ONLY_COUNT)
    except Exception as _e:
        _print(f"(HUD indisponible : {_e})")
_overlay = _iv_overlay = _targets_panel = _hub          # anciens noms, au cas où un autre module les utilise


def ui_eggs(collecting: bool, in_party: int, target: int) -> None:
    """Phase du Breed total : collecting=True : les oeufs se remplissent à mesure qu'ils sont pris (« RÉCUPÉRATION ») ;
    collecting=False : compte les éclosions de la série (« ÉCLOSIONS »). À appeler à chaque changement du nombre d'oeufs."""
    if collecting:
        ui_set(phase="collect", p_value=max(0, in_party), p_total=target)
    else:
        ui_set(phase="hatch", p_value=max(0, target - in_party), p_total=target)


def ui_party(read, counted, target, note: str = "") -> None:
    """Oeufs de l'équipe affichés dans le HUD : read = lu à l'écran (None si illisible), counted = compte du bot. note = message court
    (ex. « corrigé : 5 → 4 ») affiché quelques secondes."""
    kw = {"party_read": read, "party_counted": counted, "party_target": target}
    if note:
        kw.update(party_note=note, party_note_t=time.time())
    if _hub is not None:
        _hub.set(**kw)


def ui_set(**kw) -> None:
    """Met à jour le HUD (sans effet s'il est désactivé)."""
    if kw.get("state") == "run" and is_paused():
        kw.pop("state")                    # le HUD reste sur « En pause » tant que le bot est en pause
    if _hub is not None:
        _hub.set(**kw)


def _console_print(*args, **kwargs) -> None:
    """print() qui ne plante JAMAIS sur un caractère que la console Windows (cp1252) ne sait pas écrire (★, ♂...) : il est remplacé par « ? »."""
    try:
        _print(*args, **kwargs)
    except UnicodeEncodeError:
        enc = getattr(kwargs.get("file") or sys.stdout, "encoding", None) or "ascii"
        try:
            _print(*[str(a).encode(enc, "replace").decode(enc) for a in args], **kwargs)
        except Exception:
            pass
    except (OSError, ValueError, AttributeError):          # pas de console (exe sans fenêtre) : on ignore
        pass


def print(*args, **kwargs):              # noqa: A001 - affiche aussi dans le HUD et dans le journal
    _console_print(*args, **kwargs)
    text = kwargs.get("sep", " ").join(str(a) for a in args)
    log(text)
    if _hub is not None:
        _hub.add(text)


# ------------------------------------------------------------------ pause / reprise : branchement du HUD
_pause_saved = {}


def _on_pause_change(paused: bool) -> None:
    """Appelée par winio à chaque pause / reprise (bouton du HUD ou touche PAUSE_KEY)."""
    log("Pause" if paused else "Reprise")
    if _hub is None:
        return
    if paused:
        _pause_saved["title"] = _hub._s.get("title", "En cours")
        ui_set(state="pause", title="En pause", action=f"Clique sur Reprendre (ou {PAUSE_KEY.upper()}) pour continuer")
    else:
        ui_set(state="run", title=_pause_saved.get("title", "En cours"), action="Reprise...")


_pause_listeners.append(_on_pause_change)
