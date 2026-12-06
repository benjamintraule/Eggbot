"""Onglet Chasse : préparer une nouvelle chasse (cible + réglages comme Shiny Tracker, les chances suivent), herbes rares de n'importe
quel jour (◀ ▶), chasses en pause et historique des shiny. « Lancer la chasse » réduit la fenêtre au petit compteur."""
import datetime
import math
import tkinter as tk

from . import data
from . import progress as P
from . import raregrass
from .ui_common import (FONT, FONT_B, GOLD, Button, Link, Scroll, T, card, fmt_date, fmt_day, fmt_n, fmt_t, section, type_badge)


class HuntPage:
    def __init__(self, win):
        self.w, self.st = win, win.st
        self.frame = f = tk.Frame(win.body, bg=T["bg"])
        self.draft = dict(self.st.setup())
        self.day = raregrass.paris_today()
        self.side_tab = "rare"
        # ---- colonne de droite (d'abord : elle garde sa largeur)
        right = tk.Frame(f, bg=T["bg"], width=440)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)
        tabs = tk.Frame(right, bg=T["bg"])
        tabs.pack(fill="x", pady=(0, 6))
        self.side_btns = {}
        for k, lab in (("rare", "Herbes rares"), ("paused", "En pause"), ("hist", "Historique")):
            b = Button(tabs, lab, small=True, command=lambda k=k: self._side(k))
            b.pack(side="left", padx=(0, 4))
            self.side_btns[k] = b
        self.side_head = tk.Frame(right, bg=T["bg"])
        self.side_head.pack(fill="x")
        self.side = Scroll(right, bg=T["panel"])
        self.side.pack(fill="both", expand=True)
        # ---- colonne de gauche : nouvelle chasse
        left = Scroll(f, bg=T["bg"])
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))
        self.left = left.inner
        self._build_left()

    # ================================================================== colonne de gauche
    def _build_left(self):
        L = self.left
        self.cur = card(L)                                   # chasse en cours / en pause (si elle existe)
        c = card(L)
        c.pack(fill="x", pady=(0, 10))
        tk.Label(c, text="NOUVELLE CHASSE", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 4))
        # cible
        top = tk.Frame(c, bg=T["panel"])
        top.pack(fill="x", padx=16, pady=(4, 0))
        self.spr_n = tk.Label(top, bg=T["panel"])
        self.spr_n.pack(side="left")
        tk.Label(top, text="›", bg=T["panel"], fg=T["faint"], font=(FONT, 16)).pack(side="left", padx=2)
        self.spr_s = tk.Label(top, bg=T["panel"], cursor="hand2")
        self.spr_s.pack(side="left")
        self.spr_s.bind("<Button-1>", lambda e: self.draft.get("target") and self.w.goto_dex(self.draft["target"]))
        info = tk.Frame(top, bg=T["panel"])
        info.pack(side="left", fill="x", expand=True, padx=14)
        self.t_name = tk.Label(info, text="", bg=T["panel"], fg=T["text"], font=(FONT_B, 20), anchor="w", cursor="hand2")
        self.t_name.pack(fill="x")
        self.t_name.bind("<Button-1>", lambda e: self.draft.get("target") and self.w.goto_dex(self.draft["target"]))
        self.t_types = tk.Frame(info, bg=T["panel"])
        self.t_types.pack(fill="x", pady=(2, 4))
        self.t_where = tk.Label(info, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w", justify="left")
        self.t_where.pack(fill="x")
        self.rare_banner = tk.Frame(c, bg=T["panel"])
        self.rare_banner.pack(fill="x", padx=16, pady=(6, 0))
        # recherche
        srow = tk.Frame(c, bg=T["panel"])
        srow.pack(fill="x", padx=16, pady=(10, 0))
        self.q = tk.StringVar()
        e = tk.Entry(srow, textvariable=self.q, bg=T["row"], fg=T["text"], insertbackground=T["text"], relief="flat", font=(FONT, 11),
                     highlightthickness=1, highlightbackground=T["line"], highlightcolor=T["acc1"])
        e.pack(fill="x", ipady=5)
        self.w.typing(e)
        self.q.trace_add("write", lambda *_: self._suggest())
        self.sugg = tk.Frame(c, bg=T["panel"])
        self.sugg.pack(fill="x", padx=16, pady=(4, 0))
        tk.Label(c, text="Cherche un Pokémon par son nom (français ou anglais) pour changer de cible.", bg=T["panel"], fg=T["faint"],
                 font=(FONT, 8), anchor="w").pack(fill="x", padx=16, pady=(2, 10))
        # méthode
        c2 = card(L)
        c2.pack(fill="x", pady=(0, 10))
        tk.Label(c2, text="COMMENT TU CHASSES", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
        grid = tk.Frame(c2, bg=T["panel"])
        grid.pack(fill="x", padx=16)
        self.mcards = {}
        for i, key in enumerate(P.METHOD_ORDER):
            name, sub, fam, base = P.METHODS[key]
            fr = tk.Frame(grid, bg=T["row"], cursor="hand2", highlightthickness=2, highlightbackground=T["row"])
            fr.grid(row=i // 4, column=i % 4, sticky="nsew", padx=3, pady=3)
            grid.columnconfigure(i % 4, weight=1)
            a = tk.Label(fr, text=name, bg=T["row"], fg=T["text"], font=(FONT_B, 10), anchor="w")
            a.pack(fill="x", padx=8, pady=(6, 0))
            b = tk.Label(fr, text=sub, bg=T["row"], fg=T["dim"], font=(FONT, 8), anchor="w")
            b.pack(fill="x", padx=8)
            o = tk.Label(fr, text="", bg=T["track"], fg=T["text"], font=(FONT_B, 8), padx=5)
            o.pack(anchor="w", padx=8, pady=(4, 7))
            for w in (fr, a, b, o):
                w.bind("<Button-1>", lambda e, k=key: self._set(method=k))
            self.mcards[key] = (fr, a, b, o)
        self.m_note = tk.Label(c2, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w", justify="left", wraplength=640)
        self.m_note.pack(fill="x", padx=16, pady=(6, 4))
        # réglages
        self.opts = tk.Frame(c2, bg=T["panel"])
        self.opts.pack(fill="x", padx=16, pady=(4, 6))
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
        # résumé des chances + lancer
        c3 = card(L)
        c3.pack(fill="x", pady=(0, 10))
        self.odds_big = tk.Label(c3, text="", bg=T["panel"], fg=T["text"], font=(FONT_B, 24), anchor="w")
        self.odds_big.pack(fill="x", padx=16, pady=(12, 0))
        self.odds_sub = tk.Label(c3, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w", justify="left")
        self.odds_sub.pack(fill="x", padx=16)
        self.marks = tk.Label(c3, text="", bg=T["panel"], fg=T["text"], font=(FONT, 9), anchor="w", justify="left")
        self.marks.pack(fill="x", padx=16, pady=(6, 0))
        Button(c3, "▶  Lancer la chasse", accent=True, big=True, command=self._launch).pack(anchor="w", padx=16, pady=(10, 14))

    def _opt_row(self, title, help_):
        r = tk.Frame(self.opts, bg=T["panel"])
        r.pack(fill="x", pady=3)
        col = tk.Frame(r, bg=T["panel"])
        col.pack(side="left", fill="x", expand=True)
        tk.Label(col, text=title, bg=T["panel"], fg=T["text"], font=(FONT_B, 10), anchor="w").pack(fill="x")
        tk.Label(col, text=help_, bg=T["panel"], fg=T["faint"], font=(FONT, 8), anchor="w").pack(fill="x")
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
            fr.configure(bg=bg, highlightbackground=T["acc2"] if on else T["row"])
            for w in (a, b):
                w.configure(bg=bg)
            hh = {**h, "method": key}
            o.configure(text=("jusqu'à 1/200" if key == "radar" else f"1/{fmt_n(round(P.odds(hh)))}"),
                        bg=T["acc2"] if on else T["track"])
        egg = P.is_egg(h)
        notes = {"rare": "1 sur 2 048 par Pokémon : double chance sur les herbes rares (notes de patch, confirmé par le journal du jeu).",
                 "sweet": "1 sur 4 096 : taux moderne de Platinum Together. Seules les herbes rares ont la double chance.",
                 "full": "1 sur 4 096 : taux moderne de Platinum Together.",
                 "sr": "1 sur 4 096 par reset (le taux de base).",
                 "radar": "Courbe de la 4e génération : 1 sur 4 096 jusqu'à une chaîne de 20, environ 1 sur 200 dès 40. "
                          "La chance exacte est lue dans le journal du jeu à chaque combat.",
                 "masuda": "Œufs : 1 sur 8 192 de base, parent d'une autre langue : 1 sur 1 365 ; avec le Charme 1 sur 1 024 ; "
                           "avec aussi un Shiny Lure 1 sur 819 (le maximum). Les œufs éclos par le bot comptent tout seuls.",
                 "eggs": "Œufs sans Masuda : 1 sur 8 192 de base. Les œufs éclos par le bot comptent tout seuls."}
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
        o = P.odds(h)
        self.odds_big.configure(text=f"1 sur {fmt_n(round(o))}")
        sub = "par œuf" if egg else "par Pokémon"
        if h.get("battles") == "double" and not egg:
            sub += f"  ·  1 sur {fmt_n(round(P.per_battle(h)))} par combat double"
        sub += f"  ·  {P.rolls(h)} tirage{'s' if P.rolls(h) > 1 else ''} sur 8 192"
        self.odds_sub.configure(text=sub)
        unit = "œufs" if egg else ("rencontres de la cible" if (sid and d.get("target_only", True)) else "rencontres")
        rows = []
        for pct in (50, 90, 99):
            n = math.ceil(math.log(1 - pct / 100) / math.log(1 - 1 / o))
            rows.append(f"{pct} % de chance  :  {fmt_n(n)} {unit}")
        self.marks.configure(text="\n".join(rows))
        self._current()
        self._side_refresh()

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
        Button(fr, "Voir sur la carte ›", small=True, bg="#163a2a", command=lambda: self.w.goto_map(rare_place=places[0][2])).pack(side="right", padx=6)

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
        row.pack(fill="x", padx=14, pady=10)
        img = self.w.img.get(h.get("target"), 48)
        a = tk.Label(row, image=img or "", bg=T["panel"])
        a.image = img
        a.pack(side="left")
        col = tk.Frame(row, bg=T["panel"])
        col.pack(side="left", fill="x", expand=True, padx=10)
        running = h.get("status") == "running"
        tk.Label(col, text=("CHASSE EN COURS" if running else "CHASSE EN PAUSE"), bg=T["panel"], fg=T["green"] if running else T["amber"],
                 font=(FONT_B, 8), anchor="w").pack(fill="x")
        tk.Label(col, text=f"{data.name(h.get('target')) if h.get('target') else 'Toutes rencontres'}  ·  {fmt_n(h.get('count'))} rencontres"
                           f"  ·  {P.METHODS[h['method']][0]}" + (f" · {fmt_t(h.get('secs'))}" if h.get("secs") else ""),
                 bg=T["panel"], fg=T["text"], font=(FONT_B, 11), anchor="w").pack(fill="x")
        if h.get("st_run"):
            warn = self.st.st_paused_warning()
            tk.Label(col, text=warn or "Synchronisée avec Shiny Tracker", bg=T["panel"], fg=T["amber"] if warn else T["faint"],
                     font=(FONT, 8), anchor="w").pack(fill="x")
        Button(row, "■ Terminer", small=True, danger=True, command=self.st.end_hunt).pack(side="right", padx=(4, 0))
        if running:
            Button(row, "Afficher le compteur", accent=True, command=self.w.to_compact).pack(side="right")
        else:
            Button(row, "▶ Reprendre", accent=True, command=lambda: (self.st.toggle_run(), self.w.to_compact())).pack(side="right")

    # ================================================================== colonne de droite
    def _side(self, k):
        self.side_tab = k
        self._side_refresh()

    def _side_refresh(self):
        for k, b in self.side_btns.items():
            b.set_active(k == self.side_tab)
        for c in self.side_head.winfo_children():
            c.destroy()
        self.side.clear()
        {"rare": self._rare, "paused": self._paused, "hist": self._hist}[self.side_tab]()

    def _day(self, delta=None):
        self.day = raregrass.paris_today() if delta is None else self.day + datetime.timedelta(days=delta)
        self.refresh(force=True)
        try:
            self.w.pages["map"].set_day(self.day)
        except Exception:
            pass

    def _rare(self):
        h = tk.Frame(self.side_head, bg=T["bg"])
        h.pack(fill="x", pady=(0, 6))
        Button(h, "◀", small=True, command=lambda: self._day(-1)).pack(side="left")
        today = raregrass.paris_today()
        lab = fmt_day(self.day) + ("  (aujourd'hui)" if self.day == today else ("  (demain)" if self.day == today + datetime.timedelta(1) else ""))
        tk.Label(h, text=lab, bg=T["bg"], fg=T["text"], font=(FONT_B, 11)).pack(side="left", padx=8)
        Button(h, "▶", small=True, command=lambda: self._day(1)).pack(side="left")
        if self.day != today:
            Button(h, "Aujourd'hui", small=True, command=lambda: self._day(None)).pack(side="right")
        dayd = raregrass.day(self.day)
        tot = sum(n for _s, n, _p in dayd["species"])
        tk.Label(self.side_head, text=f"{len(dayd['species'])} Pokémon sur {tot} cases d'herbe rare. Change tous les jours à minuit (heure de Paris).",
                 bg=T["bg"], fg=T["faint"], font=(FONT, 8), anchor="w", wraplength=420, justify="left").pack(fill="x", pady=(0, 4))
        dex = self.st.dex()
        tgt = self.st.hunt.get("target")
        for sid, n, places in dayd["species"]:
            row = tk.Frame(self.side.inner, bg=T["row_hi"] if sid == tgt else T["panel"])
            row.pack(fill="x", padx=4, pady=1)
            bg = row.cget("bg")
            img = self.w.img.get(sid, 40, shiny=False)
            a = tk.Label(row, image=img or "", bg=bg, cursor="hand2")
            a.image = img
            a.pack(side="left")
            a.bind("<Button-1>", lambda e, s=sid: self.w.goto_dex(s))
            col = tk.Frame(row, bg=bg)
            col.pack(side="left", fill="x", expand=True)
            top = tk.Frame(col, bg=bg)
            top.pack(fill="x")
            Link(top, data.name(sid), lambda s=sid: self.w.goto_dex(s), bg=bg).pack(side="left")
            if sid in dex:
                tk.Label(top, text="★", bg=bg, fg=GOLD, font=(FONT, 9)).pack(side="left", padx=3)
            where = ", ".join(f"{p} ({k})" for p, k, _i in places[:3]) + ("..." if len(places) > 3 else "")
            tk.Label(col, text=f"{n} case{'s' if n > 1 else ''} · {where}", bg=bg, fg=T["faint"], font=(FONT, 8), anchor="w",
                     wraplength=250, justify="left").pack(fill="x")
            Button(row, "Chasser", small=True, accent=True, command=lambda s=sid: self.prepare(s, "rare")).pack(side="right", padx=3)
            Button(row, "Carte", small=True, command=lambda i=places[0][2]: self.w.goto_map(rare_place=i)).pack(side="right")

    def _paused(self):
        rows = self.st.paused()
        if not rows:
            tk.Label(self.side.inner, text="Aucune chasse en pause.", bg=T["panel"], fg=T["faint"], font=(FONT, 9)).pack(anchor="w", padx=10, pady=8)
        for i, r in enumerate(rows):
            row = tk.Frame(self.side.inner, bg=T["panel"])
            row.pack(fill="x", padx=6, pady=2)
            img = self.w.img.get(r.get("target"), 36)
            a = tk.Label(row, image=img or "", bg=T["panel"], width=38)
            a.image = img
            a.pack(side="left")
            Button(row, "✕", small=True, danger=True, command=lambda i=i: self.st.delete_paused(i)).pack(side="right", padx=2)
            Button(row, "Reprendre", small=True, command=lambda i=i: (self.st.resume(i), self.w.to_compact())).pack(side="right", padx=2)
            col = tk.Frame(row, bg=T["panel"])
            col.pack(side="left", fill="x", expand=True)
            tk.Label(col, text=data.name(r.get("target")), bg=T["panel"], fg=T["text"], font=(FONT_B, 10), anchor="w").pack(fill="x")
            sub = f"{fmt_n(r.get('count'))} renc. · {P.METHODS[P.method_key(r.get('method'))][0]}" + (f" · {r['origin']}" if r.get("origin") else "")
            tk.Label(col, text=sub, bg=T["panel"], fg=T["faint"], font=(FONT, 8), anchor="w").pack(fill="x")

    def _hist(self):
        for r in self.st.history()[:80]:
            row = tk.Frame(self.side.inner, bg=T["panel"])
            row.pack(fill="x", padx=6, pady=2)
            img = self.w.img.get(r.get("target"), 36)
            a = tk.Label(row, image=img or "", bg=T["panel"], width=38, cursor="hand2")
            a.image = img
            a.pack(side="left")
            a.bind("<Button-1>", lambda e, s=r.get("target"): s and self.w.goto_dex(s))
            col = tk.Frame(row, bg=T["panel"])
            col.pack(side="left", fill="x", expand=True)
            txt = data.name(r.get("target")) + ("  (phase)" if r.get("phase") else "")
            tk.Label(col, text=txt, bg=T["panel"], fg=GOLD if not r.get("phase") else T["text"], font=(FONT_B, 10), anchor="w").pack(fill="x")
            sub = (f"{fmt_n(r.get('count'))} renc. · " if r.get("count") else "") + f"{r.get('method') or ''} · {fmt_date(r.get('when'))}"
            tk.Label(col, text=sub, bg=T["panel"], fg=T["faint"], font=(FONT, 8), anchor="w").pack(fill="x")
