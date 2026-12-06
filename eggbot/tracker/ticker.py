"""Bandeau qui défile : les Pokémon des herbes rares d'un jour (sprite, nom, nombre de cases, ★ si déjà dans le shiny dex).

Il défile tout seul de droite à gauche et s'arrête quand la souris passe dessus. Clic sur un Pokémon = le préparer comme cible
(méthode herbes rares) ; clic droit = sa fiche Pokédex. À gauche : la date (◀ ▶) et le nombre de Pokémon du jour.
"""
import tkinter as tk

from . import data
from .ui_common import FONT, FONT_B, GOLD, Button, T, fmt_day

H = 62


class Ticker(tk.Frame):
    def __init__(self, master, win, on_pick, on_day):
        super().__init__(master, bg=T["panel"], highlightthickness=1, highlightbackground=T["line"])
        self.w, self.on_pick = win, on_pick
        left = tk.Frame(self, bg=T["panel"])
        left.pack(side="left", fill="y", padx=(8, 4))
        t = tk.Label(left, text="✿ HERBES RARES ›", bg=T["panel"], fg="#4ade80", font=(FONT_B, 8), cursor="hand2")
        t.pack(anchor="w", pady=(6, 0))
        t.bind("<Button-1>", lambda e: win.show("rare"))                 # l'onglet avec toute la liste
        nav = tk.Frame(left, bg=T["panel"])
        nav.pack(anchor="w")
        Button(nav, "◀", small=True, command=lambda: on_day(-1), bg=T["panel"]).pack(side="left")
        self.day_lbl = tk.Label(nav, text="", bg=T["panel"], fg=T["text"], font=(FONT_B, 9), width=13)
        self.day_lbl.pack(side="left")
        Button(nav, "▶", small=True, command=lambda: on_day(1), bg=T["panel"]).pack(side="left")
        self.sub = tk.Label(left, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 7))
        self.sub.pack(anchor="w")
        self.cv = tk.Canvas(self, height=H, bg=T["panel"], highlightthickness=0, cursor="hand2")
        self.cv.pack(side="left", fill="x", expand=True)
        self.items, self.x, self.width, self.paused, self._job = [], 0.0, 1, False, None
        self.cv.bind("<Enter>", lambda e: setattr(self, "paused", True))
        self.cv.bind("<Leave>", lambda e: setattr(self, "paused", False))
        self._imgs = []

    def set(self, date, species, today, dex, target):
        """species : [(espèce, nb de cases, lieux)] du jour."""
        self.day_lbl.configure(text=("aujourd'hui" if date == today else fmt_day(date)[:13]))
        tot = sum(n for _s, n, _p in species)
        self.sub.configure(text=f"{len(species)} Pokémon · {tot} cases")
        cv = self.cv
        cv.delete("all")
        self._imgs = []
        x = 0
        self.groups = []
        for rep in range(2):                                 # deux fois la liste : le défilement boucle sans trou
            for sid, n, places in species:
                tag = f"p{rep}_{sid}"
                img = self.w.img.get(sid, 44)
                self._imgs.append(img)
                on = sid == target
                if on:
                    cv.create_rectangle(x + 2, 4, x + 2, H - 4, outline=T["acc1"], width=1, tags=(tag, "it", "box", f"r{rep}"))
                if img:
                    cv.create_image(x + 26, H / 2, image=img, tags=(tag, "it", f"r{rep}"))
                name = data.name(sid) + (" ★" if sid in dex else "")
                t = cv.create_text(x + 52, H / 2 - 9, text=name, anchor="w", fill=GOLD if sid in dex else T["text"], font=(FONT_B, 9),
                                   tags=(tag, "it", f"r{rep}"))
                where = places[0][0] if places else ""
                t2 = cv.create_text(x + 52, H / 2 + 8, text=f"{n} case{'s' if n > 1 else ''} · {where}", anchor="w", fill=T["dim"],
                                    font=(FONT, 7), tags=(tag, "it", f"r{rep}"))
                bb = cv.bbox(t), cv.bbox(t2)
                w = max(b[2] for b in bb) - x + 18
                if on:
                    for it in cv.find_withtag(tag):
                        if "box" in cv.gettags(it):
                            cv.coords(it, x + 2, 4, x + w - 8, H - 4)
                cv.tag_bind(tag, "<Button-1>", lambda e, s=sid: self.on_pick(s))
                cv.tag_bind(tag, "<Button-3>", lambda e, s=sid: self.w.goto_dex(s))
                x += w
            if rep == 0:
                self.width = max(1, x)
        self.x = 0.0
        if not species:
            cv.create_text(12, H / 2, text="Pas d'herbes rares ce jour-là.", anchor="w", fill=T["dim"], font=(FONT, 9))
        if self._job is None:
            self._step()

    def _step(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        if not self.paused and self.winfo_ismapped() and self.width > 1:
            view = self.cv.winfo_width()
            if self.width > view - 20:                       # trop long pour la largeur : ça défile en boucle
                self.cv.itemconfigure("r1", state="normal")
                self.cv.move("it", -1, 0)
                self.x += 1
                if self.x >= self.width:
                    self.cv.move("it", self.width, 0)
                    self.x -= self.width
            else:                                            # tout tient : immobile, sans la copie
                self.cv.itemconfigure("r1", state="hidden")
                if self.x:
                    self.cv.move("it", self.x, 0)
                    self.x = 0.0
        self._job = self.after(30, self._step)
