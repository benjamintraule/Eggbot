"""HUD « BARRE » : une barre fine posée sur le jeu, et un menu déroulant.

  ligne 1 : état · titre · progression en segments · % · chrono · Pause · Stop · (action en cours) · Quitter
            (clic sur le titre = ouvrir / fermer le menu)
  ligne 2 : les modes en puces (Éclore, Bonheur | Breed express, Breed shiny | Légendaire, Herbes miel | Achat miel) · Outils
  menu    : onglets Réglages / Résultats / Règles du mode choisi        Outils : tests · général · affichage (thèmes)

Valeurs numériques (timings...) : trois façons de les changer SANS cliquer 10 fois sur ‹ › :
  - GLISSER la valeur à gauche / à droite (comme un curseur) : marche aussi pendant que le bot tourne ;
  - MOLETTE sur la ligne (Ctrl + molette = pas × 10) ;
  - CLIQUER la valeur puis taper le nombre et Entrée (en ms pour les timings).
Les réglages sont enregistrés et appliqués tout de suite par settings.py (valeurs) et targets.py (règles d'arrêt).
Ne dépend pas de tkinter : se dessine aussi sur un faux canvas (tests/test_ui.py, tests/render_bar.py).
Animations (toutes dessinées par tkinter, sans flou ni transparence) : survol en fondu, clic qui s'enfonce, reflet sur la puce active,
interrupteurs qui glissent, menu qui se déroule, segments qui scintillent et se remplissent en douceur (le nouveau segment s'allume),
Pause qui clignote en pause, « Confirmer ? » qui tremble, 2e ligne qui se replie avec la flèche ⌃ / ⌄.
Pendant une animation, hub.py redessine ~30 fois / s (boucle rapide) ; au repos, rien n'est redessiné.
Thèmes : theme.THEMES (Néon, Océan, Rouge platine, Terminal, Papier clair), choisis dans Outils > Affichage, mémorisés dans hub_pos.json.
"""
import math
import time

from ..config import *      # noqa: F401,F403
from .. import __version__, modes, settings, targets
from ..winio import PAUSE_KEY, _stop_flag, is_paused, pause_available, set_console_visible, toggle_pause
from .draw import Draw
from .theme import THEME_ORDER, THEMES, T, acc, lerp, theme_locked

# (id du mode, libellé de la puce) ; None = petit espace entre deux familles
CHIPS = ("express", "shinyexp", None, "shinyhunt", "honey", None, "buyhoney", "happy")
CHIP_LABEL = {"happy": "Bonheur", "express": "Breed express", "shinyexp": "Breed shiny",
              "shinyhunt": "Légendaire", "honey": "Herbes miel", "buyhoney": "Achat miel"}
PTABS = (("set", "Réglages"), ("res", "Résultats"), ("rules", "Règles"))
# onglets du menu selon le mode : Résultats (tableau des IV) et Règles (arrêt + limite de lots) seulement là où ils servent
MODE_PTABS = {"express": ("set", "res", "rules"), "shinyexp": ("set", "rules"), "iv": ("set", "res")}


def ptabs_of(mode_id) -> tuple:
    keep = MODE_PTABS.get(mode_id, ("set",))
    return tuple(t for t in PTABS if t[0] in keep)
# cartes « TESTS » de la page Outils : (action, titre, sous-titre)
TEST_CARDS = (("tsec:read", "Détection", "IV · sexe · étoile"), ("run:t_selftest", "Touches", "capture + clavier"),
              ("mode:iv", "Check IV", "lire l'équipe"), ("tsec:calib", "Calibrer", "trajets enregistrés"))
_TIME_WORDS = ("PAUSE", "DELAY", "WAIT", "SECONDS", "HOLD", "GAP", "TAP", "INTERVAL", "TIMEOUT", "SETTLE", "EXTRA", "POLL", "EVERY", "WINDOW")
SEX3 = (("M", "♂"), ("F", "♀"), ("*", "♂♀"))


def unit_of(key):
    """(facteur d'affichage, unité) d'un réglage. Les durées courtes (≤ 5 s) s'affichent et se tapent en millisecondes."""
    try:
        p = settings.spec(key)
    except KeyError:
        return 1, ""
    if p.kind != "float":
        return 1, ""
    name = key.split(":")[-1].upper()
    if any(w in name for w in _TIME_WORDS):
        return (1000, "ms") if p.hi <= 5 else (1, "s")
    return 1, ""


def fmt_val(key) -> str:
    f, u = unit_of(key)
    if u == "ms":
        return f"{int(round(settings.get(key) * 1000))} ms"
    if u == "s":
        return settings.fmt(key) + " s"
    return settings.fmt(key)


def hms(sec) -> str:
    if sec is None:
        return "00:00:00"
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


class BarView:
    WIDTH = 800           # largeur de la fenêtre (conception)
    WIN_H = 1250          # hauteur FIXE de la fenêtre (conception) : plus que le plus grand menu ; le bas est transparent et laisse passer les clics
    PANEL_W = 490         # largeur du menu déroulant
    H1, H2 = 46, 58       # hauteur des deux lignes de la barre (la 2e : onglets des modes + barre d'XP du profil de chasseur)
    XPH = 16              # bas de la 2e ligne : barre d'XP
    ROW = 32              # hauteur d'une ligne de réglage

    unit_of = staticmethod(unit_of)

    def __init__(self, hub, cv, fonts):
        self.hub, self.cv, self.f = hub, cv, fonts
        self.d = Draw(cv, fonts)
        self.s = {"hover": None, "hits": [], "edit": None, "edit_rect": None}
        self.a1, self.a2 = acc()
        self._anim = self._note = self._gold = False
        self.fx = {"t": time.time(), "fade": {}, "press": (None, 0.0), "sw": {}, "pstate": None, "popen": 0.0, "pclose": (None, 0.0),
                   "coll": None, "coll_t": 0.0, "disp": 0.0, "nfill": 0, "flash": (-1, 0.0), "cont": False}
        self._last, self._lh, self._lz, self._ph, self._edit_rect = None, {}, {}, None, None

    # ------------------------------------------------------------ animations
    _anim_base = True     # False = tout s'affiche directement à l'état final (tests)

    @property
    def ANIM(self) -> bool:
        """Animations actives : interrupteur « Animations » d'Outils > Affichage (RUNTIME["anim"]) et pas en test."""
        return self._anim_base and RUNTIME.get("anim", True)

    @ANIM.setter
    def ANIM(self, val):
        self._anim_base = bool(val)
    F_FADE, F_PRESS, F_SW, F_PANEL, F_COLL, F_FLASH, F_SHAKE = 0.15, 0.14, 0.16, 0.22, 0.20, 0.55, 0.40

    @staticmethod
    def ease(t):
        if t is None:
            return 1.0
        t = max(0.0, min(1.0, t))
        return 1 - (1 - t) ** 3

    def _step(self, now):
        """Avance les transitions (appelé au début de chaque dessin)."""
        fx = self.fx
        dt = max(0.0, min(0.1, now - fx["t"]))
        fx["t"], fx["dt"] = now, dt
        hv = self.s["hover"]
        fade = fx["fade"]
        if hv and hv not in fade:
            fade[hv] = 0.0
        if not self.ANIM:
            dt = 10.0                                    # animations coupées : tout arrive tout de suite à l'état final
        for k in list(fade):
            v = fade[k] + (dt / self.F_FADE) * (1 if k == hv else -1)
            if v <= 0 and k != hv:
                del fade[k]
            else:
                fade[k] = max(0.0, min(1.0, v))
        for k, (pos, target) in list(fx["sw"].items()):
            step = dt / self.F_SW
            pos = min(target, pos + step) if pos < target else max(target, pos - step)
            fx["sw"][k] = (pos, target)

    def hov(self, name) -> float:
        """0..1 : intensité du survol (fondu)."""
        return self.fx["fade"].get(name, 0.0)

    def pressed(self, name) -> float:
        """0..1..0 juste après un clic sur ce bouton (effet « enfoncé »)."""
        n, t = self.fx["press"]
        if not self.ANIM:
            return 0.0
        dt = time.time() - t
        return math.sin(math.pi * dt / self.F_PRESS) if n == name and dt < self.F_PRESS else 0.0

    def shine(self, x1, y1, x2, y2, c1, c2, period=2.6):
        """Reflet clair qui balaie une pilule de gauche à droite (bandes de 2 px, découpées à la forme arrondie)."""
        ph = (time.time() % period) / period
        if ph > 0.5:
            return
        r = (y2 - y1) / 2
        cx = x1 - 16 + (x2 - x1 + 32) * (ph / 0.5)
        for i in range(-12, 12, 2):
            px = cx + i
            if px < x1 or px + 2 > x2:
                continue
            if px < x1 + r:
                half = math.sqrt(max(0.0, r * r - (x1 + r - px) ** 2))
            elif px > x2 - r:
                half = math.sqrt(max(0.0, r * r - (px - (x2 - r)) ** 2))
            else:
                half = r
            if half < 1:
                continue
            base = lerp(c1, c2, (px - x1) / max(1, x2 - x1))
            col = lerp(base, "#ffffff", 0.38 * (1 - abs(i) / 12))
            self.cv.create_rectangle(px, y1 + r - half + 1, px + 2, y1 + r + half - 1, fill=col, outline="")

    # ------------------------------------------------------------ zones cliquables
    def zone(self, name, x1, y1, x2, y2):
        self.s["hits"].append((name, x1, y1, x2, y2))

    def hit(self, x, y):
        for name, x1, y1, x2, y2 in self.s["hits"]:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return name
        return None

    @staticmethod
    def match(r, rules):
        """Index de la règle d'arrêt remplie par cette ligne du tableau des IV, ou None."""
        n, vals = r.get("n"), r.get("s") or []
        if n is None:
            return None
        for k, rule in enumerate(rules):
            if n < rule["n"]:
                continue
            if rule["req"] and (len(vals) < 6 or any(vals[i] != 31 for i in rule["req"])):
                continue
            if rule["sex"] == "*" or rule["sex"] == r.get("g"):
                return k
        return None

    def wrap(self, text, font, width):
        """Découpe un texte en lignes qui tiennent dans `width`."""
        lines, cur = [], ""
        for word in text.split(" "):
            test = (cur + " " + word).strip()
            if cur and font.measure(test) > width:
                lines.append(cur)
                cur = word
            else:
                cur = test
        if cur:
            lines.append(cur)
        return lines

    # ------------------------------------------------------------ vitesse du jeu (bouton « Lire »)
    def speed_seen(self) -> str:
        try:
            from .. import speedread
            return speedread.watch_status()
        except Exception:
            return ""

    def speed_note(self) -> str:
        """Message du bouton Lire (~6 s), sinon celui de la surveillance de la vitesse."""
        text, until = getattr(self.hub, "_speed_msg", ("", 0.0))
        if text and time.time() < until:
            return text
        try:
            from .. import speedread
            return speedread.current_note()
        except Exception:
            return ""

    def read_speed(self) -> None:
        """Lit le badge de vitesse du jeu dans un fil à part (l'interface ne se fige pas pendant les captures)."""
        import threading
        hub = self.hub
        if getattr(hub, "_speed_reading", False):
            return
        hub._speed_reading = True
        hub._speed_msg = ("Lecture de la vitesse du jeu...", time.time() + 30)

        def work():
            try:
                from .. import speedread
                speedread.sync(announce=lambda m: setattr(hub, "_speed_msg", (m, time.time() + 6)))
            except BaseException as e:                     # SystemExit (arrêt demandé) compris : jamais d'erreur dans le HUD
                hub._speed_msg = (f"Lecture impossible : {e}", time.time() + 6)
            finally:
                hub._speed_reading = False
                hub._ver = getattr(hub, "_ver", 0) + 1
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ outils de dessin
    def gpill(self, x1, y1, x2, y2, c1=None, c2=None):
        """Pilule remplie d'un dégradé horizontal (accent du thème par défaut)."""
        a1, a2 = acc()
        c1, c2 = c1 or a1, c2 or a2
        h = y2 - y1
        if c1 == c2 or x2 - x1 < 2.4 * h:                    # pilule trop courte pour un dégradé propre (ex. ×4) : une seule couleur
            return self.d.rrect(x1, y1, x2, y2, h / 2, fill=c1 if c1 == c2 else lerp(c1, c2, 0.5), outline="")
        self.cv.create_oval(x1, y1, x1 + h, y2, fill=c1, outline="")
        self.cv.create_oval(x2 - h, y1, x2, y2, fill=c2, outline="")
        self.d.gradient_h(x1 + h / 2, y1, x2 - h / 2, y2, c1, c2)

    def chevron(self, cx, cy, d, color, s=3.5, w=1.6):
        if d == "<":
            pts = (cx + s / 2, cy - s, cx - s / 2, cy, cx + s / 2, cy + s)
        elif d == ">":
            pts = (cx - s / 2, cy - s, cx + s / 2, cy, cx - s / 2, cy + s)
        elif d == "^":
            pts = (cx - s, cy + s / 2, cx, cy - s / 2, cx + s, cy + s / 2)
        else:
            pts = (cx - s, cy - s / 2, cx, cy + s / 2, cx + s, cy - s / 2)
        self.cv.create_line(*pts, fill=color, width=w)

    def switch(self, x, cy, on, name=None, key=None):
        """Interrupteur 34 × 18 : le bouton rond GLISSE et la couleur passe en fondu (key = identifiant de l'animation)."""
        key = key or name or f"{x:.0f}:{cy:.0f}"
        pos, target = self.fx["sw"].get(key, (1.0 if on else 0.0, 1.0 if on else 0.0))
        target = 1.0 if on else 0.0
        self.fx["sw"][key] = (pos, target)
        if not self.ANIM:
            pos = target
            self.fx["sw"][key] = (pos, target)
        e = self.ease(pos) if target else 1 - self.ease(1 - pos)
        a1, a2 = acc()
        if e > 0.02:
            self.gpill(x, cy - 9, x + 34, cy + 9, lerp(T["track"], a1, e), lerp(T["track"], a2, e))
        else:
            self.d.rrect(x, cy - 9, x + 34, cy + 9, 9, fill=T["track"], outline=T["line"])
        kx = x + 3 + 16 * e
        r = 6 + e
        self.cv.create_oval(kx + 6 - r, cy - r, kx + 6 + r, cy + r, fill=lerp(T["dim"], "#ffffff", e), outline="")
        if name:
            self.zone(name, x - 4, cy - 12, x + 38, cy + 12)

    def chip_btn(self, name, x1, y1, x2, y2, label, on=False, font="text", outline_acc=False, dim=False):
        h = 0.0 if dim else self.hov(name)
        pr = self.pressed(name)
        self.zone(name, x1, y1, x2, y2)
        if pr:                                                # effet « enfoncé » : la puce rétrécit un instant
            x1, y1, x2, y2 = x1 + 2 * pr, y1 + 1.2 * pr, x2 - 2 * pr, y2 - 1.2 * pr
        if on:
            a1, a2 = acc()
            if pr:
                a1, a2 = lerp(a1, "#ffffff", 0.25 * pr), lerp(a2, "#ffffff", 0.25 * pr)
            self.gpill(x1, y1, x2, y2, a1, a2)
            if self.ANIM and getattr(self.cv, "layer_tag", None) in (None, "row2") and name.startswith(("mode:", "outils")):
                self.shine(x1, y1, x2, y2, a1, a2)
            self.fx["cont"] = True
            fg = T["on_acc"]
        else:
            fill = lerp(T["panel"], T["row_hi"], h)
            if pr:
                fill = lerp(fill, acc()[0], 0.30 * pr)
            self.d.rrect(x1, y1, x2, y2, (y2 - y1) / 2, fill=fill, outline=acc()[0] if outline_acc else lerp(T["line"], acc()[0], h))
            fg = T["faint"] if dim else (acc()[0] if outline_acc else T["text"])
        self.cv.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=label, fill=fg, font=self.f[font])

    def small_btn(self, name, x1, y1, x2, y2, dim=False):
        h = 0.0 if dim else self.hov(name)
        pr = self.pressed(name)
        self.zone(name, x1, y1, x2, y2)
        if pr:
            x1, y1, x2, y2 = x1 + 1.5 * pr, y1 + 1.5 * pr, x2 - 1.5 * pr, y2 - 1.5 * pr
        fill = lerp(T["bg"], T["row_hi"], h)
        if pr:
            fill = lerp(fill, acc()[0], 0.35 * pr)
        self.d.rrect(x1, y1, x2, y2, 6, fill=fill, outline=lerp(T["line"], acc()[0], max(h, pr)))

    def round_btn(self, name, cx, cy, outline=None, r=14):
        """Bouton rond de la barre (pause, stop, flèche) : survol en fondu + effet enfoncé."""
        h, pr = self.hov(name), self.pressed(name)
        rr = r - 1.6 * pr
        self.d.rrect(cx - rr, cy - rr, cx + rr, cy + rr, rr, fill=lerp(lerp(T["bg"], T["row_hi"], h), acc()[0], 0.30 * pr),
                     outline=outline or lerp(T["line"], acc()[0], h))
        self.zone(name, cx - r, cy - r, cx + r, cy + r)

    def quit_armed(self) -> bool:
        return time.time() - getattr(self.hub, "_quit_t", 0.0) < 3.0

    def note(self) -> str:
        t, until = self.s.get("note") or ("", 0)
        return t if time.time() < until else ""

    # ------------------------------------------------------------ redessin seulement si nécessaire
    def selected(self):
        """Mode dont le menu montre les réglages."""
        hub = self.hub
        sel = getattr(hub, "_sel", None)
        m = modes.get(sel)
        if m is None or not m.tabs:
            m = modes.get(hub._last_mode) if modes.get(hub._last_mode) and modes.get(hub._last_mode).tabs else modes.get("express")
        return m

    # ------------------------------------------------------------ actions
    def act(self, name: str) -> None:
        hub = self.hub
        k, _, rest = name.partition(":")
        self.fx["press"] = (name, time.time())
        if k == "collapse":
            hub._collapsed = not hub._collapsed
            hub.save_pos()
        elif k == "quitbtn":
            if self.quit_armed():
                hub._quit_t = 0.0
                return self.act("quit")
            hub._quit_t = time.time()
        elif k == "menu":
            hub._panel = None if hub._panel else "mode"
        elif k == "mode":
            if hub._panel == "mode" and getattr(hub, "_sel", None) == rest:
                hub._panel = None
            else:
                hub._sel, hub._panel, hub._ptab = rest, "mode", "set"
            hub.save_pos()
        elif k == "tracker":
            from .. import tracker
            tracker.toggle_window()
        elif k == "xpbar":
            from .. import tracker
            tracker.open_tab("profile")
        elif k == "outils":
            hub._panel = None if hub._panel == "tools" else "tools"
        elif k == "ptab":
            hub._ptab = rest
        elif k == "tsec":
            hub._tsec = None if hub._tsec == rest else rest
        elif k == "theme":
            if not theme_locked(rest):                 # thème récompense pas encore débloqué : rien (le niveau requis est affiché)
                hub.set_theme(rest)
        elif k == "speed":
            if rest == "auto":
                self.read_speed()
            else:
                settings.set_speed(int(rest))
        elif k == "run":
            hub.pick(rest, hub.count)
        elif k == "sub":
            page, _, tab = rest.partition(":")
            hub._sub[page] = tab
        elif k == "hudhome":
            hub.reset_position()
        elif k == "hudsize":
            if rest == "auto":
                hub.auto_scale_pref()
            else:
                hub.bump_scale(0.1 if rest == "+" else -0.1)
        elif k == "minus" and not hub._busy:
            hub.count = max(1, hub.count - 1)
        elif k == "plus" and not hub._busy:
            hub.count = min(99, hub.count + 1)
        elif k == "p":                                       # réglage : p:<opération>:<clé>
            op, _, key = rest.partition(":")
            {"tog": settings.toggle, "cyc": settings.cycle, "rst": settings.reset,
             "-": lambda x: settings.bump(x, -1), "+": lambda x: settings.bump(x, +1)}.get(op, lambda x: None)(key)
        elif k == "rsttab":
            settings.reset_tab(rest)
        elif k == "opt":
            if rest == "console":
                want = not RUNTIME.get("console", True)
                if set_console_visible(want):
                    RUNTIME["console"] = want
            else:
                RUNTIME[rest] = not RUNTIME.get(rest, settings._RT_DEFAULTS.get(rest, True))
                if rest == "anim":
                    hub.save_pos()                                # mémorisé comme le thème
        elif k == "pause":
            toggle_pause()
        elif k == "stop":
            _stop_flag.set()
        elif k == "quit":
            RUNTIME["quit"] = True
            hub._status = "Fermeture..."
            _stop_flag.set()
        # --- règles d'arrêt (enregistrées tout de suite dans iv_rules.json)
        elif k == "add":
            targets.add_rule()
        elif k == "shiny":
            targets.toggle_shiny()
        elif k == "del":
            targets.delete_rule(int(rest))
        elif k == "sex":
            i, _, code = rest.partition(":")
            targets.set_sex(int(i), code)
        elif k in ("nm", "np"):
            i = int(rest)
            rules = targets.get_rules()
            if 0 <= i < len(rules):
                targets.set_n(i, rules[i]["n"] + (1 if k == "np" else -1))
        elif k == "req":
            i, _, st_ = rest.partition(":")
            targets.toggle_req(int(i), int(st_))
        hub._ver += 1

    def wheel(self, name: str, direction: int, mult: int = 1) -> bool:
        if name.startswith("nv:"):
            i = int(name.split(":")[1])
            rules = targets.get_rules()
            if 0 <= i < len(rules):
                targets.set_n(i, rules[i]["n"] + direction)
                return True
            return False
        if name.startswith("speed:"):
            settings.set_speed(max(1, min(4, settings.speed() + direction)))
            return True
        if name.startswith("p:"):
            _, op, key = name.split(":", 2)
            if op in ("-", "+", "row", "edit"):
                p = settings.spec(key)
                if p.kind in ("int", "float"):
                    settings.bump(key, direction, mult)
                    return True
                if p.kind == "choice":
                    settings.cycle(key)
                    return True
            return False
        if not self.hub._busy and name in ("minus", "plus", "count", "countedit"):
            self.hub.count = max(1, min(99, self.hub.count + direction * mult))
            return True
        return False

    # ------------------------------------------------------------ dessin complet
    # ------------------------------------------------------------ dessin par COUCHES (ligne 1 · ligne 2 · menu)
    # Seule la couche qui change est effacée et redessinée : la vague de la barre de progression ne redessine que la ligne 1,
    # le reflet de la puce active que la ligne 2, et le menu (le plus lourd) seulement quand son contenu change.
    LAYERS = True          # False (tests, aperçus) : tout est redessiné à chaque fois

    def _coll(self, now):
        """(hauteur de la barre, ouverture 0..1 de la 2e ligne, animation en cours ?) : la 2e ligne se replie avec la flèche."""
        fx, hub = self.fx, self.hub
        coll = bool(hub._collapsed) and not hub._panel
        if fx["coll"] is None:
            fx["coll"] = coll
        elif fx["coll"] != coll:
            fx["coll"], fx["coll_t"] = coll, now
        t = (now - fx["coll_t"]) / self.F_COLL if self.ANIM else None
        e = self.ease(t)
        open2 = (1 - e) if coll else e
        return self.H1 + self.H2 * open2, open2, t is not None and t < 1.0

    def _panel_state(self, now):
        """(menu affiché, ouverture 0..1, en train de se fermer ?) : le menu se déroule / se replie."""
        fx, cur = self.fx, self.hub._panel
        if cur != fx["pstate"]:
            if cur and not fx["pstate"]:
                fx["popen"] = now
            elif fx["pstate"] and not cur:
                fx["pclose"] = (fx["pstate"], now)
            fx["pstate"] = cur
        closing, tclose = fx["pclose"]
        if cur:
            return cur, self.ease((now - fx["popen"]) / self.F_PANEL if self.ANIM else None), False
        if self.ANIM and closing and now - tclose < self.F_PANEL:
            return closing, 1 - self.ease((now - tclose) / self.F_PANEL), True
        return None, 0.0, False

    def _moving(self, layer, now) -> bool:
        """Une transition (survol, clic, interrupteur) est-elle en cours sur une zone de cette couche ?"""
        if not self.ANIM:
            return False
        names = self._lz.get(layer, ())
        hv = self.s["hover"]
        for k, v in self.fx["fade"].items():
            if k in names and (0 < v < 1 or (k != hv and v > 0) or (k == hv and v < 1)):
                return True
        pn, pt = self.fx["press"]
        if pn in names and now - pt < self.F_PRESS:
            return True
        if layer == "panel" and any(abs(p - t) > 1e-3 for p, t in self.fx["sw"].values()):
            return True
        return False

    def _sigs(self):
        """Signature de chaque couche : si elle n'a pas changé, la couche n'est pas redessinée (mémorisée 5 ms : appelée plusieurs fois par image)."""
        now = time.time()
        memo = getattr(self, "_sig_memo", None)
        if memo and now - memo[0] < 0.005 and memo[1] == (self.s["hover"], self.hub._ver, self.hub._panel, self.fx["press"]):
            return memo[2]
        out = self._sigs_now(now)
        self._sig_memo = (now, (self.s["hover"], self.hub._ver, self.hub._panel, self.fx["press"]), out)
        return out

    def _sigs_now(self, now):
        hub, fx = self.hub, self.fx
        with hub._lock:
            st = hub._s
            state, ivs, head = st["state"], st["ivs"], st["iv_head"]
            el = hub._elapsed(now)
        paused = is_paused()
        bh, open2, coll_anim = self._coll(now)
        shown, k, closing = self._panel_state(now)
        hv = self.s["hover"]
        t30, t15 = int(now * 30), int(now * 12)          # transitions : 30 images / s ; effets continus : 12 images / s
        gold = bool(ivs) and any(r.get("n") == 6 or r.get("sh") for r in ivs)
        theme = getattr(hub, "_theme", None)
        flow = self.ANIM and (now - fx.get("flow", 0.0) < 0.15 or now - fx["flash"][1] < self.F_FLASH)
        shake = self.ANIM and now - getattr(hub, "_quit_t", 0.0) < self.F_SHAKE
        if self._moving("row1", now) or flow or shake or coll_anim:
            b1 = t30
        elif (state == "run" or paused or gold) and self.ANIM:
            b1 = t15                                               # vague de la barre, pause qui clignote, cadre doré
        else:
            b1 = 0
        r1 = (hub._ver, theme, hv if hv in self._lz.get("row1", ()) else None, b1, int(el or 0), paused, self.quit_armed(),
              hub._collapsed, getattr(hub, "_game_found", True), self.note(), round(bh, 1))
        ph = (now % 2.6) / 2.6
        shine = bool(shown) and ph < 0.55 and self.ANIM
        b2 = t30 if (self._moving("row2", now) or coll_anim) else (t15 if shine else (int(now * 6) if hub._busy and self.ANIM else 0))
        r2 = (hub._ver, theme, hv if hv in self._lz.get("row2", ()) else None, b2, getattr(hub, "_sel", None), hub._panel, hub._busy,
              hub._mode, hub._collapsed, open2 > 0.99, settings.version(), self._xp_sig())   # b2 doit rester en 4e position (fast / wants_fast)
        bp = t30 if self._moving("panel", now) else (int(now * 6) if gold and getattr(hub, "_ptab", None) == "res" else 0)
        pn = (hub._ver, settings.version(), theme, hv if hv in self._lz.get("panel", ()) else None, bp, shown, closing,
              getattr(hub, "_ptab", None), getattr(hub, "_tsec", None), getattr(hub, "_sel", None), tuple(sorted(hub._sub.items())),
              hub._busy, hub._mode, hub.count, self.s.get("edit"), self.speed_note(), self.speed_seen(), len(getattr(hub, "_log", []) or []),
              tuple(sorted((kk, bool(v)) for kk, v in RUNTIME.items() if isinstance(v, bool))), round(bh, 1), self.note(), id(ivs), head)
        hgt = t30 if (0 < k < 1 or closing) else 0                 # le menu se déroule : seule la hauteur de la fenêtre change
        return {"row1": r1, "row2": r2, "panel": pn, "h": hgt}

    def signature(self):
        """Tout ce qui change l'image. Identique à la précédente = pas de redessin (le HUD reste léger au repos)."""
        sg = self._sigs()
        return (sg["row1"], sg["row2"], sg["panel"], sg["h"])

    def fast(self) -> bool:
        """Vrai pendant une transition courte (survol, clic, menu, progression...)."""
        sg = self._sigs()
        t30 = int(time.time() * 30)
        return any(abs(x - t30) <= 1 for x in (sg["row1"][3], sg["row2"][3], sg["panel"][4], sg["h"]) if x)

    def wants_fast(self) -> bool:
        """hub.py : faut-il la boucle de redessin rapide (une couche au moins a une animation en cours) ?"""
        sg = self._sigs()
        return bool(sg["row1"][3] or sg["row2"][3] or sg["panel"][4] or sg["h"])

    def draw(self) -> int:
        hub, cv, d, s = self.hub, self.cv, self.d, self.s
        W, now = self.WIDTH, time.time()
        if hub._page in ("res", "rules"):                        # demande venue du bot (premiers résultats IV) : on ouvre l'onglet
            hub._ptab, hub._panel, hub._page = hub._page, "mode", None
        self._step(now)
        with hub._lock:
            st = dict(hub._s)
            elapsed = hub._elapsed(now)
        a1, a2 = acc()
        self.a1, self.a2 = a1, a2
        ivs = st["ivs"] or []
        rules = targets.get_rules()
        matches = [self.match(r, rules) for r in ivs]
        gold = any(r.get("n") == 6 or r.get("sh") for r in ivs) or any(m is not None for m in matches)
        self._gold = gold
        sg = self._sigs()
        bh, open2, _ca = self._coll(now)
        _ca = _ca and self.ANIM
        shown, k, closing = self._panel_state(now)
        layered = self.LAYERS and hasattr(cv, "layer_tag")
        full = not layered or self._last is None
        if full:
            cv.delete("all")
        todo = [n for n in ("row1", "row2", "panel") if full or sg[n] != self._last.get(n)]

        def layer(name, fn):
            if layered:
                if not full:
                    cv.delete(name)
                cv.layer_tag = name
            s["hits"] = []
            fn()
            self._lh[name] = s["hits"]
            self._lz[name] = {z[0] for z in s["hits"]}
            if layered:
                cv.layer_tag = None

        def draw_row1():
            frame = lerp(T["line"], T["amber"], 0.55 + 0.45 * math.sin(now * 5)) if gold else T["line"]
            bg = d.rrect(1, 1, W - 1, max(bh, self.H1), 14, fill=T["panel"], outline=frame)
            cv.tag_lower(bg)
            self.row1(st, elapsed, W)

        def draw_row2():
            if open2 > 0.02:
                cv.create_line(2, self.H1, W - 2, self.H1, fill=T["line"])
                self.row2(W)
                if open2 < 0.99:
                    s["hits"] = []                                  # pas de clic pendant l'animation

        def draw_panel():
            s["edit_rect"] = None
            self._ph = None
            if shown:
                y0 = bh + 8
                x1 = W - self.PANEL_W - 1
                if shown == "tools":
                    y = self.panel_tools(x1, y0, W - 1)
                else:
                    y = self.panel_mode(x1, y0, W - 1, st, ivs, matches, rules)
                bg = d.rrect(x1, y0, W - 1, y, 14, fill=T["panel"], outline=T["line"])
                cv.tag_lower(bg)
                self._ph = y + 1
                if closing:
                    s["hits"] = []
            self._edit_rect = s["edit_rect"]

        for name, fn in (("row1", draw_row1), ("row2", draw_row2), ("panel", draw_panel)):
            if name in todo:
                layer(name, fn)
        self._last = sg
        s["edit_rect"] = getattr(self, "_edit_rect", None)
        s["hits"] = self._lh.get("row1", []) + self._lh.get("row2", []) + [("header", 0, 0, W, bh)] + self._lh.get("panel", [])
        # Hauteur VISIBLE (animation) et hauteur de la FENÊTRE. Pendant une animation, la fenêtre prend tout de suite sa taille finale et
        # un « cache » de la couleur transparente masque ce qui n'est pas encore déplié : redimensionner la fenêtre à chaque image
        # faisait apparaître une bande noire sous Windows (zone découverte peinte en noir avant d'être redessinée).
        if shown and self._ph:
            vis = bh + (self._ph - bh) * k
            full = self._ph
        else:
            vis = bh
            full = self.H1 + self.H2 if _ca else bh
        self.vis_h = vis
        if layered:
            cv.delete("cover")
        if full - vis > 0.5:
            if layered:
                cv.layer_tag = "cover"
            cv.create_rectangle(0, vis + 1, W + 2, full + 4, fill=T["key"], outline="")
            if layered:
                cv.layer_tag = None
            if hasattr(cv, "tag_raise"):
                try:
                    cv.tag_raise("cover")
                except Exception:
                    pass
        return int(full + 1)

    # ------------------------------------------------------------ ligne 1 : état, progression, chrono, pause / stop, menu
    def row1(self, st, elapsed, W):
        hub, cv, d, f, now = self.hub, self.cv, self.d, self.f, time.time()
        a1, a2 = acc()
        state = st["state"]
        cy = self.H1 / 2 + 1
        dot = {"run": a1, "pause": T["amber"], "done": T["green"], "stop": T["red"]}.get(state, a1)
        if state == "run" and self.ANIM:
            r = 7 + 2 * math.sin(now * 4)
            cv.create_oval(18 - r, cy - r, 18 + r, cy + r, fill=lerp(T["panel"], dot, 0.30), outline="")
        cv.create_oval(14, cy - 4, 22, cy + 4, fill=dot, outline="")
        run_mode = modes.get(hub._last_mode)
        title = st["title"] or "Prêt"
        title = d.fit(title, f["row"], 150)
        tw = f["row"].measure(title)
        cv.create_text(32, cy, text=title, anchor="w", fill=T["text"], font=f["row"])
        # -- progression en segments
        total = st["total"]
        hunt = bool(run_mode and run_mode.group == "hunt")
        v = int(st["value"] or 0)
        frac = min(1.0, v / total) if total else 0.0
        sx1 = max(32 + tw + 16, 150)
        sx2 = sx1 + 250
        n = int(total) if total and 2 <= total <= 20 and not hunt else 14
        gap = 4
        sw = (sx2 - sx1 - (n - 1) * gap) / n
        c1, c2 = {"pause": (T["amber"], T["amber"]), "stop": (T["red"], T["red"]), "done": (T["green"], T["green"])}.get(state, (a1, a2))
        fx = self.fx
        if frac < fx["disp"] - 1e-6 or not total or not self.ANIM:
            fx["disp"] = frac                                     # nouveau lot / remise à zéro : pas d'animation à l'envers
        else:
            fx["disp"] += (frac - fx["disp"]) * min(1.0, fx.get("dt", 0.1) * 7)   # la barre avance en glissant
            if abs(frac - fx["disp"]) < 2e-3:
                fx["disp"] = frac
        if abs(frac - fx["disp"]) > 1e-3:
            fx["flow"] = now
        filled = int(frac * n + 1e-6)
        if filled > fx["nfill"] and total:
            fx["flash"] = (filled - 1, now)                       # le segment qui vient de se remplir s'allume
        fx["nfill"] = filled if total else 0
        fill_f = fx["disp"] * n
        fi, ft = fx["flash"]
        for i in range(n):
            x = sx1 + i * (sw + gap)
            d.rrect(x, cy - 4, x + sw, cy + 4, 2.5, fill=T["track"], outline="")
            part = max(0.0, min(1.0, fill_f - i))
            if part <= 0.01:
                if i == filled and state == "run" and total and self.ANIM:   # prochain segment : respire doucement
                    d.rrect(x, cy - 4, x + sw, cy + 4, 2.5, fill=lerp(T["track"], c1, 0.18 + 0.25 * (0.5 + 0.5 * math.sin(now * 4))), outline="")
                continue
            col = lerp(c1, c2, i / max(1, n - 1))
            if state == "run" and self.ANIM:                         # vague de lumière sur les segments remplis
                col = lerp(col, "#ffffff", 0.16 * (0.5 + 0.5 * math.sin(now * 4 - i * 0.6)))
            grow = 0.0
            if i == fi and now - ft < self.F_FLASH and self.ANIM:                  # segment tout juste rempli : flash blanc + petit saut
                t = (now - ft) / self.F_FLASH
                col = lerp("#ffffff", col, self.ease(t))
                grow = 2.5 * (1 - self.ease(t))
            d.rrect(x, cy - 4 - grow, x + max(3, sw * part), cy + 4 + grow, 2.5, fill=col, outline="")
        if state == "run" and total:
            fx["cont"] = True
        # -- % (ou rencontres) + chrono
        x = sx2 + 12
        if hunt:
            ptxt = f"{v:,}".replace(",", " ")
        else:
            ptxt = f"{int(round(fx['disp'] * 100))} %" if total else "– %"
        cv.create_text(x, cy, text=ptxt, anchor="w", fill=T["text"], font=f["mono"])
        x += max(40, f["mono"].measure(ptxt) + 8)
        ttxt = hms(elapsed)
        cv.create_text(x, cy, text=ttxt, anchor="w", fill=T["timer"] if elapsed is not None else T["faint"], font=f["mono"])
        x += f["mono"].measure(ttxt) + 22
        # -- pause / reprendre
        paused = is_paused()
        can = paused or pause_available()
        for nm, cx in (("pause", x + 14), ("stop", x + 50)):
            out = None
            if nm == "pause" and paused and self.ANIM:                                 # en pause : le contour clignote doucement
                out = lerp(T["line"], T["amber"], 0.5 + 0.5 * math.sin(now * 4.5))
                self.fx["cont"] = True
            self.round_btn(nm, cx, cy, outline=out)
            if nm == "pause":
                col = T["amber"] if paused else (T["text"] if can else T["faint"])
                if paused:
                    cv.create_polygon(cx - 3, cy - 5, cx - 3, cy + 5, cx + 5, cy, fill=col, outline="")
                else:
                    cv.create_rectangle(cx - 4, cy - 4.5, cx - 1.5, cy + 4.5, fill=col, outline="")
                    cv.create_rectangle(cx + 1.5, cy - 4.5, cx + 4, cy + 4.5, fill=col, outline="")
            else:
                cv.create_rectangle(cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5, fill=T["red"], outline="")
        x += 78
        # -- Quitter EggBot (2 clics : le 1er arme « Confirmer ? » pendant 3 s, pour éviter de fermer le bot par erreur à côté de Stop)
        mx2, mx1 = W - 14, W - 14 - 84
        armed = self.quit_armed()
        self.zone("quitbtn", mx1, cy - 14, mx2, cy + 14)
        dt_q = now - getattr(hub, "_quit_t", 0.0)
        if armed and dt_q < self.F_SHAKE and self.ANIM:                                  # « Confirmer ? » tremble
            dx = 3.2 * math.sin(dt_q * 55) * (1 - dt_q / self.F_SHAKE)
            mx1, mx2 = mx1 + dx, mx2 + dx
        h_q, pr = self.hov("quitbtn"), self.pressed("quitbtn")
        d.rrect(mx1 + 2 * pr, cy - 14 + pr, mx2 - 2 * pr, cy + 14 - pr, 14 - pr,
                fill=lerp(T["panel"], T["red"], 0.30 if armed else 0.05 + 0.13 * h_q), outline=T["red"])
        cv.create_text((mx1 + mx2) / 2, cy, text="Confirmer ?" if armed else "Quitter", fill=T["red"], font=f["row"] if armed else f["text"])
        # -- flèche : replier / déplier la 2e ligne (les modes)
        ax = mx1 - 22
        self.round_btn("collapse", ax, cy, r=13)
        up = not hub._collapsed
        self.chevron(ax, cy + (-1 if up else 1), "^" if up else "v", T["text"], s=4)
        mx1 = ax - 14
        self.zone("menu", 8, cy - 14, 32 + tw + 6, cy + 14)              # clic sur le titre : ouvre / ferme le menu
        # -- action en cours (ou jeu non détecté), entre les boutons et le menu
        action = st["action"]
        acol = T["dim"]
        if not getattr(hub, "_game_found", True) and getattr(hub, "anchor_title", None):
            action, acol = f"Jeu non détecté : ouvre « {hub.anchor_title} »", T["amber"]
        elif self.note():
            action, acol = self.note(), T["amber"]
        if action and mx1 - 12 - x > 40:
            cv.create_text(x, cy, text=d.fit(action, f["small"], mx1 - 12 - x), anchor="w", fill=acol, font=f["small"])

    # ------------------------------------------------------------ ligne 2 : modes + outils
    def row2(self, W):
        hub, cv, f = self.hub, self.cv, self.f
        y1, y2 = self.H1 + 8, self.H1 + self.H2 - 8 - self.XPH
        self.xp_bar(14, y2 + 5, W - 14, self.H1 + self.H2 - 6)
        sel = self.selected()
        x = 14
        running = hub._mode if hub._busy else None
        for mid in CHIPS:
            if mid is None:
                x += 8
                continue
            lab = CHIP_LABEL[mid]
            w = f["text"].measure(lab) + (28 if running == mid else 22)
            on = sel is not None and sel.id == mid and hub._panel == "mode"
            self.chip_btn(f"mode:{mid}", x, y1, x + w, y2, lab, on=on, outline_acc=(running == mid and not on))
            if running == mid:
                r = 2.5 + (1 * math.sin(time.time() * 5) if self.ANIM else 0)
                my = (y1 + y2) / 2
                cv.create_oval(x + w - 7 - r, my - r, x + w - 7 + r, my + r, fill=T["on_acc"] if on else T["green"], outline="")
            x += w + 5
        w = f["text"].measure("Outils") + 26
        ox1 = W - 14 - w
        on = hub._panel == "tools"
        self.chip_btn("outils", ox1, y1, W - 14, y2, "Outils", on=on, outline_acc=not on)
        from .. import tracker as _trk
        tlab = _trk.bar_label()                                  # « ★ » ou, avec la récompense « Badge de niveau », « ★ 17 »
        tx1 = ox1 - 5 - max(y2 - y1 + 6, f["text"].measure(tlab) + 20)   # ★ = fenêtre Tracker : chasse, carte, shiny dex (F6)
        self.chip_btn("tracker", tx1, y1, ox1 - 5, y2, tlab, on=_trk.panel_shown())
        self.speed_chips(x + 4, y1, y2, tx1 - 8)

    def _xp_sig(self):
        try:
            from .. import tracker as _trk
            v = _trk.xp_progress()
        except Exception:
            return None
        if not v:
            return None
        lv, xin, need, gain, age = v
        return (lv, xin, need, gain, int(age * 4) if age < 4.5 else -1)

    def xp_bar(self, x1, y1, x2, y2):
        """Barre d'XP du profil de chasseur, sous les onglets : niveau actuel à gauche, niveau suivant à droite. Elle avance EN DIRECT
        à chaque rencontre ou œuf ; « +N XP » s'affiche quelques secondes quand ça monte. Clic = onglet Profil du tracker."""
        from .. import tracker as _trk
        v = _trk.xp_progress()
        if not v:
            return
        cv, f = self.cv, self.f
        lv, xin, need, gain, age = v
        a1, a2 = acc()
        cy = (y1 + y2) / 2
        font = f["small"]
        left = f"Nv {lv}"
        prog = (f"{xin:,} / {need:,} XP".replace(",", " ") + f"   Nv {lv + 1}") if need else "Niveau maximum"
        fresh = bool(gain) and age < 4
        cv.create_text(x1, cy, text=left, anchor="w", fill=a1, font=font)
        cv.create_text(x2, cy, text=prog, anchor="e", fill=T["dim"], font=font)
        rx = x2 - font.measure(prog) - 10
        if fresh:                                                # « +N XP » qui apparaît quand l'XP monte
            g = f"+{gain:,} XP".replace(",", " ")
            cv.create_text(rx, cy, text=g, anchor="e", fill=lerp(a1, T["text"], min(1.0, age / 4)), font=font)
            rx -= font.measure(g) + 10
        bx1, bx2 = x1 + font.measure(left) + 10, rx
        frac = 1.0 if not need else max(0.0, min(1.0, xin / need))
        h = 3
        if bx2 - bx1 > 20:
            self.d.rrect(bx1, cy - h, bx2, cy + h, h, fill=T["track"], outline="")
            if frac > 0.004:
                self.gpill(bx1, cy - h, bx1 + max(2 * h, (bx2 - bx1) * frac), cy + h, a1, a2)
        self.zone("xpbar", x1, y1 - 2, x2, y2 + 2)

    def speed_chips(self, x, y1, y2, xmax):
        """Vitesse du jeu ×1..×4 (à côté de Bonheur) : clic = change tout de suite les trajets et pauses du bot ; molette = ± 1."""
        cv, f, d, hv = self.cv, self.f, self.d, self.s["hover"]
        cur = settings.speed()
        lab = "Vitesse"
        lw = f["small"].measure(lab) + 8
        seg = 24
        need = 4 * seg + 4
        show_lab = x + lw + need <= xmax
        if x + need > xmax:
            return
        if show_lab:
            cv.create_text(x, (y1 + y2) / 2, text=lab, anchor="w", fill=T["dim"], font=f["small"])
            x += lw
        d.rrect(x, y1, x + need, y2, (y2 - y1) / 2, fill=T["bg"], outline=T["line"])
        for i in range(4):
            n = i + 1
            bx1, bx2 = x + 2 + i * seg, x + 2 + (i + 1) * seg
            name = f"speed:{n}"
            if n == cur:
                self.gpill(bx1, y1 + 2, bx2, y2 - 2)
                col = T["on_acc"]
            else:
                h = self.hov(name)
                if h > 0.01:
                    d.rrect(bx1, y1 + 2, bx2, y2 - 2, (y2 - y1 - 4) / 2, fill=lerp(T["bg"], T["row_hi"], h), outline="")
                col = T["text"] if hv == name else T["dim"]
            cv.create_text((bx1 + bx2) / 2, (y1 + y2) / 2, text=f"×{n}", fill=col, font=f["small"])
            self.zone(name, bx1, y1, bx2, y2)

    # ------------------------------------------------------------ menu : réglages / résultats / règles du mode choisi
    def ptabs(self, x1, y, x2, tabs, active):
        cv, f = self.cv, self.f
        tw = (x2 - x1) / len(tabs)
        for i, (tid, lab) in enumerate(tabs):
            tx = x1 + i * tw
            on, lit = tid == active, self.s["hover"] == f"ptab:{tid}"
            cv.create_text(tx + tw / 2, y + 20, text=lab, fill=T["text"] if (on or lit) else T["dim"], font=f["row"] if on else f["text"])
            if on:
                self.d.gradient_h(tx + 2, y + 38, tx + tw - 2, y + 40, *acc())
            self.zone(f"ptab:{tid}", tx, y, tx + tw, y + 40)
        cv.create_line(x1, y + 40, x2, y + 40, fill=T["line"])
        return y + 40

    def section(self, y, text, right=None, x1=None, x2=None):
        cv, f = self.cv, self.f
        cv.create_text(x1, y + 8, text=text.upper(), anchor="w", fill=acc()[0], font=f["tag"])
        if right:
            cv.create_text(x2, y + 8, text=self.d.fit(right, f["small"], x2 - x1 - f["tag"].measure(text.upper()) - 20), anchor="e",
                           fill=T["faint"], font=f["small"])
        return y + 20

    def panel_mode(self, X1, y, X2, st, ivs, matches, rules):
        hub = self.hub
        m = self.selected()
        tabs = ptabs_of(m.id)
        tab = getattr(hub, "_ptab", "set") or "set"
        if tab not in dict(tabs):
            tab = "set"
        y = self.ptabs(X1 + 1, y, X2 - 1, tabs, tab)
        x1, x2 = X1 + 14, X2 - 14
        if tab == "res":
            y = self.tab_results(x1, y + 12, x2, st, ivs, matches)
        elif tab == "rules":
            y = self.tab_rules(x1, y + 12, x2, rules, shiny_only=(m.id == "shinyexp"))
        else:
            y = self.tab_settings(x1, y + 12, x2, m)
        return y

    # -- une ligne de réglage (étiquette à gauche, contrôle à droite)
    def setting_row(self, p, y, x1, x2):
        cv, d, f, hv = self.cv, self.d, self.f, self.s["hover"]
        key, H = p.key, self.ROW
        cy = y + H / 2
        mod, pend = settings.is_modified(key), settings.pending_restart(key)
        lit = bool(hv) and hv.startswith("p:") and hv.split(":", 2)[2] == key
        if lit:
            d.rrect(x1 - 6, y + 1, x2 + 6, y + H - 1, 8, fill=T["row"], outline="")
        if mod:
            cv.create_oval(x1 - 4, cy - 2, x1, cy + 2, fill=acc()[1], outline="")
        ctrl_w = 150 if p.kind in ("int", "float") else (110 if p.kind == "choice" else 50)
        lab = d.fit(p.label, f["text"], x2 - x1 - ctrl_w - 30)
        cv.create_text(x1 + 4, cy, text=lab, anchor="w", fill=T["text"], font=f["text"])
        hint = "↻ au prochain lancement" if pend else p.hint
        lw = f["text"].measure(lab) + 10
        room = x2 - ctrl_w - 26 - (x1 + 4 + lw)
        if hint and room > 40:
            cv.create_text(x1 + 4 + lw, cy + 1, text=d.fit(hint, f["small"], room), anchor="w", fill=T["amber"] if pend else T["faint"], font=f["small"])
        if mod and p.kind != "bool":
            rx = x2 - ctrl_w - 20
            lit_r = hv == f"p:rst:{key}"
            cv.create_text(rx + 8, cy, text="↺", fill=acc()[0] if lit_r else T["faint"], font=f["text"])
            self.zone(f"p:rst:{key}", rx, cy - 10, rx + 16, cy + 10)
        if p.kind == "bool":
            self.switch(x2 - 34, cy, settings.get(key), key=f"p:{key}")
            self.zone(f"p:tog:{key}", x1 - 6, y, x2 + 6, y + H)
        elif p.kind == "choice":
            name = f"p:cyc:{key}"
            self.chip_btn(name, x2 - 100, cy - 11, x2, cy + 11, str(settings.get(key)), font="small", outline_acc=True)
            self.zone(f"p:row:{key}", x1 - 6, y, x2 + 6, y + H)
        else:
            self.stepper(f"p:-:{key}", f"p:edit:{key}", f"p:+:{key}", ("p", key), fmt_val(key), x2, cy,
                         color=T["amber"] if pend else T["text"])
            self.zone(f"p:row:{key}", x1 - 6, y, x2 + 6, y + H)
        cv.create_line(x1, y + H, x2, y + H, fill=T["line"])
        return y + H

    def stepper(self, n_minus, n_edit, n_plus, edit_key, text, x2, cy, color=None, vw=76, dim=False):
        """‹  valeur  › : la valeur se GLISSE (gauche / droite), se tape (clic) ou change à la molette."""
        cv, d, f, hv = self.cv, self.d, self.f, self.s["hover"]
        bx2 = x2
        self.small_btn(n_plus, bx2 - 22, cy - 11, bx2, cy + 11, dim=dim)
        self.chevron(bx2 - 11, cy, ">", T["faint"] if dim else T["text"])
        vx2 = bx2 - 28
        vx1 = vx2 - vw
        rect = (vx1, cy - 11, vx2, cy + 11)
        if edit_key is not None and self.s.get("edit") == edit_key:     # sans clé (ex. nombre d'IV d'une règle) : jamais en saisie, toujours affiché
            self.s["edit_rect"] = rect
        else:
            if hv == n_edit and not dim:
                d.rrect(*rect, 6, fill=T["row_hi"], outline=acc()[0])
            cv.create_text((vx1 + vx2) / 2, cy, text=text, fill=T["faint"] if dim else (color or T["text"]), font=f["mono"])
        if n_edit:
            self.zone(n_edit, *rect)
        self.small_btn(n_minus, vx1 - 28, cy - 11, vx1 - 6, cy + 11, dim=dim)
        self.chevron(vx1 - 17, cy, "<", T["faint"] if dim else T["text"])

    def tab_settings(self, x1, y, x2, m):
        hub, cv, d, f = self.hub, self.cv, self.d, self.f
        y = self.section(y, m.title, m.sub, x1, x2)
        if m.count:                                                     # compteur du mode (nombre d'oeufs...)
            busy = hub._busy
            cy = y + self.ROW / 2
            cv.create_text(x1 + 4, cy, text=m.count, anchor="w", fill=T["faint"] if busy else T["text"], font=f["text"])
            self.stepper("minus", None if busy else "countedit", "plus", ("count", ""), str(hub.count), x2, cy, color=acc()[0], vw=50, dim=busy)
            self.zone("count", x1 - 6, y, x2 + 6, y + self.ROW)
            cv.create_line(x1, y + self.ROW, x2, y + self.ROW, fill=T["line"])
            y += self.ROW + 6
        tabs = [t for t in m.tabs if t in settings.SUBTABS]
        if not tabs:
            return y
        active = hub._sub.get(m.id)
        if active not in tabs:
            active = tabs[0]
        if len(tabs) > 1:                                               # sous-onglets en petites puces
            x = x1
            for t in tabs:
                lab = settings.SUBTABS[t][0]
                w = f["small"].measure(lab) + 20
                if x + w > x2:
                    x, y = x1, y + 28
                on = t == active
                self.chip_btn(f"sub:{m.id}:{t}", x, y + 2, x + w, y + 24, lab, on=on, font="small")
                if not on and any(settings.is_modified(p.key) for p in settings.SUBTABS[t][1]):
                    cv.create_oval(x + w - 8, y + 4, x + w - 3, y + 9, fill=acc()[1], outline="")
                x += w + 5
            y += 32
        y = self.section(y, settings.SUBTABS[active][0], None, x1, x2)
        for p in settings.SUBTABS[active][1]:
            y = self.setting_row(p, y, x1, x2)
        y += 12
        # -- pied : lancer + défauts
        cv.create_line(x1 - 14, y, x2 + 14, y, fill=T["line"])
        y += 12
        running = hub._busy and hub._mode == m.id
        if running:
            d.rrect(x1, y, x1 + 140, y + 30, 15, fill=lerp(T["panel"], T["green"], 0.15), outline=T["green"])
            cv.create_text(x1 + 70, y + 15, text="En cours", fill=T["green"], font=f["row"])
        elif hub._busy:
            d.rrect(x1, y, x1 + 140, y + 30, 15, fill=T["bg"], outline=T["line"])
            cv.create_text(x1 + 70, y + 15, text="Bot occupé", fill=T["faint"], font=f["text"])
        else:
            lit = self.s["hover"] == f"run:{m.id}"
            self.gpill(x1, y, x1 + 140, y + 30, *(acc() if not lit else (acc()[1], acc()[0])))
            cv.create_polygon(x1 + 22, y + 9, x1 + 22, y + 21, x1 + 31, y + 15, fill=T["on_acc"], outline="")
            cv.create_text(x1 + 82, y + 15, text="Lancer", fill=T["on_acc"], font=f["row"])
            self.zone(f"run:{m.id}", x1, y, x1 + 140, y + 30)
        self.chip_btn(f"rsttab:{active}", x1 + 150, y, x1 + 290, y + 30, "Valeurs par défaut")
        cv.create_text(x2, y + 15, text=self.note() or "glisse ↔ · molette · clic = taper", anchor="e",
                       fill=T["amber"] if self.note() else T["faint"], font=f["small"])
        return y + 44

    # -- onglet Résultats : tableau des IV
    def tab_results(self, x1, y, x2, st, ivs, matches):
        cv, d, f = self.cv, self.d, self.f
        head, hkind = st["iv_head"] or ("", "run")
        hcol = {"gold": T["amber"], "none": T["dim"], "error": T["red"]}.get(hkind, acc()[1])
        y = self.section(y, "Tableau des IV", None, x1, x2)
        cv.create_text(x2, y - 12, text=d.fit(head or ("aucun contrôle pour l'instant" if not ivs else ""), f["small"], 300), anchor="e",
                       fill=hcol if head else T["faint"], font=f["small"])
        cx0, cw, gap = x1 + 58, 44, 5
        for k, lab in enumerate(targets.NAMES):
            cv.create_text(cx0 + k * (cw + gap) + cw / 2, y + 6, text=lab, fill=T["faint"], font=f["tag"])
        y += 16
        nrows = len(ivs) if ivs else int(globals().get("IV_CHECK_COUNT", 5))
        pulse = 0.55 + 0.45 * math.sin(time.time() * 5)
        for i in range(nrows):
            r = ivs[i] if i < len(ivs) else {}
            m = matches[i] if i < len(matches) else None
            ry = y + i * 30
            six = r.get("n") == 6 or bool(r.get("sh"))
            hot = six or m is not None
            if hot:
                d.rrect(x1 - 6, ry - 2, x2 + 6, ry + 26, 9, fill=lerp(T["panel"], T["amber"], 0.10), outline=lerp(T["line"], T["amber"], pulse))
            cv.create_oval(x1 + 2, ry + 3, x1 + 20, ry + 21, fill=T["row"], outline=T["amber"] if hot else T["line"])
            cv.create_text(x1 + 11, ry + 12, text="★" if r.get("sh") else str(i + 1), fill=T["amber"] if hot else T["dim"], font=f["tag"])
            gtxt, gcol = {"M": ("♂", "#60a5fa"), "F": ("♀", "#f472b6")}.get(r.get("g"), ("", T["faint"]))
            cv.create_text(x1 + 36, ry + 12, text=gtxt, fill=gcol, font=f["title"])
            vals = r.get("s") or [None] * 6
            for k in range(6):
                bx = cx0 + k * (cw + gap)
                val = vals[k] if k < len(vals) else None
                if val == 31:
                    self.gpill(bx, ry + 1, bx + cw, ry + 23)
                    cv.create_text(bx + cw / 2, ry + 12, text="31", fill=T["on_acc"], font=f["row"])
                else:
                    d.rrect(bx, ry + 1, bx + cw, ry + 23, 11, fill=T["row"], outline=T["line"])
                    if isinstance(val, int):
                        cv.create_text(bx + cw / 2, ry + 12, text=str(val), fill=T["dim"], font=f["text"])
            if m is not None:
                cv.create_text(x2, ry + 12, text=f"✓ règle {m + 1}", anchor="e", fill=T["green"], font=f["small"])
            elif r.get("n") is not None:
                cv.create_text(x2, ry + 12, text=f"{r['n']}×31", anchor="e", fill=T["amber"] if six else T["dim"], font=f["small"])
        return y + nrows * 30 + 10

    # -- onglet Règles : règles d'arrêt du Breed express
    def tab_rules(self, x1, y, x2, rules, shiny_only=False):
        cv, d, f, hv = self.cv, self.d, self.f, self.s["hover"]
        if shiny_only:                                   # Breed shiny : pas de règles d'IV, seulement l'étoile
            y = self.section(y, "Arrêt", None, x1, x2)
            cv.create_text(x1 + 4, y + 12, text="Le bot s'arrête dès qu'un Pokémon éclos est shiny.", anchor="w", fill=T["text"], font=f["text"])
            cv.create_line(x1, y + 26, x2, y + 26, fill=T["line"])
            return self._rules_tail(x1, y + 34, x2)
        y = self.section(y, "Règles d'arrêt", f"{len(rules)}/{targets.MAX_RULES}", x1, x2)
        for k, r in enumerate(rules):
            d.rrect(x1 - 4, y, x2 + 4, y + 66, 10, fill=T["row"], outline=T["line"])
            cy = y + 18
            # sexe : ♂ / ♀ / ♂♀
            sx = x1 + 6
            d.rrect(sx, cy - 11, sx + 112, cy + 11, 11, fill=T["bg"], outline=T["line"])
            for j, (code, lab) in enumerate(SEX3):
                bx = sx + 2 + j * 36
                nm = f"sex:{k}:{code}"
                if r["sex"] == code:
                    self.gpill(bx, cy - 9, bx + 36, cy + 9)
                elif hv == nm:
                    d.rrect(bx, cy - 9, bx + 36, cy + 9, 9, fill=T["row_hi"], outline="")
                col = T["on_acc"] if r["sex"] == code else ({"M": "#60a5fa", "F": "#f472b6"}.get(code, T["dim"]))
                cv.create_text(bx + 18, cy, text=lab, fill=col, font=f["row"])
                self.zone(nm, bx, cy - 9, bx + 36, cy + 9)
            tx = sx + 124
            cv.create_text(tx, cy, text="au moins", anchor="w", fill=T["text"], font=f["text"])
            tx += f["text"].measure("au moins") + 10
            self.stepper(f"nm:{k}", f"nv:{k}", f"np:{k}", None, str(r["n"]), tx + 22 + 28 + 32 + 6, cy, vw=32)
            tx += 22 + 28 + 32 + 6 + 10
            cv.create_text(tx, cy, text="IV à 31", anchor="w", fill=T["text"], font=f["text"])
            lit = hv == f"del:{k}"
            d.rrect(x2 - 22, cy - 11, x2, cy + 11, 7, fill=T["row_hi"] if lit else T["bg"], outline=T["red"] if lit else T["line"])
            cv.create_text(x2 - 11, cy, text="×", fill=T["red"], font=f["row"])
            self.zone(f"del:{k}", x2 - 22, cy - 11, x2, cy + 11)
            # stats obligatoires
            cy2 = y + 48
            cv.create_text(sx, cy2, text="dont", anchor="w", fill=T["faint"], font=f["small"])
            bx = sx + 36
            for i, nm in enumerate(targets.NAMES):
                w = f["small"].measure(nm) + 20
                self.chip_btn(f"req:{k}:{i}", bx, cy2 - 10, bx + w, cy2 + 10, nm, on=i in r["req"], font="small")
                bx += w + 4
            cv.create_text(x2, cy2, text="à 31 obligatoires" if r["req"] else "facultatif", anchor="e", fill=T["faint"], font=f["small"])
            y += 72
        # shiny
        on = targets.stop_on_shiny()
        d.rrect(x1 - 4, y, x2 + 4, y + 34, 10, fill=T["row"], outline=T["line"])
        self.switch(x1 + 6, y + 17, on, key="shiny")
        cv.create_text(x1 + 52, y + 17, text="Un shiny est trouvé", anchor="w", fill=T["text"], font=f["row"])
        self.zone("shiny", x1 - 4, y, x2 + 4, y + 34)
        y += 40
        if len(rules) < targets.MAX_RULES:
            lit = hv == "add"
            d.rrect(x1 - 4, y, x2 + 4, y + 32, 10, fill=T["row_hi"] if lit else T["panel"], outline=acc()[0], dash=(4, 3))
            cv.create_text((x1 + x2) / 2, y + 16, text="+ Ajouter une règle", fill=acc()[0], font=f["text"])
            self.zone("add", x1 - 4, y, x2 + 4, y + 32)
            y += 38
        cv.create_text(x1, y + 6, text="Le bot s'arrête dès qu'une seule règle est remplie (ou sur un 6 IV).", anchor="w", fill=T["dim"], font=f["small"])
        y += 22
        return self._rules_tail(x1, y, x2)

    def _rules_tail(self, x1, y, x2):
        """Bas de l'onglet Règles (Breed express et Breed shiny) : ce qui se passe sinon, et la limite de lots à cocher."""
        cv, f = self.cv, self.f
        y = self.section(y, "Sinon", None, x1, x2)
        cv.create_text(x1 + 4, y + 12, text="Reset et continuer", anchor="w", fill=T["text"], font=f["text"])
        cv.create_text(x2, y + 12, text="Ctrl+R, « y », nouveau lot", anchor="e", fill=T["faint"], font=f["small"])
        cv.create_line(x1, y + 26, x2, y + 26, fill=T["line"])
        y += 34
        y = self.section(y, "Limites", None, x1, x2)
        y = self.setting_row(settings.spec("EXPRESS_LIMIT_LOTS"), y, x1, x2)
        if settings.get("EXPRESS_LIMIT_LOTS"):
            y = self.setting_row(settings.spec("EXPRESS_MAX_LOTS"), y, x1, x2)
        else:
            cv.create_text(x1 + 4, y + 14, text="Pas de limite : le bot continue jusqu'à trouver ce que tu demandes.", anchor="w",
                           fill=T["faint"], font=f["small"])
            y += 26
        y += 10
        cv.create_line(x1 - 14, y, x2 + 14, y, fill=T["line"])
        cv.create_text(x2, y + 18, text="Enregistré tout de suite · Breed express et Breed shiny", anchor="e", fill=T["faint"], font=f["small"])
        return y + 36

    # ------------------------------------------------------------ menu Outils : tests · général · affichage
    def panel_tools(self, X1, y, X2):
        hub, cv, d, f, hv = self.hub, self.cv, self.d, self.f, self.s["hover"]
        x1, x2 = X1 + 14, X2 - 14
        cv.create_text(x1, y + 20, text="Outils", anchor="w", fill=T["text"], font=f["row"])
        cv.create_text(x1 + f["row"].measure("Outils") + 10, y + 21, text="tests · général · affichage", anchor="w", fill=T["dim"], font=f["small"])
        cv.create_line(X1 + 1, y + 40, X2 - 1, y + 40, fill=T["line"])
        y += 52
        # -- TESTS
        y = self.section(y, "Tests", None, x1, x2)
        n = len(TEST_CARDS)
        cw = (x2 - x1 - (n - 1) * 8) / n
        tsec = getattr(hub, "_tsec", None)
        for i, (name, title, sub) in enumerate(TEST_CARDS):
            cx = x1 + i * (cw + 8)
            on = name == f"tsec:{tsec}"
            running = name.startswith("run:") and hub._busy and hub._mode == name[4:]
            lit = hv == name
            d.rrect(cx, y, cx + cw, y + 46, 10, fill=T["row_hi"] if (lit or on) else T["row"], outline=acc()[0] if (lit or on or running) else T["line"])
            cv.create_text(cx + 12, y + 16, text=title, anchor="w", fill=T["text"], font=f["row"])
            cv.create_text(cx + 12, y + 32, text=d.fit("en cours..." if running else sub, f["small"], cw - 20), anchor="w",
                           fill=T["green"] if running else T["dim"], font=f["small"])
            self.zone(name, cx, y, cx + cw, y + 46)
        y += 54
        if tsec:
            for tid, t, sub in modes.tools_in_section(tsec):
                running = hub._busy and hub._mode == tid
                lit = hv == f"run:{tid}"
                if lit:
                    d.rrect(x1 - 6, y, x2 + 6, y + 26, 8, fill=T["row"], outline="")
                cv.create_polygon(x1 + 2, y + 8, x1 + 2, y + 18, x1 + 10, y + 13, fill=T["faint"] if hub._busy else acc()[0], outline="")
                cv.create_text(x1 + 18, y + 13, text=t, anchor="w", fill=T["text"], font=f["text"])
                cv.create_text(x2, y + 13, text="en cours" if running else d.fit(sub, f["small"], x2 - x1 - f["text"].measure(t) - 40),
                               anchor="e", fill=T["green"] if running else T["faint"], font=f["small"])
                self.zone(f"run:{tid}", x1 - 6, y, x2 + 6, y + 26)
                y += 27
            y += 4
        log = getattr(hub, "_log", None)
        if log and (tsec or modes.is_tool(hub._last_mode)):
            y = self.result_box2(x1, y, x2, log)
        # -- GÉNÉRAL
        y = self.section(y + 2, "Général", None, x1, x2)
        cy = y + 16
        cv.create_text(x1 + 4, cy, text="Vitesse du jeu", anchor="w", fill=T["text"], font=f["text"])
        spd = settings.speed()
        sx1, sx2 = x2 - 230, x2 - 96
        d.rrect(sx1, cy - 2, sx2, cy + 2, 2, fill=T["track"], outline="")
        kx = sx1 + (sx2 - sx1) * (max(1, min(4, spd)) - 1) / 3
        if kx > sx1 + 2:
            self.gpill(sx1, cy - 2, kx, cy + 2)
        for i in range(4):
            tx = sx1 + (sx2 - sx1) * i / 3
            self.zone(f"speed:{i + 1}", tx - (sx2 - sx1) / 6, cy - 12, tx + (sx2 - sx1) / 6, cy + 12)
        cv.create_oval(kx - 7, cy - 7, kx + 7, cy + 7, fill="#ffffff", outline=acc()[1], width=2)
        cv.create_text(sx2 + 24, cy, text=f"×{spd}", fill=T["text"], font=f["mono"])
        self.chip_btn("speed:auto", x2 - 46, cy - 11, x2, cy + 11, "Lire", font="small")
        note = self.speed_note()
        cv.create_line(x1, y + 32, x2, y + 32, fill=T["line"])
        y += 32
        if note:
            cv.create_text(x1 + 4, y + 10, text=d.fit(note, f["small"], x2 - x1), anchor="w", fill=T["amber"], font=f["small"])
            y += 20
        for nm, label in (("sound", "Son à la fin"), ("auto_iv", "Ouvrir les résultats IV après un contrôle"),
                          ("egg_screen", "Compter les oeufs à l'écran"), ("console", "Afficher la console")):
            on = RUNTIME.get(nm, settings._RT_DEFAULTS.get(nm, True))
            if hv == f"opt:{nm}":
                d.rrect(x1 - 6, y + 1, x2 + 6, y + 31, 8, fill=T["row"], outline="")
            cv.create_text(x1 + 4, y + 16, text=label, anchor="w", fill=T["text"], font=f["text"])
            self.switch(x2 - 34, y + 16, on, key=f"opt:{nm}")
            self.zone(f"opt:{nm}", x1 - 6, y, x2 + 6, y + 32)
            cv.create_line(x1, y + 32, x2, y + 32, fill=T["line"])
            y += 32
        cv.create_text(x1 + 4, y + 16, text="HUD perdu hors de l'écran ?", anchor="w", fill=T["text"], font=f["text"])
        self.chip_btn("hudhome", x2 - 120, y + 5, x2, y + 27, f"Ramener ({HUD_HOME_KEY.upper()})", font="small")
        y += 40
        # -- AFFICHAGE
        y = self.section(y, "Affichage", None, x1, x2)
        cy = y + 16
        cv.create_text(x1 + 4, cy, text="Taille du HUD", anchor="w", fill=T["text"], font=f["text"])
        # échelle −  100 %  +
        k_now = getattr(hub, "_k", 1.0)
        auto = getattr(hub, "_scale_pref", None) is None
        zx2 = x2
        self.small_btn("hudsize:+", zx2 - 22, cy - 11, zx2, cy + 11)
        cv.create_text(zx2 - 11, cy, text="+", fill=T["text"], font=f["row"])
        pct = f"{int(round(k_now * 100))} %"
        lit = hv == "hudsize:auto"
        cv.create_text(zx2 - 54, cy, text=pct, fill=acc()[0] if (auto or lit) else T["text"], font=f["mono"])
        self.zone("hudsize:auto", zx2 - 82, cy - 11, zx2 - 26, cy + 11)
        self.small_btn("hudsize:-", zx2 - 108, cy - 11, zx2 - 86, cy + 11)
        cv.create_text(zx2 - 97, cy, text="−", fill=T["text"], font=f["row"])
        y += 40
        on = RUNTIME.get("anim", True)
        if hv == "opt:anim":
            d.rrect(x1 - 6, y + 1, x2 + 6, y + 31, 8, fill=T["row"], outline="")
        cv.create_text(x1 + 4, y + 16, text="Animations", anchor="w", fill=T["text"], font=f["text"])
        cv.create_text(x1 + 4 + f["text"].measure("Animations") + 10, y + 17, text="survol, clics, menu, barre de progression", anchor="w",
                       fill=T["faint"], font=f["small"])
        self.switch(x2 - 34, y + 16, on, key="opt:anim")
        self.zone("opt:anim", x1 - 6, y, x2 + 6, y + 32)
        cv.create_line(x1, y + 32, x2, y + 32, fill=T["line"])
        y += 40
        # thèmes : 9 vignettes par ligne (avec les thèmes récompense du profil de chasseur)
        per = 9
        tw = (x2 - x1 - (per - 1) * 8) / per
        cur = getattr(hub, "_theme", "neon")
        # thèmes récompense : seulement ceux déjà débloqués + le PROCHAIN à débloquer (les 40 autres sont dans l'onglet Profil du tracker)
        nxt = next((t for t in THEME_ORDER if theme_locked(t)), None)
        shown = [t for t in THEME_ORDER if not theme_locked(t) or t == nxt]
        if len(shown) > 27:                            # 3 lignes au plus : les 11 de base, le thème choisi et les plus récents débloqués
            base, extra = shown[:11], shown[11:]
            keep = set(extra[-(15 if nxt else 16):]) | {cur} | ({nxt} if nxt else set())
            shown = base + [t for t in extra if t in keep][-16:]
        for i, tid in enumerate(shown):
            th = THEMES[tid]
            tx, ty = x1 + (i % per) * (tw + 8), y + (i // per) * 56
            on, lit = tid == cur, hv == f"theme:{tid}"
            d.rrect(tx, ty, tx + tw, ty + 36, 9, fill=th["bg"], outline=T["text"] if on else (acc()[0] if lit else th["line"]), width=2 if on else 1)
            c1, c2 = th["acc1"], th["acc2"]
            if c1 == c2:
                d.rrect(tx + 9, ty + 25, tx + tw - 9, ty + 29, 2, fill=c1, outline="")
            else:
                d.gradient_h(tx + 9, ty + 25, tx + tw - 9, ty + 29, c1, c2, steps=12)
            cv.create_oval(tx + 9, ty + 9, tx + 17, ty + 17, fill=c1, outline="")
            lock = theme_locked(tid)
            if lock:                                   # thème récompense : cadenas + niveau de chasseur requis (onglet Profil du tracker)
                d.rrect(tx, ty, tx + tw, ty + 36, 9, fill=lerp(th["bg"], "#000000", 0.45), outline=th["line"])
                cv.create_text(tx + tw / 2, ty + 18, text=f"🔒 Nv {lock}", fill="#e5e5e5", font=f["small"])
            cv.create_text(tx + tw / 2, ty + 47, text=d.fit(th["name"], f["small"], tw + 6), fill=T["text"] if on else (T["faint"] if lock else T["dim"]),
                           font=f["small"])
            self.zone(f"theme:{tid}", tx, ty, tx + tw, ty + 56)
        y += ((len(shown) - 1) // per + 1) * 56 + 6
        # -- pied
        cv.create_line(X1 + 1, y, X2 - 1, y, fill=T["line"])
        y += 12
        lit = hv == "quit"
        d.rrect(x1, y, x1 + 120, y + 30, 15, fill=lerp(T["panel"], T["red"], 0.18 if lit else 0.06), outline=T["red"])
        cv.create_text(x1 + 60, y + 15, text="Quitter EggBot", fill=T["red"], font=f["text"])
        self.zone("quit", x1, y, x1 + 120, y + 30)
        cv.create_text(x2, y + 15, text=f"{HUD_TOGGLE_KEY.upper()} masquer · {PAUSE_KEY.upper()} pause · v{__version__}", anchor="e",
                       fill=T["faint"], font=f["small"])
        return y + 44

    def result_box2(self, x1, y, x2, log, max_lines=7):
        cv, d, f = self.cv, self.d, self.f
        wrapped = []
        for line in log[-12:]:
            wrapped += self.wrap(line, f["small"], x2 - x1 - 24)
        wrapped = wrapped[-max_lines:]
        h = 24 + 14 * len(wrapped) + 6
        d.rrect(x1 - 4, y, x2 + 4, y + h, 10, fill=T["bg"], outline=T["line"])
        cv.create_text(x1 + 8, y + 12, text="RÉSULTAT", anchor="w", fill=T["faint"], font=f["tag"])
        for i, line in enumerate(wrapped):
            cv.create_text(x1 + 8, y + 28 + i * 14, text=line, anchor="w", fill=T["text"] if i == len(wrapped) - 1 else T["dim"], font=f["small"])
        return y + h + 10
