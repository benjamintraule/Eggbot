"""Onglet Pokédex : grille des 612 Pokémon du jeu (★ = shiny obtenu) et fiche complète de chacun : statistiques de Platine, talents,
taux de capture, reproduction, sensibilités, évolutions, où le trouver (sauvage, Poké Radar, herbes rares du jour, cadeaux...),
attaques. Depuis la fiche : chasser ce shiny, le voir sur la carte, l'ajouter / le retirer du shiny dex."""
import math
import tkinter as tk

from . import data
from . import dexinfo as D
from . import raregrass
from .ui_common import (FONT, FONT_B, GOLD, METHOD_COLORS, Button, Link, Scroll, T, card, fit, install_wheel, fmt_date, fmt_day, fmt_n, section,
                        stat_bar, type_badge)


class DexPage:
    CW, CH = 100, 108

    def __init__(self, win):
        self.w, self.st = win, win.st
        self.frame = f = tk.Frame(win.body, bg=T["bg"])
        self.entry_sid = None
        self.sub = "over"
        self.shiny_view = True
        # ---- grille
        self.gridf = tk.Frame(f, bg=T["bg"])
        bar = tk.Frame(self.gridf, bg=T["bg"])
        bar.pack(fill="x", pady=(0, 8))
        self.q = tk.StringVar(master=win.top)
        e = tk.Entry(bar, textvariable=self.q, bg=T["row"], fg=T["text"], insertbackground=T["text"], relief="flat", width=16,
                     font=(FONT, 11), highlightthickness=1, highlightbackground=T["line"], highlightcolor=T["acc1"])
        e.pack(side="left", ipady=4, padx=(0, 10))
        win.typing(e)
        self.q.trace_add("write", lambda *_: self.refresh(force=True))
        self.filter = "all"
        self.fbtns = {}
        for key, lab in (("all", "Tous"), ("got", "Shiny obtenus"), ("miss", "Shiny manquants"), ("rare", "✿ Herbes rares du jour"),
                         ("modern", "Modernes")):
            b = Button(bar, lab, small=True, command=lambda k=key: self._filter(k))
            b.pack(side="left", padx=2)
            self.fbtns[key] = b
        self.lbl = tk.Label(bar, text="", bg=T["bg"], fg=GOLD, font=(FONT_B, 12))
        self.lbl.pack(side="right")
        self.cv = tk.Canvas(self.gridf, bg=T["panel"], highlightthickness=1, highlightbackground=T["line"])
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self._layout())
        self.cv.bind("<Button-1>", self._click)
        self.cv.bind("<Motion>", self._hover)
        self.cv._wheel_target = True                      # molette : voir ui_common._on_wheel
        install_wheel(self.cv)
        self.gridf.pack(fill="both", expand=True)
        # ---- fiche
        self.entryf = tk.Frame(f, bg=T["bg"])
        self.rows = []
        self._cols = 1
        self._hov = None

    # ================================================================== grille
    def _filter(self, k):
        self.filter = k
        self.refresh(force=True)

    def refresh(self, force=False):
        dex = self.st.dex()
        sig = tuple(sorted(dex))
        if not force and sig == getattr(self, "_sig", None):
            return                                   # une rencontre de plus ne change rien ici : on ne redessine pas
        self._sig = sig
        if self.entry_sid:
            self._entry()
            return
        for k, b in self.fbtns.items():
            b.set_active(k == self.filter)
        dex = self.st.dex()
        self._dex = dex
        q = self.q.get().strip()
        allsp = data.find(q) if q else sorted(data.load()["species"], key=lambda s: (s["modern"], s["dex"]))
        if self.filter == "got":
            allsp = [s for s in allsp if s["id"] in dex]
        elif self.filter == "miss":
            allsp = [s for s in allsp if s["id"] not in dex]
        elif self.filter == "rare":
            today = {sid for sid, _n, _p in raregrass.day(raregrass.paris_today())["species"]}
            allsp = [s for s in allsp if s["id"] in today]
        elif self.filter == "modern":
            allsp = [s for s in allsp if s["modern"]]
        self.rows = allsp
        total = len(data.load()["species"])
        self.lbl.configure(text=f"★ {len(dex)} / {total} shiny   ({len(dex) * 100 / total:.1f} %)")
        self._layout()

    def _layout(self):
        cv = self.cv
        cv.delete("all")
        W = max(200, cv.winfo_width())
        cols = max(1, (W - 8) // self.CW)
        dex = getattr(self, "_dex", {})
        for i, sp in enumerate(self.rows):
            r, c = divmod(i, cols)
            x, y = 6 + c * self.CW, 6 + r * self.CH
            got = sp["id"] in dex
            hov = self._hov == i
            cv.create_rectangle(x + 2, y + 2, x + self.CW - 2, y + self.CH - 2, fill=T["row_hi"] if hov else T["row"],
                                outline=GOLD if got else (T["acc1"] if hov else T["line"]), width=2 if got else 1)
            img = self.w.img.get(sp["id"], 64, shiny=got)
            if img:
                cv.create_image(x + self.CW / 2, y + 42, image=img)
            else:
                cv.create_text(x + self.CW / 2, y + 42, text="?", fill=T["faint"], font=(FONT, 20))
            cv.create_text(x + 8, y + self.CH - 28, text=f"#{sp['dex']:04d}", fill=T["faint"], anchor="w", font=(FONT, 7))
            cv.create_text(x + 8, y + self.CH - 15, text=sp["name"], fill=GOLD if got else T["text"], anchor="w",
                           font=(FONT_B, 9), width=self.CW - 12)
            if got:
                cv.create_text(x + self.CW - 11, y + 12, text="★", fill=GOLD, font=(FONT, 10))
        rows = math.ceil(len(self.rows) / cols)
        cv.configure(scrollregion=(0, 0, W, 12 + rows * self.CH))
        self._cols = cols

    def _index(self, e):
        x, y = self.cv.canvasx(e.x) - 6, self.cv.canvasy(e.y) - 6
        c, r = int(x // self.CW), int(y // self.CH)
        if 0 <= c < self._cols:
            i = r * self._cols + c
            if 0 <= i < len(self.rows):
                return i
        return None

    def _hover(self, e):
        i = self._index(e)
        if i != self._hov:
            self._hov = i
            self.cv.configure(cursor="hand2" if i is not None else "arrow")
            self._layout()

    def _click(self, e):
        i = self._index(e)
        if i is not None:
            self.open_entry(self.rows[i]["id"])

    # ================================================================== fiche
    def open_entry(self, sid):
        self.entry_sid = sid
        self.sub = "catch" if self.sub == "catch" else "over"      # l'onglet Capture reste ouvert d'un Pokémon à l'autre
        self.gridf.pack_forget()
        self.entryf.pack(fill="both", expand=True)
        self._entry()

    def back(self):
        self.entry_sid = None
        self.entryf.pack_forget()
        self.gridf.pack(fill="both", expand=True)
        self.refresh(force=True)

    def _step(self, d):
        lst = sorted(data.load()["species"], key=lambda s: (s["modern"], s["dex"]))
        ids = [s["id"] for s in lst]
        i = ids.index(self.entry_sid)
        self.open_entry(ids[(i + d) % len(ids)])

    def _entry(self):
        for c in self.entryf.winfo_children():
            c.destroy()
        sid = self.entry_sid
        sp = data.species(sid)
        inf = D.info(sid)
        dex = self.st.dex()
        got = sid in dex
        nav = tk.Frame(self.entryf, bg=T["bg"])
        nav.pack(fill="x", pady=(0, 6))
        Button(nav, "‹ Pokédex", small=True, command=self.back).pack(side="left")
        Button(nav, "▶", small=True, command=lambda: self._step(1)).pack(side="right")
        Button(nav, "◀", small=True, command=lambda: self._step(-1)).pack(side="right", padx=2)
        sc = Scroll(self.entryf, bg=T["bg"])
        sc.pack(fill="both", expand=True)
        B = sc.inner
        # ---- en-tête
        head = card(B)
        head.pack(fill="x", pady=(0, 10))
        left = tk.Frame(head, bg=T["panel"])
        left.pack(side="left", padx=16, pady=14)
        box = tk.Frame(left, bg=T["row"], width=200, height=200)
        box.pack()
        box.pack_propagate(False)
        img = self.w.img.get(sid, 150, shiny=self.shiny_view)
        a = tk.Label(box, image=img or "", bg=T["row"], text="" if img else "?", fg=T["faint"], font=(FONT, 40))
        a.image = img
        a.pack(expand=True)
        if img:                                          # sprite animé (s'il est là ou dès qu'il est téléchargé)
            from .anim import Animated
            self._anim = Animated(a, self.w.img, size=150, shiny=self.shiny_view)
            self._anim.set(sid)
        tg = tk.Frame(left, bg=T["panel"])
        tg.pack(pady=(6, 0))
        bn = Button(tg, "Normal", small=True, command=lambda: self._view(False))
        bn.pack(side="left", padx=2)
        bs = Button(tg, "✦ Shiny", small=True, command=lambda: self._view(True))
        bs.pack(side="left", padx=2)
        bn.set_active(not self.shiny_view)
        bs.set_active(self.shiny_view)
        mid = tk.Frame(head, bg=T["panel"])
        mid.pack(side="left", fill="both", expand=True, padx=(4, 16), pady=14)
        tk.Label(mid, text=f"#{sp['dex']:04d}" + ("   ·   Pokémon moderne" if sp["modern"] else ""), bg=T["panel"], fg=T["faint"],
                 font=(FONT, 10), anchor="w").pack(fill="x")
        tk.Label(mid, text=sp["name"], bg=T["panel"], fg=GOLD if got else T["text"], font=(FONT_B, 26), anchor="w").pack(fill="x")
        if inf.get("category") or sp["en"] != sp["name"]:
            tk.Label(mid, text=" · ".join(x for x in (inf.get("category", ""), f"anglais : {sp['en']}" if sp["en"] != sp["name"] else "") if x),
                     bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w").pack(fill="x")
        ty = tk.Frame(mid, bg=T["panel"])
        ty.pack(fill="x", pady=(6, 6))
        for t in sp["types"]:
            type_badge(ty, t).pack(side="left", padx=(0, 4))
        if got:
            info = dex[sid]
            txt = f"★ Shiny obtenu le {fmt_date(info.get('first'))}" + (f"  ·  ×{info['n']}" if info.get("n", 1) > 1 else "")
            if info.get("count"):
                txt += f"  ·  en {fmt_n(info['count'])} rencontres"
            tk.Label(mid, text=txt, bg=T["panel"], fg=GOLD, font=(FONT_B, 10), anchor="w").pack(fill="x")
        else:
            tk.Label(mid, text="○ Pas encore de shiny", bg=T["panel"], fg=T["dim"], font=(FONT, 10), anchor="w").pack(fill="x")
        btns = tk.Frame(mid, bg=T["panel"])
        btns.pack(fill="x", pady=(10, 0))
        rare_today = raregrass.where_today(sid)
        Button(btns, "✦ Chasser ce shiny", accent=True, command=lambda: self.w.hunt(sid, "rare" if rare_today else "full")).pack(side="left", padx=(0, 6))
        spots = data.where(sid)
        if spots or rare_today:
            Button(btns, "Voir sur la carte", command=lambda: (self.w.goto_map(rare_place=rare_today[0][2]) if rare_today
                                                               else self.w.goto_map(area=spots[0][0]))).pack(side="left", padx=(0, 6))
        if got:
            Button(btns, "Retirer du shiny dex", danger=True, command=lambda: self.st.remove_dex(sid)).pack(side="left")
        else:
            Button(btns, "★ Ajouter au shiny dex", command=lambda: self.st.add_dex(sid)).pack(side="left")
        if rare_today:
            fr = tk.Frame(mid, bg="#163a2a")
            fr.pack(fill="x", pady=(10, 0))
            Button(fr, "Chasser là", small=True, accent=True, command=lambda: self.w.hunt(sid, "rare")).pack(side="right", padx=4)
            Button(fr, "Carte", small=True, bg="#163a2a", command=lambda: self.w.goto_map(rare_place=rare_today[0][2])).pack(side="right")
            fit(tk.Label(fr, text="✿ En herbes rares aujourd'hui : " + ", ".join(f"{p} ({n} case{'s' if n > 1 else ''})" for p, n, _i in rare_today[:3]),
                         bg="#163a2a", fg="#4ade80", font=(FONT, 9), anchor="w")).pack(side="left", fill="x", expand=True, padx=8, pady=6)
        # résumé à droite
        q = tk.Frame(head, bg=T["panel"])
        q.pack(side="right", padx=16, pady=14, anchor="n", before=mid)     # sa place d'abord : jamais coupé
        section(q, "STATS DE BASE", bg=T["panel"]).pack(anchor="w")
        tk.Label(q, text=str(sum(inf.get("stats") or [0])), bg=T["panel"], fg=T["text"], font=(FONT_B, 22)).pack(anchor="w")
        evo = D.evolution_chain(sid)
        nxt = [s for st_ in evo for s, _m in st_]
        if len(nxt) > 1:
            section(q, "FAMILLE", bg=T["panel"]).pack(anchor="w", pady=(6, 0))
            tk.Label(q, text=" › ".join(data.name(s) for s, _m in [x for st_ in evo for x in st_][:4]), bg=T["panel"], fg=T["dim"],
                     font=(FONT, 9), wraplength=170, justify="left").pack(anchor="w")
        # ---- sous-onglets
        tabs = tk.Frame(B, bg=T["bg"])
        tabs.pack(fill="x", pady=(0, 8))
        for k, lab in (("over", "Aperçu"), ("evo", "Évolution"), ("where", "Où le trouver"), ("moves", "Attaques"),
                       ("catch", "Capture")):
            b = Button(tabs, lab, command=lambda k=k: self._sub(k))
            b.pack(side="left", padx=(0, 4), fill="x", expand=True)
            b.set_active(k == self.sub)
        body = tk.Frame(B, bg=T["bg"])
        body.pack(fill="both", expand=True)
        {"over": self._over, "evo": self._evo, "where": self._where, "moves": self._moves,
         "catch": self._catch}[self.sub](body, sid, sp, inf)

    def _view(self, shiny):
        self.shiny_view = shiny
        self._entry()

    def _sub(self, k):
        self.sub = k
        self._entry()

    # ---- Chances de capture
    def _catch(self, B, sid, sp, inf):
        """Chances de capture avec chaque Ball : niveau, PV restants, statut et situation réglables (formule de Platine)."""
        from . import catchcalc as CC
        rate = inf.get("catch")
        c = card(B)
        c.pack(fill="x", pady=(0, 10))
        tk.Label(c, text="Chances de capture", bg=T["panel"], fg=T["text"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 2))
        if rate is None:
            tk.Label(c, text="Taux de capture inconnu pour ce Pokémon.", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w").pack(
                fill="x", padx=16, pady=(0, 14))
            return
        wname, wmult = CC.world_setting()
        info_txt = f"Taux de capture {rate} / 255  ·  réglage du monde : {CC.WORLD_FR.get(wname, wname)}"
        tk.Label(c, text=info_txt, bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w").pack(fill="x", padx=16)
        o = getattr(self, "cc", None)
        if not o:
            o = self.cc = {"level": 30, "hp": 100, "one": False, "status": "none", "turn": 1, "night": False, "water": False,
                           "caught": False}
        res = tk.Frame(B, bg=T["bg"])

        def show():
            for w in res.winfo_children():
                w.destroy()
            rows = CC.table(rate, (inf.get("stats") or [50])[0], sp.get("types") or (), level=o["level"], hp_pct=o["hp"],
                            one_hp=o["one"], status=o["status"], turn=o["turn"], night_or_cave=o["night"], underwater=o["water"],
                            caught_before=o["caught"], world=wmult)
            cr = card(res)
            cr.pack(fill="x")
            hm = CC.max_hp((inf.get("stats") or [50])[0], o["level"])
            hn = 1 if o["one"] else max(1, round(hm * o["hp"] / 100))
            tk.Label(cr, text=f"Niveau {o['level']}  ·  {hn} / {hm} PV  ·  {next(n for k, n, _m in CC.STATUS if k == o['status'])}",
                     bg=T["panel"], fg=T["text"], font=(FONT_B, 10), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
            for key, name, bonus, p in rows:
                r = tk.Frame(cr, bg=T["panel"])
                r.pack(fill="x", padx=16, pady=2)
                tk.Label(r, text=name, bg=T["panel"], fg=T["text"], font=(FONT_B if p >= 0.5 else FONT, 9), width=13, anchor="w").pack(side="left")
                tk.Label(r, text="toujours" if bonus is None else f"×{bonus:g}".replace(".", ","), bg=T["panel"], fg=T["faint"],
                         font=(FONT, 8), width=6, anchor="w").pack(side="left")
                bar = tk.Canvas(r, height=10, bg=T["panel"], highlightthickness=0)
                bar.pack(side="left", fill="x", expand=True, padx=8)
                col = "#4ade80" if p >= 0.5 else ("#fbbf24" if p >= 0.1 else "#f87171")

                def draw(_e=None, cv=bar, p=p, col=col):
                    cv.delete("all")
                    w = max(10, cv.winfo_width())
                    cv.create_rectangle(0, 2, w, 8, fill=T["track"], outline="")
                    cv.create_rectangle(0, 2, max(2, w * p), 8, fill=col, outline="")
                bar.bind("<Configure>", draw)
                pct = "100 %" if p >= 1 else (f"{p * 100:.1f} %".replace(".", ",") if p >= 0.01 else f"{p * 100:.2f} %".replace(".", ","))
                need = CC.balls_needed(p)
                avg = "" if p >= 1 else (f"≈ {need:.0f} lancers" if need < 1e6 else "")
                tk.Label(r, text=avg, bg=T["panel"], fg=T["dim"], font=(FONT, 8), width=12, anchor="e").pack(side="right")
                tk.Label(r, text=pct, bg=T["panel"], fg=col, font=(FONT_B, 9), width=8, anchor="e").pack(side="right")
            tk.Label(cr, text="Formule de Platine (4e génération) : chances très proches de celles du jeu, Platinum Together ne publiant "
                              "pas la sienne. « Lancers » = nombre moyen de Balls à prévoir.", bg=T["panel"], fg=T["faint"],
                     font=(FONT, 8), anchor="w", wraplength=760, justify="left").pack(fill="x", padx=16, pady=(8, 12))

        def setv(**kw):
            o.update(kw)
            paint()
            show()

        ctl = tk.Frame(c, bg=T["panel"])
        ctl.pack(fill="x", padx=16, pady=(8, 14))
        btns = {}

        def row(label):
            f = tk.Frame(ctl, bg=T["panel"])
            f.pack(fill="x", pady=3)
            tk.Label(f, text=label, bg=T["panel"], fg=T["faint"], font=(FONT, 8), width=12, anchor="w").pack(side="left")
            return f

        f = row("Niveau")
        for d in (-10, -1):
            Button(f, f"{d}", small=True, command=lambda d=d: setv(level=max(1, o["level"] + d))).pack(side="left", padx=(0, 3))
        lv = tk.Label(f, text="", bg=T["panel"], fg=T["text"], font=(FONT_B, 11), width=4)
        lv.pack(side="left")
        for d in (1, 10):
            Button(f, f"+{d}", small=True, command=lambda d=d: setv(level=min(100, o["level"] + d))).pack(side="left", padx=(3, 0))
        f = row("PV restants")
        for v, lab in ((100, "PV pleins"), (50, "50 %"), (20, "20 % (jaune)"), (10, "10 % (rouge)")):
            btns[("hp", v)] = Button(f, lab, small=True, command=lambda v=v: setv(hp=v, one=False))
            btns[("hp", v)].pack(side="left", padx=(0, 3))
        btns[("one", True)] = Button(f, "1 PV (Faux-Chage)", small=True, command=lambda: setv(one=True))
        btns[("one", True)].pack(side="left")
        f = row("Statut")
        for k, n, _m in CC.STATUS:
            btns[("status", k)] = Button(f, n, small=True, command=lambda k=k: setv(status=k))
            btns[("status", k)].pack(side="left", padx=(0, 3))
        f = row("Situation")
        for k, n in (("night", "Nuit ou grotte"), ("water", "Sous l'eau / pêche"), ("caught", "Déjà capturé")):
            btns[(k, True)] = Button(f, n, small=True, command=lambda k=k: setv(**{k: not o[k]}))
            btns[(k, True)].pack(side="left", padx=(0, 3))
        f = row("Tour du combat")
        Button(f, "-1", small=True, command=lambda: setv(turn=max(1, o["turn"] - 1))).pack(side="left", padx=(0, 3))
        tv = tk.Label(f, text="", bg=T["panel"], fg=T["text"], font=(FONT_B, 11), width=4)
        tv.pack(side="left")
        Button(f, "+1", small=True, command=lambda: setv(turn=min(40, o["turn"] + 1))).pack(side="left", padx=(3, 3))
        Button(f, "+10", small=True, command=lambda: setv(turn=min(40, o["turn"] + 10))).pack(side="left")
        tk.Label(f, text="(Rapide Ball : 1er tour · Chrono Ball : plus c'est long, mieux c'est)", bg=T["panel"], fg=T["faint"],
                 font=(FONT, 8)).pack(side="left", padx=8)

        def paint():
            lv.configure(text=str(o["level"]))
            tv.configure(text=str(o["turn"]))
            for (k, v), b in btns.items():
                on = (o["one"] if k == "one" else (o[k] == v if k in ("hp", "status") else bool(o[k])))
                if k == "hp":
                    on = on and not o["one"]
                b.set_active(on)
        paint()
        res.pack(fill="x")
        show()

    # ---- Aperçu
    def _over(self, B, sid, sp, inf):
        row = tk.Frame(B, bg=T["bg"])
        row.pack(fill="x")
        c1 = card(row)
        c1.pack(side="left", fill="both", expand=True, padx=(0, 10))
        tk.Label(c1, text="En bref", bg=T["panel"], fg=T["text"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
        g = tk.Frame(c1, bg=T["panel"])
        g.pack(fill="x", padx=16)
        items = [("Taille", inf.get("height") or "?"), ("Poids", f"{inf['weight']:g} kg".replace(".", ",") if inf.get("weight") else "?"),
                 ("Taux de capture", D.catch_text(sid)), ("Croissance", D.growth_text(sid)),
                 ("EV donnés", inf.get("ev_yield") or "?"), ("Exp. de base", inf.get("base_exp") or "?"),
                 ("Bonheur de base", inf.get("base_friendship") or "?")]
        for i, (k, v) in enumerate(items):
            f = tk.Frame(g, bg=T["panel"])
            f.grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 30), pady=4)
            tk.Label(f, text=k, bg=T["panel"], fg=T["faint"], font=(FONT, 8)).pack(anchor="w")
            tk.Label(f, text=str(v), bg=T["panel"], fg=T["text"], font=(FONT, 10)).pack(anchor="w")
        tk.Label(c1, text="Talents", bg=T["panel"], fg=T["faint"], font=(FONT, 8), anchor="w").pack(fill="x", padx=16, pady=(8, 2))
        ab = tk.Frame(c1, bg=T["panel"])
        ab.pack(fill="x", padx=16, pady=(0, 14))
        hidden = inf.get("hidden") or ""
        for a in [a for a in inf.get("abilities") or [] if a != hidden]:
            tk.Label(ab, text=f"◆ {a}", bg=T["row"], fg=T["text"], font=(FONT, 9), padx=8, pady=3).pack(side="left", padx=(0, 4))
        if hidden:
            tk.Label(ab, text=f"◇ {inf['hidden']} (caché, jeux récents)", bg=T["row"], fg=T["dim"], font=(FONT, 9), padx=8, pady=3).pack(side="left")
        c2 = card(row)
        c2.pack(side="left", fill="both", expand=True)
        tk.Label(c2, text="Statistiques de base (Platine)", bg=T["panel"], fg=T["text"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
        st_ = inf.get("stats") or [0] * 6
        for name, v in zip(D.STAT_NAMES, st_):
            stat_bar(c2, name, v, bg=T["panel"]).pack(fill="x", padx=16, pady=2)
        best = D.STAT_NAMES[st_.index(max(st_))] if any(st_) else "?"
        tk.Label(c2, text=f"Total {sum(st_)}  ·  meilleure : {best}", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w").pack(fill="x", padx=16, pady=(6, 14))
        row2 = tk.Frame(B, bg=T["bg"])
        row2.pack(fill="x", pady=(10, 0))
        c3 = card(row2)
        c3.pack(side="left", fill="both", expand=True, padx=(0, 10))
        tk.Label(c3, text="Reproduction", bg=T["panel"], fg=T["text"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
        for k, v in (("Groupes d'œufs", ", ".join(D.egg_groups(sid)) or "?"), ("Cycles d'éclosion", D.cycles_text(sid))):
            tk.Label(c3, text=k, bg=T["panel"], fg=T["faint"], font=(FONT, 8), anchor="w").pack(fill="x", padx=16)
            tk.Label(c3, text=v, bg=T["panel"], fg=T["text"], font=(FONT, 10), anchor="w").pack(fill="x", padx=16, pady=(0, 6))
        gtxt, male = D.gender_text(sid)
        tk.Label(c3, text="Sexe", bg=T["panel"], fg=T["faint"], font=(FONT, 8), anchor="w").pack(fill="x", padx=16)
        gb = tk.Canvas(c3, height=10, bg=T["panel"], highlightthickness=0)
        gb.pack(fill="x", padx=16, pady=(2, 2))

        def draw_g(_e=None, cv=gb, m=male):
            cv.delete("all")
            w = max(20, cv.winfo_width())
            if m is None:
                cv.create_rectangle(0, 1, w, 9, fill=T["track"], outline="")
            else:
                cv.create_rectangle(0, 1, w * m, 9, fill="#3b82f6", outline="")
                cv.create_rectangle(w * m, 1, w, 9, fill="#ec4899", outline="")
        gb.bind("<Configure>", draw_g)
        tk.Label(c3, text=gtxt, bg=T["panel"], fg=T["text"], font=(FONT, 10), anchor="w").pack(fill="x", padx=16, pady=(0, 14))
        c4 = card(row2)
        c4.pack(side="left", fill="both", expand=True)
        tk.Label(c4, text="Sensibilités (dégâts reçus)", bg=T["panel"], fg=T["text"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
        g = tk.Frame(c4, bg=T["panel"])
        g.pack(fill="x", padx=16, pady=(0, 14))
        eff = D.effectiveness(sp["types"])
        for i, t in enumerate(D.TYPES):
            m = eff[t]
            bg = "#5c2430" if m > 1 else ("#1f4a37" if m < 1 else T["row"])
            f = tk.Frame(g, bg=bg)
            f.grid(row=i // 3, column=i % 3, sticky="ew", padx=2, pady=2)
            g.columnconfigure(i % 3, weight=1)
            tk.Label(f, text="▌", bg=bg, fg=D.TYPE_COLOR[t], font=(FONT, 9)).pack(side="left")
            tk.Label(f, text=D.type_fr(t), bg=bg, fg=T["text"], font=(FONT, 9)).pack(side="left")
            mt = {0: "×0", 0.25: "×¼", 0.5: "×½", 1: "×1", 2: "×2", 4: "×4"}.get(m, f"×{m:g}")
            tk.Label(f, text=mt, bg=bg, fg="#f87171" if m > 1 else ("#4ade80" if m < 1 else T["dim"]), font=(FONT_B, 9)).pack(side="right", padx=6)

    # ---- Évolution
    def _evo(self, B, sid, sp, inf):
        c = card(B)
        c.pack(fill="x")
        chain = D.evolution_chain(sid)
        if len(chain) == 1 and len(chain[0]) == 1:
            tk.Label(c, text="Ce Pokémon n'évolue pas.", bg=T["panel"], fg=T["dim"], font=(FONT, 10)).pack(padx=16, pady=16, anchor="w")
            return
        row = tk.Frame(c, bg=T["panel"])
        row.pack(padx=16, pady=16, anchor="w")
        for i, stage in enumerate(chain):
            if i:
                tk.Label(row, text="›", bg=T["panel"], fg=T["faint"], font=(FONT, 26)).pack(side="left", padx=6)
            col = tk.Frame(row, bg=T["panel"])
            col.pack(side="left", anchor="n")
            for s, method in stage:
                cell = tk.Frame(col, bg=T["row_hi"] if s == sid else T["row"], cursor="hand2")
                cell.pack(pady=3, fill="x")
                img = self.w.img.get(s, 72, shiny=s in self.st.dex())
                a = tk.Label(cell, image=img or "", bg=cell.cget("bg"))
                a.image = img
                a.pack(side="left", padx=4, pady=4)
                tcol = tk.Frame(cell, bg=cell.cget("bg"))
                tcol.pack(side="left", padx=(0, 10))
                Link(tcol, data.name(s), lambda s=s: self.open_entry(s), bg=cell.cget("bg"),
                     fg=GOLD if s in self.st.dex() else T["text"]).pack(anchor="w")
                if method:
                    tk.Label(tcol, text=method, bg=cell.cget("bg"), fg=T["dim"], font=(FONT, 8), wraplength=220, justify="left").pack(anchor="w")
                for w in (cell, a):
                    w.bind("<Button-1>", lambda e, s=s: self.open_entry(s))
        tk.Label(c, text="Conditions d'évolution : texte du wiki Platinum Together (en anglais).", bg=T["panel"], fg=T["faint"],
                 font=(FONT, 8)).pack(padx=16, pady=(0, 12), anchor="w")

    # ---- Où le trouver
    def _where(self, B, sid, sp, inf):
        rare = raregrass.where_today(sid)
        if rare:
            c = card(B)
            c.pack(fill="x", pady=(0, 10))
            tk.Label(c, text=f"✿ Herbes rares — {fmt_day(raregrass.paris_today())}", bg=T["panel"], fg="#4ade80", font=(FONT_B, 12),
                     anchor="w").pack(fill="x", padx=16, pady=(12, 4))
            for p, n, i in rare:
                r = tk.Frame(c, bg=T["panel"])
                r.pack(fill="x", padx=16, pady=2)
                tk.Label(r, text=f"{p}  ·  {n} case{'s' if n > 1 else ''}", bg=T["panel"], fg=T["text"], font=(FONT, 10)).pack(side="left")
                Button(r, "Chasser là", small=True, accent=True, command=lambda: self.w.hunt(sid, "rare")).pack(side="right", padx=2)
                Button(r, "Carte", small=True, command=lambda i=i: self.w.goto_map(rare_place=i)).pack(side="right")
            tk.Label(c, text="Herbes rares de n'importe quel jour : onglet Chasse ou Carte (◀ ▶).", bg=T["panel"], fg=T["faint"],
                     font=(FONT, 8), anchor="w").pack(fill="x", padx=16, pady=(4, 12))
        c = card(B)
        c.pack(fill="x", pady=(0, 10))
        tk.Label(c, text="À l'état sauvage", bg=T["panel"], fg=T["text"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 4))
        rows = [w for w in data.load()["wild"] if w["s"] == sid]
        if not rows:
            tk.Label(c, text="Nulle part à l'état sauvage." if not data.unobtainable(sid) else "Impossible à obtenir pour l'instant.",
                     bg=T["panel"], fg=T["dim"], font=(FONT, 10), anchor="w").pack(fill="x", padx=16, pady=(0, 12))
        hdr = tk.Frame(c, bg=T["panel"])
        if rows:
            hdr.pack(fill="x", padx=16)
            for txt, w_ in (("Lieu", 30), ("Méthode", 14), ("Niveaux", 9), ("Matin / jour / nuit", 16), ("Accessible", 16)):
                tk.Label(hdr, text=txt, bg=T["panel"], fg=T["faint"], font=(FONT, 9), width=w_, anchor="w").pack(side="left")
        for w in sorted(rows, key=lambda w: (-max(w["c"]), w["a"])):
            p = data.load()["places"].get(w["a"]) or {}
            r = tk.Frame(c, bg=T["panel"])
            r.pack(fill="x", padx=16, pady=1)
            lk = Link(r, p.get("name", w["a"]), lambda a=w["a"]: self.w.goto_map(area=a), font=(FONT, 9))
            lk.configure(width=30, anchor="w")
            lk.pack(side="left")
            tk.Label(r, text="● " + data.METHODS.get(w["m"], (w["m"],))[0], bg=T["panel"], fg=METHOD_COLORS.get(w["m"], T["dim"]),
                     font=(FONT, 9), width=14, anchor="w").pack(side="left")
            tk.Label(r, text=w["lv"], bg=T["panel"], fg=T["text"], font=(FONT, 9), width=9, anchor="w").pack(side="left")
            tk.Label(r, text=f"{w['c'][0]} / {w['c'][1]} / {w['c'][2]} %", bg=T["panel"], fg=T["text"], font=(FONT, 9), width=16,
                     anchor="w").pack(side="left")
            tk.Label(r, text=data.load()["stages_fr"].get(w["stage"], w["stage"]) + (f"  ·  {data.SETTINGS[w['set']]}" if w["set"] else ""),
                     bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w").pack(side="left")
        if rows:
            tk.Label(c, text="", bg=T["panel"]).pack(pady=2)
        others = data.other_ways(sid)
        evo = data.evolves_from(sid)
        if others or evo:
            c = card(B)
            c.pack(fill="x")
            tk.Label(c, text="Autres façons de l'obtenir", bg=T["panel"], fg=T["text"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 4))
            if evo:
                r = tk.Frame(c, bg=T["panel"])
                r.pack(fill="x", padx=16, pady=1)
                tk.Label(r, text="● Évolution de ", bg=T["panel"], fg=T["text"], font=(FONT, 9)).pack(side="left")
                Link(r, data.name(evo[0]), lambda: self.open_entry(evo[0]), font=(FONT_B, 9)).pack(side="left")
                tk.Label(r, text=f"  ({evo[1]})", bg=T["panel"], fg=T["dim"], font=(FONT, 9), wraplength=700, justify="left").pack(side="left")
            for how, where_, when in others:
                tk.Label(c, text=f"● {how} : {where_}" + (f"  ({when})" if when else ""), bg=T["panel"], fg=T["text"], font=(FONT, 9),
                         anchor="w", wraplength=900, justify="left").pack(fill="x", padx=16, pady=1)
            tk.Label(c, text="Détails du wiki Platinum Together (en anglais).", bg=T["panel"], fg=T["faint"], font=(FONT, 8),
                     anchor="w").pack(fill="x", padx=16, pady=(4, 12))

    # ---- Attaques
    def _moves(self, B, sid, sp, inf):
        ls = D.learnset(sid)
        for title, rows in (("Par niveau", [(str(lv) if lv else "Évol.", m) for lv, m in ls["lv"]]),
                            ("CT / CS", [(t, m) for t, m in ls["tm"]]),
                            ("Donneurs d'attaques", [("", m) for m in ls["tutor"]]),
                            ("Attaques œufs", [("", m) for m in ls["egg"]])):
            if not rows:
                continue
            c = card(B)
            c.pack(fill="x", pady=(0, 10))
            tk.Label(c, text=f"{title}  ({len(rows)})", bg=T["panel"], fg=T["text"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 4))
            hdr = tk.Frame(c, bg=T["panel"])
            hdr.pack(fill="x", padx=16)
            for txt, w_ in (("", 6), ("Attaque", 20), ("Type", 12), ("Catégorie", 10), ("Puiss.", 6), ("Préc.", 6), ("PP", 4)):
                tk.Label(hdr, text=txt, bg=T["panel"], fg=T["faint"], font=(FONT, 9), width=w_, anchor="w").pack(side="left")
            for k, mid in rows:
                m = D.move(mid)
                r = tk.Frame(c, bg=T["panel"])
                r.pack(fill="x", padx=16, pady=1)
                tk.Label(r, text=k, bg=T["panel"], fg=T["dim"], font=(FONT, 9), width=6, anchor="w").pack(side="left")
                nm = tk.Label(r, text=m["name"], bg=T["panel"], fg=T["text"], font=(FONT, 9), width=20, anchor="w")
                nm.pack(side="left")
                tf = tk.Frame(r, bg=T["panel"])
                tf.pack(side="left")
                tk.Label(tf, text="", bg=T["panel"], font=(FONT, 9), width=12).grid(row=0, column=0)
                if m["type"]:
                    type_badge(tf, m["type"], small=True).grid(row=0, column=0, sticky="w")
                for v, w_ in ((m["cat"], 10), (m["power"] or "—", 6), (m["acc"] or "—", 6), (m["pp"] or "—", 4)):
                    tk.Label(r, text=str(v), bg=T["panel"], fg=T["text"], font=(FONT, 9), width=w_, anchor="w").pack(side="left")
                if m["desc"]:
                    tip = m["desc"]
                    nm.bind("<Enter>", lambda e, t=tip, n=nm: n.configure(fg=T["acc1"]) or self._tip(e, t))
                    nm.bind("<Leave>", lambda e, n=nm: n.configure(fg=T["text"]) or self._tip(None, None))
            tk.Label(c, text="", bg=T["panel"]).pack(pady=2)
        tk.Label(B, text="Attaques de la version Platinum Together (survole un nom pour sa description, en anglais).", bg=T["bg"],
                 fg=T["faint"], font=(FONT, 8)).pack(anchor="w")

    def _tip(self, e, text):
        if getattr(self, "_tipw", None):
            try:
                self._tipw.destroy()
            except tk.TclError:
                pass
            self._tipw = None
        if e is None:
            return
        t = tk.Toplevel(self.w.top)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        tk.Label(t, text=text, bg=T["row_hi"], fg=T["text"], font=(FONT, 9), wraplength=360, justify="left", padx=8, pady=5).pack()
        t.geometry(f"+{e.x_root + 14}+{e.y_root + 10}")
        self._tipw = t
