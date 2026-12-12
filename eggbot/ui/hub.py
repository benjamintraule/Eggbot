"""Données partagées du HUD (état du bot, file des modes choisis) + fenêtre tkinter.
set() / add() sont appelables depuis n'importe quel thread. Le dessin est dans bar.py."""
import json
import os
import queue
import threading
import time

from ..config import *      # noqa: F401,F403
from .. import modes, settings
from . import placement as P
from .draw import ScaledCanvas, FrontWatch, drop_top, game_in_front, give_focus_back, is_visible, keep_top, no_focus, scaled_font, take_focus

_print = print


class Hub:
    W = 400
    POS_FILE = os.path.join(SCRIPT_DIR, "hub_pos.json")
    # valeurs par défaut au niveau de la classe (position, taille, détection du jeu)
    _rel = _abs = _legacy = _scale_pref = None
    _game_found, _reset_req, _k_req, _k, _last_toggle = False, False, False, 1.0, 0.0
    _panel, _ptab, _tsec, _sel, _theme, _theme_req = None, "set", None, None, "neon", False   # HUD « barre » : menu ouvert, onglet, thème

    def __init__(self, alpha, anchor_title, corner, margin, y_offset, pos, default_count):
        self.alpha, self.anchor_title, self.corner, self.margin, self.y_offset, self.pos = alpha, anchor_title, corner, margin, y_offset, pos
        from .bar import BarView
        self.layout = "bar"
        self.win_w, self.W = BarView.WIDTH, BarView.PANEL_W     # largeur de la fenêtre / du menu déroulant (conception)
        self._lock = threading.Lock()
        self._s = dict(state="idle", title="Prêt", action="", label="", value=0, total=None, footer="",
                       phase=None, p_value=0, p_total=None, phase_t=0.0,
                       mirror=True, show_count=True, steps_per_egg=1,
                       ivs=None, iv_head=None,
                       party_read=None, party_counted=None, party_target=globals().get("EGGS_TARGET", 5),
                       party_note="", party_note_t=0.0)
        self._log = []                   # dernières lignes écrites par le bot (cadre « RÉSULTAT » de l'onglet TEST/OUTILS)
        self._ver = 0                    # +1 à chaque changement de données : le HUD ne se redessine que si ça bouge
        self._t0, self._frozen = None, 0.0
        self._queue = queue.Queue()
        self._busy, self._mode = False, None
        self._last_mode = None           # dernier mode lancé : décide de la carte du haut (barre d'oeufs ou compteur de rencontres)
        self._status = "Prêt : choisis un mode"
        self.count = max(1, int(default_count))
        self._want_nav = None            # (groupe, page) à ouvrir au prochain tick (ex. résultats IV)
        self._rel = None                 # position mémorisée, en FRACTION de la zone de jeu (suit la fenêtre à toute taille)
        self._abs = None                 # position mémorisée sur l'écran quand le jeu n'est pas trouvé
        self._legacy = None              # ancien format (pixels depuis le coin de la fenêtre) : converti ou abandonné au 1er placement
        self._scale_pref = None          # taille choisie dans les options (None = automatique)
        self._game_found = False         # le jeu est-il trouvé ? (affiché dans le HUD tant que ce n'est pas le cas)
        self._reset_req = False          # F9 / bouton : ramener le HUD à sa place d'origine
        self._k = 1.0                    # échelle actuelle du dessin
        self._k_req = False              # l'échelle a changé : reconstruire polices et canevas
        self._last_toggle = 0.0
        self._grp, self._page, self._sub, self._collapsed = "egg", None, {}, False
        self._ready, self._failed = threading.Event(), None
        threading.Thread(target=self._run, daemon=True).start()
        self._ready.wait(5.0)
        if self._failed:
            raise RuntimeError(self._failed)
        self._register_hotkeys()

    # --- touches globales : F8 afficher / masquer, F9 ramener le HUD ---
    def _register_hotkeys(self) -> None:
        try:
            import keyboard
            from .. import tracker
            for key, fn in ((HUD_TOGGLE_KEY, self.toggle_visible), (HUD_HOME_KEY, self.reset_position),
                            (globals().get("TRACKER_KEY", "f6"), tracker.toggle_window)):
                if key:
                    keyboard.add_hotkey(key, fn)
        except Exception as e:
            _print(f"(Touches du HUD indisponibles : {e})")

    def toggle_visible(self) -> None:
        now = time.time()
        if now - self._last_toggle < 0.35:           # anti-rebond
            return
        self._last_toggle = now
        RUNTIME["hud"] = not RUNTIME.get("hud", True)
        self._ver += 1

    def reset_position(self) -> None:
        """Ramène le HUD dans le coin de la zone de jeu (et le réaffiche) : sert quand il a été déplacé hors de vue."""
        self._rel = self._abs = self._legacy = None
        self._reset_req = True
        RUNTIME["hud"] = True
        self.save_pos()
        self._ver += 1

    def bump_scale(self, step: float) -> None:
        """Taille du HUD +/- (options). Enregistrée ; un 2e clic sur « auto » la remet automatique."""
        cur = self._scale_pref or self._k
        self._scale_pref = P.clamp_scale(round((cur + step) * 20) / 20)
        self._k_req = True
        self.save_pos()
        self._ver += 1

    def set_theme(self, name) -> None:
        """Thème du HUD « barre » (Outils > Affichage). Appliqué tout de suite, mémorisé dans hub_pos.json."""
        from .theme import apply_theme
        self._theme = apply_theme(name)
        self._theme_req = True
        self.save_pos()
        self._ver += 1

    def auto_scale_pref(self) -> None:
        self._scale_pref = None
        self._k_req = True
        self.save_pos()
        self._ver += 1

    # --- API (appelable depuis n'importe quel thread) ---
    def _elapsed(self, now):
        if self._t0 is None:
            return None
        return now - self._t0 if self._s["state"] == "run" else self._frozen

    def set(self, **kw) -> None:
        with self._lock:
            now = time.time()
            if "state" in kw:
                old, new = self._s["state"], kw["state"]
                if new == "run" and old != "run":
                    self._t0 = now - (self._frozen if old == "pause" else 0.0)
                elif old == "run" and new != "run":
                    self._frozen = now - self._t0
                if new == "idle":
                    self._t0, self._frozen = None, 0.0
                    self._s.update(phase=None, p_value=0, p_total=None)
            if "phase" in kw and kw["phase"] != self._s["phase"]:
                kw["phase_t"] = now
            if kw.get("ivs") and not self._s.get("ivs") and RUNTIME.get("auto_iv", True):
                self._want_nav = (None, "res")           # premiers résultats d'un contrôle : on ouvre la page des IV (dans l'onglet affiché)
            self._s.update(kw)
            self._ver += 1

    def add(self, text: str) -> None:
        """Compatibilité avec print() : la dernière ligne devient l'action en cours."""
        for line in str(text).splitlines():                    # historique complet (cadre RÉSULTAT des tests)
            line = line.strip().strip("=").strip()
            if line and "capture de" not in line:
                self._log.append(line)
        del self._log[:-60]
        t = text.strip().strip("=").strip()
        if t and "capture de" not in t:
            self.set(action=t.splitlines()[-1].strip() if "\n" in t else t)
        else:
            self._ver += 1

    # --- modes ---
    def pick(self, mode: str, n: int) -> None:
        if self._busy or modes.get(mode) is None:
            return
        self._busy, self._mode, self._last_mode = True, mode, mode
        if modes.is_tool(mode):
            self._log = []                                        # nouveau test : on repart d'un cadre RÉSULTAT vide
        self._status = "En cours : " + modes.display_name(mode, n, int(globals().get("HAPPINESS_POINTS_PER_COUNT", 10)))
        self._ver += 1
        self._queue.put((mode, n))

    def choose(self):
        """Attend un clic sur un mode."""
        self._busy, self._mode = False, None
        self._status = "Prêt : choisis un mode"
        self._ver += 1
        while True:
            if RUNTIME.get("quit"):
                raise KeyboardInterrupt          # bouton « Quitter » : sortie propre de la boucle principale
            try:
                return self._queue.get(timeout=0.2)
            except queue.Empty:
                pass

    # --- position / navigation mémorisées ---
    def _load_pos(self) -> None:
        try:
            with open(self.POS_FILE, encoding="utf-8") as f:
                data = json.load(f)
            rel = P.clean_rel(data.get("rel"))
            if rel:
                self._rel = rel
            elif data.get("offset"):
                self._legacy = data["offset"]                  # ancien format en pixels
            if data.get("abs"):
                self._abs = tuple(int(v) for v in data["abs"])
            if data.get("scale"):
                self._scale_pref = P.clamp_scale(data["scale"])
            if data.get("grp") in [g for g, _t in modes.GROUPS]:
                self._grp = data["grp"]
            self._collapsed = bool(data.get("collapsed", False))
            if data.get("theme"):
                self._theme = str(data["theme"])
            if modes.get(data.get("sel")):
                self._sel = data["sel"]
            if "anim" in data:
                RUNTIME["anim"] = bool(data["anim"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    def save_pos(self) -> None:
        try:
            with open(self.POS_FILE, "w", encoding="utf-8") as f:
                json.dump({"v": 2, "rel": list(self._rel) if self._rel else None, "abs": list(self._abs) if self._abs else None,
                           "scale": self._scale_pref, "grp": self._grp, "collapsed": self._collapsed,
                           "theme": self._theme, "sel": self._sel,
                           "anim": RUNTIME.get("anim", True)}, f)
        except OSError:
            pass

    # --- fenêtre ---
    def _find_game(self):
        """(fenêtre pygetwindow, zone d'affichage en coordonnées écran) ou (None, None)."""
        try:
            from ..winio import game_window
            win = game_window()
        except BaseException:                      # SystemExit « fenêtre introuvable » comprise
            return None, None
        rect = P.client_rect_of(getattr(win, "_hWnd", 0)) or (win.left, win.top, win.left + win.width, win.top + win.height)
        return win, rect

    def _run(self) -> None:
        try:
            import tkinter as tk
            import tkinter.font as tkfont
            from ..dpi import dpi_scale
            from .bar import BarView as HubView
            root = tk.Tk()
            root.withdraw()
            root.title("egg_hub")
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            try:
                root.tk.call("tk", "scaling", 96.0 / 72.0)       # polices en pixels de conception, quel que soit le DPI de Windows
            except Exception:
                pass
            from .theme import T
            root.configure(bg=T["key"])
            for attr, val in (("-transparentcolor", T["key"]), ("-alpha", self.alpha)):
                try:
                    root.attributes(attr, val)
                except Exception:
                    pass
            W = self.win_w
            cv_real = tk.Canvas(root, width=W, height=200, bg=T["key"], highlightthickness=0, bd=0)
            cv_real.pack()
            fonts = {                                           # polices de CONCEPTION : servent aux mesures de texte
                "title": tkfont.Font(root=root, family="Segoe UI Semibold", size=11),
                "row": tkfont.Font(root=root, family="Segoe UI Semibold", size=10),
                "text": tkfont.Font(root=root, family="Segoe UI", size=9),
                "small": tkfont.Font(root=root, family="Segoe UI", size=8),
                "tag": tkfont.Font(root=root, family="Segoe UI Semibold", size=7),
                "mono": tkfont.Font(root=root, family="Consolas", size=10),
                "monob": tkfont.Font(root=root, family="Consolas", size=12, weight="bold"),
                "num": tkfont.Font(root=root, family="Segoe UI Semibold", size=14),
                "big": tkfont.Font(root=root, family="Segoe UI Semibold", size=22),
                "chip": tkfont.Font(root=root, family="Segoe UI Semibold", size=8),
            }
            cv = ScaledCanvas(cv_real, 1.0)
            self._load_pos()
            from .theme import apply_theme
            self._theme = apply_theme(self._theme)
            view = HubView(self, cv, fonts)
            v = {"win": None, "anchor": None, "shown": False, "tick": 0, "h": 200, "drag": None, "err": False, "hwnd": None, "miss": 0,
                 "sig": None, "k": 1.0, "applied": None, "areas": P.work_areas(), "areas_t": 0}

            ed = {"entry": None, "target": None, "prev": None}

            def apply_scale() -> None:
                """(Re)calcule l'échelle du HUD et reconstruit polices et canevas."""
                if self._scale_pref:
                    k = P.clamp_scale(self._scale_pref)
                elif HUD_SCALE and HUD_SCALE > 0:
                    k = P.clamp_scale(HUD_SCALE)
                else:
                    k = P.auto_scale(dpi_scale(v["hwnd"] or 0))
                v["k"], self._k = k, k
                cv.set_scale(k, {id(fonts[n]): scaled_font(fonts[n], k, tkfont, root) for n in fonts})
                cv_real.config(width=int(W * k))
                if ed.get("entry") is not None:
                    ed["entry"].config(font=scaled_font(fonts["mono"], k, tkfont, root))
                v["sig"] = None                                   # force le redessin
                v["applied"] = None

            def desired_position():
                """Où mettre le HUD maintenant (x, y) : accroché à la zone de jeu, ramené dans l'écran visible."""
                k = v["k"]
                hw, hh = int(W * k), int(v["h"] * k)
                anchor = v["anchor"]
                if time.time() - v["areas_t"] > 3.0:               # les écrans peuvent changer (branchement, résolution)
                    v["areas"], v["areas_t"] = P.work_areas(), time.time()
                areas = v["areas"]
                if anchor is not None:
                    if self._reset_req:
                        self._reset_req = False
                        self._rel = self._abs = self._legacy = None
                    if self._legacy is not None:                  # ancien format : gardé seulement s'il tombait bien dans la fenêtre
                        win = v["win"]
                        wr = (win.left, win.top, win.left + win.width, win.top + win.height)
                        self._rel = P.legacy_offset_to_rel(self._legacy, wr, hw, hh)
                        self._legacy = None
                        self.save_pos()
                    if self._rel is not None:
                        x, y = P.pos_from_rel(self._rel, anchor)
                    else:
                        x, y = P.default_position(anchor, hw, hh, self.corner, self.margin * k, self.y_offset * k)
                else:
                    if self._reset_req:
                        self._reset_req = False
                        self._rel = self._abs = self._legacy = None
                    if self._abs is not None:
                        x, y = self._abs
                    elif self.anchor_title:
                        x, y = P.default_position(areas[0], hw, hh, self.corner, 20 * k, 20 * k)   # jeu pas encore trouvé : coin de l'écran principal
                    else:
                        x, y = self.pos
                if HUD_KEEP_ON_SCREEN:
                    x, y = P.ensure_visible(x, y, hw, hh, areas)
                return int(x), int(y), hw, hh

            def place(force: bool = False) -> None:
                if v["drag"] is not None:
                    return
                x, y, hw, hh = desired_position()
                wh = win_h()
                if force or v["applied"] != (x, y, hw, wh):
                    root.geometry(f"{hw}x{wh}+{x}+{y}")
                    v["applied"] = (x, y, hw, wh)

            def win_h() -> int:
                """Hauteur RÉELLE de la fenêtre : fixe (BarView.WIN_H), jamais changée quand un menu s'ouvre ou se ferme.
                Agrandir la fenêtre faisait apparaître un bloc noir sous Windows (zone découverte peinte en noir avant tkinter).
                Tout ce qui n'est pas dessiné a la couleur transparente : invisible et les clics passent au jeu."""
                return int(max(v["h"], getattr(view, "WIN_H", 0)) * v["k"])

            # ---- saisie directe d'une valeur (clic sur le chiffre -> on tape -> Entrée). Les coordonnées de view.s["edit_rect"] sont celles de
            # CONCEPTION (400 px de large) : on les multiplie par l'échelle du HUD, comme le reste du dessin.
            def edit_place() -> None:
                """Colle le champ de saisie sur la valeur ; s'il n'y a plus de valeur à cet endroit (page changée...), on annule."""
                if ed["target"] is None:
                    return
                rect = view.s.get("edit_rect")
                if rect is None:
                    edit_end(False)
                    return
                k = v["k"]
                x1, y1, x2, y2 = (int(c * k) for c in rect)
                ed["entry"].place(x=x1, y=y1, width=x2 - x1, height=y2 - y1)

            def edit_end(commit: bool) -> None:
                ent, target = ed["entry"], ed["target"]
                if target is None:
                    return
                ed["target"] = None                                   # d'abord : évite le double appel (Entrée puis perte du focus)
                raw = ent.get() if ent is not None else ""
                if ent is not None:
                    ent.place_forget()
                if v["hwnd"]:
                    give_focus_back(v["hwnd"], ed["prev"])
                ed["prev"] = None
                view.s["edit"], view.s["edit_rect"] = None, None
                if commit:
                    try:
                        num = float(raw.strip().replace(",", ".").replace(" ", ""))
                        if target[0] == "count":
                            self.count = max(1, min(99, int(round(num))))
                        else:
                            fac = view.unit_of(target[1])[0] if hasattr(view, "unit_of") else 1
                            settings.set_value(target[1], num / fac)       # borne + enregistre + applique tout de suite, comme les boutons
                    except (ValueError, KeyError):
                        pass                                          # texte illisible : on garde l'ancienne valeur
                self._ver += 1
                redraw()

            def edit_start(target) -> None:
                from ..winio import is_paused
                if self._busy and target[0] == "count":
                    return
                if not BACKGROUND_MODE and self._busy and not is_paused():
                    view.s["note"] = ("Bot en marche : glisse la valeur ou utilise la molette (saisie au clavier en pause)", time.time() + 5)
                    self._ver += 1
                    return          # sans le mode arrière-plan, les touches du bot iraient dans le HUD : on saisit en pause seulement
                edit_end(True)
                if target[0] == "count":
                    cur = str(self.count)
                else:
                    p = settings.spec(target[1])
                    fac = view.unit_of(target[1])[0] if hasattr(view, "unit_of") else 1
                    if fac != 1:
                        cur = str(int(round(settings.get(target[1]) * fac)))
                    else:
                        cur = f"{settings.get(target[1]):.{p.decimals}f}" if p.kind == "float" else str(settings.get(target[1]))
                ed["target"] = target
                view.s["edit"] = target
                ent = ed["entry"]
                try:
                    ent.config(bg=T["bg"], fg=T.get("acc1", T["amber"]), insertbackground=T["text"], highlightcolor=T.get("acc1", T["amber"]),
                               highlightbackground=T["line"], selectbackground=T["line"], selectforeground=T["text"])
                except Exception:
                    pass
                ent.delete(0, "end")
                ent.insert(0, cur)
                redraw()                                              # pose view.s["edit_rect"]
                edit_place()
                if ed["target"] is None:
                    return
                if v["hwnd"]:
                    ed["prev"] = take_focus(v["hwnd"])
                ent.focus_force()
                ent.select_range(0, "end")
                ent.icursor("end")

            ent = tk.Entry(root, font=scaled_font(fonts["mono"], 1.0, tkfont, root), justify="center", bd=0, relief="flat", highlightthickness=1,
                           bg=T["bg"], fg=T["amber"], insertbackground=T["text"], selectbackground=T["line"], selectforeground=T["text"],
                           highlightbackground=T["line"], highlightcolor=T["amber"],
                           validate="key", validatecommand=(root.register(lambda s: len(s) <= 7 and all(c in "0123456789.,-" for c in s)), "%P"))
            ent.bind("<Return>", lambda _e: edit_end(True))
            ent.bind("<KP_Enter>", lambda _e: edit_end(True))
            ent.bind("<Escape>", lambda _e: edit_end(False))
            ent.bind("<FocusOut>", lambda _e: edit_end(True))
            ed["entry"] = ent

            def redraw() -> None:
                v["h"] = view.draw()
                v["sig"] = view.signature()
                if cv_real.winfo_reqheight() != win_h():
                    cv_real.config(height=win_h())
                place(force=True)
                edit_place()

            def tick() -> None:
                try:
                    v["tick"] += 1
                    try:                                   # panneau Tracker accroché sous le HUD (bouton ★, F6, shiny trouvé)
                        from .. import tracker
                        from ..tracker import window as _tw
                        _req = tracker.take_open_request()
                        if _req:
                            if str(_req).startswith("tab:"):      # clic sur la barre d'XP : onglet Profil
                                _tw.open_or_focus(root, tab=_req[4:])
                            else:
                                _tw.open_or_focus(root, toggle=(_req == "toggle"))
                        _tw.follow(root, v.get("anchor"), v.get("shown", True), int(v.get("h", 0) * v.get("k", 1.0)))
                    except Exception as _e:
                        if not v.get("trk_err"):
                            v["trk_err"] = True
                            _print(f"(Tracker : panneau impossible à afficher : {_e!r})")
                    if v["tick"] % 5 == 1:
                        win, anchor = self._find_game() if self.anchor_title else (None, None)
                        if win is not None:
                            v["win"], v["anchor"], v["miss"] = win, anchor, 0
                            self._game_found = True
                        else:
                            # fenêtre introuvable un instant (le titre change parfois quand le jeu perd le focus) : on garde la dernière
                            # position connue ; ce n'est qu'après ~3 s d'absence continue qu'on considère le jeu comme absent
                            v["miss"] += 1
                            if v["miss"] >= 6:
                                v["win"] = v["anchor"] = None
                                if self._game_found:
                                    self._game_found = False
                                    self._ver += 1
                                elif v["tick"] <= 5:
                                    self._ver += 1
                    if self._k_req:
                        self._k_req = False
                        apply_scale()
                    if self._theme_req:
                        self._theme_req = False
                        v["sig"] = None
                    win = v["win"]
                    minimized = bool(win is not None and getattr(win, "isMinimized", False))
                    absent = bool(self.anchor_title) and win is None
                    hidden = minimized or (absent and not HUD_ALWAYS_SHOW) or not RUNTIME.get("hud", True)
                    if hidden:
                        if v["shown"]:
                            root.withdraw()
                            v["shown"] = False
                    else:
                        if self._want_nav:
                            grp, page = self._want_nav
                            if grp is not None:
                                self._grp = grp
                            self._page = page
                            self._want_nav = None
                            self.save_pos()
                        if not v["shown"] or view.signature() != v["sig"]:      # ne redessine QUE si quelque chose a changé
                            redraw()
                        else:
                            place()                                   # suit la fenêtre du jeu si elle bouge / change de taille
                        if not v["shown"]:
                            root.deiconify()
                            v["shown"] = True
                            if v["hwnd"] and game_in_front():
                                keep_top(v["hwnd"])
                        if v["tick"] % 4 == 0:                   # environ toutes les 0,5 s
                            # au-dessus du jeu (et des fenêtres du bot), mais PAS des autres programmes : sur l'explorateur de
                            # fichiers, le navigateur..., le HUD passe derrière comme une fenêtre normale ; retour au jeu = devant
                            # (SetWindowPos sans activation : la fenêtre ne prend JAMAIS le focus au jeu ; « non » après 2 s seulement)
                            front = v.setdefault("fw", FrontWatch()).front()
                            if v["hwnd"]:
                                if front:
                                    keep_top(v["hwnd"])
                                elif v.get("top", True):
                                    drop_top(v["hwnd"])
                            v["top"] = front
                        if v["hwnd"] and v["tick"] % 8 == 0 and v["shown"]:
                            # auto-réparation : Windows l'a caché / réduit sans qu'on l'ait demandé, ou il est sorti de l'écran -> on le remet
                            if not is_visible(v["hwnd"]):
                                root.deiconify()
                                place(force=True)
                                if game_in_front():
                                    keep_top(v["hwnd"])
                            elif HUD_KEEP_ON_SCREEN and not P.is_fully_visible(root.winfo_x(), root.winfo_y(), root.winfo_width(), int(v["h"] * v["k"]), v["areas"]) and v["drag"] is None:
                                place(force=True)
                except Exception as e:                       # un bug de dessin ne doit jamais figer le HUD
                    if not v["err"]:
                        v["err"] = True
                        _print(f"(HUD : erreur de dessin {e!r})")
                root.after(120, tick)

            def hit_at(e):
                return view.hit(e.x / v["k"], e.y / v["k"])

            def on_motion(e):
                if v["drag"] is not None:
                    return
                name = hit_at(e)
                if name == "header":
                    name = None
                cur = "sb_h_double_arrow" if (name and (name.startswith("p:edit:") or name == "countedit")) else ("hand2" if name and not name.startswith("p:row:") and name != "count" else "")
                if cur != v.get("cursor"):
                    v["cursor"] = cur
                    try:
                        cv_real.config(cursor=cur)
                    except Exception:
                        pass
                if name != view.s["hover"]:
                    view.s["hover"] = name
                    redraw()

            def on_leave(_e):
                if view.s["hover"] is not None and v["drag"] is None:
                    view.s["hover"] = None
                    redraw()

            def scrub_apply(name, delta):
                """Glisser une valeur : delta pas (positif = plus). Ne prend jamais le focus : marche pendant que le bot tourne."""
                if not delta:
                    return
                if name == "countedit":
                    if not self._busy:
                        self.count = max(1, min(99, self.count + delta))
                    return
                key = name.split(":", 2)[2]
                p = settings.spec(key)
                if p.kind in ("int", "float"):
                    settings.bump(key, 1 if delta > 0 else -1, abs(delta))

            def on_press(e):
                name = hit_at(e)
                if name == "header":
                    edit_end(True)
                    v["drag"] = (e.x_root, e.y_root, root.winfo_x(), root.winfo_y())
                elif name and (name.startswith("p:edit:") or name == "countedit"):
                    if ed["target"] is not None and ed["target"] == (("count", "") if name == "countedit" else ("p", name.split(":", 2)[2])):
                        return                                       # clic dans le champ déjà ouvert
                    edit_end(True)
                    v["scrub"] = {"name": name, "x": e.x_root, "done": 0, "moved": False}
                elif name:
                    edit_end(True)
                    view.act(name)
                    redraw()
                else:
                    edit_end(True)

            def on_drag(e):
                sc = v.get("scrub")
                if sc is not None:
                    dx = e.x_root - sc["x"]
                    if abs(dx) > 3 * v["k"]:
                        sc["moved"] = True
                    if sc["moved"]:
                        steps = int(dx / (7 * v["k"]))              # 7 px de conception = 1 pas
                        scrub_apply(sc["name"], steps - sc["done"])
                        if steps != sc["done"]:
                            sc["done"] = steps
                            self._ver += 1
                            redraw()
                    return
                if v["drag"] is not None:
                    x0, y0, wx, wy = v["drag"]
                    root.geometry(f"+{wx + e.x_root - x0}+{wy + e.y_root - y0}")

            def on_release(e):
                sc = v.get("scrub")
                if sc is not None:
                    v["scrub"] = None
                    if not sc["moved"]:                               # simple clic : saisie au clavier
                        name = sc["name"]
                        edit_start(("count", "") if name == "countedit" else ("p", name.split(":", 2)[2]))
                    return
                if v["drag"] is None:
                    return
                x0, y0, wx, wy = v["drag"]
                nx, ny = wx + e.x_root - x0, wy + e.y_root - y0
                v["drag"] = None
                if (nx, ny) == (wx, wy):
                    return
                hw, hh = int(W * v["k"]), int(v["h"] * v["k"])
                nx, ny = P.ensure_visible(nx, ny, hw, hh, v["areas"]) if HUD_KEEP_ON_SCREEN else (nx, ny)
                if v["anchor"] is not None:
                    self._rel = P.rel_from_pos(nx, ny, v["anchor"])      # en fraction de la zone de jeu : suit la fenêtre à toute taille
                else:
                    self._abs = (nx, ny)
                self.save_pos()
                place(force=True)

            def on_reset(e):
                if hit_at(e) != "header":
                    return
                v["drag"] = None
                self.reset_position()

            def on_wheel(e):
                mult = 10 if (e.state & 0x0004) else 1                # Ctrl + molette : pas × 10
                if view.wheel(hit_at(e) or "", 1 if e.delta > 0 else -1, mult):
                    redraw()

            cv_real.bind("<Motion>", on_motion)
            cv_real.bind("<Leave>", on_leave)
            cv_real.bind("<Button-1>", on_press)
            cv_real.bind("<B1-Motion>", on_drag)
            cv_real.bind("<ButtonRelease-1>", on_release)
            cv_real.bind("<Double-Button-1>", on_reset)
            cv_real.bind("<MouseWheel>", on_wheel)
            root.update_idletasks()
            v["hwnd"] = no_focus(root)
            apply_scale()

            # ---- Bouton dans la barre des tâches : le HUD n'en a pas (fenêtre sans bordure) ; s'il passe derrière une autre fenêtre on
            # ne pouvait plus le retrouver. Ce petit bouton « EggBot » reste réduit dans la barre ; UN CLIC dessus ramène le HUD devant.
            def bring_back(_e=None) -> None:
                RUNTIME["hud"] = True
                v["shown"] = False                              # tick() refait deiconify + premier plan
                if v["hwnd"] and not P.is_fully_visible(root.winfo_x(), root.winfo_y(), root.winfo_width(), int(v["h"] * v["k"]), v["areas"]):
                    self.reset_position()
                self._ver += 1
                try:
                    root.deiconify()
                    place(force=True)
                    if v["hwnd"]:
                        keep_top(v["hwnd"])
                    v["shown"] = True
                except Exception:
                    pass

            if HUD_TASKBAR_BUTTON:
                try:
                    tb = tk.Toplevel(root)
                    tb.title("EggBot (clic = afficher le HUD)")
                    if os.path.exists(ICON_FILE):                         # logo dans la barre des tâches (assets/eggbot.ico)
                        try:
                            tb.iconbitmap(default=ICON_FILE)
                        except Exception:
                            pass
                    tb.geometry("260x60+60+60")
                    tk.Label(tb, text="EggBot tourne.\nLe HUD est dans le jeu (F8 / F9).", justify="left").pack(padx=10, pady=8)
                    tb.protocol("WM_DELETE_WINDOW", lambda: None)       # la croix ne ferme rien : le bot continue

                    def on_tb_map(_e=None) -> None:
                        if tb.state() == "normal":                       # clic sur le bouton : la fenêtre-bouton se rouvre -> on la remet en icône et on montre le HUD
                            bring_back()
                            tb.after(60, tb.iconify)
                    tb.bind("<Map>", on_tb_map)
                    tb.iconify()
                except Exception as e:
                    _print(f"(Bouton de la barre des tâches indisponible : {e})")
            def fast() -> None:
                """Boucle rapide (~30 images / s) : seulement pendant une animation (survol, clic, menu, progression...)."""
                try:
                    if v["shown"] and v["drag"] is None and hasattr(view, "wants_fast") and view.wants_fast() and view.signature() != v["sig"]:
                        redraw()
                except Exception:
                    pass
                root.after(33, fast)

            tick()
            fast()
            self._ready.set()
            root.mainloop()
        except Exception as e:
            self._failed = str(e)
            self._ready.set()
