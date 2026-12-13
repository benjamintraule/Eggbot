"""Catalogue des modes : UNE seule liste, utilisée par le HUD (ui/) et par egg_bot.py.

Pour ajouter un mode : une ligne dans MODES (+ son runner dans egg_bot.RUNNERS, + ses réglages dans settings.SUBTABS).
Pour ajouter un test / outil sans réglages : une ligne dans TOOLS (+ sa fonction dans egg_bot.TOOL_FUNCS).
  group  : onglet du HUD où le mode apparaît (egg / hunt / tools)
  eggs   : True = la barre « ÉQUIPE » (oeufs) est affichée pendant ce mode. Faux pour les chasses : elles affichent un compteur de rencontres.
  count  : libellé du compteur du menu (nombre d'oeufs...) ou None si le mode n'en a pas besoin
  tabs   : sous-onglets de réglages (clés de settings.SUBTABS) montrés sur la page du mode ; () = pas de réglages, un clic lance directement
L'onglet SYSTÈME n'a pas de liste : il affiche directement les options et raccourcis (ui/bar.py, menu Outils).
"""
from collections import namedtuple

Mode = namedtuple("Mode", "id title sub group eggs count tabs")

GROUPS = (
    ("egg", "ÉLEVAGE"),
    ("hunt", "CHASSE"),
    ("tools", "TEST/OUTILS"),
    ("sys", "SYSTÈME"),
)

_EGG_TABS = ("eggs", "ride", "watch", "talk", "hatch")

MODES = (
    # ---------- ÉLEVAGE
    Mode("happy", "Bonheur", "Allers-retours seuls pour monter le bonheur", "egg", False, "Dizaines de points", ("happy", "ride")),
    Mode("express", "Breed express", "Contrôle sur place, Ctrl+R si raté", "egg", True, None, ("iv",) + _EGG_TABS + ("reset",)),
    Mode("shinyexp", "Breed shiny express", "Comme express, mais shiny seulement (pas d'IV)", "egg", True, None, ("shinyhud",) + _EGG_TABS + ("reset",)),
    # ---------- CHASSE
    Mode("shinyhunt", "Chasse shiny légendaire", "E jusqu'au combat puis étoile ; sinon Ctrl+R", "hunt", False, None, ("shuntstart", "shunt", "reset")),
    Mode("honey", "Chasse herbes miel", "I, E, E puis étoile en combat ; sinon FUITE et on recommence", "hunt", False, None, ("honey", "honeyflee", "reset", "shunt")),
    # ---------- TEST / OUTILS : modes avec réglages
    Mode("iv", "Check IV", "Lit les IV et le sexe de tes Pokémon éclos", "tools", False, None, ("iv",)),
    Mode("buyhoney", "Achat miel", "E, Bas, E, E en boucle (pauses réglables), sans bouger", "tools", False, None, ("buyhoney",)),
)

# Tests et outils SANS réglages : id -> (titre, sous-titre, rubrique). Un clic sur la ligne les lance (plus besoin d'ouvrir une console).
# Les résultats s'affichent dans le cadre « RÉSULTAT » de l'onglet. Les fonctions sont dans egg_bot.TOOL_FUNCS.
# rubrique -> (nom de l'onglet-puce, texte d'aide). « mods » = les modes de l'onglet qui ont leurs propres réglages (Check IV, Test route du Centre...).
TOOLS = {
    "t_selftest": ("Capture + touches", "La capture n'est pas noire et les touches arrivent dans le jeu", "read"),
    "t_scale": ("Échelle de l'écran", "Près de la pension : le jeu est-il vu à la bonne taille ?", "read"),
    "t_iv": ("Lecture des IV (page Stats)", "Page « IV ET EV » affichée : stats à 31 + valeur de chaque barre", "read"),
    "t_gender": ("Sexe + shiny (1re page du résumé)", "1re page du résumé affichée : ♂ / ♀ et étoile", "read"),
    "t_shiny": ("Shiny (page Résumé)", "Page Résumé affichée : étoile shiny ou non", "read"),
    "t_hudshiny": ("Étoiles de l'équipe (HUD du jeu)", "Carte en jeu : étoiles shiny dans l'équipe (Breed shiny express)", "read"),
    "t_speed": ("Vitesse du jeu (badge x2/x3/x4)", "Carte en jeu : lit le badge sous l'équipe (aucun badge = x1) + image debug de la zone", "read"),
    "t_star": ("Étoile shiny en combat", "Écran de COMBAT affiché : étoile + menu de combat", "read"),
    "t_oh": ("Texte « Oh ? » (éclosion)", "Boîte « Oh ? » affichée : le bot la voit-il ?", "read"),
    "t_honey": ("Séquence miel (I, E, E)", "Joue I, E, E une fois, sans fuir", "read"),
    "t_where": ("Position du monsieur", "Mesure où le bot voit le monsieur de la pension", "read"),
    "t_rec": ("Enregistrer : trajet du monsieur", "F10 pour démarrer / arrêter l'enregistrement", "calib"),
    "t_rec_return": ("Enregistrer : retour du monsieur", "F10 pour démarrer / arrêter l'enregistrement", "calib"),
}
MODES = MODES + tuple(Mode(tid, t, s, "tools", False, None, ()) for tid, (t, s, _sec) in TOOLS.items())

_BY_ID = {m.id: m for m in MODES}


def get(mode_id):
    return _BY_ID.get(mode_id)


def in_group(group: str) -> list:
    return [m for m in MODES if m.group == group]


def tools_in_section(section: str) -> list:
    """Modes de l'onglet TEST/OUTILS rangés dans une rubrique (id, titre, sous-titre)."""
    return [(tid, t, s) for tid, (t, s, sec) in TOOLS.items() if sec == section]


def is_tool(mode_id) -> bool:
    """Vrai pour tout ce qui se lance depuis l'onglet TEST/OUTILS (tests, outils, Check IV, Test route du Centre, Achat miel)."""
    m = _BY_ID.get(mode_id)
    return bool(m and m.group == "tools")


def display_name(mode_id: str, n: int = 0, points_per_count: int = 10) -> str:
    """Texte du statut « En cours : ... »."""
    return {"happy": f"Bonheur (+{n * points_per_count} points)"}.get(mode_id) or (_BY_ID[mode_id].title if mode_id in _BY_ID else mode_id)


def log_name(mode_id: str) -> str:
    """Nom court écrit dans le journal de session."""
    return _BY_ID[mode_id].title if mode_id in _BY_ID else mode_id
