"""Profil de chasseur shiny : expérience, niveaux, titres, badges à paliers et récompenses pour personnaliser sa carte.

Tout est calculé à partir de ce que le tracker sait déjà (historique des shinies du bot ET de Shiny Tracker, shiny dex, rencontres,
œufs, chaîne Poké Radar...) : rien à saisir, et la progression passée compte dès le premier lancement. Ça ne change rien au jeu.
Les choix de personnalisation (pseudo, titre, style de carte, avatar, badges mis en avant) sont gardés dans tracker.json (s["profile"]).
"""
from . import data

MAX_LEVEL = 100

# ---------------------------------------------------------------- d'où vient l'expérience
XP_RULES = (
    ("Shiny capturé", 500, "par shiny (cible de la chasse)"),
    ("Phase", 300, "shiny d'un autre Pokémon pendant une chasse"),
    ("Nouvelle espèce au shiny dex", 150, "par espèce"),
    ("Shiny en herbes rares", 150, "bonus par shiny trouvé sur herbe rare"),
    ("Coup de chance", 250, "bonus : shiny avant la moitié des chances"),
    ("Persévérance", 250, "bonus : shiny après 3 fois les chances"),
    ("Rencontres", 1, "par tranche de 10 rencontres"),
    ("Œufs éclos", 2, "par œuf"),
    ("Temps de chasse", 30, "par heure"),
)

TITLES = ((1, "Débutant"), (3, "Curieux des herbes"), (5, "Chercheur d'étoiles"), (10, "Traqueur"), (15, "Chasseur confirmé"),
          (20, "Expert des herbes rares"), (25, "Œil de lynx"), (30, "Maître chasseur"), (40, "Légende scintillante"),
          (50, "Étoile vivante"), (60, "Collectionneur d'aurores"), (75, "Mythe shiny"), (90, "Gardien des éclats"),
          (100, "Champion chromatique"))

# styles de carte : (clé, nom, niveau requis, (couleur haut, couleur bas), couleur du cadre, animé)
CARD_STYLES = (
    ("nuit", "Nuit", 1, ("#1b1734", "#0e0c1d"), "#2f2856", False),
    ("bronze", "Bronze", 5, ("#3a2516", "#1a120b"), "#cd7f32", False),
    ("argent", "Argent", 10, ("#2a2f3a", "#14171d"), "#c0c7d4", False),
    ("ocean", "Océan", 15, ("#0b3150", "#071827"), "#38bdf8", False),
    ("or", "Or", 20, ("#3d2f0b", "#1a1406"), "#fbbf24", False),
    ("foret", "Forêt", 25, ("#0f3324", "#071a12"), "#4ade80", False),
    ("aurore", "Aurore", 30, ("#3b1d4a", "#140b24"), "#f472b6", True),
    ("braise", "Braise", 40, ("#4a1a0d", "#1f0905"), "#f97316", True),
    ("cosmos", "Cosmos", 50, ("#1e1b4b", "#020617"), "#a78bfa", True),
    ("prisme", "Prisme", 75, ("#1f2937", "#0b0f19"), "rainbow", True),
    ("chroma", "Chromatique", 100, ("#3d2f0b", "#0e0c1d"), "rainbow", True),
)

SHOWCASE_SLOTS = ((1, 1), (10, 2), (20, 3), (35, 4), (50, 5))      # (niveau, nb de badges mis en avant sur la carte)

TIER_NAMES = ("Bronze", "Argent", "Or", "Platine")
TIER_COLORS = ("#cd7f32", "#c0c7d4", "#fbbf24", "#a5f3fc")

# badges : (clé, nom, icône, description, paliers, fonction de mesure sur les stats)
BADGES = (
    ("first", "Premier éclat", "✦", "Attraper son premier shiny", (1,), lambda s: s["shinies"]),
    ("collect", "Collectionneur", "★", "Shinies attrapés", (5, 25, 100, 250), lambda s: s["shinies"]),
    ("dex", "Shiny dex", "▦", "Espèces dans le shiny dex", (10, 50, 150, 300), lambda s: s["species"]),
    ("rare", "Herbes rares", "✿", "Shinies trouvés sur herbe rare", (1, 10, 50, 100), lambda s: s["rare"]),
    ("phase", "Surprise !", "◈", "Phases (shiny d'un autre Pokémon)", (1, 3, 10, 25), lambda s: s["phases"]),
    ("luck", "Insolent", "☘", "Shiny avant 10 % des chances", (1, 3, 10), lambda s: s["lucky"]),
    ("grit", "Persévérant", "⛰", "Shiny après 3 fois les chances", (1, 3, 10), lambda s: s["grit"]),
    ("enc", "Endurance", "∞", "Rencontres au total", (10_000, 100_000, 500_000, 1_000_000), lambda s: s["encounters"]),
    ("time", "Marathon", "◷", "Heures de chasse", (10, 50, 200, 500), lambda s: s["hours"]),
    ("eggs", "Éleveur", "◒", "Œufs éclos", (100, 1_000, 5_000, 20_000), lambda s: s["eggs"]),
    ("masuda", "Masuda", "⚘", "Shinies sortis d'un œuf", (1, 5, 20), lambda s: s["egg_shinies"]),
    ("radar", "Radar", "◎", "Meilleure chaîne Poké Radar", (10, 20, 40, 100), lambda s: s["radar"]),
    ("family", "Toute la famille", "♛", "Familles d'évolution complètes en shiny", (1, 5, 20, 50), lambda s: s["families"]),
    ("level", "Vétéran", "♜", "Niveau de chasseur", (10, 25, 50, 100), lambda s: s["level"]),
)


def xp_for(level: int) -> int:
    """XP totale pour ATTEINDRE ce niveau (niveau 1 = 0)."""
    return sum(200 + 60 * n for n in range(1, level))


def level_of(xp: int):
    """(niveau, XP dans le niveau, XP du niveau entier)."""
    lv = 1
    while lv < MAX_LEVEL and xp >= xp_for(lv + 1):
        lv += 1
    if lv >= MAX_LEVEL:
        return MAX_LEVEL, 0, 0
    return lv, xp - xp_for(lv), xp_for(lv + 1) - xp_for(lv)


def title_for(level: int) -> str:
    t = TITLES[0][1]
    for need, name in TITLES:
        if level >= need:
            t = name
    return t


def _families(species: set) -> int:
    """Familles d'évolution (2 Pokémon ou plus) dont TOUS les membres sont dans le shiny dex."""
    kids = {}
    for e in data.load().get("evolutions", []):
        if e.get("from"):
            kids.setdefault(e["from"], []).append(e["s"])
    roots = {e["from"] for e in data.load().get("evolutions", []) if e.get("from")} - {e["s"] for e in data.load().get("evolutions", [])}
    n = 0
    for r in roots:
        fam, todo = [], [r]
        while todo:
            s = todo.pop()
            fam.append(s)
            todo += kids.get(s, [])
        if len(fam) >= 2 and all(s in species for s in fam):
            n += 1
    return n


def _dedupe(rows):
    """Un même shiny noté par le bot ET par Shiny Tracker ne compte qu'une fois (même espèce à moins de 30 min)."""
    out = []
    for r in sorted(rows, key=lambda r: r.get("when") or 0):
        if r.get("lost"):
            continue
        dup = next((o for o in out if o.get("target") == r.get("target") and abs((o.get("when") or 0) - (r.get("when") or 0)) < 1800), None)
        if dup is None:
            out.append(r)
    return out


def stats(st) -> dict:
    """Tout ce qui compte pour le profil, calculé depuis le tracker."""
    hist = _dedupe(st.history())
    dex = st.dex()
    s = st.s
    shinies = [r for r in hist if not r.get("phase")]
    phases = [r for r in hist if r.get("phase")]
    rare = [r for r in hist if "herbe" in (r.get("method") or "").lower() and "rare" in (r.get("method") or "").lower()]
    lucky = grit = 0
    for r in hist:
        if r.get("count") and r.get("odds"):
            x = r["count"] / max(1, r["odds"])
            if x < 0.1:
                lucky += 1
            elif x > 3:
                grit += 1
    luckh = sum(1 for r in hist if r.get("count") and r.get("odds") and r["count"] / max(1, r["odds"]) < 0.5)
    enc = sum(int(r.get("count") or 0) for r in hist)
    enc += sum(int(r.get("count") or 0) for r in st.paused()) + int(st.hunt.get("count") or 0)
    enc = max(enc, int(s["world"].get("encounters") or 0))
    secs = sum(int(r.get("secs") or 0) for r in hist) + sum(int(r.get("secs") or 0) for r in st.paused()) + int(st.hunt.get("secs") or 0)
    eggs = int(s["world"].get("eggs") or 0)
    egg_sh = sum(1 for r in hist if (r.get("method") or "").lower().startswith(("masuda", "œufs", "oeufs")))
    out = {"shinies": len(shinies), "phases": len(phases), "species": len(dex), "rare": len(rare), "lucky": lucky, "grit": grit,
           "lucky_half": luckh, "encounters": enc, "hours": secs // 3600, "secs": secs, "eggs": eggs, "egg_shinies": egg_sh,
           "radar": int((s.get("radar") or {}).get("best") or 0), "families": _families(set(dex))}
    xp_parts = [
        ("Shinies capturés", len(shinies) * 500), ("Phases", len(phases) * 300), ("Shiny dex", len(dex) * 150),
        ("Herbes rares", len(rare) * 150), ("Coups de chance", luckh * 250), ("Persévérance", grit * 250),
        ("Rencontres", enc // 10), ("Œufs éclos", eggs * 2), ("Temps de chasse", (secs // 3600) * 30),
    ]
    out["xp_parts"] = xp_parts
    out["xp"] = sum(v for _k, v in xp_parts)
    out["level"], out["xp_in"], out["xp_need"] = level_of(out["xp"])
    return out


def badges(stt) -> list:
    """[(clé, nom, icône, description, palier atteint (-1 = aucun), valeur, prochain objectif ou None, paliers)]."""
    out = []
    for key, name, icon, desc, tiers, f in BADGES:
        v = int(f(stt))
        tier = -1
        for i, t in enumerate(tiers):
            if v >= t:
                tier = i
        nxt = tiers[tier + 1] if tier + 1 < len(tiers) else None
        if len(tiers) == 1 and tier == 0:
            tier = 2                                   # badge unique : affiché en or
        out.append((key, name, icon, desc, tier, v, nxt, tiers))
    return out


def unlocked_styles(level):
    return [c for c in CARD_STYLES if level >= c[2]]


def showcase_slots(level):
    n = 1
    for need, k in SHOWCASE_SLOTS:
        if level >= need:
            n = k
    return n


def rewards():
    """Liste des récompenses par niveau : [(niveau, texte)]."""
    r = [(need, f"Titre « {name} »") for need, name in TITLES if need > 1]
    r += [(c[2], f"Style de carte « {c[1]} »" + (" (animé)" if c[5] else "")) for c in CARD_STYLES if c[2] > 1]
    r += [(need, f"{k} badges mis en avant sur la carte") for need, k in SHOWCASE_SLOTS if need > 1]
    return sorted(r)


def settings(st) -> dict:
    p = st.s.setdefault("profile", {})
    p.setdefault("pseudo", "")
    p.setdefault("title", None)
    p.setdefault("style", "nuit")
    p.setdefault("avatar", None)
    p.setdefault("showcase", [])
    p.setdefault("seen_level", 0)
    return p


def lerp(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def rainbow(t):
    """Couleur de l'arc-en-ciel (t de 0 à 1) pour les cadres « Prisme » et « Chromatique »."""
    h = (t % 1.0) * 6
    i, f = int(h), h - int(h)
    v = [(1, f, 0), (1 - f, 1, 0), (0, 1, f), (0, 1 - f, 1), (f, 0, 1), (1, 0, 1 - f)][i % 6]
    return "#%02x%02x%02x" % tuple(int(90 + 165 * c) for c in v)


def fmt_big(n):
    return f"{n:,}".replace(",", " ")


def level_progress_text(stt):
    if stt["level"] >= MAX_LEVEL:
        return "Niveau maximum !"
    return f"{fmt_big(stt['xp_in'])} / {fmt_big(stt['xp_need'])} XP vers le niveau {stt['level'] + 1}"

