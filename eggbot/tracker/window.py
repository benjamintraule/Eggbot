"""Panneau « Tracker » accroché au HUD : onglets Chasse, Carte et Pokédex ; pendant une chasse, il se réduit à un petit compteur.

Ce n'est pas une fenêtre à part : un panneau sans bordure collé sous la barre du HUD, qui suit le HUD quand on le déplace, disparaît avec
lui (F8, jeu réduit) et, comme lui, ne prend jamais le focus du jeu (sauf le temps de taper dans un champ de recherche). Le bouton ★ de la
barre (ou F6) l'ouvre et le ferme. Il vit dans le thread tkinter du HUD : open_or_focus / follow ne s'appellent que depuis ce thread
(ui/hub.py, à chaque tick). La capture du jeu passe par PrintWindow : le panneau posé sur le jeu ne gêne pas la lecture de l'écran.
  page_hunt.py   nouvelle chasse (réglages comme Shiny Tracker), herbes rares par date, chasses en pause, historique
  compact.py     petit compteur de la chasse lancée (rencontres, chances, rythme à l'heure, −1 / +1, pause, Capturé !)
  page_map.py    carte de Sinnoh (images de la minimap du jeu) : molette = zoom, glisser = déplacer, clic = Pokémon du lieu
  page_dex.py    Pokédex complet (grille shiny + fiche de chaque Pokémon)
"""
import os
import time
import tkinter as tk

from .ui_common import FONT, FONT_B, Button, Images, T

_win = {"w": None}

try:
    from ..ui.draw import FrontWatch, drop_top, give_focus_back, keep_top, no_focus, take_focus
except Exception:                          # hors du bot (tests) : pas de gestion du focus Windows
    class FrontWatch:
        def front(self):
            return True

    def drop_top(_h):
        return None

    def no_focus(_w):
        return None

    def take_focus(_h):
        return None

    def give_focus_back(_h, _p):
        return None

    def keep_top(_h):
        return None


def open_or_focus(root, st=None, tab=None, toggle=False):
    """Montre le panneau (le crée au besoin). toggle=True : le cache s'il est déjà visible (bouton ★ / F6)."""
    w = _win["w"]
    if w is not None:
        try:
            if w.top.winfo_exists():
                if toggle and w.visible:
                    w.hide()
                else:
                    w.show_panel()
                    if tab:
                        w.show(tab)
                return w
        except tk.TclError:
            pass
    if st is None:
        from .. import tracker
        st = tracker.store()
        tracker.start()
    _win["w"] = TrackerWindow(root, st, full=toggle)        # ★ / F6 : le grand menu ; un shiny (ouverture auto) : le compteur
    if tab:
        _win["w"].show(tab)
    return _win["w"]


def follow(root, game_rect=None, hud_shown=True, bar_h=None):
    """Appelée à chaque tick du HUD : colle le panneau sous la barre (ou là où on l'a glissé), le cache avec le HUD.
    bar_h : hauteur VISIBLE de la barre (la fenêtre du HUD est plus haute : de la place transparente est gardée pour ses menus)."""
    w = _win["w"]
    if w is None:
        return
    try:
        if w.top.winfo_exists():
            w.follow(root, game_rect, hud_shown, bar_h)
    except tk.TclError:
        _win["w"] = None


def shown() -> bool:
    w = _win["w"]
    return bool(w and w.visible)


def game_in_front() -> bool:
    """Vrai si la fenêtre au premier plan est le jeu (titre « Platinum Together ») ou une fenêtre d'EggBot (HUD, tracker...).
    Le tracker n'est « toujours au-dessus » que dans ce cas : si tu passes sur l'explorateur de fichiers, le navigateur...,
    il passe derrière comme une fenêtre normale. Hors Windows (ou si on ne peut pas savoir) : vrai."""
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        fg = u.GetForegroundWindow()
        if not fg:
            return True
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if pid.value == os.getpid():
            return True
        buf = ctypes.create_unicode_buffer(256)
        u.GetWindowTextW(fg, buf, 256)
        return "platinum together" in buf.value.lower()
    except Exception:
        return True


def monitor_at(x, y, default):
    """Zone utile (gauche, haut, droite, bas) de l'écran qui contient le point (x, y) : Windows, plusieurs écrans. default ailleurs."""
    try:
        import ctypes
        from ctypes import wintypes

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        u = ctypes.windll.user32
        u.MonitorFromPoint.restype = ctypes.c_void_p
        h = u.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)          # 2 = l'écran le plus proche
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if h and u.GetMonitorInfoW(ctypes.c_void_p(h), ctypes.byref(mi)):
            r = mi.rcWork
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    return default


class RailButton(tk.Frame):
    """Bouton de la barre de navigation : icône au-dessus, nom dessous."""

    def __init__(self, master, icon, text, command):
        super().__init__(master, bg=T["panel"], cursor="hand2", width=74, height=47)
        self.pack_propagate(False)
        self.active = False
        self.i = tk.Label(self, text=icon, bg=T["panel"], font=(FONT, 14))
        self.i.pack(pady=(3, 0))
        self.t = tk.Label(self, text=text, bg=T["panel"], font=(FONT_B, 8))
        self.t.pack()
        for w in (self, self.i, self.t):
            w.bind("<Button-1>", lambda e: command())
            w.bind("<Enter>", lambda e: self._paint(True))
            w.bind("<Leave>", lambda e: self._paint(False))
        self._paint(False)

    def set_active(self, on):
        self.active = on
        self._paint(False)

    def _paint(self, hover):
        """Survol : le fond glisse doucement vers la couleur de survol (animations coupées : direct)."""
        from .ui_common import anim_on, mix
        on = self.active or hover
        target = 1.0 if on else 0.0
        fg = T["acc1"] if self.active else (T["text"] if hover else T["dim"])
        self.i.configure(fg=fg)
        self.t.configure(fg=fg)
        if getattr(self, "_job", None):
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
        self._job = None
        cur = getattr(self, "_k", target)

        def step(k):
            self._k = k
            bg = mix(T["panel"], T["row_hi"], k)
            try:
                for w in (self, self.i, self.t):
                    w.configure(bg=bg)
            except tk.TclError:
                return
            if k != target:
                nk = k + (0.2 if target > k else -0.2)
                nk = target if abs(target - nk) < 0.11 else nk
                self._job = self.after(16, lambda: step(nk))
        step(target if not anim_on() else cur if cur != target else target)


class TrackerWindow:
    W, H = 1280, 820

    def __init__(self, root, st, full=False):
        from .compact import Compact
        from .page_dex import DexPage
        from .page_hunt import HuntPage
        from .page_map import MapPage
        self.st = st
        self.root = root
        self.top = tk.Toplevel(root)
        self.top.withdraw()
        self.top.overrideredirect(True)                  # pas de barre de titre : un panneau du HUD
        self.top.attributes("-topmost", True)
        self.top.configure(bg=T["line"])
        self.img = Images(self.top)
        self._ver = -1
        self.tab = None
        self.visible = True
        self.compact_on = False
        self.wanted_full = False                 # « ⤢ » pendant une chasse : le grand panneau reste ouvert
        self.hwnd = None
        self._prev_focus = None
        self._geom = None
        self._hud_shown = True
        self._top_t = 0.0
        self._drag = None
        self._hud = None
        # --- grand panneau : en-tête + pages
        self.full = tk.Frame(self.top, bg=T["bg"])
        head = tk.Frame(self.full, bg=T["bg"])
        head.pack(fill="x", padx=14, pady=(10, 6))
        grip = tk.Label(head, text="⠿", bg=T["bg"], fg=T["faint"], font=(FONT, 12))
        grip.pack(side="left", padx=(0, 6))
        title = tk.Label(head, text="★ TRACKER SHINY", bg=T["bg"], fg=T["acc1"], font=(FONT_B, 13))
        title.pack(side="left", padx=(0, 18))
        Button(head, "✕", small=True, danger=True, command=self.hide).pack(side="right", padx=(10, 0))
        self.b_counter = Button(head, "▶ Compteur", accent=True, command=self.to_compact)
        self.status = tk.Label(head, text="", bg=T["bg"], fg=T["faint"], font=(FONT, 9), width=1, anchor="e")
        self.status.pack(side="right", fill="x", expand=True)        # se coupe s'il manque de place, jamais les boutons
        self.draggable(head, grip, title, self.status)       # glisser l'en-tête = déplacer ; double-clic = retour sous la barre
        row = tk.Frame(self.full, bg=T["bg"])
        row.pack(fill="both", expand=True)
        # barre de navigation à gauche (icône + nom) : Chasse, Carte, Pokédex, Shiny dex, Réglages
        rail = tk.Frame(row, bg=T["panel"], highlightthickness=1, highlightbackground=T["line"])
        rail.pack(side="left", fill="y", padx=(10, 0), pady=(0, 12))
        self.tabs = {}
        self._rail = rail
        self._ind = tk.Frame(rail, bg=T["acc1"], width=3, height=0)     # petit trait d'accent qui glisse vers l'onglet choisi
        self._ind_y = None
        self._ind_target = self._ind_job = None
        rail.bind("<Configure>", lambda e: self._slide_ind(), add="+")    # la barre change de taille : le trait suit
        for key, icon, lab in (("hunt", "★", "Chasse"), ("rare", "✿", "Herbes rares"), ("map", "◎", "Carte"), ("dex", "▦", "Pokédex"), ("shiny", "✦", "Shiny dex"), ("boxes", "▣", "Boîtes PC"), ("profile", "♛", "Profil"),
                               ("settings", "⚙", "Réglages")):
            b = RailButton(rail, icon, lab, command=lambda k=key: self.show(k))
            b.pack(fill="x", padx=4, pady=(6 if key == "hunt" else 2, 0))
            self.tabs[key] = b
        self.body = tk.Frame(row, bg=T["bg"])
        self.body.pack(side="left", fill="both", expand=True, padx=12, pady=(0, 12))
        from .page_boxes import BoxesPage
        from .page_profile import ProfilePage
        from .page_rare import RarePage
        from .page_settings import SettingsPage
        self.pages = {"hunt": HuntPage(self), "rare": RarePage(self), "map": MapPage(self), "dex": DexPage(self),
                      "boxes": BoxesPage(self), "profile": ProfilePage(self),
                      "settings": SettingsPage(self)}
        # --- petit compteur
        self.compact = Compact(self)
        self.draggable(*self.compact.grab)
        if st.active and not full:
            self.to_compact()
        elif full:                                       # premier clic sur ★ : le grand menu, même si une chasse est lancée
            self.wanted_full = True
            self.to_full()
        else:
            self.to_full()
        self.top.update_idletasks()
        self.hwnd = no_focus(self.top)                   # comme le HUD : jamais de focus volé au jeu
        self.show_panel()
        self.top.after(200, self._tick)
        self._fx_t, self._accent_on = 0, False
        self.top.after(150, self._fx)

    # ------------------------------------------------------------------ focus clavier (champs de recherche)
    def typing(self, entry, hwnd=None):
        """Un champ de saisie du panneau : clic = le panneau prend le focus le temps de taper ; Entrée / Échap / clic ailleurs = le jeu
        le reprend (même principe que la saisie des valeurs dans le HUD)."""
        def start(_e=None):
            h = hwnd or self.hwnd
            if h and self._prev_focus is None:
                self._prev_focus = take_focus(h) or 0
            entry.focus_force()

        def end(_e=None):
            h = hwnd or self.hwnd
            if h and self._prev_focus is not None:
                prev, self._prev_focus = self._prev_focus, None
                give_focus_back(h, prev or None)
        entry.bind("<Button-1>", start, add="+")
        entry.bind("<Return>", end, add="+")
        entry.bind("<Escape>", end, add="+")
        entry.bind("<FocusOut>", end, add="+")

    # ------------------------------------------------------------------ visibilité / position
    def show_panel(self):
        was = self.visible and self.top.winfo_ismapped()
        self.visible = True
        self._geom = None
        if self._hud_shown:
            self.top.deiconify()
            if not was:
                # (plus de fondu : sous Windows, la transparence -alpha rend la fenêtre « en couches » et, quand elle revient à
                # 100 %, Windows ne la redessine pas toujours : le compteur restait NOIR jusqu'au prochain rafraîchissement)
                self.top.after(80, self._repaint_now)
                self._ind_y = None                       # réapparition : le trait se replace directement sur l'onglet
                self.top.after(60, self._slide_ind)
            if self.hwnd and game_in_front():
                keep_top(self.hwnd)
        self._bump_hud()

    def hide(self):
        self.visible = False
        self.top.withdraw()
        self.st.flush(force=True)
        self._bump_hud()

    def _bump_hud(self):
        import sys
        ui = sys.modules.get(__name__.rsplit(".", 2)[0] + ".ui")   # le HUD déjà chargé (jamais importé d'ici : ça le créerait)
        hub = getattr(ui, "_hub", None) if ui else None
        if hub is not None:
            hub._ver += 1                               # le bouton ★ du HUD change d'aspect

    def _key(self):
        return "compact_off" if self.compact_on else "panel_off"

    def follow(self, root, game_rect, hud_shown, bar_h=None):
        self._hud_shown = bool(hud_shown)
        if not (self.visible and hud_shown):
            if self.top.winfo_ismapped():
                self.top.withdraw()
            return
        if self._drag:
            return                                       # en train d'être glissé : on ne le replace pas
        try:
            hx, hy = root.winfo_rootx(), root.winfo_rooty()
            hw = root.winfo_width()
            hh = int(bar_h) if bar_h else root.winfo_height()
        except tk.TclError:
            return
        self._hud = (hx, hy, hw, hh)
        sw, sh = self.top.winfo_screenwidth(), self.top.winfo_screenheight()
        gl, gt, gr, gb = game_rect if game_rect else (0, 0, sw, sh)
        off = self.st.s.get(self._key())
        if self.compact_on:
            w, h = self.compact.size()
        else:
            w = int(min(self.W, max(900, (gr - gl) - 16)))
        if off:                                          # position choisie en glissant : gardée PAR RAPPORT au HUD (il suit le HUD)
            x, y = hx + int(off[0]), hy + int(off[1])
            if not self.compact_on:
                h = self.H                               # recalé plus bas sur la hauteur de SON écran
        else:
            if self.compact_on:
                x = hx + hw - w
            else:
                x = hx
                h = int(min(self.H, max(520, max(gb - (hy + hh) - 12, hy - gt - 12))))
            below = (hy + hh + 4 + h <= max(gb, sh)) or (hy - h - 4 < 0)
            y = hy + hh + 4 if below else hy - h - 4
        # l'écran (moniteur) où il doit aller : celui où on l'a glissé, sinon celui du HUD (plusieurs écrans possibles)
        ml, mt, mr, mb = monitor_at(int(x + w / 2), int(y + 20), (0, 0, sw, sh))
        if off and not self.compact_on:
            h = int(min(self.H, max(420, mb - y - 8)))
        w = int(min(w, mr - ml - 8))                     # petit écran : le panneau ne dépasse jamais de son écran
        h = int(min(h, mb - mt - 8))
        x = int(max(ml, min(x, mr - w)))
        y = int(max(mt, min(y, mb - 60)))
        geom = f"{w}x{h}+{x}+{y}"
        if geom != self._geom:
            self._geom = geom
            self.top.geometry(geom)
        if not self.top.winfo_ismapped():
            self.top.deiconify()
        now = time.time()
        if now - self._top_t > 0.3:                          # au-dessus du jeu, mais PAS des autres programmes (explorateur...)
            self._top_t = now
            # SetWindowPos sans activation (jamais attributes("-topmost") : il pouvait voler le focus au jeu) ; « non » après 2 s
            if not hasattr(self, "_fw"):
                self._fw = FrontWatch()
            front = self._fw.front()
            if self.hwnd:
                if front:
                    keep_top(self.hwnd)
                elif getattr(self, "_is_top", True):
                    drop_top(self.hwnd)
            self._is_top = front

    # ------------------------------------------------------------------ déplacement à la souris (en-tête)
    def draggable(self, *widgets):
        """Glisser l'en-tête déplace le panneau (position gardée par rapport au HUD). Double-clic : retour sous la barre."""
        for wd in widgets:
            wd.bind("<ButtonPress-1>", self._drag_start, add="+")
            wd.bind("<B1-Motion>", self._drag_move, add="+")
            wd.bind("<ButtonRelease-1>", self._drag_end, add="+")
            wd.bind("<Double-Button-1>", self._drag_reset, add="+")
            try:
                wd.configure(cursor="fleur")
            except tk.TclError:
                pass

    def _drag_start(self, e):
        self._drag = (e.x_root, e.y_root, self.top.winfo_x(), self.top.winfo_y())

    def _drag_move(self, e):
        if not self._drag:
            return
        x0, y0, wx, wy = self._drag
        self.top.geometry(f"+{wx + e.x_root - x0}+{wy + e.y_root - y0}")

    def _drag_end(self, e):
        if not self._drag:
            return
        x0, y0, wx, wy = self._drag
        self._drag = None
        if abs(e.x_root - x0) + abs(e.y_root - y0) < 3:
            return                                       # simple clic
        hx, hy = (self._hud or (0, 0, 0, 0))[:2]
        self.st.s[self._key()] = [self.top.winfo_x() - hx, self.top.winfo_y() - hy]
        self._geom = None
        self.st.touch(True)

    def _drag_reset(self, _e=None):
        self._drag = None
        self.st.s.pop(self._key(), None)
        self._geom = None
        self.st.touch(True)

    # ------------------------------------------------------------------ navigation
    def show(self, key):
        if self.compact_on:
            self.wanted_full = True
            self.to_full()
        page = "dex" if key == "shiny" else key
        if page == "dex":
            d = self.pages["dex"]
            want = "got" if key == "shiny" else ("all" if d.filter == "got" and self.tab == "shiny" else d.filter)
            if d.filter != want:
                d.filter = want
                self._ver = -1
        for k, p in self.pages.items():
            if k != page:
                p.frame.pack_forget()
        for k, b in self.tabs.items():
            b.set_active(k == key)
        self._slide_ind(self.tabs.get(key))
        if key != self.tab:
            self.tab = key
            self.pages[page].frame.pack(fill="both", expand=True)
            self.pages[page].refresh(force=True)

    def _slide_ind(self, b=None):
        """Le trait d'accent de la barre de gauche glisse jusqu'à l'onglet choisi (direct si les animations sont coupées).
        UNE seule animation à la fois : chaque appel remplace la précédente (avant, plusieurs tournaient en même temps et tiraient
        le trait vers des onglets différents : il se posait au mauvais endroit et bougeait tout seul)."""
        if b is not None:
            self._ind_target = b
        job = getattr(self, "_ind_job", None)
        if job:
            try:
                self.top.after_cancel(job)
            except tk.TclError:
                pass
        self._ind_job = None
        self._ind_step(0)

    def _ind_step(self, n):
        from .ui_common import anim_on
        self._ind_job = None
        b = getattr(self, "_ind_target", None)
        try:
            if b is None or not b.winfo_exists():
                return
            if not b.winfo_ismapped() or b.winfo_height() < 5:         # pas encore affiché : on réessaie un peu plus tard
                if n < 40:
                    self._ind_job = self.top.after(50, lambda: self._ind_step(n + 1))
                return
            ty, h = b.winfo_y() + 8, b.winfo_height() - 16
            if self._ind_y is None or not anim_on() or not self._ind.winfo_ismapped():
                y = ty                                                # première fois / sans animations : directement à sa place
            else:
                y = self._ind_y + (ty - self._ind_y) * 0.45
                if abs(ty - y) < 1:
                    y = ty
            self._ind_y = y
            self._ind.place(x=1, y=int(round(y)), width=3, height=max(4, h))
            self._ind.lift()
            if y != ty:
                self._ind_job = self.top.after(16, lambda: self._ind_step(n))
        except tk.TclError:
            pass

    def _repaint_now(self):
        """Le panneau vient de réapparaître : tout est redessiné une fois posé (compteur compris)."""
        try:
            self.top.update_idletasks()
            if self.compact_on:
                self._repaint_compact()
        except tk.TclError:
            pass

    def goto_dex(self, sid):
        """Fiche Pokédex d'un Pokémon (depuis n'importe où : carte, herbes rares, historique...)."""
        self.show("dex")
        self.pages["dex"].open_entry(sid)

    def goto_map(self, area=None, rare_place=None, day=None, sid=None):
        """Ouvre la carte ET va directement à l'endroit (lieu, ou touffe d'herbes rares du jour choisi). La carte vient d'apparaître :
        on attend qu'elle ait sa taille réelle avant de centrer (sinon elle restait sur la vue d'ensemble)."""
        self.show("map")
        mp = self.pages["map"]
        if day is not None and getattr(mp, "day", None) != day:
            mp.set_day(day)

        def go(tries=0):
            try:
                if mp.cv.winfo_width() < 50 and tries < 15:
                    return self.top.after(60, lambda: go(tries + 1))
                if area:
                    mp.select_area(area)
                elif rare_place is not None:
                    if not mp.select_rare(rare_place, sid) and tries < 15:
                        return self.top.after(80, lambda: go(tries + 1))
            except tk.TclError:
                pass
        self.top.update_idletasks()
        go()

    def hunt(self, sid, method="rare"):
        """« Chasser ce Pokémon » : ouvre la nouvelle chasse avec ce Pokémon et cette méthode, prête à lancer."""
        self.show("hunt")
        self.pages["hunt"].prepare(sid, method)

    def to_compact(self):
        self.compact_on = True
        self.wanted_full = False
        self.full.pack_forget()
        self.compact.frame.pack(fill="both", expand=True)
        self._geom = None
        self.compact.refresh()
        # Windows dessine parfois le sprite avec un carré noir au tout premier affichage du compteur (canvas pas encore à sa taille) :
        # on refait l'affichage une fois le compteur posé (ce que faisait « Menu » puis « Compteur » à la main).
        self.top.after(350, self._repaint_compact)
        self.top.after(1200, self._repaint_compact)

    def _repaint_compact(self):
        try:
            if self.compact_on and self.compact.frame.winfo_exists():
                self.compact.frame.pack_forget()
                self.compact.frame.pack(fill="both", expand=True)
                self.compact.anim.redraw()
        except tk.TclError:
            pass

    def to_full(self):
        self.compact_on = False
        self.compact.frame.pack_forget()
        self.full.pack(fill="both", expand=True, padx=2, pady=2)
        self._geom = None
        self.b_counter.pack_forget()
        if self.st.running:
            self.b_counter.pack(side="right", padx=(10, 0), before=self.status)
        if self.tab is None:
            self.show("hunt")

    # ------------------------------------------------------------------ rafraîchissement
    def _tick(self):
        try:
            if not self.top.winfo_exists():
                return
            running = self.st.running
            hk = (self.st.hunt.get("target"), self.st.hunt.get("started"))
            if getattr(self, "_hunt_key", None) is None:
                self._hunt_key = hk
            elif hk != self._hunt_key:                   # une NOUVELLE chasse vient de démarrer (herbe rare auto, reprise...)
                self._hunt_key = hk
                if running:
                    self.wanted_full = False             # le petit compteur s'ouvre, même si le grand menu était resté ouvert
            if self.st.active and not self.compact_on and not self.wanted_full:
                self.to_compact()
            elif not self.st.active and self.compact_on:     # seulement quand la chasse est terminée (■), pas en pause ni après un shiny
                self.to_full()
            self._level_check()
            from ..ui.theme import CURRENT as _TH
            if getattr(self, "_theme0", None) is None:
                self._theme0 = _TH.get("theme")
            elif _TH.get("theme") != self._theme0:          # thème du HUD changé : le tracker se reconstruit à ses couleurs
                self._rebuild()
                return
            cel = getattr(self.st, "celebrate", None)
            if cel is not None:
                self.st.celebrate = None
                self.celebrate(cel)
            if self.visible:
                if self.st.ver != self._ver:
                    self._ver = self.st.ver
                    if self.compact_on:
                        self.compact.refresh()
                    else:
                        self.b_counter.pack_forget()
                        if running:
                            self.b_counter.pack(side="right", padx=(10, 0), before=self.status)
                        self._keep_scroll(self.pages['dex' if self.tab == 'shiny' else self.tab])
                elif self.compact_on:
                    self.compact.tick()                 # chrono et rythme bougent même sans nouvelle rencontre
                self._status()
        except tk.TclError:
            return
        except Exception as e:                              # une erreur d'affichage ne doit pas tuer le panneau
            self.status.configure(text=f"(erreur d'affichage : {e!r})", fg=T["red"])
        self.top.after(400, self._tick)

    def _keep_scroll(self, page):
        """Redessine la page SANS la faire remonter en haut : une nouvelle rencontre (chasse en cours) redessinait la page et
        ramenait la vue tout en haut. On note où en était chaque zone défilante (en pixels) et on y revient après."""
        def scrollers(w):
            for c in w.winfo_children():
                if isinstance(c, tk.Canvas) and getattr(c, "_wheel_target", False):
                    yield c
                yield from scrollers(c)
        saved = []
        for cv in scrollers(page.frame):
            try:
                y0 = cv.yview()[0]
                sr = cv.cget("scrollregion").split()
                saved.append(y0 * (float(sr[3]) if len(sr) == 4 else 0.0))
            except (tk.TclError, ValueError):
                saved.append(0.0)
        page.refresh()
        if not any(saved):
            return

        def back():
            try:
                cvs = list(scrollers(page.frame))
                for cv, px in zip(cvs, saved):
                    sr = cv.cget("scrollregion").split()
                    hgt = float(sr[3]) if len(sr) == 4 else 0.0
                    if px and hgt > 0:
                        cv.yview_moveto(px / hgt)
            except tk.TclError:
                pass
        try:
            self.top.update_idletasks()
        except tk.TclError:
            return
        back()
        self.top.after(30, back)                        # la hauteur du contenu peut encore bouger d'un cran

    def _status(self):
        from .. import tracker
        c = tracker.counter()
        txt = c.status if c else "Compteur arrêté"
        stt = self.st.s["st"]
        if stt.get("seen") and (self.st.s.get("settings") or {}).get("st_sync", False):
            txt += f"   ·   Synchro Shiny Tracker : {time.strftime('%H:%M', time.localtime(stt['seen']))}"
        self.status.configure(text=txt, fg=T["faint"])

    def _fx(self):
        """Récompenses du profil de chasseur : bordure du panneau (or, néon qui pulse, arc-en-ciel) et couleurs d'accent de TOUT le
        HUD (thème qui respire, arc-en-ciel qui défile). Revient aux couleurs du thème dès qu'on les retire."""
        try:
            if not self.top.winfo_exists():
                return
        except tk.TclError:
            return
        try:
            import math
            from . import profile as PR
            self._fx_t += 1
            t = self._fx_t
            lv = PR.cached_level(self.st)
            b = PR.equipped(self.st, "panel_border", lv)[3]
            if b == "rainbow":
                col = PR.rainbow(t / 40)
            elif b == "pulse":
                col = PR.lerp(T["acc1"], "#ffffff", 0.5 + 0.5 * math.sin(t / 5))
            else:
                col = b or T["line"]
            if not self.compact_on:
                self.top.configure(bg=col)
            ac = PR.equipped(self.st, "accent", lv)[3]
            from ..ui.theme import THEMES, CURRENT
            base = THEMES.get(CURRENT.get("theme") or "neon", THEMES["neon"])
            if ac:
                if ac == "rainbow":
                    T["acc1"], T["acc2"] = PR.rainbow(t / 60), PR.rainbow(t / 60 + 0.3)
                else:
                    k = 0.5 + 0.5 * math.sin(t / 9)
                    T["acc1"] = PR.lerp(base["acc1"], "#ffffff", 0.35 * k)
                    T["acc2"] = PR.lerp(base["acc2"], base["acc1"], 0.5 * k)
                self._accent_on = True
                if t % 3 == 0:
                    self._bump_hud()
            elif self._accent_on:                           # retiré : les vraies couleurs du thème reviennent
                T["acc1"], T["acc2"] = base["acc1"], base["acc2"]
                self._accent_on = False
                self._bump_hud()
        except Exception:
            pass
        self.top.after(150, self._fx)

    def _rebuild(self):
        root, st, compact, tab, vis = self.root, self.st, self.compact_on, self.tab, self.visible
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        w = TrackerWindow(root, st, full=not compact)
        _win["w"] = w
        if tab and not compact:
            w.show(tab)
        if not vis:
            w.hide()

    def _level_check(self):
        """Profil de chasseur : PAS d'annonce à chaque niveau pendant une chasse (les premiers niveaux tomberaient toutes les minutes).
        Pendant que la chasse tourne on accumule ; dès qu'elle s'arrête (pause, fin, shiny...) ou hors chasse : UN résumé
        « +X XP, niveau A -> B, N récompenses débloquées »."""
        if time.time() - getattr(self, "_lv_t", 0) < 3 and self.st.running == getattr(self, "_lv_run", None):
            return
        if getattr(self, "_lv_run", False) and not self.st.running:
            self._lv_was_run = True                             # la chasse vient de s'arrêter : résumé tout de suite
        self._lv_t, self._lv_run = time.time(), self.st.running
        try:
            from . import profile as PR
            p = PR.settings(self.st)
            stt = PR.stats(self.st)
            lv, xp = stt.get("real_level", stt["level"]), stt["xp"]   # le mode test ne déclenche pas de résumé
            if not p.get("seen_level"):
                p["seen_level"], p["seen_xp"] = lv, xp           # premier lancement : rien à annoncer
                self.st.touch(True)
                return
            if p.get("seen_xp") is None:
                p["seen_xp"] = PR.xp_for(p["seen_level"])
            if lv != getattr(self, "_lv_last", None):          # le niveau bouge encore : on attend qu'il se calme
                self._lv_last, self._lv_since = lv, time.time()
            if self.st.running or lv <= p["seen_level"]:
                return                                          # la chasse tourne : le résumé viendra à la fin de la run
            if time.time() - getattr(self, "_lv_since", 0) < 60 and not getattr(self, "_lv_was_run", False):
                return                                          # hors chasse (Breed, sauvegarde...) : résumé après 1 min sans nouveau niveau
            self._lv_was_run = False
            old, gained = p["seen_level"], xp - int(p["seen_xp"])
            p["seen_level"], p["seen_xp"] = lv, xp
            self.st.touch(True)
            from .celebrate import LevelUp
            LevelUp(self, old, lv, gained)
        except Exception:
            pass

    def celebrate(self, entry):
        """Écran « Shiny trouvé ! » DANS le compteur (sprite, confettis, musique) : il remplace le compteur le temps de l'annonce."""
        try:
            old = getattr(self, "_cel", None)
            if old is not None:
                old.close()
            if not self.compact_on:                         # l'écran shiny s'affiche DANS le compteur (plus de fenêtre au milieu)
                self.to_compact()
            self.show_panel()
            self._cel = self.compact.show_shiny(entry)
        except Exception as e:
            self.status.configure(text=f"(écran shiny : {e!r})", fg=T["red"])

    def close(self):
        self.hide()
