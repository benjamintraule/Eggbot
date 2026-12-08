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

    def get(self, sid, size=64, silhouette=False, shiny=True, solid=False):
        if ImageTk is None or not sid:
            return None
        key = (sid, size, silhouette, shiny, solid)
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
                if solid:                                  # sprite posé sur un canvas (compteur) : pas de carré noir sous Windows
                    from .anim import solid_alpha
                    sq = solid_alpha(sq)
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


def anim_on() -> bool:
    """Interrupteur « Animations » du HUD (Outils > Affichage) : coupé = tout s'affiche directement, sans effet."""
    try:
        from ..config import RUNTIME
        return bool(RUNTIME.get("anim", True))
    except Exception:
        return True


def _rgb(c):
    c = str(c).lstrip("#")
    if len(c) == 3:
        c = "".join(x * 2 for x in c)
    try:
        return tuple(int(c[k:k + 2], 16) for k in (0, 2, 4))
    except ValueError:
        return (40, 36, 70)


def mix(a, b, t: float) -> str:
    """Couleur entre a et b (t = 0 -> a, 1 -> b)."""
    ra, rb = _rgb(a), _rgb(b)
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(ra, rb))


_PILL = {}
_FONTS = {}


def _pill(w, h, fill, fill2=None, edge=None, radius=None, icon=None, icol=None):
    """Fond de bouton arrondi (anti-crénelé, dégradé gauche -> droite si fill2), en cache. Les coins sont transparents."""
    key = (w, h, fill, fill2, edge, radius, icon, icol)
    img = _PILL.get(key)
    if img is not None:
        return img
    if ImageTk is None or w < 2 or h < 2:
        return None
    from PIL import ImageDraw
    k = 3                                                  # dessiné 3x plus grand puis réduit : bords lisses
    W, H = w * k, h * k
    r = (radius if radius is not None else min(h // 2, 9)) * k
    a, b = _rgb(fill), _rgb(fill2 or fill)
    if fill2:
        grad = Image.new("RGBA", (W, 1))
        for x in range(W):
            t = x / max(1, W - 1)
            grad.putpixel((x, 0), tuple(round(p + (q - p) * t) for p, q in zip(a, b)) + (255,))
        body = grad.resize((W, H))
    else:
        body = Image.new("RGBA", (W, H), a + (255,))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=r, fill=255)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(body, (0, 0), mask)
    if edge:                                               # liseré fin (survol / bouton actif)
        ImageDraw.Draw(out).rounded_rectangle((0, 0, W - 1, H - 1), radius=r, outline=_rgb(edge) + (255,), width=k)
    if icon:                                               # icône dessinée (pause / lecture) : nette à toutes les tailles
        dr = ImageDraw.Draw(out)
        col = _rgb(icol or "#ffffff") + (255,)
        s_ = min(W, H) * 0.42
        cx, cy = W / 2, H / 2
        if icon == "pause":
            bw, gap = s_ * 0.30, s_ * 0.26
            for x in (cx - gap / 2 - bw, cx + gap / 2):
                dr.rounded_rectangle((x, cy - s_ / 2, x + bw, cy + s_ / 2), radius=bw / 2.2, fill=col)
        elif icon == "play":
            dr.polygon([(cx - s_ * 0.36, cy - s_ / 2), (cx - s_ * 0.36, cy + s_ / 2), (cx + s_ * 0.50, cy)], fill=col)
    out = out.resize((w, h), Image.LANCZOS)
    img = ImageTk.PhotoImage(out)
    if len(_PILL) > 900:                                   # les boutons gardent leur image : vider le cache ne les efface pas
        _PILL.clear()
    _PILL[key] = img
    return img


class Button(tk.Label):
    """Bouton aux couleurs du thème : coins arrondis, dégradé pour les boutons d'accent, couleur qui glisse au survol, petit
    « enfoncement » au clic. Même utilisation qu'avant (texte, command, set_active, configure(text=...))."""

    STEPS = 6                                              # images par transition (≈ 100 ms)

    def __init__(self, master, text, command=None, accent=False, danger=False, small=False, width=None, big=False, bg=None, icon=None):
        size = 9 if small else (12 if big else 10)
        self._fnt = (FONT_B, size)
        self._px, self._py = (9 if small else (18 if big else 13)), (3 if small else (9 if big else 6))
        self._wchars = width
        super().__init__(master, text=text, cursor="hand2", font=self._fnt, compound="center", bd=0, padx=0, pady=0,
                         highlightthickness=0)
        self.command, self.accent, self.danger, self.active, self.base = command, accent, danger, False, bg
        self.icon = icon                                   # "pause" / "play" : icône dessinée à la place du texte
        self._hover = self._down = False
        self._t = 0.0                                      # 0 = repos, 1 = survolé (animé entre les deux)
        self._job = None
        self._img = None
        self._alloc = None
        self.bind("<Button-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release, add="+")
        self.bind("<Enter>", lambda e: self._paint(True))
        self.bind("<Leave>", lambda e: self._paint(False))
        self.bind("<Configure>", self._resized, add="+")
        self._paint(False)

    # --- taille
    def _font(self):
        f = _FONTS.get(self._fnt)
        if f is None:
            import tkinter.font as tkfont
            f = _FONTS[self._fnt] = tkfont.Font(root=self._root(), font=self._fnt)
        return f

    def _natural(self):
        f = self._font()
        lines = str(self.cget("text")).split("\n") or [""]
        tw = max(f.measure(x) for x in lines)
        if self._wchars:
            tw = max(tw, f.measure("0") * int(self._wchars))
        return tw + 2 * self._px, f.metrics("linespace") * len(lines) + 2 * self._py

    def _resized(self, e):
        a = (e.width, e.height)
        if a != self._alloc and self._img is not None and (e.width, e.height) != (self._img.width(), self._img.height()):
            self._alloc = a
            self._render()

    # --- couleurs
    def _colors(self):
        """(fond au repos, fond survolé, 2e couleur du dégradé ou None, texte)."""
        if self.accent or self.active:
            return T["acc1"], mix(T["acc1"], "#ffffff", 0.18), T["acc2"], T["on_acc"]
        base = self.base or T["row"]
        fg = T["red"] if self.danger else T["text"]
        if getattr(self, "muted", False) and not self.danger:
            fg = T["faint"] if not self._hover else T["text"]
        return base, T["row_hi"], None, fg

    def _render(self):
        try:
            par = self.master.cget("bg")
        except tk.TclError:
            par = T["bg"]
        rest, hov, grad, fg = self._colors()
        t = self._t
        fill = mix(rest, hov, t)
        fill2 = mix(grad, mix(grad, "#ffffff", 0.18), t) if grad else None
        if self._down:
            fill = mix(fill, "#000000", 0.18)
            fill2 = mix(fill2, "#000000", 0.18) if fill2 else None
        edge = mix(T["line"], T["acc1"], t) if not grad else (mix(fill, "#ffffff", 0.25 * t) if t > 0.05 else None)
        nw, nh = self._natural()
        w, h = nw, nh
        if self._alloc:                                    # place donnée par pack / grid (fill="x"...) : le bouton la remplit
            w, h = max(nw, self._alloc[0]), max(nh, self._alloc[1])
        img = _pill(int(w), int(h), fill, fill2, edge, icon=self.icon, icol=fg if self.icon else None)
        if img is None:                                    # sans Pillow : l'ancien bouton plat
            tk.Label.configure(self, bg=fill, fg=fg, padx=self._px - 3, pady=self._py - 2)
            return
        self._img = img
        tk.Label.configure(self, image=img, bg=par, fg=fg, activebackground=par)

    def _paint(self, hover, animate=True):
        self._hover = bool(hover)
        target = 1.0 if hover else 0.0
        if self._job:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        if not (animate and anim_on()) or not self.winfo_ismapped():
            self._t = target
            self._render()
            return

        def step():
            self._job = None
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            d = target - self._t
            self._t = target if abs(d) < 1 / self.STEPS + 1e-6 else self._t + (1 / self.STEPS if d > 0 else -1 / self.STEPS)
            self._render()
            if self._t != target:
                self._job = self.after(16, step)
        step()

    def _press(self, _e=None):
        self._down = True
        self._render()
        if self.command:
            self.command()

    def _release(self, _e=None):
        try:
            if self.winfo_exists():
                self._down = False
                self._render()
        except tk.TclError:
            pass

    def set_active(self, on: bool):
        self.active = on
        self._paint(self._hover, animate=False)

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, str):
            return tk.Label.configure(self, cnf)
        if cnf:
            kw = {**cnf, **kw}
        bg = kw.pop("bg", None) or kw.pop("background", None)
        if bg:
            self.base = bg
        if "width" in kw:
            self._wchars = kw.pop("width")
        icon_changed = False
        if "icon" in kw:
            icon_changed = kw.get("icon") != self.icon
            self.icon = kw.pop("icon")
        if "font" in kw:
            self._fnt = kw["font"] if isinstance(kw["font"], tuple) else self._fnt
        redraw = bool(bg) or icon_changed or "text" in kw or "font" in kw or "fg" in kw or "foreground" in kw
        r = tk.Label.configure(self, **kw) if kw else None
        if redraw:
            self._alloc = None if "text" in kw else self._alloc       # nouveau texte : la taille repart de la taille naturelle
            self._render()
        return r

    config = configure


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
