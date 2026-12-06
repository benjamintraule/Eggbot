"""Briques communes de la fenêtre Tracker : couleurs du thème, boutons plats, cadre défilant, sprites, petits formats."""
import os
import time
import tkinter as tk

from . import data
from . import dexinfo

try:
    from PIL import Image, ImageTk
except Exception:                         # Pillow est une dépendance du bot ; sans lui, pas d'images mais tout le reste marche
    Image = ImageTk = None

try:
    from ..ui.theme import T
except Exception:                         # utilisé seul (tests de rendu)
    T = {"bg": "#0e0c1d", "panel": "#141129", "row": "#1b1734", "row_hi": "#251f45", "line": "#2f2856", "text": "#f2effe",
         "dim": "#a29cc6", "faint": "#625c88", "track": "#2a2550", "acc1": "#a78bfa", "acc2": "#f472b6", "timer": "#c4b5fd",
         "red": "#f87171", "green": "#4ade80", "amber": "#fbbf24", "blue": "#60a5fa", "on_acc": "#ffffff"}

GOLD = "#fbbf24"
FONT = "Segoe UI"
FONT_B = "Segoe UI Semibold"
METHOD_COLORS = {"grass": "#4ade80", "cave": "#c4a484", "surf": "#60a5fa", "old_rod": "#7dd3fc", "good_rod": "#38bdf8",
                 "super_rod": "#0ea5e9", "radar": "#f472b6"}


def fmt_n(n) -> str:
    return f"{int(n or 0):,}".replace(",", " ")


def fmt_t(secs) -> str:
    secs = int(secs or 0)
    h, m = divmod(secs // 60, 60)
    return f"{h} h {m:02d}" if h else f"{m} min"


def fmt_date(unix) -> str:
    return time.strftime("%d/%m/%Y", time.localtime(unix)) if unix else "?"


JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")


def fmt_day(d) -> str:
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


class Images:
    """Sprites en cache : (espèce, taille, silhouette, shiny) -> PhotoImage rattachée à la fenêtre."""

    def __init__(self, master=None):
        self.cache = {}
        self.master = master

    def _path(self, sid, shiny):
        s = data.species(sid)
        if not s:
            return None
        folder = "sprites" if shiny else "sprites_normal"
        for suffix in (".png", ".v2.png"):
            p = os.path.join(data.DATA_DIR, folder, data.slug_of(s["en"]) + suffix)
            if os.path.exists(p):
                return p
        return None if not shiny else self._path(sid, False)        # pas de shiny : le sprite normal plutôt que rien

    def get(self, sid, size=64, silhouette=False, shiny=True):
        if ImageTk is None or not sid:
            return None
        key = (sid, size, silhouette, shiny)
        if key in self.cache:
            return self.cache[key]
        img = None
        p = self._path(sid, shiny)
        if p:
            try:
                im = Image.open(p).convert("RGBA")
                k = min(size / im.width, size / im.height)
                if k < 1 or size >= 64 or k >= 1.4:       # petits sprites agrandis aussi (boîtes, bandeau...) : plus de « miniatures »
                    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))),
                                   Image.NEAREST if k >= 1 else Image.LANCZOS)
                if silhouette:
                    a = im.getchannel("A").point(lambda v: 150 if v > 40 else 0)
                    im = Image.new("RGBA", im.size, (40, 36, 70, 255))
                    im.putalpha(a)
                sq = Image.new("RGBA", (max(size, im.width), max(size, im.height)), (0, 0, 0, 0))
                sq.paste(im, ((sq.width - im.width) // 2, (sq.height - im.height) // 2))
                img = ImageTk.PhotoImage(sq, master=self.master)
            except Exception:
                img = None
        self.cache[key] = img
        return img

    def pil(self, sid, size=32, shiny=True):
        """Image PIL (pour la carte, posée sur le rendu)."""
        p = self._path(sid, shiny)
        if not p or Image is None:
            return None
        key = ("pil", sid, size, shiny)
        if key not in self.cache:
            im = Image.open(p).convert("RGBA")
            im.thumbnail((size, size), Image.LANCZOS)
            self.cache[key] = im
        return self.cache[key]


class Button(tk.Label):
    """Bouton plat aux couleurs du thème (survol, actif, désactivé)."""

    def __init__(self, master, text, command=None, accent=False, danger=False, small=False, width=None, big=False, bg=None):
        size = 9 if small else (12 if big else 10)
        super().__init__(master, text=text, cursor="hand2", padx=7 if small else (16 if big else 10), pady=2 if small else (8 if big else 5),
                         font=(FONT_B, size), width=width)
        self.command, self.accent, self.danger, self.active, self.base = command, accent, danger, False, bg
        self.bind("<Button-1>", lambda e: self.command and self.command())
        self.bind("<Enter>", lambda e: self._paint(True))
        self.bind("<Leave>", lambda e: self._paint(False))
        self._paint(False)

    def set_active(self, on: bool):
        self.active = on
        self._paint(False)

    def _paint(self, hover):
        if self.accent or self.active:
            bg, fg = (T["acc2"] if hover else T["acc1"]), T["on_acc"]
        elif self.danger:
            bg, fg = (T["row_hi"] if hover else (self.base or T["row"])), T["red"]
        else:
            bg, fg = (T["row_hi"] if hover else (self.base or T["row"])), T["text"]
        self.configure(bg=bg, fg=fg)


class Link(tk.Label):
    """Texte cliquable (nom de Pokémon -> sa fiche)."""

    def __init__(self, master, text, command, fg=None, font=None, bg=None):
        super().__init__(master, text=text, cursor="hand2", fg=fg or T["text"], bg=bg or master.cget("bg"), font=font or (FONT_B, 10))
        self.fg = fg or T["text"]
        self.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self.configure(fg=T["acc1"]))
        self.bind("<Leave>", lambda e: self.configure(fg=self.fg))


def type_badge(master, t, small=False):
    return tk.Label(master, text=dexinfo.type_fr(t).upper(), bg=dexinfo.TYPE_COLOR.get(t, "#777"), fg="#ffffff",
                    font=(FONT_B, 7 if small else 8), padx=6, pady=1)


def section(master, text, bg=None):
    return tk.Label(master, text=text, bg=bg or master.cget("bg"), fg=T["faint"], font=(FONT_B, 8), anchor="w")


def fit(label, pad=4, wrap=True):
    """Le texte ne réclame plus de largeur : il se replie (ou se coupe) à la place, les boutons voisins gardent toujours la leur."""
    label.configure(width=1)
    if wrap:
        label.configure(justify="left")
        label.bind("<Configure>", lambda e: label.configure(wraplength=max(40, e.width - pad)), add="+")
    return label


def card(master, **kw):
    return tk.Frame(master, bg=T["panel"], highlightbackground=T["line"], highlightthickness=1, **kw)


_wheel = {"on": False}


def _on_wheel(e):
    """Molette n'importe où dans le tracker : fait défiler la zone défilante qui est sous la souris (sans avoir à ressortir et
    revenir dessus). Remonte de la case survolée jusqu'à un canvas marqué _wheel_target."""
    w = e.widget
    try:
        while w is not None and not isinstance(w, str):
            if getattr(w, "_wheel_target", False):
                first, last = w.yview()
                if first <= 0.0 and last >= 1.0:          # tout est visible : rien à faire défiler
                    return None
                w.yview_scroll(-1 if e.delta > 0 else 1, "units")
                return "break"
            if getattr(w, "_wheel_own", False):          # la carte : la molette y zoome
                return None
            w = w.master
    except Exception:
        return None
    return None


def install_wheel(widget):
    if not _wheel["on"]:
        _wheel["on"] = True
        widget.bind_all("<MouseWheel>", _on_wheel, add="+")


class Scroll(tk.Frame):
    """Cadre défilant (molette) : self.inner reçoit les lignes."""

    def __init__(self, master, bg=None, **kw):
        bg = bg or T["panel"]
        super().__init__(master, bg=bg, **kw)
        self.cv = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, yscrollincrement=24)
        self.cv._wheel_target = True
        self.inner = tk.Frame(self.cv, bg=bg)
        self.win = self.cv.create_window(0, 0, anchor="nw", window=self.inner)
        self.cv.pack(fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self.cv.configure(scrollregion=(0, 0, e.width, e.height)))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self.win, width=e.width))
        install_wheel(self)

    def clear(self):
        for c in self.inner.winfo_children():
            c.destroy()
        self.cv.yview_moveto(0)


def stat_bar(master, label, value, vmax=180, bg=None, width=320):
    bg = bg or master.cget("bg")
    row = tk.Frame(master, bg=bg)
    tk.Label(row, text=label, bg=bg, fg=T["dim"], font=(FONT, 9), width=10, anchor="w").pack(side="left")
    tk.Label(row, text=str(value), bg=bg, fg=T["text"], font=(FONT_B, 10), width=4, anchor="e").pack(side="left", padx=(0, 8))
    cv = tk.Canvas(row, height=10, width=width, bg=bg, highlightthickness=0)
    cv.pack(side="left", fill="x", expand=True)
    col = "#f34444" if value < 50 else ("#ff7f0f" if value < 80 else ("#ffdd57" if value < 100 else ("#a0e515" if value < 120 else "#23cd5e")))

    def draw(_e=None):
        cv.delete("all")
        w = max(20, cv.winfo_width())
        cv.create_rectangle(0, 1, w, 9, fill=T["track"], outline="")
        cv.create_rectangle(0, 1, w * min(1, value / vmax), 9, fill=col, outline="")
    cv.bind("<Configure>", draw)
    draw()
    return row
