"""Couleurs du HUD. T = couleurs du thème courant (dict modifié SUR PLACE par apply_theme : tous les modules qui ont importé T voient le
changement). 11 thèmes dans Outils > Affichage : Néon + 10 thèmes aux couleurs de Pokémon (mémorisé dans hub_pos.json ; inconnu = Néon).
Chaque thème donne aussi le dégradé d'accent acc1 -> acc2 (puces actives, interrupteurs, barre de progression)."""

T = {"key": "#010203"}        # « key » = couleur rendue transparente autour du HUD (ne change jamais) ; le reste vient du thème

_C = {"red": "#f87171", "green": "#4ade80", "amber": "#fbbf24", "blue": "#60a5fa", "on_acc": "#ffffff"}      # couleurs communes (thèmes sombres)
_L = {"red": "#b91c1c", "green": "#15803d", "amber": "#b45309", "blue": "#1d4ed8", "on_acc": "#ffffff"}      # thèmes clairs : plus foncées
THEMES = {
    "neon": {**_C, "name": "Néon",
             "bg": "#0e0c1d", "panel": "#141129", "row": "#1b1734", "row_hi": "#251f45", "line": "#2f2856",
             "text": "#f2effe", "dim": "#a29cc6", "faint": "#625c88", "track": "#2a2550", "acc1": "#a78bfa", "acc2": "#f472b6", "timer": "#c4b5fd"},
    # ---- thèmes inspirés des Pokémon (couleurs seulement)
    "pikachu": {**_C, "name": "Pikachu", "on_acc": "#1d1a0e",
                "bg": "#16130a", "panel": "#1d1a0e", "row": "#272212", "row_hi": "#332c17", "line": "#3d3518",
                "text": "#fff8db", "dim": "#c9bb85", "faint": "#7d7246", "track": "#3a331a", "acc1": "#facc15", "acc2": "#f97316", "timer": "#fde047"},
    "dracaufeu": {**_C, "name": "Dracaufeu",
                  "bg": "#0f1420", "panel": "#141b2b", "row": "#1b2438", "row_hi": "#232f48", "line": "#2c3a58",
                  "text": "#fff1e6", "dim": "#a9b4cc", "faint": "#5f6b86", "track": "#26324c", "acc1": "#f97316", "acc2": "#facc15", "timer": "#fdba74"},
    "tortank": {**_C, "name": "Tortank",
                "bg": "#071827", "panel": "#0b2034", "row": "#0f2a44", "row_hi": "#143656", "line": "#1e4468",
                "text": "#e8f4ff", "dim": "#9cc2e0", "faint": "#587d9b", "track": "#163a5c", "acc1": "#38bdf8", "acc2": "#a78b5a", "timer": "#7dd3fc"},
    "bulbizarre": {**_C, "name": "Bulbizarre",
                   "bg": "#0a1a17", "panel": "#0e221e", "row": "#132d27", "row_hi": "#193a33", "line": "#21483f",
                   "text": "#e9fbf4", "dim": "#97c9b8", "faint": "#557f71", "track": "#1b4037", "acc1": "#2dd4bf", "acc2": "#f472b6", "timer": "#5eead4"},
    "ectoplasma": {**_C, "name": "Ectoplasma",
                   "bg": "#120a1c", "panel": "#180e25", "row": "#211433", "row_hi": "#2b1a42", "line": "#382354",
                   "text": "#f5ecff", "dim": "#b39ccf", "faint": "#6d5888", "track": "#2e1d46", "acc1": "#a855f7", "acc2": "#ef4444", "timer": "#d8b4fe"},
    "mewtwo": {**_C, "name": "Mewtwo",
               "bg": "#17141f", "panel": "#1d1927", "row": "#262133", "row_hi": "#302a40", "line": "#3b344f",
               "text": "#f7f3ff", "dim": "#bdb2d6", "faint": "#77708f", "track": "#352e48", "acc1": "#c4b5fd", "acc2": "#8b5cf6", "timer": "#ddd6fe"},
    "rayquaza": {**_C, "name": "Rayquaza",
                 "bg": "#050f0b", "panel": "#081610", "row": "#0c2017", "row_hi": "#112b1f", "line": "#173727",
                 "text": "#ecfdf3", "dim": "#8fc7a8", "faint": "#4d7a61", "track": "#123324", "acc1": "#10b981", "acc2": "#fbbf24", "timer": "#34d399"},
    "lugia": {**_L, "name": "Lugia",
              "bg": "#e9eef5", "panel": "#f5f8fc", "row": "#e3e9f2", "row_hi": "#d7e0ec", "line": "#c8d3e2",
              "text": "#1e293b", "dim": "#55657d", "faint": "#8c9ab0", "track": "#d3dce9", "acc1": "#2563eb", "acc2": "#60a5fa", "timer": "#55657d"},
    "pokeball": {**_L, "name": "Poké Ball",
                 "bg": "#f4f4f5", "panel": "#ffffff", "row": "#f1f1f3", "row_hi": "#e6e6ea", "line": "#d4d4d8",
                 "text": "#18181b", "dim": "#52525b", "faint": "#a1a1aa", "track": "#e4e4e7", "acc1": "#dc2626", "acc2": "#dc2626", "timer": "#52525b"},
    "shiny": {**_C, "name": "Shiny doré", "on_acc": "#1b170d",
              "bg": "#14110a", "panel": "#1b170d", "row": "#252013", "row_hi": "#302918", "line": "#3d341d",
              "text": "#fff9e8", "dim": "#cbbd92", "faint": "#7e7350", "track": "#3a3220", "acc1": "#fde68a", "acc2": "#d97706", "timer": "#fcd34d"},
}
THEME_ORDER = ("neon", "pikachu", "dracaufeu", "tortank", "bulbizarre", "ectoplasma", "mewtwo", "rayquaza", "lugia", "pokeball", "shiny")
CURRENT = {"theme": None}


def apply_theme(name) -> str:
    """Applique un thème. Retourne le nom réellement appliqué (neon si inconnu)."""
    name = name if name in THEMES else "neon"
    T.update({k: v for k, v in THEMES[name].items() if k != "name"})
    CURRENT["theme"] = name
    return name


def acc():
    """Dégradé d'accent du thème courant (acc1, acc2)."""
    return T["acc1"], T["acc2"]


def lerp(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


apply_theme("neon")           # couleurs valides dès l'import (le HUD applique ensuite le thème enregistré)
