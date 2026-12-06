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
import time
import tkinter as tk

from .ui_common import FONT, FONT_B, Button, Images, T

_win = {"w": None}

try:
    from ..ui.draw import give_focus_back, keep_top, no_focus, take_focus
except Exception:                          # hors du bot (tests) : pas de gestion du focus Windows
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
    _win["w"] = TrackerWindow(root, st)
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


class TrackerWindow:
    W, H = 1280, 820

    def __init__(self, root, st):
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
        self.tabs = {}
        for key, lab in (("hunt", "Chasse"), ("map", "Carte"), ("dex", "Pokédex")):
            b = Button(head, lab, command=lambda k=key: self.show(k))
            b.pack(side="left", padx=3)
            self.tabs[key] = b
        Button(head, "✕", small=True, danger=True, command=self.hide).pack(side="right", padx=(10, 0))
        self.b_counter = Button(head, "▶ Compteur", accent=True, command=self.to_compact)
        self.status = tk.Label(head, text="", bg=T["bg"], fg=T["faint"], font=(FONT, 9))
        self.status.pack(side="right")
        self.draggable(head, grip, title, self.status)       # glisser l'en-tête = déplacer ; double-clic = retour sous la barre
        self.body = tk.Frame(self.full, bg=T["bg"])
        self.body.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self.pages = {"hunt": HuntPage(self), "map": MapPage(self), "dex": DexPage(self)}
        # --- petit compteur
        self.compact = Compact(self)
        self.draggable(*self.compact.grab)
        if st.running:
            self.to_compact()
        else:
            self.to_full()
        self.top.update_idletasks()
        self.hwnd = no_focus(self.top)                   # comme le HUD : jamais de focus volé au jeu
        self.show_panel()
        self.top.after(200, self._tick)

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
        self.visible = True
        self._geom = None
        if self._hud_shown:
            self.top.deiconify()
            if self.hwnd:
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
            w, h = self.compact.W, self.compact.H
        else:
            w = int(min(self.W, max(900, (gr - gl) - 16)))
        if off:                                          # position choisie en glissant : gardée PAR RAPPORT au HUD (il suit le HUD)
            x, y = hx + int(off[0]), hy + int(off[1])
            if not self.compact_on:
                h = int(min(self.H, max(420, min(gb, sh) - y - 8)))
        else:
            if self.compact_on:
                x = hx + hw - w
            else:
                x = hx
                h = int(min(self.H, max(520, max(gb - (hy + hh) - 12, hy - gt - 12))))
            below = (hy + hh + 4 + h <= max(gb, sh)) or (hy - h - 4 < 0)
            y = hy + hh + 4 if below else hy - h - 4
        x = int(max(0, min(x, sw - w)))
        y = int(max(0, min(y, sh - 60)))
        geom = f"{w}x{h}+{x}+{y}"
        if geom != self._geom:
            self._geom = geom
            self.top.geometry(geom)
        if not self.top.winfo_ismapped():
            self.top.deiconify()
        now = time.time()
        if self.hwnd and now - self._top_t > 0.5:            # reste au-dessus du jeu, comme le HUD
            self._top_t = now
            keep_top(self.hwnd)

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
        for k, p in self.pages.items():
            if k != key:
                p.frame.pack_forget()
            self.tabs[k].set_active(k == key)
        if key != self.tab:
            self.tab = key
            self.pages[key].frame.pack(fill="both", expand=True)
            self.pages[key].refresh(force=True)

    def goto_dex(self, sid):
        """Fiche Pokédex d'un Pokémon (depuis n'importe où : carte, herbes rares, historique...)."""
        self.show("dex")
        self.pages["dex"].open_entry(sid)

    def goto_map(self, area=None, rare_place=None):
        self.show("map")
        if area:
            self.pages["map"].select_area(area)
        elif rare_place is not None:
            self.pages["map"].select_rare(rare_place)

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

    def to_full(self):
        self.compact_on = False
        self.compact.frame.pack_forget()
        self.full.pack(fill="both", expand=True, padx=1, pady=1)
        self._geom = None
        self.b_counter.pack_forget()
        if self.st.running:
            self.b_counter.pack(side="right", padx=(10, 0))
        if self.tab is None:
            self.show("hunt")

    # ------------------------------------------------------------------ rafraîchissement
    def _tick(self):
        try:
            if not self.top.winfo_exists():
                return
            running = self.st.running
            if running and not self.compact_on and not self.wanted_full:
                self.to_compact()
            elif not running and self.compact_on:
                self.to_full()
            if self.visible:
                if self.st.ver != self._ver:
                    self._ver = self.st.ver
                    if self.compact_on:
                        self.compact.refresh()
                    else:
                        self.b_counter.pack_forget()
                        if running:
                            self.b_counter.pack(side="right", padx=(10, 0))
                        self.pages[self.tab].refresh()
                elif self.compact_on:
                    self.compact.tick()                 # chrono et rythme bougent même sans nouvelle rencontre
                self._status()
        except tk.TclError:
            return
        except Exception as e:                              # une erreur d'affichage ne doit pas tuer le panneau
            self.status.configure(text=f"(erreur d'affichage : {e!r})", fg=T["red"])
        self.top.after(400, self._tick)

    def _status(self):
        from .. import tracker
        c = tracker.counter()
        txt = c.status if c else "Compteur arrêté"
        stt = self.st.s["st"]
        if stt.get("seen"):
            txt += f"   ·   Synchro Shiny Tracker : {time.strftime('%H:%M', time.localtime(stt['seen']))}"
        self.status.configure(text=txt, fg=T["faint"])

    def close(self):
        self.hide()
