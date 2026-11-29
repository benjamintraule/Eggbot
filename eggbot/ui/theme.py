"""Couleurs du HUD. Chaque GROUPE a sa couleur d'accent (dégradé de 2 teintes) : émeraude = élevage, ambre = chasse,
violet = test / outils, bleu ciel = système. Le panneau prend la couleur du groupe affiché ; la barre de progression prend celle du mode en cours."""

T = {
    "key": "#010203",          # couleur rendue transparente (coins arrondis)
    "bg": "#0b0f14", "panel": "#111820", "row": "#161e29", "row_hi": "#1e2837", "line": "#27344a",
    "text": "#e9eef6", "dim": "#8c9bb2", "faint": "#4f5d73",
    "red": "#ef4444", "green": "#4ade80", "amber": "#fbbf24", "blue": "#60a5fa",
}

# groupe -> (teinte 1, teinte 2)
GROUP_COLORS = {
    "egg": ("#34d399", "#2dd4bf"),      # émeraude -> turquoise
    "hunt": ("#fbbf24", "#fb923c"),     # ambre -> orange
    "tools": ("#a78bfa", "#f472b6"),    # violet -> rose
    "sys": ("#60a5fa", "#38bdf8"),      # bleu -> ciel
}
DEFAULT_ACCENT = GROUP_COLORS["egg"]

# état -> couleur du badge (la barre de progression « run » utilise l'accent du groupe)
STATE = {"idle": T["dim"], "run": T["green"], "pause": T["amber"], "done": T["blue"], "stop": T["red"]}
BADGE = {"idle": "PRÊT", "run": "EN COURS", "pause": "PAUSE", "done": "TERMINÉ", "stop": "ARRÊT"}
IDLE_BAR = ("#5b6579", "#8c9bb2")
PAUSE_BAR = ("#f59e0b", "#fde68a")
DONE_BAR = ("#22d3ee", "#4ade80")
STOP_BAR = ("#b91c1c", "#f87171")

PHASE_PAL = {"collect": ("#2dd4bf", "#60a5fa", "#2dd4bf"),      # récupération : turquoise -> bleu
             "hatch": ("#34d399", "#bef264", "#a3e635")}       # éclosions : émeraude -> citron vert
PHASE_SHORT = {"collect": "RÉCUPÉRATION", "hatch": "ÉCLOSIONS"}


def lerp(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def fmt_time(sec: float) -> str:
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def bar_colors(state: str, accent: tuple) -> tuple:
    """Dégradé de la barre de progression selon l'état."""
    return {"run": accent, "pause": PAUSE_BAR, "done": DONE_BAR, "stop": STOP_BAR}.get(state, IDLE_BAR)
