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
# ---- thèmes « récompense » : débloqués par le niveau du profil de chasseur shiny (onglet Profil du tracker)
THEMES.update({
    "aurore": {**_C, "name": "Aurore boréale", "bg": "#061416", "panel": "#0a1d20", "row": "#0f282c", "row_hi": "#14343a", "line": "#1d4249",
               "text": "#e8fffb", "dim": "#93cfc6", "faint": "#56857e", "track": "#15383d", "acc1": "#34d399", "acc2": "#a78bfa", "timer": "#6ee7b7"},
    "sakura": {**_C, "name": "Sakura", "bg": "#1a0f14", "panel": "#22131a", "row": "#2c1922", "row_hi": "#38202c", "line": "#462837",
               "text": "#fff0f6", "dim": "#e3aac4", "faint": "#94647b", "track": "#3e2331", "acc1": "#f9a8d4", "acc2": "#fde68a", "timer": "#fbcfe8"},
    "givre": {**_C, "name": "Givre", "bg": "#0b1220", "panel": "#101a2c", "row": "#16233a", "row_hi": "#1d2d4a", "line": "#27395c",
              "text": "#f0f9ff", "dim": "#a5c8e6", "faint": "#62809e", "track": "#1d3150", "acc1": "#bae6fd", "acc2": "#818cf8", "timer": "#e0f2fe"},
    "lave": {**_C, "name": "Lave", "bg": "#160805", "panel": "#1f0c07", "row": "#2b110a", "row_hi": "#38160d", "line": "#4a1d11",
             "text": "#fff1e8", "dim": "#e8a98a", "faint": "#996152", "track": "#40190e", "acc1": "#f97316", "acc2": "#dc2626", "timer": "#fdba74"},
    "abysses": {**_C, "name": "Abysses", "bg": "#030712", "panel": "#06101f", "row": "#0a182c", "row_hi": "#0f2139", "line": "#152c4a",
                "text": "#e0f2fe", "dim": "#7fb2d6", "faint": "#46708f", "track": "#0e2440", "acc1": "#22d3ee", "acc2": "#1d4ed8", "timer": "#67e8f9"},
    "emeraude": {**_C, "name": "Émeraude", "bg": "#04140c", "panel": "#071d12", "row": "#0b2819", "row_hi": "#103421", "line": "#16442b",
                 "text": "#ecfdf5", "dim": "#8fd1b0", "faint": "#4f8a6c", "track": "#0f3a24", "acc1": "#10b981", "acc2": "#bef264", "timer": "#6ee7b7"},
    "galaxie": {**_C, "name": "Galaxie", "bg": "#0a0618", "panel": "#100a24", "row": "#170f33", "row_hi": "#201544", "line": "#2c1d5c",
                "text": "#f5f3ff", "dim": "#b9acec", "faint": "#7466a8", "track": "#251a50", "acc1": "#c084fc", "acc2": "#22d3ee", "timer": "#e9d5ff"},
    "couchant": {**_C, "name": "Coucher de soleil", "bg": "#170b12", "panel": "#21101a", "row": "#2d1623", "row_hi": "#3a1c2d", "line": "#4b2439",
                 "text": "#fff1f2", "dim": "#f0a9b8", "faint": "#a06473", "track": "#43202f", "acc1": "#fb7185", "acc2": "#fbbf24", "timer": "#fda4af"},
    "ormassif": {**_C, "name": "Or massif", "on_acc": "#1a1405", "bg": "#120e04", "panel": "#1a1407", "row": "#241c0b", "row_hi": "#30250f",
                 "line": "#403114", "text": "#fffbeb", "dim": "#e5cf8f", "faint": "#998753", "track": "#3a2d12", "acc1": "#fcd34d",
                 "acc2": "#b45309", "timer": "#fde68a"},
    "ombre": {**_C, "name": "Ombre", "bg": "#050505", "panel": "#0c0c0f", "row": "#131318", "row_hi": "#1b1b22", "line": "#26262f",
              "text": "#f4f4f5", "dim": "#a1a1aa", "faint": "#63636e", "track": "#1f1f27", "acc1": "#e11d48", "acc2": "#7c3aed", "timer": "#fda4af"},
    "chroma": {**_C, "name": "Néon chroma", "bg": "#05010d", "panel": "#0b0418", "row": "#120726", "row_hi": "#1a0b36", "line": "#260f4f",
               "text": "#fdf4ff", "dim": "#d8a6f0", "faint": "#8a5fa8", "track": "#200c42", "acc1": "#f0abfc", "acc2": "#22d3ee", "timer": "#f5d0fe"},
    "diamant": {**_L, "name": "Diamant", "bg": "#eef4fb", "panel": "#f8fbff", "row": "#e7eff9", "row_hi": "#dbe7f5", "line": "#c9d9ec",
                "text": "#0f2742", "dim": "#4a6688", "faint": "#8aa2bf", "track": "#d4e2f2", "acc1": "#3b82f6", "acc2": "#06b6d4", "timer": "#4a6688"},
    "platine": {**_C, "name": "Platine", "bg": "#101214", "panel": "#171a1d", "row": "#1f2327", "row_hi": "#282d32", "line": "#353b42",
                "text": "#f8fafc", "dim": "#c3cbd4", "faint": "#7b8691", "track": "#2b3137", "acc1": "#e2e8f0", "acc2": "#94a3b8", "timer": "#e2e8f0"},
    "legende": {**_C, "name": "Légende", "on_acc": "#1a1405", "bg": "#0c0816", "panel": "#130d22", "row": "#1b1330", "row_hi": "#251a40",
                "line": "#33245a", "text": "#fffaf0", "dim": "#e9d6a8", "faint": "#9a8562", "track": "#2a1d4a", "acc1": "#fde047",
                "acc2": "#f472b6", "timer": "#fde68a"},
})


def _gen_theme(name, h1, h2, sat=0.75, dark=True):
    """Thème complet fabriqué à partir de deux teintes (0-1) : fond très sombre teinté, accents vifs."""
    import colorsys

    def c(h, s, l):
        r, g, b = colorsys.hls_to_rgb(h % 1.0, l, s)
        return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))
    if dark:
        return {**_C, "name": name, "bg": c(h1, 0.45, 0.05), "panel": c(h1, 0.42, 0.075), "row": c(h1, 0.38, 0.105),
                "row_hi": c(h1, 0.36, 0.14), "line": c(h1, 0.35, 0.19), "text": c(h1, 0.6, 0.95), "dim": c(h1, 0.35, 0.72),
                "faint": c(h1, 0.22, 0.46), "track": c(h1, 0.36, 0.16), "acc1": c(h1, sat, 0.66), "acc2": c(h2, sat, 0.6),
                "timer": c(h1, sat, 0.8)}
    return {**_L, "name": name, "bg": c(h1, 0.4, 0.93), "panel": c(h1, 0.5, 0.97), "row": c(h1, 0.35, 0.91), "row_hi": c(h1, 0.35, 0.86),
            "line": c(h1, 0.3, 0.8), "text": c(h1, 0.5, 0.15), "dim": c(h1, 0.25, 0.38), "faint": c(h1, 0.18, 0.6),
            "track": c(h1, 0.3, 0.84), "acc1": c(h1, sat, 0.45), "acc2": c(h2, sat, 0.5), "timer": c(h1, 0.25, 0.38)}


# thèmes des hauts niveaux (101 à 1000) : (clé, nom, niveau, teinte 1, teinte 2, saturation, sombre)
_HIGH = (("nebuleuse", "Nébuleuse", 110, 0.78, 0.92, 0.8, True), ("corail", "Corail", 130, 0.02, 0.10, 0.85, True),
         ("menthe", "Menthe givrée", 150, 0.45, 0.55, 0.7, True), ("eclipse", "Éclipse", 175, 0.08, 0.75, 0.9, True),
         ("lagon", "Lagon", 200, 0.50, 0.42, 0.8, True), ("volcan", "Volcan", 225, 0.0, 0.07, 0.95, True),
         ("lilas", "Lilas", 250, 0.75, 0.85, 0.6, False), ("orage", "Orage", 275, 0.6, 0.14, 0.9, True),
         ("jungle", "Jungle", 300, 0.33, 0.20, 0.8, True), ("cerise", "Cerise", 330, 0.95, 0.05, 0.85, True),
         ("polaire", "Nuit polaire", 360, 0.55, 0.48, 0.6, True), ("ambre", "Ambre", 390, 0.10, 0.03, 0.9, True),
         ("saphir", "Saphir", 420, 0.62, 0.70, 0.85, True), ("rubis", "Rubis", 450, 0.98, 0.90, 0.85, True),
         ("opale", "Opale", 480, 0.52, 0.85, 0.6, False), ("emeraude2", "Émeraude royale", 510, 0.38, 0.13, 0.85, True),
         ("cosmique", "Cosmique", 550, 0.72, 0.50, 0.95, True), ("solaire", "Éruption solaire", 600, 0.07, 0.15, 1.0, True),
         ("abime", "Abîme", 650, 0.68, 0.98, 0.9, True), ("tenebres", "Ténèbres", 666, 0.0, 0.8, 0.9, True),
         ("perle", "Perle", 700, 0.6, 0.9, 0.35, False), ("dragon", "Dragon céleste", 750, 0.33, 0.12, 0.9, True),
         ("hyperespace", "Hyperespace", 800, 0.85, 0.55, 1.0, True), ("prisme", "Prisme", 850, 0.0, 0.5, 1.0, True),
         ("aube", "Aube divine", 900, 0.12, 0.92, 0.9, False), ("infini", "Infini", 950, 0.75, 0.45, 1.0, True),
         ("divin", "Divin chromatique", 1000, 0.13, 0.83, 1.0, True))
THEMES.update({k: _gen_theme(n, h1, h2, sat, dk) for k, n, _lv, h1, h2, sat, dk in _HIGH})

# (clé, niveau de chasseur requis) : l'ordre d'affichage dans Outils > Affichage, après les thèmes de base
REWARD_THEMES = (("aurore", 3), ("sakura", 6), ("givre", 9), ("lave", 13), ("abysses", 17), ("emeraude", 21), ("galaxie", 26),
                 ("couchant", 31), ("ormassif", 38), ("ombre", 45), ("chroma", 55), ("diamant", 65), ("platine", 80), ("legende", 100)) \
    + tuple((k, lv) for k, _n, lv, *_r in _HIGH)
REWARD_LEVEL = dict(REWARD_THEMES)
THEME_ORDER = ("neon", "pikachu", "dracaufeu", "tortank", "bulbizarre", "ectoplasma", "mewtwo", "rayquaza", "lugia", "pokeball", "shiny") \
    + tuple(k for k, _lv in REWARD_THEMES)


def theme_locked(name) -> int:
    """Niveau de chasseur encore requis pour ce thème (0 = disponible). Les thèmes de base sont toujours disponibles."""
    need = REWARD_LEVEL.get(name, 0)
    if not need:
        return 0
    try:
        from .. import tracker
        return 0 if tracker.hunter_level() >= need else need
    except Exception:
        return need
CURRENT = {"theme": None}


def apply_theme(name) -> str:
    """Applique un thème. Retourne le nom réellement appliqué (neon si inconnu, ou si c'est un thème récompense pas encore débloqué)."""
    name = name if name in THEMES else "neon"
    if name in REWARD_LEVEL and theme_locked(name):
        name = "neon"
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
