"""Onglet Herbes rares : tous les Pokémon des herbes rares d'un jour (◀ ▶ pour les autres jours), en grille.

Chaque carte : sprite, nom (★ doré si déjà dans le shiny dex), nombre de cases, lieux, les phases possibles de sa famille (avec leur
part) et deux boutons : Carte (la touffe sur la carte) et Chasser (prépare la chasse en herbes rares). Clic sur le sprite = la fiche.
Filtres : tous / pas encore en shiny.
"""
import datetime
import tkinter as tk

from . import data
from . import raregrass
from .ui_common import FONT, FONT_B, GOLD, Button, Scroll, T, fit, fmt_day

CELL_W = 250


class RarePage:
    def __init__(self, win):
        self.w, self.st = win, win.st
        self.day = raregrass.paris_today()
        self.only_missing = False
        self.frame = f = tk.Frame(win.body, bg=T["bg"])
        bar = tk.Frame(f, bg=T["bg"])
        bar.pack(fill="x", pady=(0, 8))
        Button(bar, "◀", small=True, command=lambda: self._day(-1)).pack(side="left")
        self.l_day = tk.Label(bar, text="", bg=T["bg"], fg=T["text"], font=(FONT_B, 12))
        self.l_day.pack(side="left", padx=8)
        Button(bar, "▶", small=True, command=lambda: self._day(1)).pack(side="left")
        self.b_today = Button(bar, "Aujourd'hui", small=True, command=lambda: self._day(None))
        self.b_all = Button(bar, "Tous", small=True, command=lambda: self._filter(False))
        self.b_miss = Button(bar, "Pas encore en shiny", small=True, command=lambda: self._filter(True))
        self.b_miss.pack(side="right")
        self.b_all.pack(side="right", padx=4)
        self.l_info = fit(tk.Label(bar, text="", bg=T["bg"], fg=T["dim"], font=(FONT, 9), anchor="w"), wrap=False)
        self.l_info.pack(side="left", fill="x", expand=True, padx=12)
        self.sc = Scroll(f, bg=T["bg"])
        self.sc.pack(fill="both", expand=True)
        self.grid = self.sc.inner
        self._cols = 0
        self._sig = None
        self.grid.bind("<Configure>", lambda e: self._reflow(e.width), add="+")   # add : garde la mise à jour du défilement

    def _day(self, delta):
        self.day = raregrass.paris_today() if delta is None else self.day + datetime.timedelta(days=delta)
        self.refresh(force=True)
        self.sc.cv.yview_moveto(0)

    def _filter(self, missing):
        self.only_missing = missing
        self.refresh(force=True)
        self.sc.cv.yview_moveto(0)

    def _reflow(self, width):
        cols = max(1, width // CELL_W)
        if cols != self._cols:
            self._cols = cols
            self._place()

    def _place(self):
        cols = max(1, self._cols or 3)
        for c in range(6):
            self.grid.columnconfigure(c, weight=1 if c < cols else 0, uniform="c" if c < cols else "")
        for i, cell in enumerate(getattr(self, "cells", [])):
            cell.grid(row=i // cols, column=i % cols, sticky="nsew", padx=4, pady=4)

    def refresh(self, force=False):
        dex = self.st.dex()
        today = raregrass.paris_today()
        sig = (self.day, self.only_missing, len(dex), self.st.hunt.get("target"))
        if sig == self._sig and (not force or getattr(self, "cells", None)):      # déjà construit pour ce jour : rien à refaire
            return
        self._sig = sig
        when = "aujourd'hui" if self.day == today else ("demain" if self.day == today + datetime.timedelta(1) else "")
        self.l_day.configure(text=fmt_day(self.day) + (f"  ({when})" if when else ""))
        if self.day == today:
            self.b_today.pack_forget()
        else:
            self.b_today.pack(side="left", padx=(8, 0), after=self.l_day.master.winfo_children()[2])
        self.b_all.set_active(not self.only_missing)
        self.b_miss.set_active(self.only_missing)
        species = raregrass.day(self.day)["species"]
        miss = [s for s in species if s[0] not in dex]
        tot = sum(n for _s, n, _p in species)
        self.l_info.configure(text=f"{len(species)} Pokémon sur {tot} cases · {len(miss)} pas encore en shiny · change à minuit (heure de Paris)")
        rows = miss if self.only_missing else species
        for c in getattr(self, "cells", []):
            c.destroy()
        self.cells = [self._cell(sid, n, places, sid in dex) for sid, n, places in rows]
        if not rows:
            self.cells = [tk.Label(self.grid, text="Rien à afficher.", bg=T["bg"], fg=T["dim"], font=(FONT, 10))]
        self._place()

    def _cell(self, sid, n, places, got):
        tgt = self.st.hunt.get("target")
        bg = T["row_hi"] if sid == tgt else T["panel"]
        edge = GOLD if got else (T["acc1"] if sid == tgt else T["line"])          # déjà en shiny : cadre doré comme dans le Pokédex
        c = tk.Frame(self.grid, bg=bg, highlightthickness=2 if got else 1, highlightbackground=edge)
        top = tk.Frame(c, bg=bg)
        top.pack(fill="x", padx=8, pady=(8, 0))
        img = self.w.img.get(sid, 56)
        a = tk.Label(top, image=img or "", text="" if img else "?", bg=bg, cursor="hand2")
        a.image = img
        a.pack(side="left")
        a.bind("<Button-1>", lambda e: self.w.goto_dex(sid))
        col = tk.Frame(top, bg=bg)
        col.pack(side="left", fill="x", expand=True, padx=(8, 0))
        fit(tk.Label(col, text=data.name(sid) + ("  ★" if got else ""), bg=bg, fg=GOLD if got else T["text"], font=(FONT_B, 11),
                     anchor="w"), wrap=False).pack(fill="x")
        tk.Label(col, text=f"{n} case{'s' if n > 1 else ''}", bg=bg, fg=T["dim"], font=(FONT, 9), anchor="w").pack(fill="x")
        where = ", ".join(f"{p} ({k})" for p, k, _i in places[:3]) + ("…" if len(places) > 3 else "")
        fit(tk.Label(c, text=where, bg=bg, fg=T["dim"], font=(FONT, 8), anchor="w"), pad=16).pack(fill="x", padx=8, pady=(4, 0))
        ph = [p for p in raregrass.phases(sid) if p["pct"] > 0]
        if len(ph) > 1:
            pr = tk.Frame(c, bg=bg)
            pr.pack(fill="x", padx=8, pady=(4, 0))
            for p in ph[:4]:
                cell = tk.Frame(pr, bg=T["row"])
                cell.pack(side="left", padx=(0, 3))
                im = self.w.img.get(p["sid"], 26)
                l1 = tk.Label(cell, image=im or "", text="" if im else "?", bg=T["row"])
                l1.image = im
                l1.pack(side="left")
                tk.Label(cell, text=("≈" if not p["sure"] else "") + f"{p['pct'] * 100:.0f} %", bg=T["row"], fg=T["dim"],
                         font=(FONT, 7)).pack(side="left", padx=(0, 4))
                for wdg in (cell, l1):
                    wdg.bind("<Button-1>", lambda e, s=p["sid"]: self.w.goto_dex(s))
        btns = tk.Frame(c, bg=bg)
        btns.pack(fill="x", padx=8, pady=8)
        Button(btns, "Chasser", small=True, accent=True, command=lambda: self.w.hunt(sid, "rare")).pack(side="right")
        Button(btns, "Carte", small=True, command=lambda: places and self.w.goto_map(rare_place=places[0][2], day=self.day,
                                                                                    sid=sid)).pack(side="right", padx=4)
        return c
