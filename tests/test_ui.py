"""Tests sans jeu ni Windows : catalogue de réglages, propagation à chaud, persistance, dessin de toutes les pages avec un faux canvas.
Lancer :  python tests/test_ui.py      (les modules Windows manquants sont remplacés par des doublures)"""
import importlib
import json
import os
import sys
import tempfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
for name in ("winsound", "keyboard", "pyautogui", "pydirectinput", "pygetwindow", "win32api", "win32con", "win32gui", "win32ui"):
    try:
        importlib.import_module(name)
    except Exception:
        sys.modules[name] = mock.MagicMock()
os.environ.setdefault("EGGBOT_TEST", "1")
os.environ.setdefault("EGGBOT_DATA_DIR", tempfile.mkdtemp(prefix="eggbot_ui_"))      # dossier vierge : jamais les vrais réglages de l'utilisateur
os.environ.setdefault("EGGBOT_NO_DEFAULTS", "1")                                         # pas de réglages perso livrés : on teste les valeurs d'usine

from eggbot import config as C, legend_cfg, modes, settings, targets      # noqa: E402

FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  ECHEC ") + msg)
    if not cond:
        FAILS.append(msg)


# ------------------------------------------------------------------ 1. catalogue
print("1. Catalogue")
for m in modes.MODES:
    for t in m.tabs:
        check(t in settings.SUBTABS, f"mode {m.id} : sous-onglet '{t}' existe") if t not in settings.SUBTABS else None
check(all(t in settings.SUBTABS for m in modes.MODES for t in m.tabs), "tous les sous-onglets des modes existent")
check(all(g in dict(modes.GROUPS) for g in {m.group for m in modes.MODES}), "tous les groupes de modes existent")
real = [p for _t, ps in settings.SUBTABS.values() for p in ps if ":" not in p.key]
check(all(hasattr(C, p.key) for p in real), f"{len(real)} réglages existent dans config.py")
bad = []
for p in settings._BY_KEY.values():
    if p.kind in ("int", "float"):
        d = settings.default(p.key)
        if not (p.lo <= d <= p.hi):
            bad.append((p.key, d, p.lo, p.hi))
    if p.kind == "choice" and settings.default(p.key) not in p.lo:
        bad.append((p.key, settings.default(p.key), p.lo))
check(not bad, "chaque valeur par défaut est dans les bornes du réglage " + (str(bad) if bad else ""))
check(max(len(ps) for _t, ps in settings.SUBTABS.values()) <= 8, "8 réglages au maximum par sous-onglet")

# ------------------------------------------------------------------ 2. réglages à chaud
print("1b. Aucun réglage « modifié » au départ")
import eggbot.settings as _S
_mod = [k for k in _S._BY_KEY if k not in ("lc:stats",) and _S.is_modified(k)]
check(not _mod, f"valeurs d'origine = défauts (pas de faux « modifié ») {_mod}")
print("2. Réglages à chaud")
tmp = tempfile.mkdtemp()
settings.FILE = os.path.join(tmp, "live_settings.json")
legend_cfg.FILE = os.path.join(tmp, "legend_settings.json")
legend_cfg._S = None
fake = type(sys)("eggbot.fakemod")                      # module qui a copié la constante à l'import (comme « from .config import * »)
fake.EGG_RIDE_HITS = C.EGG_RIDE_HITS
sys.modules["eggbot.fakemod"] = fake
v0 = settings.get("EGG_RIDE_HITS")
settings.bump("EGG_RIDE_HITS", +1)
check(settings.get("EGG_RIDE_HITS") == v0 + 1 and C.EGG_RIDE_HITS == v0 + 1 and fake.EGG_RIDE_HITS == v0 + 1, "bump : config ET modules déjà chargés mis à jour")
check(settings.is_modified("EGG_RIDE_HITS"), "réglage modifié détecté")
saved = json.load(open(settings.FILE))
check(saved == {"EGG_RIDE_HITS": v0 + 1}, f"enregistré dans live_settings.json : {saved}")
settings.bump("EGG_RIDE_HITS", -1)
check(not os.path.getsize(settings.FILE) > 5 or json.load(open(settings.FILE)) == {}, "revenir à la valeur par défaut efface l'entrée du fichier")
settings.set_value("EGG_RIDE_STRONG_MIN", 5)
check(C.EGG_RIDE_STRONG_MIN == 1.0, "valeur hors bornes ramenée au maximum")
settings.set_value("RIDE_SECONDS", 3.0)
settings.set_value("GAME_SPEED", 3)
check(C.GAME_SPEED == 3 and abs(C.TIME_K - 1.0) < 1e-9 and abs(C.RIDE_SECONDS - 2.0) < 1e-9, "GAME_SPEED appliqué EN DIRECT : TIME_K = 1, RIDE_SECONDS = 2.0")
check("RIDE_SECONDS" not in json.load(open(settings.FILE)), "changer la vitesse efface les durées « scaled » réglées à la main")
settings.set_speed(4)
settings.cycle("RESET_INPUT")
check(C.RESET_INPUT in ("attach", "post", "real") and C.RESET_INPUT != "attach", "choix : cycle")
settings.set_value("lc:min", 4)
settings.set_value("lc:reset_wait", 9.0)
check(legend_cfg.snapshot()["min"] == 4 and legend_cfg.snapshot()["reset_wait"] == 9.0, "réglages légendaire (lc:) passent par legend_cfg")
settings.toggle("rt:fly_menu")
check(C.RUNTIME["fly_menu"] is True, "interrupteur runtime (rt:)")
settings.reset_all()
check(C.RESET_INPUT == settings.default("RESET_INPUT") and legend_cfg.snapshot()["min"] == int(C.LEGEND_IV_MIN_PERFECT), "reset_all remet tout par défaut")
check(settings.get("HAPPINESS_START") == 120 and "HAPPINESS_START" in C.DEFAULTS, "réglages Bonheur / HUD shiny maintenant dans DEFAULTS")

# ------------------------------------------------------------------ 2b. vitesse du jeu
print("2b. Vitesse du jeu (x1..x4)")
import copy
names = [n for n, _c in settings._derived()] + ["TIME_K"]
check(len(names) >= 10, f"{len(names)} durées de déplacement détectées dans config.py (lues dans le code source, aucune formule dupliquée)")
before = {n: getattr(C, n) for n in names}
pauses0 = {k: getattr(C, k) for k in settings._PAUSE_REF}
settings.set_speed(4)
check(all(abs(getattr(C, n) - before[n]) < 1e-12 for n in names), "x4 : recalcul identique aux valeurs de config.py (formules relues correctement)")
check(all(getattr(C, k) == v for k, v in pauses0.items()), "x4 : pauses inchangées (facteur 1)")
fake.TIME_K, fake.EGG_TALK_DELAY = C.TIME_K, C.EGG_TALK_DELAY
settings.set_speed(2)
check(abs(C.TIME_K - 1.5) < 1e-9 and abs(C.RIDE_SECONDS - 3.0) < 1e-9 and abs(C.MOVE_SPEED_PX - 2800 / 1.5) < 1e-6, "x2 : TIME_K 1.5, RIDE_SECONDS 3.0, MOVE_SPEED_PX recalculé")
check(abs(C.HOME_SECONDS - 7.5) < 1e-9, "x2 : HOME_SECONDS recalculé")
check(fake.TIME_K == C.TIME_K, "x2 : TIME_K propagé aux modules déjà chargés")
check(abs(C.EGG_TALK_DELAY - 2 * pauses0["EGG_TALK_DELAY"]) < 1e-9 and fake.EGG_TALK_DELAY == C.EGG_TALK_DELAY, "x2 : pauses fixes x2 (et propagées)")
check(settings.get("EGG_TALK_DELAY") == pauses0["EGG_TALK_DELAY"], "le HUD affiche toujours la valeur de référence (x4), pas la valeur adaptée")
check(abs(legend_cfg.snapshot()["scale"] - 2 * legend_cfg.snapshot(raw=True)["scale"]) < 1e-9, "x2 : « vitesse des pauses » du Reset légendaire lue x2 par le bot, valeur saisie inchangée")
check(json.load(open(settings.FILE)).get("GAME_SPEED") == 2, "la vitesse est enregistrée dans live_settings.json")
settings.set_value("EGG_TALK_DELAY", 0.5)
check(abs(C.EGG_TALK_DELAY - 1.0) < 1e-9 and json.load(open(settings.FILE))["EGG_TALK_DELAY"] == 0.5, "x2 : régler une pause à 0.5 -> le bot reçoit 1.0, le fichier garde 0.5")
settings.set_speed(1)
check(abs(C.EGG_TALK_DELAY - 2.0) < 1e-9 and abs(C.TIME_K - 3.0) < 1e-9, "x1 : pause x4, TIME_K x3 (la référence 0.5 est conservée)")
settings.set_value("SPEED_SCALE_PAUSES", False)
check(abs(C.EGG_TALK_DELAY - 0.5) < 1e-9 and abs(C.TIME_K - 3.0) < 1e-9 and legend_cfg.snapshot()["scale"] == legend_cfg.snapshot(raw=True)["scale"], "option « adapter les pauses » coupée : pauses de référence, déplacements toujours adaptés")
settings.set_value("SPEED_SCALE_PAUSES", True)
settings.reset("EGG_TALK_DELAY")
settings.set_speed(4)
check(all(abs(getattr(C, n) - before[n]) < 1e-12 for n in names) and all(getattr(C, k) == v for k, v in pauses0.items()), "retour à x4 : tout est exactement revenu aux valeurs d'origine")
check("GAME_SPEED" not in json.load(open(settings.FILE)), "x4 (valeur par défaut) : plus rien d'enregistré pour la vitesse")
settings.set_speed(2)
check(not settings.is_modified("RIDE_SECONDS"), "à x2, RIDE_SECONDS n'est pas vu comme « modifié » (défaut = valeur de la vitesse actuelle)")
settings.set_speed(4)

# nouveau processus : la vitesse enregistrée est reprise au démarrage
import shutil, subprocess
tmpd = tempfile.mkdtemp()
shutil.copytree(os.path.join(ROOT, "eggbot"), os.path.join(tmpd, "eggbot"), ignore=shutil.ignore_patterns("__pycache__"))
json.dump({"GAME_SPEED": 2, "EGG_TALK_DELAY": 0.5}, open(os.path.join(tmpd, "live_settings.json"), "w"))
code = ("import sys; sys.path.insert(0, %r); from eggbot import config as C, settings as S; "
        "print(C.TIME_K, C.RIDE_SECONDS, C.EGG_TALK_DELAY, S.get('EGG_TALK_DELAY'), S.speed())" % tmpd)
out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={**os.environ, "EGGBOT_DATA_DIR": tmpd}).stdout.split()
check(out == ["1.5", "3.0", "1.0", "0.5", "2"], f"redémarrage à x2 : TIME_K 1.5, RIDE 3.0, pause envoyée 1.0, pause affichée 0.5 {out}")

# ------------------------------------------------------------------ 3. dessin
print("3. Dessin (faux canvas)")
from eggbot.ui.hub import Hub                         # noqa: E402
from eggbot.ui.view import HubView                    # noqa: E402


class Font:
    def measure(self, t):
        return len(str(t)) * 6


class Canvas:
    def __init__(self):
        self.items, self.n = [], 0

    def _add(self, kind, args, kw):
        self.n += 1
        self.items.append((kind, args, kw))
        return self.n

    def create_polygon(self, *a, **k): return self._add("poly", a, k)
    def create_rectangle(self, *a, **k): return self._add("rect", a, k)
    def create_oval(self, *a, **k): return self._add("oval", a, k)
    def create_line(self, *a, **k): return self._add("line", a, k)
    def create_text(self, *a, **k): return self._add("text", a, k)
    def delete(self, *_): self.items, self.n = [], 0
    def tag_lower(self, *_): pass
    def config(self, **_): pass

    def texts(self):
        return [k.get("text", "") for kind, _a, k in self.items if kind == "text"]


def make():
    hub = Hub.__new__(Hub)                                 # sans fenêtre tkinter : seulement les données
    import queue, threading
    hub.__dict__.update(alpha=1, anchor_title=None, corner="top-right", margin=0, y_offset=0, pos=(0, 0), _lock=threading.Lock(),
                        _s=dict(state="idle", title="Prêt", action="", label="", value=0, total=None, footer="", phase=None, p_value=0, p_total=None,
                                phase_t=0.0, mirror=True, show_count=True, steps_per_egg=1, ivs=None, iv_head=None, party_read=None,
                                party_counted=None, party_target=5, party_note="", party_note_t=0.0),
                        _ver=0, _t0=None, _frozen=0.0, _marks=[], _queue=queue.Queue(), _busy=False, _mode=None, _last_mode=None, _status="Prêt",
                        count=5, _want_nav=None, _off=None, _grp="egg", _page=None, _sub={}, _collapsed=False, _confirm_reset_t=0.0, _log=[])
    cv = Canvas()
    fonts = {k: Font() for k in ("title", "row", "text", "small", "tag", "mono", "monob", "num", "big", "chip")}
    return hub, cv, HubView(hub, cv, fonts)


def sim_run(hub, mode, **kw):
    hub.pick(mode, 5)
    hub.set(state="run", title=modes.get(mode).title, **kw)


worst = 0
for g, _t in modes.GROUPS:
    hub, cv, view = make()
    hub._grp = g
    h = view.draw()
    worst = max(worst, h)
    check(h > 150 and len(cv.items) > 50, f"groupe {g} : liste dessinée (hauteur {h}, {len(cv.items)} éléments)")
for m in modes.MODES:
    for t in m.tabs:
        hub, cv, view = make()
        hub._grp, hub._page = m.group, m.id
        hub._sub[m.id] = t
        try:
            h = view.draw()
            worst = max(worst, h)
        except Exception as e:
            check(False, f"{m.id}/{t} : dessin échoué {e!r}")
check(not [f for f in FAILS if "dessin échoué" in f], f"toutes les pages de réglages se dessinent ({sum(len(m.tabs) for m in modes.MODES)} combinaisons)")
for page in ("res", "rules"):
    hub, cv, view = make()
    hub._grp, hub._page = modes.PAGES[page][0][0], page
    hub._s["ivs"] = [{"g": "M", "s": [31, 31, 20, 31, 5, 31], "n": 4, "sh": False}, {"g": "F", "s": [31] * 6, "n": 6, "sh": True}]
    worst = max(worst, view.draw())
check(True, f"pages res / rules dessinées (plus haute fenêtre : {worst} px)")

# barre d'oeufs : seulement pour les modes d'élevage
print("4. Barre d'oeufs / compteur de rencontres")
for m in modes.MODES:
    hub, cv, view = make()
    sim_run(hub, m.id, label="Rencontres", value=42, total=20000)
    view.draw()
    t = cv.texts()
    has_eggs, has_hunt = "ÉQUIPE" in t, any("depuis" in str(x) or "limite de sécurité" in str(x) for x in t)
    check(has_eggs == m.eggs, f"{m.id:<10} barre « ÉQUIPE » {'présente' if has_eggs else 'absente'} (attendu : {'oui' if m.eggs else 'non'})")
    if m.group == "hunt":
        check(has_hunt and not has_eggs, f"{m.id:<10} carte « rencontres » affichée")
hub, cv, view = make()
view.draw()
check("ÉQUIPE" not in cv.texts(), "au repos (aucun mode lancé) : pas de barre d'oeufs")
from eggbot import __version__                       # noqa: E402
check(f"v{__version__}" in cv.texts(), f"la version installée (v{__version__}) est affichée en bas du HUD")
hub, cv, view = make()
hub._status = "Un message d'état très long " * 6
view.draw()
check(f"v{__version__}" in cv.texts(), "version toujours affichée même avec un long message d'état")

# ------------------------------------------------------------------ 5. clics
print("5. Clics et navigation")
hub, cv, view = make()
view.draw()
names = [h[0] for h in view.s["hits"]]
check("grp:hunt" in names and "run:hatch" in names and "open:hatch" in names, "zones : onglets de groupes, ▶ et ouverture de la page")
view.act("open:honey")
check(hub._page == "honey" and hub._grp == "hunt", "ouvrir un mode change aussi le groupe affiché")
view.draw()
names = [h[0] for h in view.s["hits"]]
check(any(n.startswith("p:+:HONEY_PAUSE_I") for n in names), "la page affiche les réglages du mode (HONEY_PAUSE_I)")
v0 = settings.get("HONEY_PAUSE_I")
view.act("p:+:HONEY_PAUSE_I")
check(abs(settings.get("HONEY_PAUSE_I") - (v0 + 0.05)) < 1e-9 and abs(C.HONEY_PAUSE_I - (v0 + 0.05)) < 1e-9, "clic + : valeur changée immédiatement dans le bot")
check(view.wheel("p:row:HONEY_PAUSE_I", -1) and abs(settings.get("HONEY_PAUSE_I") - v0) < 1e-9, "molette sur la ligne : -1 pas")
hits = {h[0]: h for h in view.s["hits"]}
check("p:edit:HONEY_PAUSE_I" in hits, "la valeur d'un réglage numérique est cliquable (saisie au clavier)")
order = [h[0] for h in view.s["hits"]]
check(order.index("p:edit:HONEY_PAUSE_I") < order.index("p:row:HONEY_PAUSE_I"), "la zone de saisie est prioritaire sur la ligne")
check(view.hit(*[(hits["p:edit:HONEY_PAUSE_I"][1] + hits["p:edit:HONEY_PAUSE_I"][3]) / 2, (hits["p:edit:HONEY_PAUSE_I"][2] + hits["p:edit:HONEY_PAUSE_I"][4]) / 2]) == "p:edit:HONEY_PAUSE_I", "un clic au centre de la valeur tombe sur la saisie")
view.s["edit"] = ("p", "HONEY_PAUSE_I")
view.draw()
check(view.s["edit_rect"] is not None, "en saisie : le rectangle du champ est fourni à la fenêtre")
view.s["edit"] = None
settings.set_value("HONEY_PAUSE_I", 0.15)
check(abs(C.HONEY_PAUSE_I - 0.15) < 1e-9, "valeur tapée (0.15) appliquée au bot")
settings.set_value("HONEY_PAUSE_I", 9)
check(abs(C.HONEY_PAUSE_I - 2.0) < 1e-9, "valeur tapée hors bornes : ramenée au maximum")
settings.set_value("HONEY_PAUSE_I", v0)
view.act("sub:honey:honeyflee")
view.draw()
check(any(h[0].startswith("p:+:HONEY_STAR_SAMPLES") for h in view.s["hits"]), "changer de sous-onglet")
view.act("rsttab:honeyflee")
view.act("run:honey")
check(hub._busy and hub._queue.get_nowait() == ("honey", 5), "▶ / LANCER met le mode en file")
view.act("run:hatch")
check(hub._queue.empty(), "un 2e lancement est ignoré tant qu'un mode tourne")
view.act("grp:egg")
check(hub._page is None and hub._grp == "egg", "changer de groupe revient à la liste")
for _ in range(2):
    view.act("resetall")
check(settings.version() > 0 and not settings._SAVED, "réinitialisation totale : 2 clics nécessaires")

view.act("grp:egg")
check(any(h[0] == "speed:3" for h in view.s["hits"]) or (view.draw() and any(h[0] == "speed:3" for h in view.s["hits"])), "le sélecteur x1..x4 est présent sur toutes les pages")
view.act("speed:2")
check(settings.speed() == 2 and abs(C.TIME_K - 1.5) < 1e-9, "clic sur x2 : vitesse changée en direct")
view.draw()
check("VITESSE DU JEU" in cv.texts() and any("pauses ×2.00" in str(x) for x in cv.texts()), "le HUD affiche le facteur des trajets et des pauses")
view.act("speed:4")
check(settings.speed() == 4, "clic sur x4 : retour à la vitesse de référence")

# ------------------------------------------------------------------ 6. redessin conditionnel
print("6. Allègement : redessin seulement si changement")
hub, cv, view = make()
view.draw()
s1 = view.signature()
check(view.signature() == s1, "au repos : signature identique, aucun redessin")
hub.set(action="x")
check(view.signature() != s1, "une donnée change : redessin")
sim_run(hub, "hatch")
view.draw()
import time
a = view.signature()
time.sleep(0.2)
check(view.signature() != a, "en marche : l'animation redessine ~6 fois par seconde")

# ------------------------------------------------------------------ 7. nouveaux onglets (élevage / test-outils / système)
print("7. Onglets : ÉLEVAGE, TEST/OUTILS, SYSTÈME")
ids = lambda g: [m.id for m in modes.in_group(g)]
check(dict(modes.GROUPS) == {"egg": "ÉLEVAGE", "hunt": "CHASSE", "tools": "TEST/OUTILS", "sys": "SYSTÈME"}, "4 onglets : ÉLEVAGE, CHASSE, TEST/OUTILS, SYSTÈME")
check({"express", "shinyexp"} <= set(ids("egg")) and "sixiv" not in set(ids("egg")), "Breed express et Breed shiny express sont dans ÉLEVAGE (Breed 6IV supprimé)")
check(not ({"full", "collect", "legend", "grass"} & {m.id for m in modes.MODES}), "Breed total, Prendre les oeufs, Reset légendaire, Chasse shiny herbes : supprimés du HUD")
check({"honey", "shinyhunt"} <= set(ids("hunt")), "CHASSE : shiny légendaire et herbes miel conservés")
check({"iv"} <= set(ids("tools")) and "center" not in set(ids("tools")), "TEST/OUTILS : Check IV (plus de test route du Centre)")
src = open(os.path.join(ROOT, "egg_bot.py"), encoding="utf-8").read()
check(all(f'"{tid}"' in src for tid in modes.TOOLS), "chaque test de modes.TOOLS a sa fonction dans egg_bot.TOOL_FUNCS")
check(all(f'"{m}"' in src for m in ids("egg") + ids("hunt") + ["iv", "buyhoney"]), "chaque mode du HUD a son runner dans egg_bot.RUNNERS")

hub, cv, view = make()
hub._grp = "sys"
view.draw()
names = [h[0] for h in view.s["hits"]]
check("opt:sound" in names and "resetall" in names and "hudhome" in names, "SYSTÈME : options visibles tout de suite, sans clic en plus")
check(not any(n.startswith("open:") for n in names) and "back" not in names, "SYSTÈME : plus de ligne « Options & raccourcis » à cliquer, pas de bouton Retour")
check("RACCOURCIS" in cv.texts(), "SYSTÈME : les raccourcis clavier sont affichés")

hub, cv, view = make()
hub._grp = "tools"
for sec, label, _h in modes.TOOL_SECTIONS:
    hub._sub["tools"] = sec
    view.draw()
    names = [h[0] for h in view.s["hits"]]
    check(f"sub:tools:{sec}" in names, f"TEST/OUTILS : puce « {label} » présente")
    if sec == "mods":
        check({"open:iv", "run:iv"} <= set(names) and "open:center" not in set(names), "TEST/OUTILS > Outils : Check IV (réglages + lancer)")
    else:
        want = {f"run:{tid}" for tid, _t, _s in modes.tools_in_section(sec)}
        check(want <= set(names) and want, f"TEST/OUTILS > {label} : {len(want)} tests lançables d'un clic")
hub._sub["tools"] = "read"
view.act("run:t_oh")
check(hub._busy and hub._queue.get_nowait() == ("t_oh", 5), "clic sur un test : lancé comme un mode (aucune console)")
view.act("run:t_star")
check(hub._queue.empty(), "un 2e test est ignoré tant qu'un test tourne")
hub._log = ["Analyse dans 3 secondes", "hatch_oh.png : confiance 0.93 (seuil 0.80) -> vu", "« Oh ? » DÉTECTÉ : le bot réagira à l'éclosion."]
view.draw()
check("RÉSULTAT" in cv.texts() and any("DÉTECTÉ" in str(x) for x in cv.texts()), "cadre RÉSULTAT : affiche ce que le test a écrit")
hub, cv, view = make()
hub.add("ligne 1\nligne 2")
check(hub._log[-2:] == ["ligne 1", "ligne 2"], "Hub.add garde l'historique des lignes (cadre RÉSULTAT)")
hub._grp = "tools"
view.act("open:iv")
check(hub._page == "iv" and hub._grp == "tools", "ouvrir Check IV : page de réglages, dans l'onglet TEST/OUTILS")
hub._grp = "tools"; view.act("open:res")
check(hub._page == "res" and hub._grp == "tools", "la page Résultats s'ouvre dans l'onglet où l'on est (pas de saut d'onglet)")
view.draw()
view.act("back")
check(hub._page is None, "Retour : retour à la liste de l'onglet")

print()
print("RÉSULTAT :", "tout est bon" if not FAILS else f"{len(FAILS)} échec(s) : {FAILS}")
if __name__ == "__main__":
    sys.exit(1 if FAILS else 0)
