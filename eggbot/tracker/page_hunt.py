"""Onglet Chasse : préparer une nouvelle chasse (cible + réglages comme Shiny Tracker, les chances suivent), herbes rares de n'importe
quel jour (◀ ▶), chasses en pause et historique des shiny. « Lancer la chasse » réduit la fenêtre au petit compteur."""
import datetime
import math
import time
import tkinter as tk

from . import data
from . import progress as P
from . import raregrass
from .ui_common import (FONT, FONT_B, GOLD, Button, Link, Scroll, T, card, fit, fmt_date, fmt_day, fmt_n, fmt_t, section, type_badge)


class HuntPage:
    def __init__(self, win):
        self.w, self.st = win, win.st
        self.frame = f = tk.Frame(win.body, bg=T["bg"])
        self.draft = dict(self.st.setup())
        self.day = raregrass.paris_today()
        # ---- bandeau qui défile : herbes rares du jour (◀ ▶ pour un autre jour)
        from .ticker import Ticker
        self.band = Ticker(f, win, on_pick=lambda sid: self.prepare(sid, "rare"), on_day=self._day)
        self.band.pack(fill="x", pady=(0, 10))
        self.hist_open = False
        # ---- colonne de gauche : nouvelle chasse
        left = Scroll(f, bg=T["bg"])
        left.pack(fill="both", expand=True)
        self.left = left.inner
        self._build_left()

    # ================================================================== colonne de gauche
    def _build_left(self):
        L = self.left
        self.cur = card(L)                                   # chasse en cours / en pause (si elle existe)

        def head(c, text, right=None):
            r = tk.Frame(c, bg=T["panel"])
            r.pack(fill="x", padx=16, pady=(12, 6))
            tk.Label(r, text=text, bg=T["panel"], fg=T["dim"], font=(FONT_B, 9)).pack(side="left")
            if right:
                right(r)
            return r
        # ---- 1. cible
        c = card(L)
        c.pack(fill="x", pady=(0, 10))
        head(c, "1 · QUEL POKÉMON ?")
        top = tk.Frame(c, bg=T["panel"])
        top.pack(fill="x", padx=16)
        self.spr_n = tk.Label(top, bg=T["panel"])
        self.spr_n.pack(side="left")
        tk.Label(top, text="›", bg=T["panel"], fg=T["faint"], font=(FONT, 16)).pack(side="left", padx=2)
        self.spr_s = tk.Label(top, bg=T["panel"], cursor="hand2")
        self.spr_s.pack(side="left")
        self.spr_s.bind("<Button-1>", lambda e: self.draft.get("target") and self.w.goto_dex(self.draft["target"]))
        info = tk.Frame(top, bg=T["panel"])
        info.pack(side="left", fill="x", expand=True, padx=14)
        self.t_name = fit(tk.Label(info, text="", bg=T["panel"], fg=T["text"], font=(FONT_B, 18), anchor="w", cursor="hand2"), wrap=False)
        self.t_name.pack(fill="x")
        self.t_name.bind("<Button-1>", lambda e: self.draft.get("target") and self.w.goto_dex(self.draft["target"]))
        self.t_types = tk.Frame(info, bg=T["panel"])
        self.t_types.pack(fill="x", pady=(2, 4))
        self.t_where = fit(tk.Label(info, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w"))
        self.t_where.pack(fill="x")
        self.rare_banner = tk.Frame(c, bg=T["panel"])
        self.rare_banner.pack(fill="x", padx=16, pady=(6, 0))
        srow = tk.Frame(c, bg=T["panel"])
        srow.pack(fill="x", padx=16, pady=(10, 0))
        self.q = tk.StringVar(master=self.w.top)
        e = tk.Entry(srow, textvariable=self.q, bg=T["row"], fg=T["text"], insertbackground=T["text"], relief="flat", font=(FONT, 11),
                     highlightthickness=1, highlightbackground=T["line"], highlightcolor=T["acc1"])
        e.pack(fill="x", ipady=5)
        self.w.typing(e)
        self.q.trace_add("write", lambda *_: self._suggest())
        self.sugg = tk.Frame(c, bg=T["panel"])
        self.sugg.pack(fill="x", padx=16, pady=(4, 0))
        fit(tk.Label(c, text="Tape un nom (français ou anglais) pour changer de cible.", bg=T["panel"], fg=T["faint"],
                     font=(FONT, 8), anchor="w")).pack(fill="x", padx=16, pady=(2, 12))
        # ---- 2. méthode : une puce par méthode avec ses chances, réglages repliés
        c2 = card(L)
        c2.pack(fill="x", pady=(0, 10))
        head(c2, "2 · COMMENT ?")
        grid = tk.Frame(c2, bg=T["panel"])
        grid.pack(fill="x", padx=16)
        self.mcards = {}
        for i, key in enumerate(P.METHOD_ORDER):
            name, sub, fam, base = P.METHODS[key]
            fr = tk.Frame(grid, bg=T["row"], cursor="hand2", highlightthickness=1, highlightbackground=T["row"])
            fr.grid(row=i // 4, column=i % 4, sticky="nsew", padx=2, pady=2)
            grid.columnconfigure(i % 4, weight=1, uniform="m")
            a = fit(tk.Label(fr, text=name, bg=T["row"], fg=T["text"], font=(FONT_B, 10), anchor="w"), wrap=False)
            a.pack(side="left", fill="x", expand=True, padx=(8, 4), pady=7)
            b = tk.Label(fr, text=sub, bg=T["row"])                 # (sous-titre gardé pour la bulle, pas affiché)
            o = tk.Label(fr, text="", bg=T["track"], fg=T["text"], font=(FONT_B, 8), padx=5)
            o.pack(side="right", padx=(0, 6))
            for w in (fr, a, o):
                w.bind("<Button-1>", lambda e, k=key: self._set(method=k))
            self.mcards[key] = (fr, a, b, o)
        self._mcols = 4
        grid.bind("<Configure>", lambda e, g=grid: self._reflow(g, e.width))
        self.m_note = tk.Label(c2, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w", justify="left")
        fit(self.m_note)
        self.m_note.pack(fill="x", padx=16, pady=(6, 2))
        srow = tk.Frame(c2, bg=T["panel"])
        srow.pack(fill="x", padx=16, pady=(4, 10))
        self.b_opts = Button(srow, "Réglages ▾", small=True, command=self._toggle_opts)
        self.b_opts.pack(side="right")
        self.summ = fit(tk.Label(srow, text="", bg=T["panel"], fg=T["text"], font=(FONT, 9), anchor="w"), wrap=False)
        self.summ.pack(side="left", fill="x", expand=True)
        self.opts_open = False
        self.opts = tk.Frame(c2, bg=T["panel"])
        self.row_battles = self._opt_row("Combats", "Doubles : 2 Pokémon par combat, le compteur avance de 2 en 2.")
        self.b_bat = {}
        for k in ("double", "single", "unsure"):
            b = Button(self.row_battles, P.BATTLES[k], small=True, command=lambda k=k: self._set(battles=k))
            b.pack(side="right", padx=2)
            self.b_bat[k] = b
        r = self._opt_row("Charmes Chroma dans le Sac", "Sauvage : +1 tirage par charme. Œufs : un seul compte (+2).")
        Button(r, "+", small=True, command=lambda: self._set(charms=min(8, int(self.draft.get("charms") or 0) + 1))).pack(side="right")
        self.l_charms = tk.Label(r, text="0", bg=T["panel"], fg=T["text"], font=(FONT_B, 11), width=3)
        self.l_charms.pack(side="right")
        Button(r, "−", small=True, command=lambda: self._set(charms=max(0, int(self.draft.get("charms") or 0) - 1))).pack(side="right")
        r = self._opt_row("Shiny Lure allumé", "Sauvage : +3 tirages, œufs : +2, tant qu'il brûle.")
        self.b_lure = Button(r, "", small=True, command=lambda: self._set(lure=not self.draft.get("lure")))
        self.b_lure.pack(side="right")
        self.row_tonly = self._opt_row("Chances seulement sur la cible", "Seules les rencontres de ta cible comptent pour les chances.")
        self.b_tonly = Button(self.row_tonly, "", small=True, command=lambda: self._set(target_only=not self.draft.get("target_only")))
        self.b_tonly.pack(side="right")
        # ---- chances + lancer
        c3 = card(L)
        c3.pack(fill="x", pady=(0, 10))
        r3 = tk.Frame(c3, bg=T["panel"])
        r3.pack(fill="x", padx=16, pady=12)
        b_go = Button(r3, "▶  Lancer la chasse", accent=True, big=True, command=self._launch)
        oc = tk.Frame(r3, bg=T["panel"])
        self._go_mode = None

        def place_go(width):                               # bouton à droite si la place le permet, sinon dessous (jamais coupé)
            mode = "side" if width >= 460 else "below"
            if mode == self._go_mode:
                return
            self._go_mode = mode
            b_go.pack_forget()
            oc.pack_forget()
            if mode == "side":
                b_go.pack(side="right")
                oc.pack(side="left", fill="x", expand=True)
            else:
                oc.pack(fill="x")
                b_go.pack(anchor="w", pady=(8, 0))
        r3.bind("<Configure>", lambda e: place_go(e.width), add="+")
        place_go(800)
        self.odds_big = tk.Label(oc, text="", bg=T["panel"], fg=T["text"], font=(FONT_B, 20), anchor="w")
        self.odds_big.pack(fill="x")
        self.odds_sub = fit(tk.Label(oc, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w"), wrap=False)
        self.odds_sub.pack(fill="x")
        self.marks = fit(tk.Label(oc, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w"))
        self.marks.pack(fill="x")
        # ---- derniers shinys
        c4 = card(L)
        c4.pack(fill="x", pady=(0, 10))
        head(c4, "DERNIERS SHINYS", lambda r: self._hist_link(r))
        self.recent = tk.Frame(c4, bg=T["panel"])
        self.recent.pack(fill="x", padx=12, pady=(0, 10))
        # ---- chasses en pause (seulement s'il y en a)
        self.pcard = card(L)
        head(self.pcard, "CHASSES EN PAUSE")
        self.pbox = tk.Frame(self.pcard, bg=T["panel"])
        self.pbox.pack(fill="x", padx=10, pady=(0, 10))
        self._recent_cols = 3
        self.recent.bind("<Configure>", lambda e: (3 if e.width >= 480 else 2) != self._recent_cols and self._recent(), add="+")

    def _hist_link(self, r):
        self.hist_lnk = Link(r, "Tout l'historique ›", self._toggle_hist, fg=T["acc1"], font=(FONT_B, 9), bg=T["panel"])
        self.hist_lnk.pack(side="right")

    def _toggle_hist(self):
        self.hist_open = not self.hist_open
        self.hist_lnk.configure(text="Réduire ‹" if self.hist_open else "Tout l'historique ›")
        self._recent()

    def _toggle_opts(self):
        self.opts_open = not self.opts_open
        if self.opts_open:
            self.opts.pack(fill="x", padx=16, pady=(0, 10))
        else:
            self.opts.pack_forget()
        self.b_opts.configure(text="Réglages ▴" if self.opts_open else "Réglages ▾")

    def _recent(self):
        for c in self.recent.winfo_children():
            c.destroy()
        rows = self.st.history()[:(60 if self.hist_open else 6)]
        if not rows:
            tk.Label(self.recent, text="Pas encore de shiny trouvé avec le tracker.", bg=T["panel"], fg=T["faint"], font=(FONT, 9)).pack(
                anchor="w", padx=4)
            return
        cols = 3 if self.recent.winfo_width() >= 480 or self.recent.winfo_width() <= 1 else 2
        self._recent_cols = cols
        for i, r in enumerate(rows):
            cell = tk.Frame(self.recent, bg=T["row"], cursor="hand2")
            cell.grid(row=i // cols, column=i % cols, sticky="nsew", padx=3, pady=3)
            self.recent.columnconfigure(i % cols, weight=1, uniform="r")
            sid = r.get("target")
            img = self.w.img.get(sid, 40)
            a = tk.Label(cell, image=img or "", text="" if img else "?", bg=T["row"], width=44)
            a.image = img
            a.pack(side="left", padx=(4, 2), pady=4)
            col = tk.Frame(cell, bg=T["row"])
            col.pack(side="left", fill="x", expand=True)
            nm = data.name(sid) + ("  (raté)" if r.get("lost") else ("  (phase)" if r.get("phase") else ""))
            fg = T["red"] if r.get("lost") else (GOLD if not r.get("phase") else T["text"])
            fit(tk.Label(col, text=nm, bg=T["row"], fg=fg, font=(FONT_B, 9), anchor="w"),
                wrap=False).pack(fill="x")
            sub = (f"{fmt_n(r.get('count'))} rencontres" if r.get("count") else (r.get("method") or "")) + f" · {fmt_date(r.get('when'))}"
            fit(tk.Label(col, text=sub, bg=T["row"], fg=T["dim"], font=(FONT, 8), anchor="w"), wrap=False).pack(fill="x")
            for w in (cell, a, col):
                w.bind("<Button-1>", lambda e, s=sid: s and self.w.goto_dex(s))

    def _reflow(self, grid, width):
        """Cartes des méthodes : 4 par ligne si la place le permet, sinon 3 ou 2 (rien n'est coupé sur un petit écran)."""
        cols = max(2, min(4, width // 150))
        if cols == self._mcols:
            return
        self._mcols = cols
        for c in range(4):
            grid.columnconfigure(c, weight=1 if c < cols else 0, uniform="m" if c < cols else "")
        for i, key in enumerate(P.METHOD_ORDER):
            self.mcards[key][0].grid_configure(row=i // cols, column=i % cols)

    def _opt_row(self, title, help_):
        r = tk.Frame(self.opts, bg=T["panel"])
        r.pack(fill="x", pady=3)
        col = tk.Frame(r, bg=T["panel"])
        col.pack(side="left", fill="x", expand=True)
        fit(tk.Label(col, text=title, bg=T["panel"], fg=T["text"], font=(FONT_B, 10), anchor="w")).pack(fill="x")
        fit(tk.Label(col, text=help_, bg=T["panel"], fg=T["faint"], font=(FONT, 8), anchor="w")).pack(fill="x")
        return r

    # ------------------------------------------------------------------ réglages
    def prepare(self, sid, method=None):
        """Pré-remplit la nouvelle chasse (depuis la carte, le Pokédex, les herbes rares)."""
        self.draft["target"] = sid
        if method:
            self.draft["method"] = method
        self.refresh(force=True)

    def _set(self, **kw):
        self.draft.update(kw)
        self.refresh(force=True)

    def _launch(self):
        d = self.draft
        self.st.start_hunt(d.get("target"), d.get("method") or "rare", battles=d.get("battles") or "single",
                           charms=int(d.get("charms") or 0), lure=bool(d.get("lure")), target_only=bool(d.get("target_only", True)))
        self.w.wanted_full = False
        self.w.to_compact()

    def _suggest(self):
        for c in self.sugg.winfo_children():
            c.destroy()
        q = self.q.get().strip()
        if not q:
            return
        for sp in data.find(q)[:6]:
            cell = tk.Frame(self.sugg, bg=T["row"], cursor="hand2")
            cell.pack(side="left", padx=(0, 4))
            img = self.w.img.get(sp["id"], 40, shiny=False)
            a = tk.Label(cell, image=img or "", bg=T["row"])
            a.image = img
            a.pack()
            b = tk.Label(cell, text=sp["name"], bg=T["row"], fg=T["text"], font=(FONT, 8))
            b.pack(padx=4, pady=(0, 3))
            for w in (cell, a, b):
                w.bind("<Button-1>", lambda e, sid=sp["id"]: (self.q.set(""), self._set(target=sid)))

    # ================================================================== rafraîchissement
    def refresh(self, force=False):
        h = self.st.hunt
        sig = (len(self.st.s["paused"]), len(self.st.history()), len(self.st.dex()), h.get("status"), h.get("target"), h.get("method"))
        if not force and sig == getattr(self, "_sig", None):
            self._current()                          # une rencontre de plus : seulement la carte « chasse en cours »
            return
        self._sig = sig
        d = self.draft
        sid = d.get("target")
        for lab, shiny in ((self.spr_n, False), (self.spr_s, True)):
            img = self.w.img.get(sid, 84 if shiny else 60, shiny=shiny)
            lab.configure(image=img or "", text="" if img else "?", fg=T["faint"], font=(FONT, 22))
            lab.image = img
        sp = data.species(sid)
        self.t_name.configure(text=(f"{sp['name']}  #{sp['dex']}" if sp else "Toutes les rencontres (sans cible)"))
        for c in self.t_types.winfo_children():
            c.destroy()
        if sp:
            for t in sp["types"]:
                type_badge(self.t_types, t).pack(side="left", padx=(0, 4))
        spots = data.where(sid) if sid else []
        lines = []
        for area, m in spots[:3]:
            p = data.load()["places"].get(area) or {}
            best = max((max(w["c"]) for w in data.wild(area, m) if w["s"] == sid), default=0)
            lines.append(f"{p.get('name', area)}  ·  {data.METHODS.get(m, (m,))[0]}  ·  {best} %")
        if len(spots) > 3:
            lines.append(f"... et {len(spots) - 3} autres lieux (fiche Pokédex)")
        self.t_where.configure(text="\n".join(lines) if lines else ("Pas à l'état sauvage." if sid else ""))
        self._banner(sid)
        # méthodes
        h = {**d, "method": d.get("method") or "rare"}
        for key, (fr, a, b, o) in self.mcards.items():
            on = key == h["method"]
            bg = T["row_hi"] if on else T["row"]
            fr.configure(bg=bg, highlightbackground=T["acc1"] if on else T["row"])
            for w in (a, b):
                w.configure(bg=bg)
            a.configure(fg=T["acc1"] if on else T["text"])
            hh = {**h, "method": key}
            o.configure(text=("→ 1/200" if key == "radar" else f"1/{fmt_n(round(P.odds(hh)))}"),
                        bg=T["acc1"] if on else T["track"], fg=T["on_acc"] if on else T["text"])
        egg = P.is_egg(h)
        notes = {"rare": "Doux Parfum sur herbe rare : double chance (confirmé par le journal du jeu).",
                 "sweet": "Doux Parfum sur herbe normale : taux de base de Platinum Together.",
                 "full": "Rencontres en marchant : taux de base de Platinum Together.",
                 "sr": "Starters, légendaires, cadeaux : taux de base par reset.",
                 "radar": "1/4 096 jusqu'à une chaîne de 20, environ 1/200 dès 40 (chance lue dans le journal à chaque combat).",
                 "masuda": "Parent d'une autre langue : 1/1 365, 1/1 024 avec le Charme. Les œufs éclos par le bot comptent seuls.",
                 "eggs": "Sans Masuda : 1/8 192. Les œufs éclos par le bot comptent seuls."}
        self.m_note.configure(text=notes[h["method"]])
        for k, b in self.b_bat.items():
            b.set_active(k == (d.get("battles") or "single"))
        if egg:
            self.row_battles.pack_forget()
            self.row_tonly.pack_forget()
        else:
            self.row_battles.pack(fill="x", pady=3, before=self.opts.winfo_children()[1])
            self.row_tonly.pack(fill="x", pady=3)
        self.l_charms.configure(text=str(int(d.get("charms") or 0)))
        self.b_lure.configure(text="Allumé" if d.get("lure") else "Éteint")
        self.b_lure.set_active(bool(d.get("lure")))
        self.b_tonly.configure(text="Oui" if d.get("target_only", True) else "Non")
        self.b_tonly.set_active(bool(d.get("target_only", True)))
        bits = [] if egg else [f"Combats : {P.BATTLES[d.get('battles') or 'single']}"]
        bits += [f"Charmes : {int(d.get('charms') or 0)}", "Lure : allumé" if d.get("lure") else "Lure : éteint"]
        self.summ.configure(text="   ·   ".join(bits))
        o = P.odds(h)
        self.odds_big.configure(text=f"1 sur {fmt_n(round(o))}")
        sub = "par œuf" if egg else "par Pokémon"
        if h.get("battles") == "double" and not egg:
            sub += f"  ·  1 sur {fmt_n(round(P.per_battle(h)))} par combat double"
        self.odds_sub.configure(text=sub)
        unit = "œufs" if egg else ("rencontres de la cible" if (sid and d.get("target_only", True)) else "rencontres")
        rows = []
        for pct in (50, 90):
            n = math.ceil(math.log(1 - pct / 100) / math.log(1 - 1 / o))
            rows.append(f"{pct} % en {fmt_n(n)}")
        self.marks.configure(text="  ·  ".join(rows) + f" {unit}")
        self._recent()
        self._current()
        self._band()
        self._paused_card()

    def _banner(self, sid):
        for c in self.rare_banner.winfo_children():
            c.destroy()
        if not sid:
            return
        places = raregrass.where_today(sid, self.day)
        if not places:
            return
        fr = tk.Frame(self.rare_banner, bg="#163a2a")
        fr.pack(fill="x")
        names = ", ".join(p for p, _n, _i in places[:3])
        when = "aujourd'hui" if self.day == raregrass.paris_today() else f"le {fmt_day(self.day)}"
        tk.Label(fr, text=f"✿ En herbes rares {when} : {names}", bg="#163a2a", fg="#4ade80", font=(FONT, 9), anchor="w").pack(
            side="left", padx=8, pady=6)
        Button(fr, "Voir sur la carte ›", small=True, bg="#163a2a", command=lambda: self.w.goto_map(rare_place=places[0][2], day=self.day,
                                                                              sid=self.st.hunt.get("target"))).pack(side="right", padx=6)

    def _current(self):
        """Carte « chasse en cours » en haut : quand une chasse existe (lancée ou en pause)."""
        h = self.st.hunt
        for c in self.cur.winfo_children():
            c.destroy()
        if not h.get("count") and h.get("status") != "running":
            self.cur.pack_forget()
            return
        self.cur.pack(fill="x", pady=(0, 10), before=self.left.winfo_children()[1])
        row = tk.Frame(self.cur, bg=T["panel"])
        row.pack(fill="x", padx=14, pady=(10, 4))
        running = h.get("status") == "running"
        # boutons sur leur propre ligne sous le texte : jamais coupés, quelle que soit la largeur du panneau
        brow = tk.Frame(self.cur, bg=T["panel"])
        Button(brow, "■ Terminer", small=True, danger=True, command=self.st.end_hunt).pack(side="right", padx=(6, 0))
        if running:
            Button(brow, "Afficher le compteur", accent=True, command=self.w.to_compact).pack(side="right")
        else:
            Button(brow, "▶ Reprendre", accent=True, command=lambda: (self.st.toggle_run(), self.w.to_compact())).pack(side="right")
        img = self.w.img.get(h.get("target"), 48)
        a = tk.Label(row, image=img or "", bg=T["panel"])
        a.image = img
        a.pack(side="left")
        col = tk.Frame(row, bg=T["panel"])
        col.pack(side="left", fill="x", expand=True, padx=10)
        fit(tk.Label(col, text=("CHASSE EN COURS" if running else "CHASSE EN PAUSE"), bg=T["panel"], fg=T["green"] if running else T["amber"],
                 font=(FONT_B, 8), anchor="w")).pack(fill="x")
        fit(tk.Label(col, text=f"{data.name(h.get('target')) if h.get('target') else 'Toutes rencontres'}  ·  {fmt_n(h.get('count'))} rencontres"
                           f"  ·  {P.METHODS[h['method']][0]}" + (f" · {fmt_t(h.get('secs'))}" if h.get("secs") else ""),
                 bg=T["panel"], fg=T["text"], font=(FONT_B, 11), anchor="w")).pack(fill="x")
        brow.pack(fill="x", padx=14, pady=(2, 6))
        if h.get("st_run") and (self.st.s.get("settings") or {}).get("st_sync", False):
            warn = self.st.st_paused_warning()
            fit(tk.Label(self.cur, text=warn or "Synchronisée avec Shiny Tracker", bg=T["panel"], fg=T["amber"] if warn else T["faint"],
                     font=(FONT, 9), anchor="w"), pad=28).pack(fill="x", padx=14, pady=(0, 10))
        else:
            tk.Frame(self.cur, bg=T["panel"], height=6).pack()

    # ================================================================== bandeau + chasses en pause
    def _band(self):
        dayd = raregrass.day(self.day)
        self.band.set(self.day, dayd["species"], raregrass.paris_today(), self.st.dex(), self.draft.get("target"))

    def _day(self, delta=None):
        self.day = raregrass.paris_today() if delta is None else self.day + datetime.timedelta(days=delta)
        self.refresh(force=True)
        try:
            self.w.pages["map"].set_day(self.day)
        except Exception:
            pass

    def _finish(self, i):
        """Termine une chasse en pause et affiche son petit résumé (rencontres, temps, XP gagnée), avec « Annuler » pendant 10 s."""
        from . import profile as PR
        r = self.st.paused()[i] if 0 <= i < len(self.st.paused()) else None
        if r is None:
            return
        lv0 = PR.stats(self.st)["level"]
        done = self.st.finish_paused(i)
        if not done:
            return
        xp = int(PR.hunt_xp(dict(done, method=PR.METHODS_NAME(done.get("method")))))
        self._summary = (done, xp, lv0, time.time())
        self.refresh(force=True)

    def _summary_box(self):
        sm = getattr(self, "_summary", None)
        if not sm or time.time() - sm[3] > 12:
            return
        done, xp, lv0, t0 = sm
        box = tk.Frame(self.pbox, bg=T["row_hi"], highlightthickness=1, highlightbackground=T["acc1"])
        box.pack(fill="x", pady=(2, 6))
        img = self.w.img.get(done.get("target"), 36)
        a = tk.Label(box, image=img or "", bg=T["row_hi"], width=40)
        a.image = img
        a.pack(side="left", padx=4, pady=4)
        Button(box, "Annuler", small=True, command=lambda: (self.st.unfinish(done), setattr(self, "_summary", None),
                                                           self.refresh(force=True))).pack(side="right", padx=6)
        col = tk.Frame(box, bg=T["row_hi"])
        col.pack(side="left", fill="x", expand=True)
        tk.Label(col, text=f"✓ Chasse {data.name(done.get('target'))} terminée", bg=T["row_hi"], fg=T["acc1"], font=(FONT_B, 10),
                 anchor="w").pack(fill="x")
        secs = int(done.get("secs") or 0)
        txt = f"{fmt_n(done.get('count'))} rencontres" + (f" en {fmt_t(secs)}" if secs else "") + f"  ·  +{fmt_n(xp)} XP gagnés"
        txt += "  ·  gardée dans tes stats et ton niveau"
        fit(tk.Label(col, text=txt, bg=T["row_hi"], fg=T["text"], font=(FONT, 9), anchor="w"), wrap=False).pack(fill="x")
        self.pcard.after(12500, lambda: self.refresh(force=True))

    def _paused_card(self):
        rows = self.st.paused()
        for c in self.pbox.winfo_children():
            c.destroy()
        sm = getattr(self, "_summary", None)
        if not rows and not (sm and time.time() - sm[3] <= 12):
            self.pcard.pack_forget()
            return
        self.pcard.pack(fill="x", pady=(0, 10))
        self._summary_box()
        for i, r in enumerate(rows[:12]):
            row = tk.Frame(self.pbox, bg=T["row"])
            row.pack(fill="x", pady=2)
            img = self.w.img.get(r.get("target"), 36)
            a = tk.Label(row, image=img or "", bg=T["row"], width=40)
            a.image = img
            a.pack(side="left", padx=4)
            Button(row, "■ Terminer", small=True, command=lambda i=i: self._finish(i)).pack(side="right", padx=4)
            Button(row, "Reprendre", small=True, accent=True, command=lambda i=i: (self.st.resume(i), self.w.to_compact())).pack(side="right")
            col = tk.Frame(row, bg=T["row"])
            col.pack(side="left", fill="x", expand=True)
            fit(tk.Label(col, text=data.name(r.get("target")), bg=T["row"], fg=T["text"], font=(FONT_B, 10), anchor="w"), wrap=False).pack(fill="x")
            sub = f"{fmt_n(r.get('count'))} rencontres · {P.METHODS[P.method_key(r.get('method'))][0]}" + (f" · {r['origin']}" if r.get("origin") else "")
            fit(tk.Label(col, text=sub, bg=T["row"], fg=T["dim"], font=(FONT, 8), anchor="w"), wrap=False).pack(fill="x")
