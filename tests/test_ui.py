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
settings.set_value("lc:reset_wait", 9.0)
check(legend_cfg.snapshot()["reset_wait"] == 9.0, "réglages des resets (lc:) passent par legend_cfg")
settings.toggle("rt:fly_menu")
check(C.RUNTIME["fly_menu"] is True, "interrupteur runtime (rt:)")
settings.reset("RESET_INPUT"); settings.reset("lc:reset_wait"); settings.reset("rt:fly_menu")
check(C.RESET_INPUT == settings.default("RESET_INPUT") and legend_cfg.snapshot()["reset_wait"] == float(C.LEGEND_AFTER_RESET_WAIT), "↺ remet un réglage par défaut")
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
print("3. Dessin du HUD « barre » (faux canvas)")
from eggbot.ui.hub import Hub                         # noqa: E402
from eggbot.ui.bar import BarView, CHIPS, fmt_val, unit_of   # noqa: E402
from eggbot.ui.theme import THEME_ORDER, apply_theme, T as COL   # noqa: E402


class Font:
    def measure(self, t):
        return len(str(t)) * 5.5         # ~ largeur moyenne de Segoe UI 9 pt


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
                        _ver=0, _t0=None, _frozen=0.0, _queue=queue.Queue(), _busy=False, _mode=None, _last_mode=None, _status="Prêt",
                        count=5, _want_nav=None, _off=None, _grp="egg", _page=None, _sub={}, _collapsed=False, _log=[])
    hub.save_pos = lambda: None
    hub.set_theme = lambda n: setattr(hub, "_theme", apply_theme(n))
    cv = Canvas()
    fonts = {k: Font() for k in ("title", "row", "text", "small", "tag", "mono", "monob", "num", "big", "chip")}
    view = BarView(hub, cv, fonts)
    view.ANIM = False                                       # état final directement (les animations sont testées à part)
    return hub, cv, view


def sim_run(hub, mode, **kw):
    hub.pick(mode, 5)
    hub.set(state="run", title=modes.get(mode).title, **kw)


errs = []
for th in THEME_ORDER:
    apply_theme(th)
    for m in modes.MODES:
        for t in (m.tabs or ()):
            for ptab in ("set", "res", "rules"):
                hub, cv, view = make()
                hub._sel, hub._panel, hub._ptab = m.id, "mode", ptab
                hub._sub[m.id] = t
                hub._s["ivs"] = [{"g": "M", "s": [31, 31, 20, 31, 5, 31], "n": 4, "sh": False}, {"g": "F", "s": [31] * 6, "n": 6, "sh": True}]
                try:
                    view.draw()
                except Exception as e:
                    errs.append((th, m.id, t, ptab, repr(e)))
    for tsec in (None, "read", "calib"):
        hub, cv, view = make()
        hub._panel, hub._tsec = "tools", tsec
        hub._log = ["ligne 1", "ligne 2"]
        try:
            view.draw()
        except Exception as e:
            errs.append((th, "tools", tsec, repr(e)))
hmax = 0
for m in modes.MODES:
    for t in (m.tabs or ()):
        for ptab in ("set", "res", "rules"):
            hub, cv, view = make()
            hub._sel, hub._panel, hub._ptab = m.id, "mode", ptab
            hub._sub[m.id] = t
            hmax = max(hmax, view.draw())
for tsec in (None, "read", "calib"):
    hub, cv, view = make()
    hub._panel, hub._tsec = "tools", tsec
    hub._log = ["ligne"] * 12
    hmax = max(hmax, view.draw())
check(hmax < BarView.WIN_H, f"le plus grand menu ({hmax} px) tient dans la fenêtre fixe ({BarView.WIN_H} px)")
check(not errs, f"11 thèmes × tous les modes / sous-onglets / onglets du menu se dessinent {errs[:3]}")
apply_theme("neon")
check("hatch" not in CHIPS and CHIPS[-1] == "happy" and CHIPS[-2] == "buyhoney", "puces : plus d'Éclore, Bonheur après Achat miel")

print("4. Barre : progression, rencontres, version")
hub, cv, view = make()
sim_run(hub, "express", value=41, total=100)
view.draw()
check("41 %" in cv.texts(), "progression en % affichée")
hub, cv, view = make()
sim_run(hub, "shinyhunt", value=1284, total=5000)
view.draw()
check("1 284" in cv.texts(), "chasse : compteur de rencontres à la place du %")
from eggbot import __version__                       # noqa: E402
hub, cv, view = make()
hub._panel = "tools"
view.draw()
check(any(f"v{__version__}" in str(t) for t in cv.texts()), f"la version installée (v{__version__}) est affichée dans Outils")

# ------------------------------------------------------------------ 5. clics
print("5. Clics, molette, menu")
hub, cv, view = make()
h0 = view.draw()
view.act("menu"); h2 = view.draw()
check(h2 > h0, "clic sur le titre : ouvre le menu")
view.act("menu")
check("hud:compact" not in [h[0] for h in view.s["hits"]], "plus d'option Compact / Normal")
view.act("mode:honey"); view.draw()
check(hub._panel == "mode" and hub._sel == "honey", "clic sur une puce : ouvre les réglages du mode")
names = [h[0] for h in view.s["hits"]]
check(any(n.startswith("p:+:HONEY_PAUSE_I") for n in names), "le menu affiche les réglages du mode (HONEY_PAUSE_I)")
v0 = settings.get("HONEY_PAUSE_I")
view.act("p:+:HONEY_PAUSE_I")
check(abs(settings.get("HONEY_PAUSE_I") - (v0 + 0.05)) < 1e-9 and abs(C.HONEY_PAUSE_I - (v0 + 0.05)) < 1e-9, "clic › : valeur changée immédiatement dans le bot")
check(view.wheel("p:row:HONEY_PAUSE_I", -1) and abs(settings.get("HONEY_PAUSE_I") - v0) < 1e-9, "molette sur la ligne : -1 pas")
check(view.wheel("p:edit:HONEY_PAUSE_I", 1, 10) and abs(settings.get("HONEY_PAUSE_I") - (v0 + 0.5)) < 1e-9, "Ctrl + molette : 10 pas d'un coup")
settings.set_value("HONEY_PAUSE_I", v0)
view.draw()
hits = {h[0]: h for h in view.s["hits"]}
order = [h[0] for h in view.s["hits"]]
check("p:edit:HONEY_PAUSE_I" in hits and order.index("p:edit:HONEY_PAUSE_I") < order.index("p:row:HONEY_PAUSE_I"), "la valeur est cliquable / glissable, prioritaire sur la ligne")
view.s["edit"] = ("p", "HONEY_PAUSE_I")
view.draw()
check(view.s["edit_rect"] is not None, "en saisie : le rectangle du champ est fourni à la fenêtre")
view.s["edit"] = None
check(unit_of("EGG_TALK_DELAY") == (1000, "ms") and fmt_val("EGG_TALK_DELAY").endswith(" ms"), "timings courts affichés en ms")
check(unit_of("MAN_CONF") == (1, ""), "les seuils ne sont pas des durées")
settings.set_value("HONEY_PAUSE_I", 9)
check(abs(C.HONEY_PAUSE_I - 2.0) < 1e-9, "valeur hors bornes : ramenée au maximum")
settings.set_value("HONEY_PAUSE_I", v0)
view.act("sub:honey:honeyflee"); view.draw()
check(any(h[0].startswith("p:+:HONEY_STAR_SAMPLES") for h in view.s["hits"]), "changer de sous-onglet")
view.act("rsttab:honeyflee")
view.act("run:honey")
check(hub._busy and hub._queue.get_nowait() == ("honey", 5), "Lancer met le mode en file")
view.act("run:express")
check(hub._queue.empty(), "un 2e lancement est ignoré tant qu'un mode tourne")
view.act("mode:honey")
check(hub._panel is None, "2e clic sur la même puce : ferme le menu")
view.act("theme:pikachu")
check(hub._theme == "pikachu" and COL["acc1"] == "#facc15", "thème Pikachu appliqué")
view.act("theme:ocean")
check(hub._theme == "neon", "ancien thème supprimé (Océan) : retour à Néon")
view.act("theme:neon")
targets.add_rule(); n0 = targets.get_rules()[0]["n"]
check(view.wheel("nv:0", 1) and targets.get_rules()[0]["n"] == min(6, n0 + 1), "molette sur le nombre d'IV d'une règle")
targets.delete_rule(0)
hub._page = "res"; view.draw()
check(hub._panel == "mode" and hub._ptab == "res", "résultats IV envoyés par le bot : ouvre l'onglet Résultats")
view.draw()
names = [h[0] for h in view.s["hits"]]
zx = {h[0]: h[1] for h in view.s["hits"]}
check(all(f"speed:{n}" in zx for n in (1, 2, 3, 4)) and zx["mode:happy"] < zx["speed:1"] < zx["outils"], "vitesse ×1..×4 dans la barre, à côté de Bonheur")
view.act("speed:2")
check(settings.speed() == 2 and abs(C.TIME_K - 1.5) < 1e-9, "vitesse x2 : changée en direct")
view.act("speed:4")
hub, cv, view = make()
hub._panel, hub._tsec = "tools", "read"
view.draw()
names = [h[0] for h in view.s["hits"]]
want = {f"run:{tid}" for tid, _t, _s in modes.tools_in_section("read")}
check(want <= set(names) and "opt:sound" in names and "hudhome" in names and "quit" in names, "Outils : tests, options, Ramener, Quitter")
check(not [n for n, x1, y1, x2, y2 in view.s["hits"] if x2 > BarView.WIDTH + 0.5], "aucune zone hors de la fenêtre")
view.act("run:t_oh")
check(hub._busy and hub._queue.get_nowait() == ("t_oh", 5), "clic sur un test : lancé comme un mode")
hub._log = ["Analyse dans 3 secondes", "« Oh ? » DÉTECTÉ : le bot réagira à l'éclosion."]
view.draw()
check("RÉSULTAT" in cv.texts() and any("DÉTECTÉ" in str(x) for x in cv.texts()), "cadre RÉSULTAT : affiche ce que le test a écrit")
hub, cv, view = make()
view.draw()
check("quitbtn" in [h[0] for h in view.s["hits"]] and "Quitter" in cv.texts(), "bouton Quitter à la place de Menu")
from eggbot.config import RUNTIME as _RT
view.act("quitbtn"); view.draw()
check(not _RT.get("quit") and "Confirmer ?" in cv.texts(), "1er clic sur Quitter : demande confirmation")
_stop = __import__("eggbot.winio", fromlist=["_stop_flag"])._stop_flag
view.act("quitbtn")
check(_RT.get("quit") is True, "2e clic dans les 3 s : EggBot se ferme")
_RT["quit"] = False; _stop.clear()
hub, cv, view = make()
hub.add("ligne 1\nligne 2")
check(hub._log[-2:] == ["ligne 1", "ligne 2"], "Hub.add garde l'historique des lignes (cadre RÉSULTAT)")

import time
print("5b. Animations")


def run_frames(view, sec):
    """Simule la boucle rapide de hub.py (~30 images / s) pendant sec secondes. Retourne la hauteur VISIBLE."""
    end = time.time() + sec
    view.draw()
    while time.time() < end:
        time.sleep(0.033)
        view.draw()
    return view.vis_h


hub, cv, view = make()
view.ANIM = True
h0 = view.draw()
view.act("mode:express"); hw = view.draw()
check(any(k.get("fill") == COL["key"] for kind, a, k in cv.items if kind == "rect"), "un cache transparent masque la partie pas encore dépliée")
h1 = run_frames(view, 0.08)
h2 = run_frames(view, 0.3)
check(h0 < h1 < h2, f"le menu se déroule ({h0} -> {h1:.0f} -> {h2:.0f})")
check(hw >= h2, "pendant l'animation la fenêtre a déjà sa taille finale (pas de bande noire)")
view.act("menu"); view.draw()
h3 = run_frames(view, 0.06)
check(h3 > h0 + 1, "le menu se replie en glissant (encore visible juste après la fermeture)")
run_frames(view, 0.3)
check(view.draw() == h0, "puis disparaît (la fenêtre reprend sa taille)")
check(not view.fast(), "au repos : plus de boucle rapide")
view.act("collapse"); view.draw()
run_frames(view, 0.3); hc = view.draw()
check(hc < h0 and hub._collapsed, f"flèche : la 2e ligne se replie ({hc} < {h0})")
view.act("collapse"); view.draw()
run_frames(view, 0.3)
check(view.draw() == h0 and not hub._collapsed, "flèche : la 2e ligne revient")
sim_run(hub, "express", value=0, total=10); view.draw()
hub.set(value=3); view.draw()
run_frames(view, 0.05)
check(0 < view.fx["disp"] < 0.3 and view.fast(), "la barre de progression avance en glissant")
check(view.fx["flash"][0] == 2, "le segment qui vient de se remplir s'allume")
run_frames(view, 1.0)
check(abs(view.fx["disp"] - 0.3) < 1e-6, "puis s'arrête sur la bonne valeur")
view.s["hover"] = "mode:honey"; view.draw(); a = view.hov("mode:honey")
run_frames(view, 0.25)
check(0 <= a < 1 and view.hov("mode:honey") == 1.0, "survol en fondu")
view.act("opt:anim")
check(not view.ANIM and not view.wants_fast(), "interrupteur Animations : tout est coupé, plus de boucle rapide")
view.act("opt:anim")
check(view.ANIM, "interrupteur Animations : rallumé")
view.act("p:tog:EGG_WATCH_WHILE_RIDING")
settings.reset("EGG_WATCH_WHILE_RIDING")

print("5c. Onglets et règles")
from eggbot.ui.bar import ptabs_of                   # noqa: E402
check([t for t, _l in ptabs_of("express")] == ["set", "res", "rules"] and [t for t, _l in ptabs_of("shinyexp")] == ["set", "rules"]
      and [t for t, _l in ptabs_of("iv")] == ["set", "res"], "Résultats / Règles seulement pour Breed express, Breed shiny, Check IV")
check(all(ptabs_of(m) == (("set", "Réglages"),) for m in ("shinyhunt", "honey", "buyhoney", "happy")), "Légendaire, Herbes miel, Achat miel, Bonheur : Réglages seulement")
hub, cv, view = make()
targets.add_rule(); targets.set_n(0, 3)
hub._sel, hub._panel, hub._ptab = "express", "mode", "rules"
view.draw()
check("3" in cv.texts(), "règle : le nombre d'IV à 31 est affiché")
check("Reset et continuer" in cv.texts() and not any("Relâcher" in str(t) for t in cv.texts()), "Sinon : « Reset et continuer »")
check("p:tog:EXPRESS_LIMIT_LOTS" in [h[0] for h in view.s["hits"]] and not any(h[0].endswith("EXPRESS_MAX_LOTS") for h in view.s["hits"]),
      "limite de lots : case à cocher, nombre caché tant qu'elle est décochée")
view.act("p:tog:EXPRESS_LIMIT_LOTS"); view.draw()
check(C.EXPRESS_LIMIT_LOTS is True and any(h[0] == "p:edit:EXPRESS_MAX_LOTS" for h in view.s["hits"]), "case cochée : le nombre de lots apparaît et s'applique au bot")
from eggbot import session as S                     # noqa: E402
check(S._express_limit() == int(C.EXPRESS_MAX_LOTS), "Breed express : limite active quand la case est cochée")
view.act("p:tog:EXPRESS_LIMIT_LOTS")
check(S._express_limit() is None, "Breed express : aucune limite quand la case est décochée")
targets.delete_rule(0)
hub._sel = "shinyexp"; view.draw()
check(any("shiny" in str(t) for t in cv.texts()) and "p:tog:EXPRESS_LIMIT_LOTS" in [h[0] for h in view.s["hits"]], "Breed shiny : onglet Règles avec l'arrêt shiny et la limite de lots")
hub._sel, hub._ptab = "honey", "res"; view.draw()
check(not any("TABLEAU" in str(t).upper() for t in cv.texts()), "Herbes miel : pas de tableau des IV")

titles = []
with mock.patch.object(S, "aside_enabled", lambda: True), mock.patch.object(S, "_egg_goal", lambda: 5), mock.patch.object(S, "_party_full", lambda: False), \
     mock.patch.object(S, "ui_set", lambda **kw: titles.append(kw.get("title"))):
    S.eggs_in_party = 3; S._phase_title(True)
    S.eggs_in_party = 5; S._phase_title(True)
    S.eggs_in_party = 2; S._phase_title(False)
check(titles == ["Récupération des oeufs", "Éclosion en cours", "Éclosion en cours"],
      f"titre : « Éclosion en cours » dès que l'équipe a tous ses oeufs, sans attendre la 1re éclosion {titles}")

# ------------------------------------------------------------------ 6. redessin conditionnel
print("6. Allègement : redessin seulement si changement")
hub, cv, view = make()
view.draw()
s1 = view.signature()
check(view.signature() == s1, "au repos : signature identique, aucun redessin")
hub.set(action="x")
check(view.signature() != s1, "une donnée change : redessin")
sim_run(hub, "express")
view.ANIM = True
view.draw()
import time
a = view.signature()
time.sleep(0.2)
check(view.signature() != a, "en marche : l'animation redessine en continu (~12 fois par seconde)")

# ------------------------------------------------------------------ 7. catalogue des modes
print("7. Catalogue des modes")
ids = lambda g: [m.id for m in modes.in_group(g)]
check({"express", "shinyexp"} <= set(ids("egg")), "Breed express et Breed shiny express existent")
check({"honey", "shinyhunt"} <= set(ids("hunt")), "CHASSE : shiny légendaire et herbes miel")
src = open(os.path.join(ROOT, "egg_bot.py"), encoding="utf-8").read()
check(all(f'"{tid}"' in src for tid in modes.TOOLS), "chaque test de modes.TOOLS a sa fonction dans egg_bot.TOOL_FUNCS")
check(all(f'"{m}"' in src for m in [c for c in CHIPS if c] + ["iv"]), "chaque mode du HUD a son runner dans egg_bot.RUNNERS")

print()
print("RÉSULTAT :", "tout est bon" if not FAILS else f"{len(FAILS)} échec(s) : {FAILS}")
if __name__ == "__main__":
    sys.exit(1 if FAILS else 0)
