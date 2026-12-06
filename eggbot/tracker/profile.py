"""Profil de chasseur shiny : expérience, niveaux, titres, badges à paliers et récompenses pour personnaliser sa carte.

Tout est calculé à partir de ce que le tracker sait déjà (historique des shinies du bot ET de Shiny Tracker, shiny dex, rencontres,
œufs, chaîne Poké Radar...) : rien à saisir, et la progression passée compte dès le premier lancement. Ça ne change rien au jeu.
Les choix de personnalisation (pseudo, titre, style de carte, avatar, badges mis en avant) sont gardés dans tracker.json (s["profile"]).
"""
from . import data

MAX_LEVEL = 1000

# ---------------------------------------------------------------- d'où vient l'expérience (équilibrée selon la méthode)
# Chaque méthode va à sa vitesse : en herbes miel / rares les rencontres pleuvent, en Breed un œuf prend beaucoup plus longtemps.
# - une heure de chasse rapporte à peu près pareil quelle que soit la méthode : XP par rencontre = 150 / (rencontres par heure) ;
# - un shiny rapporte selon l'EFFORT moyen qu'il demande : 300 + 150 XP par heure de chasse attendue (chances ÷ rythme), au plus 4000.
# Rythmes par défaut (remplacés par le vrai rythme de la chasse quand il est connu) : rencontres, œufs ou resets par heure.
METHOD_PACE = {"Herbes rares": 2000, "Doux Parfum": 2000, "Promenade": 400, "Soft resets": 250, "Poké Radar": 200, "Masuda": 60,
               "Œufs": 60}
METHOD_ODDS = {"Herbes rares": 2048, "Doux Parfum": 4096, "Promenade": 4096, "Soft resets": 4096, "Poké Radar": 300, "Masuda": 1365,
               "Œufs": 8192}
XP_PER_HOUR = 150
XP_RULES = (
    ("Shiny capturé", "300 + 150 par heure attendue", "selon les chances et la vitesse de la méthode (max 4000)"),
    ("Phase", "60 % d'un shiny", "shiny d'un autre Pokémon pendant une chasse"),
    ("Nouvelle espèce au shiny dex", 200, "par espèce"),
    ("Coup de chance", 400, "bonus : shiny avant la moitié des chances"),
    ("Persévérance", 400, "bonus : shiny après 3 fois les chances"),
    ("Chasse", "≈ 150 par heure", "rencontres, œufs ou resets : la même XP à l'heure quelle que soit la méthode"),
)


def _pace(r):
    """Rencontres (ou œufs, resets) par heure de cette chasse : le vrai rythme s'il est connu, sinon celui de la méthode."""
    n, secs = int(r.get("count") or 0), int(r.get("secs") or 0)
    if n >= 50 and secs >= 900:
        return max(10.0, n / (secs / 3600))
    return float(METHOD_PACE.get(r.get("method") or "", 400))


def shiny_xp(r) -> int:
    odds = float(r.get("odds") or METHOD_ODDS.get(r.get("method") or "", 4096))
    hours = odds / _pace(r)
    v = min(4000, 300 + 150 * hours)
    return int(v * (0.6 if r.get("phase") else 1.0))


def hunt_xp(r) -> float:
    return int(r.get("count") or 0) * XP_PER_HOUR / _pace(r)


TITLES = ((1, "Débutant"), (3, "Curieux des herbes"), (5, "Chercheur d'étoiles"), (10, "Traqueur"), (15, "Chasseur confirmé"),
          (20, "Expert des herbes rares"), (25, "Œil de lynx"), (30, "Maître chasseur"), (40, "Légende scintillante"),
          (50, "Étoile vivante"), (60, "Collectionneur d'aurores"), (75, "Mythe shiny"), (90, "Gardien des éclats"),
          (100, "Champion chromatique"), (125, "Chasseur d'aurores"), (150, "Dévoreur d'herbes rares"), (175, "Œil du cyclone"),
          (200, "Maître des phases"), (225, "Astre errant"), (250, "Seigneur des éclats"), (275, "Dompteur de chances"),
          (300, "Légende vivante"), (333, "Triple étoile"), (350, "Nomade de Sinnoh"), (400, "Gardien des Pensions"),
          (450, "Prophète chromatique"), (500, "Demi-dieu shiny"), (550, "Briseur de probabilités"), (600, "Titan scintillant"),
          (666, "Démon des herbes"), (700, "Empereur des étoiles"), (750, "Arceus des chasseurs"), (800, "Voyageur dimensionnel"),
          (850, "Gardien du Distorsion"), (900, "Être de lumière"), (950, "Au-delà des chances"), (999, "Presque divin"),
          (1000, "DIVINITÉ CHROMATIQUE"))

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
    ("glace", "Glacier", 130, ("#0c2a3e", "#050f18"), "#bae6fd", True), ("sang", "Lune de sang", 170, ("#3f0a12", "#0d0205"), "#ef4444", True),
    ("jade", "Jade impérial", 210, ("#063325", "#02110c"), "#34d399", True), ("nebuleuse", "Nébuleuse", 260, ("#2e1065", "#0b0420"), "#e879f9", True),
    ("soleil", "Soleil levant", 320, ("#7c2d12", "#1c0a05"), "#fdba74", True), ("abysse", "Abysse", 380, ("#082f49", "#01060c"), "#22d3ee", True),
    ("holo", "Holographique", 450, ("#1e293b", "#0f172a"), "rainbow", True), ("eclipse", "Éclipse", 520, ("#000000", "#1f1305"), "#fbbf24", True),
    ("vide", "Le Vide", 600, ("#030303", "#000000"), "#a78bfa", True), ("enfer", "Enfer", 666, ("#450a0a", "#0a0000"), "rainbow", True),
    ("celeste", "Céleste", 750, ("#1e3a8a", "#020617"), "rainbow", True), ("dimension", "Distorsion", 850, ("#3b0764", "#000000"), "rainbow", True),
    ("divin", "DIVIN", 1000, ("#5c4400", "#140c00"), "rainbow", True),
    # scènes Pokémon vivantes (le ciel suit l'heure réelle)
    ("pk_foret", "🌲 Forêt Vestigion", 15, ("#173d2a", "#0b1f15"), "#4ade80", True),
    ("pk_ocean", "🌊 Océan", 40, ("#1f5f9e", "#0d3a5c"), "#38bdf8", True),
    ("pk_orage", "⚡ Orage d'Électhor", 80, ("#1e293b", "#0f172a"), "#facc15", True),
    ("pk_volcan", "🌋 Volcan de Groudon", 120, ("#4a1a0d", "#1f0905"), "#f97316", True),
    ("pk_grotte", "💎 Grotte de cristal", 160, ("#1a1626", "#0d0b16"), "#a78bfa", True),
    ("pk_neige", "❄ Frimapic", 200, ("#0c4a6e", "#bae6fd"), "#e0f2fe", True),
    ("pk_hante", "👻 Manoir hanté", 250, ("#1a1033", "#05040a"), "#a855f7", True),
    ("pk_ciel", "🐉 Pilier céleste", 300, ("#1a5fa8", "#6fa8dc"), "#4ade80", True),
    ("pk_espace", "🌌 Espace de Deoxys", 380, ("#0b0420", "#000000"), "#f0abfc", True),
    ("pk_lac", "💠 Lac Vérité", 450, ("#24344f", "#0b1a33"), "#c4b5fd", True),
    ("pk_abysses", "🐋 Abysses de Kyogre", 520, ("#0e7490", "#020b18"), "#22d3ee", True),
    ("pk_temps", "⏳ Dialga & Palkia", 620, ("#0b0420", "#000000"), "#60a5fa", True),
    ("pk_distorsion", "🌀 Monde Distorsion", 720, ("#3b0764", "#000000"), "#f0abfc", True),
    ("pk_hooh", "🌈 Ho-Oh arc-en-ciel", 820, ("#7c2d12", "#fbbf24"), "rainbow", True),
    ("pk_lugia", "🌊 Tempête de Lugia", 900, ("#0b2a45", "#020617"), "#93c5fd", True),
    ("pk_arceus", "✨ Arceus", 1000, ("#1a1405", "#000000"), "#fbbf24", True),
)

# Scènes animées en fond de la carte de chasseur, par style (de plus en plus chargées avec le niveau)
CARD_FX = {
    "nuit": ("etoiles",), "bronze": ("poussiere", "etoiles"), "argent": ("holo", "poussiere"), "ocean": ("vagues", "bulles"),
    "or": ("pluie_or", "holo"), "foret": ("feuilles", "poussiere"), "aurore": ("aurore", "etoiles"), "braise": ("braises", "flammes"),
    "cosmos": ("galaxie", "etoiles"), "prisme": ("hue", "holo", "etoiles"), "chroma": ("hue", "etoiles", "holo", "pluie_or"),
    "glace": ("neige", "aurore"), "sang": ("lune", "braises", "eclairs"), "jade": ("nebuleuse", "feuilles"),
    "nebuleuse": ("nebuleuse", "galaxie", "etoiles"), "soleil": ("rayons", "braises"), "abysse": ("nebuleuse", "vagues", "bulles"),
    "holo": ("hue", "grille", "holo"), "eclipse": ("rayons", "lune", "pluie_or"), "vide": ("galaxie", "glitch", "etoiles"),
    "enfer": ("flammes", "braises", "eclairs"), "celeste": ("hue", "rayons", "aurore", "etoiles"),
    "dimension": ("hue", "grille", "glitch", "eclairs"), "divin": ("hue", "rayons", "aurore", "pluie_or", "etoiles"),
}
for _c in ("foret", "ocean", "orage", "volcan", "grotte", "neige", "hante", "ciel", "espace", "lac", "abysses", "temps", "distorsion", "hooh",
           "lugia", "arceus"):
    CARD_FX["pk_" + _c] = ("pk:" + _c,)
CARD_MOTIFS = ("etoiles", "vagues", "bulles", "braises", "neige", "feuilles", "pluie_or", "aurore", "galaxie", "rayons", "holo",
               "grille", "eclairs", "glitch", "flammes", "lune", "poussiere", "nebuleuse")
CARD_MOTIF_NAMES = {"etoiles": "étoiles", "vagues": "vagues", "bulles": "bulles", "braises": "braises", "neige": "neige",
                    "feuilles": "pétales", "pluie_or": "pluie d'or", "aurore": "aurore", "galaxie": "galaxie", "rayons": "rayons",
                    "holo": "reflet holo", "grille": "grille rétro", "eclairs": "éclairs", "glitch": "glitch", "flammes": "flammes",
                    "lune": "lune", "poussiere": "poussière", "nebuleuse": "nébuleuse", "hue": "couleurs qui défilent"}
PK_SCENE_INFO = {
    "foret": "Papilusion et Charmillon le jour, Noarfang et des lucioles la nuit, Celebi shiny qui flotte, feuilles qui tombent",
    "ocean": "Magicarpe qui sautent hors de l'eau, Lokhlass qui nage, Goélise le jour, Loupio qui brillent la nuit",
    "orage": "pluie, éclairs qui illuminent le ciel, Électhor shiny dans la tempête, Raikou et Pikachu",
    "volcan": "lave qui coule, braises, Sulfura shiny, Groudon et Magmar au pied du volcan",
    "grotte": "stalactites, cristaux qui brillent, nuée de Nosferapti, Onix et Racaillou",
    "neige": "montagnes enneigées, Artikodin shiny, Givrali et Blizzi, aurore boréale la nuit",
    "hante": "pleine lune, fenêtres qui clignotent, Ectoplasma et Feuforêve qui apparaissent et disparaissent, chauves-souris",
    "ciel": "mer de nuages, Rayquaza shiny qui ondule, Altaria et Roucarnage",
    "espace": "planète à anneaux, étoiles filantes, Jirachi shiny, Deoxys qui se téléporte, Mélofée en orbite",
    "lac": "reflets sur le lac, brume, Créfadet, Créfollet et Créhelf",
    "abysses": "rayons de lumière sous l'eau, algues, Kyogre shiny, Wailord, Démanta, Lanturn",
    "temps": "anneaux d'horloge qui tournent, Dialga et Palkia face à face",
    "distorsion": "îles flottantes à l'envers, glitchs, Giratina shiny, Darkrai qui rôde",
    "hooh": "arc-en-ciel, plumes arc-en-ciel, Ho-Oh shiny, Suicune, Entei et Raikou",
    "lugia": "mer déchaînée la nuit, éclairs, pleine lune, Lugia shiny, Lokhlass",
    "arceus": "rayons divins, anneaux d'or, Arceus shiny entouré des légendaires en orbite",
}

SHOWCASE_SLOTS = ((1, 1), (10, 2), (20, 3), (35, 4), (50, 5), (150, 6), (400, 7), (800, 8))      # (niveau, nb de badges mis en avant sur la carte)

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
    ("level", "Vétéran", "♜", "Niveau de chasseur", (25, 100, 500, 1000), lambda s: s["level"]),
)


SEASON_ID = "s1-2026-12-06"      # changer cet identifiant = tout le monde repart du niveau 1 (nouvelle saison)
SEASON = 1                       # saison du profil : si le niveau 1000 est atteint, une nouvelle saison repartira avec d'autres cosmétiques


def xp_for(level: int) -> int:
    """XP totale pour ATTEINDRE ce niveau (niveau 1 = 0). Chaque niveau coûte 50 + 0,33 x niveau : ça s'enchaîne (≈ 8 000 XP
    pour le niveau 100, ≈ 215 000 pour le niveau 1000). Réglé sur ton rythme réel (≈ 3 500 XP par jour avec le bot, mesuré sur
    ton historique) : le niveau 1000 en environ 2 mois."""
    n = max(0, level - 1)
    return int(50 * n + 0.165 * n * (n + 1))


def level_of(xp: int):
    """(niveau, XP dans le niveau, XP du niveau entier)."""
    lv = 1
    while lv < MAX_LEVEL and xp >= xp_for(lv + 1):
        lv += 1
    if lv >= MAX_LEVEL:
        return MAX_LEVEL, 0, 0
    return lv, xp - xp_for(lv), xp_for(lv + 1) - xp_for(lv)


def title_for(level: int) -> str:
    _fill_gaps()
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
    """Un même shiny noté par le bot ET par Shiny Tracker ne compte qu'une fois (même espèce à moins de 30 min). Les deux fiches sont
    FUSIONNÉES (on garde le plus grand nombre de rencontres et le temps de chasse de celle qui l'a) : sinon, si la fiche gardée était
    celle sans durée, les heures de chasse disparaissaient de l'XP."""
    out = []
    for r in sorted(rows, key=lambda r: r.get("when") or 0):
        if r.get("lost"):
            continue
        dup = next((o for o in out if o.get("target") == r.get("target") and abs((o.get("when") or 0) - (r.get("when") or 0)) < 1800), None)
        if dup is None:
            out.append(dict(r))
            continue
        for k in ("secs", "count", "odds"):
            if (r.get(k) or 0) > (dup.get(k) or 0):
                dup[k] = r[k]
        for k, v in r.items():
            if dup.get(k) in (None, "", 0) and v not in (None, "", 0):
                dup[k] = v
    return out


def METHODS_NAME(m):
    """Clé de méthode d'une chasse (« rare ») -> son nom (« Herbes rares »), comme dans l'historique."""
    try:
        from .progress import METHODS
        return METHODS[m][0] if m in METHODS else (m or "")
    except Exception:
        return m or ""


def _root(sid):
    """Le premier Pokémon de la famille d'évolution (Flobio -> Gobou)."""
    seen = set()
    while sid and sid not in seen:
        seen.add(sid)
        try:
            up = (data.evolves_from(sid) or (None,))[0]
        except Exception:
            up = None
        if not up:
            break
        sid = up
    return sid


def total_shinies(st, hist=None) -> int:
    """Tous les shinies que tu as eus, même échangés ou relâchés depuis : chaque Pokémon shiny vu au moins une fois dans la sauvegarde
    (attrapé, éclos, reçu en échange...) + les shinies de tes chasses qu'on n'y a jamais vus (échangés avant que le tracker lise la
    sauvegarde). Comparé par famille d'évolution, pour qu'un shiny qui a évolué ne compte pas deux fois. Ne sert qu'à l'affichage :
    l'XP reste calculée sur les chasses et le breed."""
    import collections
    s = st.s
    if hist is None:
        hist = _dedupe(st.history())
    pids = {}
    for k in s.get("save_seen") or []:
        pid, _, sid = str(k).partition(":")
        pids.setdefault(pid, sid)
    legacy = {str(p) for p in (s.get("save_pids") or [])} - set(pids)
    known = collections.Counter(_root(sid) for sid in pids.values())
    hunted = collections.Counter(_root(r.get("target")) for r in hist if r.get("target"))
    extra = sum(max(0, n - known.get(f, 0)) for f, n in hunted.items())
    return len(pids) + len(legacy) + max(0, extra - len(legacy))


_BK = {"read": None, "path": None, "xp": None, "t": 0.0}


def _backup_path(st):
    import os
    tp = os.path.abspath(getattr(st, "path", "") or "tracker.json")
    stem = os.path.splitext(os.path.basename(tp))[0]
    return os.path.join(os.path.dirname(tp), "profil_chasseur.json" if stem == "tracker" else f"profil_chasseur_{stem}.json")


def _backup_read(st):
    """Copie de sécurité du niveau, dans le dossier du bot (jamais écrasée par une mise à jour, jamais envoyée sur GitHub)."""
    import json
    path = _backup_path(st)
    if _BK["path"] != path:
        _BK.update(path=path, read=None, xp=None)
        try:
            with open(path, encoding="utf-8") as f:
                _BK["read"] = json.load(f)
        except (OSError, ValueError):
            _BK["read"] = {}
    return _BK["read"]


def _backup_write(st, xp, p):
    import json
    import os
    import time as _t
    now = _t.time()
    if xp == _BK.get("xp") or (now - _BK["t"] < 10 and _BK.get("xp") is not None and xp - _BK["xp"] < 50):
        return
    path = _backup_path(st)
    lv = level_of(xp)[0]
    data_ = {"saison": SEASON, "season_id": SEASON_ID, "niveau": lv, "xp": int(xp), "pseudo": p.get("pseudo") or "",
             "titre": p.get("title") or title_for(lv), "mis_a_jour": _t.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data_, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        _BK.update(xp=xp, t=now, read=data_)
    except OSError:
        pass


def stats(st) -> dict:
    _fill_gaps()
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
    ended = st.ended() if hasattr(st, "ended") else []        # chasses terminées sans shiny : elles comptent toujours
    enc += sum(int(r.get("count") or 0) for r in st.paused() + ended) + int(st.hunt.get("count") or 0)
    enc = max(enc, int(s["world"].get("encounters") or 0))
    secs = sum(int(r.get("secs") or 0) for r in hist) + sum(int(r.get("secs") or 0) for r in st.paused() + ended) + int(st.hunt.get("secs") or 0)
    eggs = int(s["world"].get("eggs") or 0)
    egg_sh = sum(1 for r in hist if (r.get("method") or "").lower().startswith(("masuda", "œufs", "oeufs")))
    out = {"shinies": max(total_shinies(st, hist), len(shinies)), "hunt_shinies": len(shinies), "phases": len(phases), "species": len(dex), "rare": len(rare), "lucky": lucky, "grit": grit,
           "lucky_half": luckh, "encounters": enc, "hours": secs // 3600, "secs": secs, "eggs": eggs, "egg_shinies": egg_sh,
           "radar": int((s.get("radar") or {}).get("best") or 0), "families": _families(set(dex))}
    cur = dict(st.hunt)
    cur["method"] = METHODS_NAME(cur.get("method"))
    hunts = hist + [dict(r, method=METHODS_NAME(r.get("method"))) for r in st.paused() + ended] + [cur]
    sh_xp = sum(shiny_xp(r) for r in shinies)
    ph_xp = sum(shiny_xp(r) for r in phases)
    hunt = sum(hunt_xp(r) for r in hunts)
    if eggs and not any((r.get("method") or "") in ("Masuda", "Œufs") for r in hunts):
        hunt += eggs * XP_PER_HOUR / METHOD_PACE["Œufs"]           # œufs éclos par le bot hors chasse Masuda / Œufs
    xp_parts = [
        ("Shinies (selon l'effort)", sh_xp), ("Phases", ph_xp), ("Shiny dex", len(dex) * 200),
        ("Coups de chance", luckh * 400), ("Persévérance", grit * 400), ("Chasse (≈ 150 / heure)", int(hunt)),
    ]
    out["xp_parts"] = xp_parts
    raw = sum(v for _k, v in xp_parts)
    p = settings(st)
    if p.get("season_id") != SEASON_ID:             # nouvelle saison : on repart du niveau 1 (l'XP déjà gagnée ne compte plus)
        p.update(season_id=SEASON_ID, xp_base=raw, seen_level=1, equip={}, style="nuit", title=None, showcase=[], xp_floor=0)
        try:
            st.touch(True)
        except Exception:
            pass
    out["xp_raw"] = raw
    # L'XP ne redescend JAMAIS : si des données disparaissent (chasse en pause supprimée, synchro Shiny Tracker qui change, doublon
    # fusionné...), on garde le niveau atteint et seuls les gains suivants comptent. Une fois : on rend le niveau déjà vu (seen_level).
    bk = _backup_read(st)                                   # profil_chasseur.json : ton niveau gardé à part (comme hub_pos.json)
    if bk and bk.get("season_id") == SEASON_ID and int(bk.get("xp") or 0) > int(p.get("xp_floor") or 0):
        p["xp_floor"] = int(bk["xp"])
        p["seen_level"] = max(int(p.get("seen_level") or 1), int(bk.get("niveau") or 1))
    if p.get("xp_floor") is None:
        pend = sum(hunt_xp(r) for r in st.paused() + [st.hunt])   # + les chasses en cours / en pause pas encore comptées
        p["xp_floor"] = max(int(p.get("seen_xp") or 0), xp_for(int(p.get("seen_level") or 1))) + int(pend)
    floor = int(p.get("xp_floor") or 0)
    xp = raw - int(p.get("xp_base") or 0)
    if xp < floor:
        p["xp_base"] = raw - floor                         # (pas de touch : sauvegardé avec le reste, sans redessiner en boucle)
        xp = floor
    elif xp > floor:
        p["xp_floor"] = xp
    out["xp"] = max(0, xp)
    _backup_write(st, out["xp"], p)
    out["xp_parts"] = [(k, v) for k, v in xp_parts] + [("Avant la saison (non compté)", -int(p.get("xp_base") or 0))]
    out["level"], out["xp_in"], out["xp_need"] = level_of(out["xp"])
    out["real_level"] = out["level"]
    if p.pop("test_max", None) is not None:             # ancien « Mode test » (retiré) : on efface le réglage
        st.touch(True)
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
    _fill_gaps()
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



# ---------------------------------------------------------------- récompenses qui changent les HUD (à équiper dans l'onglet Profil)
# (clé, nom, niveau requis, valeur) ; la 1re de chaque liste est toujours disponible
COSMETICS = {
    "aura": ("Aura du compteur", "Halo qui pulse derrière le sprite du petit compteur", (
        ("aucune", "Aucune", 1, None), ("doree", "Dorée", 4, "#fbbf24"), ("rose", "Rose", 8, "#f472b6"), ("cyan", "Cyan", 11, "#22d3ee"),
        ("emeraude", "Émeraude", 15, "#34d399"), ("amethyste", "Améthyste", 19, "#a78bfa"), ("braise", "Braise", 27, "#f97316"),
        ("arcenciel", "Arc-en-ciel", 36, "rainbow"))),
    "counter_frame": ("Cadre du compteur", "Bordure du petit compteur et de son anneau", (
        ("theme", "Du thème", 1, None), ("or", "Or", 5, "#fbbf24"), ("argent", "Argent", 7, "#cbd5e1"), ("rubis", "Rubis", 14, "#e11d48"),
        ("saphir", "Saphir", 18, "#3b82f6"), ("jade", "Jade", 23, "#10b981"), ("prisme", "Prisme animé", 40, "rainbow"))),
    "digits": ("Couleur du compteur", "Couleur du grand nombre de rencontres", (
        ("theme", "Du thème", 1, None), ("or", "Or", 9, "#fde68a"), ("glace", "Glace", 20, "#bae6fd"), ("rose", "Rose", 30, "#f9a8d4"),
        ("menthe", "Menthe", 42, "#a7f3d0"), ("arcenciel", "Arc-en-ciel animé", 58, "rainbow"))),
    "ring": ("Anneau des chances", "Couleur de l'anneau autour du sprite du compteur", (
        ("theme", "Bleu / ambre", 1, None), ("or", "Or", 6, "#fbbf24"), ("rose", "Rose", 13, "#f472b6"), ("vert", "Vert", 21, "#4ade80"),
        ("violet", "Violet", 33, "#a78bfa"), ("arcenciel", "Arc-en-ciel", 46, "rainbow"))),
    "pop": ("Animation des rencontres", "Ce que fait le compteur à chaque nouvelle rencontre", (
        ("aucune", "Aucune", 1, None), ("flash", "Flash", 3, "flash"), ("rebond", "Rebond", 11, "bounce"),
        ("eclat", "Éclat ✦", 26, "burst"))),
    "sprite_size": ("Taille du sprite", "Sprite plus grand dans le compteur", (
        ("normal", "Normal", 1, 60), ("grand", "Grand", 14, 70), ("geant", "Géant", 37, 78))),
    "name_color": ("Nom du Pokémon", "Couleur du nom dans le compteur", (
        ("theme", "Du thème", 1, None), ("dore", "Doré", 8, "#fde68a"), ("ciel", "Ciel", 17, "#7dd3fc"),
        ("arcenciel", "Arc-en-ciel", 39, "rainbow"))),
    "sparkle": ("Particules", "Petites particules qui tournent autour du sprite du compteur", (
        ("aucune", "Aucune", 1, None), ("etoiles", "Étoiles ✦", 7, "✦"), ("coeurs", "Cœurs ♥", 12, "♥"), ("notes", "Notes ♪", 20, "♪"),
        ("pokeball", "Poké Balls ◓", 29, "◓"), ("fleurs", "Fleurs ✿", 34, "✿"), ("couronnes", "Couronnes ♛", 52, "♛"))),
    "confetti": ("Confettis", "Effet de l'écran « Shiny trouvé / capturé » et des niveaux gagnés", (
        ("classique", "Classiques", 1, None), ("etoiles", "Étoiles", 10, None), ("coeurs", "Cœurs", 16, None),
        ("pluie_or", "Pluie d'or", 24, None), ("arcenciel", "Arc-en-ciel", 32, None), ("feu", "Feu d'artifice", 44, None),
        ("galaxie", "Galaxie", 60, None))),
    "panel_border": ("Bordure du panneau", "Bordure du grand panneau du tracker", (
        ("theme", "Du thème", 1, None), ("or", "Or", 12, "#fbbf24"), ("neon", "Néon qui pulse", 25, "pulse"),
        ("arcenciel", "Arc-en-ciel animé", 50, "rainbow"))),
    "bar_badge": ("Puce ★ de la barre", "La puce ★ de la barre du HUD montre ton niveau", (
        ("non", "★ seule", 1, None), ("niveau", "★ + niveau", 4, "★ {lv}"), ("couronne", "♛ + niveau", 30, "♛ {lv}"),
        ("titre", "♛ niveau + rang", 64, "♛ {lv} {rank}"))),
    "accent": ("Couleurs du HUD", "Couleurs d'accent de TOUT le HUD (barre, menus, tracker)", (
        ("theme", "Du thème", 1, None), ("respire", "Thème qui respire", 47, "breathe"), ("arcenciel", "Arc-en-ciel qui défile", 70, "rainbow"))),
}
# ---- récompenses des hauts niveaux (101 à 1000) ajoutées aux listes ci-dessus
_MORE = {
    "aura": (("glace", "Givre", 120, "#e0f2fe"), ("sang", "Sang", 180, "#dc2626"), ("soleil", "Soleil", 260, "#fde047"),
             ("neant", "Néant", 380, "#4c1d95"), ("double", "Double arc-en-ciel", 520, "rainbow"), ("divine", "Divine", 900, "#fff7c2")),
    "counter_frame": (("platine", "Platine", 110, "#e2e8f0"), ("obsidienne", "Obsidienne", 160, "#4c1d95"), ("lave", "Lave", 240, "#f97316"),
                      ("glacier", "Glacier", 330, "#7dd3fc"), ("hologramme", "Hologramme", 470, "rainbow"), ("cosmos", "Cosmos", 700, "#c084fc")),
    "digits": (("lave", "Lave", 120, "#fb923c"), ("toxique", "Toxique", 230, "#a3e635"), ("neon", "Néon", 350, "#f0abfc"),
               ("sang", "Sang", 666, "#ef4444"), ("divin", "Or divin", 950, "#fff1a6")),
    "sparkle": (("comete", "Comètes ☄", 120, "☄"), ("flocons", "Flocons ❄", 170, "❄"), ("soleils", "Soleils ☀", 230, "☀"),
                ("eclairs", "Éclairs ⚡", 300, "⚡"), ("lunes", "Lunes ☾", 380, "☾"), ("diamants", "Diamants ◆", 460, "◆"),
                ("yeux", "Yeux ◉", 560, "◉"), ("cranes", "Crânes ☠", 666, "☠"), ("infini", "Infinis ∞", 800, "∞"),
                ("couronnes2", "Couronnes d'or ♔", 1000, "♔")),
    "ring": (("glace", "Glace", 140, "#bae6fd"), ("lave", "Lave", 280, "#f97316"), ("neant", "Néant", 500, "#7c3aed"),
             ("divin", "Divin", 1000, "#fde68a")),
    "name_color": (("rose", "Rose bonbon", 130, "#f9a8d4"), ("emeraude", "Émeraude", 260, "#6ee7b7"), ("feu", "Feu", 420, "#fb923c")),
    "pop": (("seisme", "Séisme", 180, "shake"), ("arcenciel", "Arc-en-ciel", 350, "rainbowpop"), ("explosion", "Explosion ✦✦", 700, "burst")),
    "sprite_size": (("titan", "Titan", 250, 84),),
    "confetti": (("neige", "Neige", 110, None), ("bulles", "Bulles", 150, None), ("petales", "Pétales", 200, None),
                 ("pieces", "Pluie de pièces", 270, None), ("eclairs", "Éclairs", 340, None), ("diamants", "Diamants", 410, None),
                 ("flammes", "Flammes", 500, None), ("pluie_shiny", "Pluie de shinies", 900, None), ("divin", "Divin", 1000, None)),
    "panel_border": (("glace", "Glacier", 140, "#7dd3fc"), ("lave", "Lave qui pulse", 290, "pulse"), ("arcenciel2", "Arc-en-ciel rapide", 600, "rainbow")),
    "bar_badge": (("etoile", "✦ niveau ✦", 150, "✦ {lv} ✦"), ("rang", "Rang seul", 300, "{rank}"), ("legende", "♛ niveau · rang ♛", 750, "♛ {lv} · {rank} ♛")),
    "accent": (("aurore", "Aurore qui ondule", 160, "breathe"), ("arcenciel2", "Arc-en-ciel turbo", 400, "rainbow")),
}
for _k, _items in _MORE.items():
    _t, _d, _base = COSMETICS[_k]
    COSMETICS[_k] = (_t, _d, tuple(_base) + tuple(_items))

COSMETICS["float"] = ("Sprite vivant", "Le sprite du compteur bouge tout seul", (
    ("aucun", "Immobile", 1, None), ("flotte", "Flotte", 120, "float"), ("danse", "Danse", 300, "dance"), ("orbite", "En orbite", 640, "orbit")))
COSMETICS["shooting"] = ("Étoiles filantes", "Des étoiles filantes traversent le compteur", (
    ("aucune", "Aucune", 1, None), ("rares", "Quelques-unes", 400, 1), ("pluie", "Pluie d'étoiles", 700, 3), ("tempete", "Tempête", 1000, 6)))

# Animations du compteur : de plus en plus nombreuses et folles avec les niveaux (couches : (effet, nb de particules, vitesse))
FX_PAL = {
    "luciole": ("#d9f99d", "#facc15", "#a3e635"), "glace": ("#ffffff", "#bae6fd", "#7dd3fc", "#e0f2fe"),
    "feu": ("#fde047", "#fb923c", "#ef4444", "#fff7ed"), "lagon": ("#22d3ee", "#2dd4bf", "#a5f3fc", "#0ea5e9"),
    "bulle": ("#67e8f9", "#f0abfc", "#c4b5fd"), "violet": ("#a855f7", "#ec4899", "#6366f1"),
    "artifice": ("#ef4444", "#fbbf24", "#ffffff", "#3b82f6", "#22c55e"), "galaxie": ("#7c3aed", "#3b82f6", "#f0abfc", "#ffffff"),
    "electrique": ("#e0f2fe", "#38bdf8", "#818cf8", "#ffffff"), "or": ("#fde68a", "#f59e0b", "#ffffff"),
    "orage": ("#c4b5fd", "#22d3ee", "#ffffff", "#6d28d9"), "nova": ("#ffffff", "#fed7aa", "#f97316", "#dc2626"),
    "rose": ("#fda4af", "#f9a8d4", "#fecdd3", "#fb7185"), "toxique": ("#a3e635", "#22c55e", "#d9f99d"),
    "sang": ("#dc2626", "#7f1d1d", "#f87171", "#fecaca"), "aurore": ("#22c55e", "#2dd4bf", "#a78bfa", "#f0abfc"),
    "rainbow": "rainbow"}
_P = FX_PAL
# Animations du compteur : chaque effet a SES couleurs, et plus le niveau monte plus il y a de couches, de particules et de vitesse
# (couche : (effet, nb, vitesse, palette))
COSMETICS["effet"] = ("Animations", "Des effets animés autour du sprite du compteur, de plus en plus fous", (
    ("aucune", "Aucune", 1, None),
    ("lucioles", "Lucioles", 8, (("lucioles", 4, 1.0, _P["luciole"]),)),
    ("scintille", "Étoiles scintillantes", 20, (("etoiles", 5, 1.0, _P["or"]),)),
    ("flocons", "Flocons", 35, (("neige", 7, 1.0, _P["glace"]),)),
    ("bulles", "Bulles", 50, (("bulles", 6, 1.0, _P["bulle"]),)),
    ("comete", "Comète de feu", 70, (("comete", 7, 1.0, _P["feu"]),)),
    ("helice", "Hélice", 90, (("helice", 12, 1.0, _P["lagon"]),)),
    ("ondes", "Ondes électriques", 110, (("onde", 3, 1.0, _P["electrique"]),)),
    ("aurore", "Aurore boréale", 135, (("aurore", 2, 1.0, _P["aurore"]),)),
    ("tourbillon", "Tourbillon violet", 160, (("tourbillon", 10, 1.0, _P["violet"]),)),
    ("eclairs", "Éclairs", 190, (("eclairs", 2, 1.0, _P["electrique"]),)),
    ("artifice", "Feu d'artifice", 220, (("artifice", 16, 1.0, _P["artifice"]),)),
    ("orbites", "Orbites d'or", 250, (("orbites", 9, 1.1, _P["or"]),)),
    ("toxique", "Nuée toxique", 290, (("lucioles", 10, 1.2, _P["toxique"]), ("bulles", 5, 1.2, _P["toxique"]))),
    ("duo", "Lucioles + comète", 330, (("lucioles", 8, 1.3, _P["luciole"]), ("comete", 8, 1.3, _P["feu"]))),
    ("blizzard", "Blizzard", 360, (("neige", 14, 1.5, _P["glace"]), ("eclairs", 2, 1.3, _P["glace"]), ("onde", 2, 1.2, _P["glace"]))),
    ("galaxie", "Galaxie", 400, (("tourbillon", 16, 1.4, _P["galaxie"]), ("orbites", 9, 1.4, _P["galaxie"]),
                                 ("etoiles", 5, 1.0, _P["galaxie"]))),
    ("orage", "Orage", 440, (("eclairs", 3, 1.5, _P["orage"]), ("aurore", 2, 1.4, _P["orage"]), ("neige", 8, 1.6, _P["orage"]))),
    ("adn", "Hélice arc-en-ciel", 480, (("helice", 20, 1.5, "rainbow"), ("onde", 3, 1.4, "rainbow"))),
    ("pulsar", "Pulsar", 520, (("rayons", 14, 1.6, _P["electrique"]), ("onde", 4, 1.6, _P["electrique"]),
                               ("comete", 6, 1.8, _P["electrique"]))),
    ("jardin", "Jardin de pétales", 570, (("lucioles", 12, 1.4, _P["rose"]), ("bulles", 8, 1.3, _P["rose"]),
                                          ("aurore", 2, 1.2, _P["rose"]))),
    ("phenix", "Phénix", 620, (("comete", 12, 1.8, _P["feu"]), ("artifice", 12, 1.6, _P["feu"]), ("rayons", 10, 1.6, _P["feu"]))),
    ("abysses", "Abysses", 670, (("bulles", 12, 1.5, _P["lagon"]), ("aurore", 3, 1.4, _P["lagon"]), ("helice", 14, 1.5, _P["lagon"]))),
    ("nuee", "Nuée magique", 710, (("lucioles", 16, 1.8, _P["violet"]), ("etoiles", 8, 1.4, _P["violet"]),
                                   ("bulles", 8, 1.6, _P["bulle"]))),
    ("bouquet", "Bouquet final", 780, (("artifice", 24, 1.8, _P["artifice"]), ("comete", 10, 1.8, _P["or"]),
                                       ("etoiles", 6, 1.5, _P["or"]))),
    ("tempete", "Tempête cosmique", 850, (("tourbillon", 18, 2.0, _P["orage"]), ("eclairs", 4, 2.0, _P["orage"]),
                                          ("rayons", 12, 2.0, _P["orage"]), ("onde", 4, 2.0, _P["orage"]))),
    ("supernova", "Supernova", 920, (("artifice", 24, 2.2, _P["nova"]), ("onde", 5, 2.2, _P["nova"]), ("orbites", 12, 2.2, _P["nova"]),
                                     ("rayons", 12, 2.0, _P["nova"]))),
    ("lunesang", "Lune de sang", 960, (("aurore", 3, 1.8, _P["sang"]), ("lucioles", 14, 2.0, _P["sang"]), ("eclairs", 3, 2.0, _P["sang"]),
                                       ("helice", 14, 2.0, _P["sang"]))),
    ("bigbang", "BIG BANG", 1000, (("tourbillon", 16, 2.4, "rainbow"), ("artifice", 18, 2.4, "rainbow"), ("comete", 12, 2.4, "rainbow"),
                                   ("onde", 5, 2.4, "rainbow"), ("eclairs", 3, 2.4, "rainbow"), ("aurore", 3, 2.2, "rainbow"),
                                   ("etoiles", 8, 2.0, "rainbow"))),
))

COSMETIC_ORDER = ("accent", "panel_border", "bar_badge", "counter_frame", "ring", "aura", "sprite_size", "float", "name_color", "digits",
                  "pop", "effet", "sparkle", "shooting", "confetti")

# Rangement de la page Profil : menus repliables
COSMETIC_GROUPS = (("Barre du HUD et tracker", ("accent", "panel_border", "bar_badge")),
                   ("Compteur", ("counter_frame", "ring", "aura", "sprite_size", "float", "name_color", "digits")),
                   ("Animations et effets", ("effet", "pop", "sparkle", "shooting")),
                   ("Écran shiny", ("confetti",)))


def equipped(st, kind, level=None):
    """L'objet équipé pour ce type (le 1er de la liste s'il n'est pas débloqué) : (clé, nom, niveau, valeur)."""
    _fill_gaps()
    items = COSMETICS[kind][2]
    key = (settings(st).get("equip") or {}).get(kind)
    lv = level if level is not None else cached_level(st)
    it = next((i for i in items if i[0] == key), items[0])
    return it if lv >= it[2] else items[0]


def equip(st, kind, key):
    settings(st).setdefault("equip", {})[kind] = key
    st.touch(True)


_lvcache = {"t": 0.0, "ver": None, "lv": 1}


def cached_level(st):
    """Niveau de chasseur, recalculé au plus toutes les 10 s (le HUD le demande souvent)."""
    import time as _t
    now = _t.time()
    if now - _lvcache["t"] > 10 or _lvcache["ver"] != getattr(st, "ver", None) and now - _lvcache["t"] > 2:
        try:
            _lvcache["lv"] = stats(st)["level"]
        except Exception:
            pass
        _lvcache["t"], _lvcache["ver"] = now, getattr(st, "ver", None)
    return _lvcache["lv"]


RANKS = ((1, "D"), (10, "C"), (25, "B"), (50, "A"), (100, "S"), (200, "SS"), (400, "SSS"), (700, "Ω"), (1000, "∞"))


def rank_of(level):
    r = "D"
    for need, name in RANKS:
        if level >= need:
            r = name
    return r


def all_rewards(_fill=True):
    """Toutes les récompenses : [(niveau, catégorie, nom)] (titres, styles de carte, badges en avant, thèmes du HUD, objets du HUD)."""
    if _fill:
        _fill_gaps()
    out = [(need, "Titre", name) for need, name in TITLES if need > 1]
    out += [(c[2], "Style de carte", c[1] + (" (animé)" if c[5] else "")) for c in CARD_STYLES if c[2] > 1]
    out += [(need, "Badges en avant", f"{k} badges sur la carte") for need, k in SHOWCASE_SLOTS if need > 1]
    try:
        from ..ui.theme import REWARD_THEMES, THEMES
        out += [(lv, "Thème du HUD", THEMES[k]["name"]) for k, lv in REWARD_THEMES]
    except Exception:
        pass
    for kind in COSMETIC_ORDER:
        title = COSMETICS[kind][0]
        out += [(it[2], title, it[1]) for it in COSMETICS[kind][2] if it[2] > 1]
    try:
        from . import sound
        names = {k: n for k, n, _f in sound.SOUNDS}
        out += [(lv, "Son du shiny", names.get(k, k)) for k, lv in sound.REWARD_LEVEL.items()]
    except Exception:
        pass
    return sorted(out, key=lambda r: (r[0], r[1]))


# ---------------------------------------------------------------- une récompense au moins tous les 10 niveaux (et jamais deux fois la même chose)
_FILLED = {"done": False}
_GEMS = ("Topaze", "Péridot", "Grenat", "Turquoise", "Améthyste", "Citrine", "Aigue-marine", "Onyx", "Tanzanite", "Malachite",
         "Lapis", "Opaline", "Spinelle", "Tourmaline", "Morganite", "Iolite", "Rhodonite", "Sodalite", "Zircon", "Labradorite",
         "Fluorine", "Héliotrope", "Jaspe", "Agate", "Cornaline", "Obsidienne bleue", "Quartz rose", "Ambre clair", "Chrysoprase",
         "Kunzite", "Larimar", "Saphir étoilé", "Rubis sang", "Émeraude vive", "Diamant noir", "Perle noire", "Nacre", "Corail",
         "Jais", "Ivoire", "Bronze ancien", "Cuivre", "Argent lunaire", "Or rose", "Platine", "Titane", "Cobalt", "Mithril")
_PLACES = ("Feu de camp", "Lac Vérité", "Mont Couronné", "Route 210", "Forêt Vestigion", "Pic Lance", "Île de Fer", "Grotte Revers",
           "Lac Courage", "Lac Savoir", "Marais Grand", "Joliberges", "Rivamar", "Unionpolis", "Célestia", "Voilaroc", "Frimapic",
           "Ligue", "Zone de Combat", "Mont Abrupt", "Distorsion", "Lune pleine", "Aube", "Crépuscule", "Minuit", "Équinoxe")
_GLYPHS = ("✧", "❖", "✺", "❀", "✵", "☘", "♫", "✪", "❋", "⚘", "✾", "♣", "♠", "♦", "✶", "❂", "☽", "✹", "✿", "❉", "✱", "✷", "❃", "✽")
_ROT = ("aura", "counter_frame", "card", "effet", "digits", "sparkle", "ring", "title", "name_color", "effet", "panel_border", "confetti_tint")
_FX_MODES = ("lucioles", "neige", "comete", "onde", "bulles", "tourbillon", "artifice", "orbites", "rayons", "helice", "eclairs",
             "aurore", "etoiles")


def _hue(i):
    import colorsys
    h = (i * 0.61803398875) % 1.0                        # nombre d'or : des teintes bien différentes à chaque fois
    r, g, b = colorsys.hls_to_rgb(h, 0.64, 0.85)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255)), h


def _fill_gaps():
    """Ajoute des récompenses là où une tranche de 10 niveaux n'en a aucune : à tour de rôle une aura, un cadre, un style de carte,
    une couleur, des particules, un anneau, un titre... toutes différentes (couleurs réparties au nombre d'or, noms uniques)."""
    if _FILLED["done"]:
        return
    _FILLED["done"] = True
    global CARD_STYLES, TITLES
    have = {need for need, _c, _t in all_rewards(_fill=False)}
    k = 0
    for w in range(1, MAX_LEVEL // 10 + 1):
        lo, hi = (w - 1) * 10 + 1, w * 10
        if any(lo <= x <= hi for x in have):
            continue
        lv = hi - 5 if hi > 10 else hi
        kind = _ROT[k % len(_ROT)]
        col, h = _hue(k + 3)
        gem = _GEMS[k % len(_GEMS)] + ("" if k < len(_GEMS) else f" {k // len(_GEMS) + 1}")
        key = f"auto{lv}"
        if kind in ("aura", "counter_frame", "digits", "ring", "name_color"):
            t, d, items = COSMETICS[kind]
            COSMETICS[kind] = (t, d, tuple(items) + ((key, gem, lv, col),))
        elif kind == "panel_border":
            t, d, items = COSMETICS[kind]
            COSMETICS[kind] = (t, d, tuple(items) + ((key, gem, lv, col),))
        elif kind == "sparkle":
            g = _GLYPHS[k % len(_GLYPHS)]
            t, d, items = COSMETICS[kind]
            COSMETICS[kind] = (t, d, tuple(items) + ((key, f"{gem} {g}", lv, g),))
        elif kind == "card":
            c2 = _hue(k + 11)[0]
            dark = lambda c, f: "#%02x%02x%02x" % tuple(int(int(c[i:i + 2], 16) * f) for i in (1, 3, 5))
            CARD_STYLES = tuple(CARD_STYLES) + ((key, gem, lv, (dark(col, 0.28), dark(c2, 0.08)), col, True),)
            nm = 1 + (lv >= 200) + (lv >= 500) + (lv >= 800)          # scène animée : 1 à 4 motifs, jamais la même combinaison
            CARD_FX[key] = tuple(dict.fromkeys(CARD_MOTIFS[(k * 7 + j * 5) % len(CARD_MOTIFS)] for j in range(nm))) + \
                (("hue",) if lv >= 650 and k % 2 else ())
        elif kind == "title":
            TITLES = tuple(sorted(tuple(TITLES) + ((lv, f"Héros de {_PLACES[k % len(_PLACES)]}"),)))
        elif kind == "effet":                                   # 1 à 4 effets, avec une palette à eux (teinte + 2 voisines + blanc)
            import colorsys
            pal = tuple("#%02x%02x%02x" % tuple(int(v * 255) for v in colorsys.hls_to_rgb((h + dh) % 1, ll, 0.85))
                        for dh, ll in ((0, 0.62), (0.09, 0.55), (-0.08, 0.7), (0, 0.92)))
            nl = 1 + (lv >= 250) + (lv >= 550) + (lv >= 850)
            layers = tuple((_FX_MODES[(k * 5 + j * 4) % len(_FX_MODES)], 5 + lv // 70 + 2 * j, round(1.0 + lv / 650, 2), pal)
                           for j in range(nl))
            names = {"lucioles": "Lucioles", "neige": "Neige", "comete": "Comète", "onde": "Ondes", "bulles": "Bulles",
                     "tourbillon": "Tourbillon", "artifice": "Étincelles", "orbites": "Orbites", "rayons": "Rayons", "helice": "Hélice",
                     "eclairs": "Éclairs", "aurore": "Aurore", "etoiles": "Étoiles"}
            for m, _n, _s, _p in layers:
                if m in ("eclairs", "aurore"):                  # ces deux-là : peu de traits suffisent
                    layers = tuple((mm, min(nn, 4) if mm in ("eclairs", "aurore") else nn, ss, pp) for mm, nn, ss, pp in layers)
                    break
            t, d, items = COSMETICS["effet"]
            nm = " + ".join(names[m] for m, _n, _s, _p in layers) + f" {gem}"
            COSMETICS["effet"] = (t, d, tuple(sorted(tuple(items) + ((key, nm, lv, layers),), key=lambda i: i[2])))
        elif kind == "confetti_tint":
            t, d, items = COSMETICS["confetti"]
            COSMETICS["confetti"] = (t, d, tuple(items) + ((key, f"Confettis {gem}", lv, col),))
        have.add(lv)
        k += 1
