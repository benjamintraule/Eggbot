"""Onglet Boîtes : l'équipe et les 36 boîtes du PC, lues dans la sauvegarde du jeu (lecture seule), comme dans Shiny Tracker.

À gauche l'équipe, au milieu la boîte (◀ ▶), à droite la fiche du Pokémon choisi : sprite animé (shiny si shiny), niveau, nature,
talent, objet tenu, Ball, Puissance Cachée, lieu / date / niveau de rencontre, dresseur, bonheur, stats avec IV et EV, attaques.
Se met à jour tout seul quand le jeu sauvegarde.
"""
import os
import time
import tkinter as tk

from . import boxes as BX
from . import data
from .anim import Animated
from .ui_common import FONT, FONT_B, GOLD, Button, Scroll, T, card, fit, type_badge

CELL = 62
BAR_COLORS = ("#f87171", "#fb923c", "#fbbf24", "#a3e635", "#4ade80")


class BoxesPage:
    def __init__(self, win):
        self.w, self.st = win, win.st
        self.box, self.sel, self.save, self._mtime = 0, ("party", 0), {}, None
        self.frame = f = tk.Frame(win.body, bg=T["bg"])
        # ---- colonne gauche : équipe + boîte
        left = tk.Frame(f, bg=T["bg"])
        left.pack(side="left", fill="y")
        # ---- recherche + filtres
        sr = tk.Frame(left, bg=T["bg"])
        sr.pack(fill="x", pady=(0, 4))
        self.q = tk.StringVar(master=win.top)
        e = tk.Entry(sr, textvariable=self.q, bg=T["row"], fg=T["text"], insertbackground=T["text"], relief="flat", font=(FONT, 10),
                     highlightthickness=1, highlightbackground=T["line"], highlightcolor=T["acc1"], width=14)
        e.pack(side="left", fill="x", expand=True, ipady=3)
        win.typing(e)
        self.q.trace_add("write", lambda *_: self._search())
        self.filt = {"shiny": False, "egg": False, "iv": 0, "nature": None, "item": False}
        self.fb = {}
        fr2 = tk.Frame(left, bg=T["bg"])
        fr2.pack(fill="x", pady=(0, 6))
        for key, lab in (("shiny", "★ Shiny"), ("egg", "Œufs"), ("iv", "IV parfaits"), ("nature", "Nature"), ("item", "Objet tenu")):
            b = Button(fr2, lab, small=True, command=lambda k=key: self._toggle(k))
            b.pack(side="left", padx=(0, 3))
            self.fb[key] = b
        self.b_clear = Button(fr2, "✕", small=True, danger=True, command=self._clear)
        nav = tk.Frame(left, bg=T["bg"])
        nav.pack(fill="x", pady=(0, 6))
        Button(nav, "◀", small=True, command=lambda: self._go(-1)).pack(side="left")
        self.l_box = tk.Label(nav, text="", bg=T["bg"], fg=T["text"], font=(FONT_B, 11))
        self.l_box.pack(side="left", fill="x", expand=True)
        Button(nav, "▶", small=True, command=lambda: self._go(1)).pack(side="left")
        row = tk.Frame(left, bg=T["bg"])
        row.pack()
        pc = tk.Frame(row, bg=T["panel"], highlightthickness=1, highlightbackground=T["line"])
        pc.pack(side="left", fill="y", padx=(0, 6))
        tk.Label(pc, text="ÉQUIPE", bg=T["panel"], fg=T["dim"], font=(FONT_B, 7)).pack(pady=(4, 2))
        self.party_cells = [self._cell(pc, ("party", i)) for i in range(6)]
        for c in self.party_cells:
            c.pack(padx=4, pady=2)
        bx = tk.Frame(row, bg=T["panel"], highlightthickness=1, highlightbackground=T["line"])
        bx.pack(side="left")
        self.bx, self.nav = bx, nav
        # résultats de la recherche (à la place de la boîte quand un filtre est actif)
        self.res = Scroll(row, bg=T["panel"])
        self.res.configure(width=6 * (CELL + 8) + 8, height=5 * (CELL + 22) + 10)
        self.res.pack_propagate(False)
        self.res_cells = []
        self.box_cells = []
        for i in range(30):
            c = self._cell(bx, ("box", i))
            c.grid(row=i // 6, column=i % 6, padx=2, pady=2)
            self.box_cells.append(c)
        self.foot = fit(tk.Label(left, text="", bg=T["bg"], fg=T["dim"], font=(FONT, 8), anchor="w"))
        self.foot.pack(fill="x", pady=(6, 0))
        tk.Label(left, text="Lu dans ta sauvegarde, sans jamais la modifier.", bg=T["bg"], fg=T["faint"], font=(FONT, 8),
                 anchor="w").pack(fill="x")
        # ---- fiche
        self.sc = Scroll(f, bg=T["bg"])
        self.sc.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.detail = self.sc.inner
        self._anim = None
        self.frame.after(4000, self._watch)

    # ------------------------------------------------------------------ cases
    def _cell(self, master, key):
        cv = tk.Canvas(master, width=CELL, height=CELL, bg=T["row"], highlightthickness=2, highlightbackground=T["row"], cursor="hand2")
        cv.key = key
        cv.bind("<Button-1>", lambda e, k=key: self._select(k))
        return cv

    def _paint(self, cv, p, selected):
        cv.delete("all")
        edge = T["acc1"] if selected else (GOLD if p and p.get("shiny") else T["row"])
        cv.configure(highlightbackground=edge, bg=T["row_hi"] if selected else T["row"])
        if not p:
            return
        if p.get("egg"):
            img = self._egg(p, CELL - 14)
            if img:
                cv.create_image(CELL / 2, CELL / 2, image=img)
                cv.img = img
            else:
                cv.create_oval(14, 12, CELL - 14, CELL - 8, fill="#f3e9c6", outline="#cbbd92")
            if p.get("shiny"):                            # l'œuf éclora shiny (PID fixé dès la Pension)
                cv.create_text(CELL - 8, 8, text="★", fill=GOLD, font=(FONT_B, 9))
            return
        img = self.w.img.get(p["sid"], CELL - 8, shiny=p.get("shiny"))
        if img:
            cv.create_image(CELL / 2, CELL / 2, image=img)
            cv.img = img
        else:
            cv.create_text(CELL / 2, CELL / 2, text="?", fill=T["faint"], font=(FONT, 16))
        if p.get("shiny"):
            cv.create_text(CELL - 8, 8, text="★", fill=GOLD, font=(FONT_B, 9))

    def _egg(self, p, size):
        """Sprite d'œuf du jeu (celui de Manaphy est différent), agrandi net."""
        key = ("egg", p.get("sid") == "MANAPHY", size)
        if key not in self.w.img.cache:
            img = None
            try:
                from PIL import Image, ImageTk
                im = Image.open(os.path.join(data.DATA_DIR, "egg_manaphy.png" if key[1] else "egg.png")).convert("RGBA")
                k = max(1, size // max(im.width, im.height))
                im = im.resize((im.width * k, im.height * k), Image.NEAREST)
                img = ImageTk.PhotoImage(im, master=self.frame)
            except Exception:
                img = None
            self.w.img.cache[key] = img
        return self.w.img.cache[key]

    def _get(self, key):
        if key[0] == "at":
            b, i = key[1], key[2]
            boxes = self.save.get("boxes") or []
            return boxes[b][i] if b < len(boxes) else None
        kind, i = key
        if kind == "party":
            party = self.save.get("party") or []
            return party[i] if i < len(party) else None
        boxes = self.save.get("boxes") or []
        return boxes[self.box][i] if self.box < len(boxes) else None

    def _select(self, key):
        self.sel = key
        if self._active():
            self._search()                               # garde les résultats, avec la case choisie en surbrillance
        else:
            self._paint_all()
        self._detail()

    def _go(self, d):
        n = len(self.save.get("boxes") or []) or 36
        self.box = (self.box + d) % n
        if self.sel[0] == "box":
            self.sel = ("box", self.sel[1])
        self._paint_all()
        self._detail()

    def _paint_all(self):
        boxes = self.save.get("boxes") or []
        cur = boxes[self.box] if self.box < len(boxes) else [None] * 30
        n = sum(1 for p in cur if p)
        self.l_box.configure(text=f"Boîte {self.box + 1}  ·  {n}/30")
        for i, c in enumerate(self.party_cells):
            self._paint(c, self._get(("party", i)), self.sel == ("party", i))
        for i, c in enumerate(self.box_cells):
            self._paint(c, cur[i] if i < len(cur) else None, self.sel == ("box", i))

    # ------------------------------------------------------------------ recherche
    NATURES = None

    def _toggle(self, k):
        f = self.filt
        if k == "iv":                                   # 0 -> 3 -> 4 -> 5 -> 6 -> 0 IV parfaits
            f["iv"] = {0: 3, 3: 4, 4: 5, 5: 6}.get(f["iv"], 0)
        elif k == "nature":
            m = tk.Menu(self.frame, tearoff=0, bg=T["panel"], fg=T["text"], activebackground=T["row_hi"], activeforeground=T["acc1"])
            m.add_command(label="Toutes", command=lambda: self._set_nature(None))
            for n in range(25):
                up, down = BX.nature_effect(n)
                short = ("PV", "Atq", "Déf", "Atq.Spé", "Déf.Spé", "Vit")
                m.add_command(label=BX.nm(202, n) + (f"  (+{short[up]} −{short[down]})" if up != down else "  (neutre)"),
                              command=lambda n=n: self._set_nature(n))
            b = self.fb["nature"]
            m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
            return
        else:
            f[k] = not f[k]
        self._search()

    def _set_nature(self, n):
        self.filt["nature"] = n
        self._search()

    def _clear(self):
        self.filt = {"shiny": False, "egg": False, "iv": 0, "nature": None, "item": False}
        self.q.set("")
        self._search()

    def _active(self):
        f = self.filt
        return bool(self.q.get().strip() or f["shiny"] or f["egg"] or f["iv"] or f["nature"] is not None or f["item"])

    def _match(self, p):
        f = self.filt
        if f["shiny"] and not p.get("shiny"):
            return False
        if f["egg"] != bool(p.get("egg")) and f["egg"]:
            return False
        if f["iv"] and sum(1 for v in p["ivs"] if v == 31) < f["iv"]:
            return False
        if f["nature"] is not None and p["nature"] != f["nature"]:
            return False
        if f["item"] and not p.get("item"):
            return False
        q = data._fold(self.q.get().strip()) if self.q.get().strip() else ""
        if q:
            sp = data.species(p["sid"]) or {}
            hay = " ".join(data._fold(x) for x in (sp.get("name", ""), sp.get("en", ""), p.get("nickname") or "",
                                                       BX.nm(392, p["item"]) if p.get("item") else ""))
            if q not in hay:
                return False
        return True

    def _search(self):
        f = self.filt
        self.fb["shiny"].set_active(f["shiny"])
        self.fb["egg"].set_active(f["egg"])
        self.fb["iv"].set_active(bool(f["iv"]))
        self.fb["iv"].configure(text=f"IV parfaits ≥ {f['iv']}" if f["iv"] else "IV parfaits")
        self.fb["nature"].set_active(f["nature"] is not None)
        self.fb["nature"].configure(text=BX.nm(202, f["nature"]) if f["nature"] is not None else "Nature")
        self.fb["item"].set_active(f["item"])
        for c in self.res_cells:
            c.destroy()
        self.res_cells = []
        if not self._active():
            self.b_clear.pack_forget()
            self.res.pack_forget()
            self.bx.pack(side="left")
            self._paint_all()
            return
        self.b_clear.pack(side="left", padx=(4, 0))
        self.bx.pack_forget()
        self.res.pack(side="left", fill="y")
        hits = []
        for b, box in enumerate(self.save.get("boxes") or []):
            for i, p in enumerate(box):
                if p and self._match(p):
                    hits.append((("at", b, i), p, f"Boîte {b + 1}"))
        for i, p in enumerate(self.save.get("party") or []):
            if self._match(p):
                hits.insert(0, (("party", i), p, "Équipe"))
        self.l_box.configure(text=f"{len(hits)} résultat{'s' if len(hits) > 1 else ''}")
        for n, (key, p, where) in enumerate(hits[:180]):
            c = tk.Frame(self.res.inner, bg=T["panel"])
            c.grid(row=n // 6, column=n % 6, padx=2, pady=2)
            cv = self._cell(c, key)
            cv.pack()
            self._paint(cv, p, self.sel == key)
            tk.Label(c, text=where, bg=T["panel"], fg=T["dim"], font=(FONT, 7)).pack()
            self.res_cells.append(c)
        if not hits:
            l = tk.Label(self.res.inner, text="Aucun Pokémon ne correspond.", bg=T["panel"], fg=T["dim"], font=(FONT, 9))
            l.grid(row=0, column=0, columnspan=6, padx=8, pady=8)
            self.res_cells.append(l)

    # ------------------------------------------------------------------ lecture de la sauvegarde
    def _watch(self):
        try:
            if not self.frame.winfo_exists():
                return
            if self.frame.winfo_ismapped():
                self.refresh()
            self.frame.after(4000, self._watch)
        except tk.TclError:
            pass

    def refresh(self, force=False):
        p = BX.save_path()
        try:
            m = os.path.getmtime(p)
        except OSError:
            m = None
        if not force and m == self._mtime and self.save:
            return
        self._mtime = m
        self.save = BX.read(p) if m else {}
        if not self.save:
            self.foot.configure(text=f"Sauvegarde introuvable ({p}). Lance le jeu et sauvegarde une fois.")
        else:
            ot = next((q.get("ot") for q in self.save["party"] if q.get("ot")), "")
            used = sum(1 for b in self.save["boxes"] if any(b))
            self.foot.configure(text=f"{ot} · {self.save['count']} Pokémon dans {used} boîtes sur {len(self.save['boxes'])} · "
                                     f"sauvegarde du jeu : {time.strftime('%d/%m %H:%M', time.localtime(self.save['saved']))}")
        if self._active():
            self._search()
        else:
            self._paint_all()
        self._detail()

    # ------------------------------------------------------------------ fiche
    def _detail(self):
        for c in self.detail.winfo_children():
            c.destroy()
        p = self._get(self.sel)
        if not p:
            tk.Label(self.detail, text="Choisis un Pokémon dans l'équipe ou dans une boîte.", bg=T["bg"], fg=T["dim"],
                     font=(FONT, 10)).pack(anchor="w", pady=20)
            return
        sid = p["sid"]
        sp = data.species(sid) or {}
        # -- en-tête
        h = card(self.detail)
        h.pack(fill="x", pady=(0, 10))
        top = tk.Frame(h, bg=T["panel"])
        top.pack(fill="x", padx=14, pady=12)
        box = tk.Canvas(top, width=132, height=132, bg=T["row"], highlightthickness=2 if p.get("shiny") else 0,
                        highlightbackground=GOLD)
        box.pack(side="left")
        if p.get("egg"):
            eimg = self._egg(p, 110)
            if eimg:
                box.create_image(66, 66, image=eimg)
                box.img = eimg
            else:
                box.create_oval(36, 30, 96, 106, fill="#f3e9c6", outline="#cbbd92")
        else:
            from .anim import CanvasImage
            self._anim = Animated(CanvasImage(box, box.create_image(66, 66)), self.w.img, size=116, shiny=bool(p.get("shiny")))
            self._anim.set(sid)
        col = tk.Frame(top, bg=T["panel"])
        col.pack(side="left", fill="x", expand=True, padx=14)
        name = (f"Œuf de {data.name(sid)}" if p.get("egg") else data.name(sid)) if sid else f"n°{p['species']}"
        nick = p.get("nickname") if p.get("nicknamed") and not p.get("egg") else ""
        star = ("   ★ ÉCLORA SHINY" if p.get("egg") else "   ★ SHINY") if p.get("shiny") else ""
        tk.Label(col, text=f"#{sp.get('dex', 0):04d}" + star, bg=T["panel"],
                 fg=GOLD if p.get("shiny") else T["dim"], font=(FONT_B, 9), anchor="w").pack(fill="x")
        fit(tk.Label(col, text=name + (f"  « {nick} »" if nick and nick.lower() != name.lower() else ""), bg=T["panel"],
                     fg=T["text"], font=(FONT_B, 18), anchor="w"), wrap=False).pack(fill="x")
        tr = tk.Frame(col, bg=T["panel"])
        tr.pack(fill="x", pady=(4, 4))
        for t in sp.get("types") or []:
            type_badge(tr, t).pack(side="left", padx=(0, 4))
        g = "" if p.get("genderless") else ("♀" if p.get("female") else "♂")
        tk.Label(tr, text=(f"   {g}" if p.get("egg") else f"   Nv {p['level']}  {g}"), bg=T["panel"], fg=T["text"], font=(FONT_B, 10)).pack(side="left")
        bt = tk.Frame(col, bg=T["panel"])
        bt.pack(fill="x", pady=(4, 0))
        if sid:
            Button(bt, "Pokédex", small=True, command=lambda: self.w.goto_dex(sid)).pack(side="left", padx=(0, 4))
            Button(bt, "Chasser ce shiny", small=True, accent=True, command=lambda: self.w.hunt(sid, "rare")).pack(side="left")
        if self.sel[0] == "party":
            where = "Équipe · place %d" % (self.sel[1] + 1)
        elif self.sel[0] == "at":
            where = f"Boîte {self.sel[1] + 1} · case {self.sel[2] + 1}"
        else:
            where = f"Boîte {self.box + 1} · case {self.sel[1] + 1}"
        tk.Label(bt, text=where, bg=T["panel"], fg=T["dim"], font=(FONT, 8)).pack(side="right")
        # -- en bref
        b = card(self.detail)
        b.pack(fill="x", pady=(0, 10))
        tk.Label(b, text="EN BREF", bg=T["panel"], fg=T["dim"], font=(FONT_B, 9), anchor="w").pack(fill="x", padx=14, pady=(10, 4))
        gr = tk.Frame(b, bg=T["panel"])
        gr.pack(fill="x", padx=14, pady=(0, 12))
        eff = p["mint"] if p.get("mint") is not None else p["nature"]            # une Aromate change l'effet, pas la nature
        up, down = BX.nature_effect(eff)
        short = ("PV", "Atq", "Déf", "Atq.Spé", "Déf.Spé", "Vit")
        nature = BX.nm(202, p["nature"]) + (f"  (+{short[up]} −{short[down]})" if up != down else "  (neutre)")
        if p.get("mint") is not None:
            nature = BX.nm(202, p["nature"]) + f"  · Aromate {BX.nm(202, eff)} (+{short[up]} −{short[down]})"
        hp_t, hp_p = BX.hidden_power(p["ivs"])
        y, m, d = p["met_date"]
        met_date = f"{d:02d}/{m:02d}/20{y:02d}" if y else "?"
        if p.get("egg"):
            ey, em, ed = p["egg_date"]
            rows = [("Éclosion dans", f"{p['egg_cycles']} cycles · ≈ {p['egg_cycles'] * 255:,} pas".replace(",", " ")),
                    ("Shiny à l'éclosion", "OUI ★" if p.get("shiny") else "non"), ("Nature", nature),
                    ("Talent", BX.nm(610, p["ability"])), ("Puissance Cachée", "{} · {}".format(*BX.hidden_power(p["ivs"]))),
                    ("Ball", BX.nm(392, p["ball"]) if p["ball"] else "?"),
                    ("Reçu à", BX.place(p["egg_loc"]) or "?"), ("Reçu le", f"{ed:02d}/{em:02d}/20{ey:02d}" if ey else "?"),
                    ("Dresseur", f"{p['ot']} · ID {p['tid']:05d}"), ("IV parfaits", f"{sum(1 for v in p['ivs'] if v == 31)} / 6")]
        else:
            rows = None
        rows = rows or [("Niveau", str(p["level"])), ("Nature", nature),
                ("Talent", BX.nm(610, p["ability"])), ("Objet tenu", BX.nm(392, p["item"]) if p["item"] else "aucun"),
                ("Ball", BX.nm(392, p["ball"]) if p["ball"] else "?"), ("Puissance Cachée", f"{hp_t} · {hp_p}"),
                ("Rencontré à", BX.place(p["met_loc"]) or (BX.place(p["egg_loc"]) + " (œuf)")),
                ("Rencontré le", f"{met_date} · Nv {p['met_level']}" if p["met_level"] else f"{met_date} (éclos)"),
                ("Dresseur", f"{p['ot']} · ID {p['tid']:05d}"), ("Bonheur", f"{p['friendship']} / 255")]
        for i, (k, v) in enumerate(rows):
            c = tk.Frame(gr, bg=T["panel"])
            c.grid(row=i // 2, column=i % 2, sticky="nsew", pady=3)
            gr.columnconfigure(i % 2, weight=1, uniform="b")
            tk.Label(c, text=k, bg=T["panel"], fg=T["dim"], font=(FONT, 8), anchor="w").pack(fill="x")
            fit(tk.Label(c, text=v, bg=T["panel"], fg=T["text"], font=(FONT_B, 10), anchor="w"), wrap=False).pack(fill="x")
        # -- stats, IV, EV
        s = card(self.detail)
        s.pack(fill="x", pady=(0, 10))
        hd = tk.Frame(s, bg=T["panel"])
        hd.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(hd, text="STATS", bg=T["panel"], fg=T["dim"], font=(FONT_B, 9)).pack(side="left")
        tk.Label(hd, text="EV", bg=T["panel"], fg=T["dim"], font=(FONT_B, 8), width=4).pack(side="right")
        tk.Label(hd, text="IV", bg=T["panel"], fg=T["dim"], font=(FONT_B, 8), width=4).pack(side="right")
        for k in range(6):
            r = tk.Frame(s, bg=T["panel"])
            r.pack(fill="x", padx=14, pady=1)
            mark = " ▲" if k == up and up != down else (" ▼" if k == down and up != down else "")
            col = T["red"] if mark == " ▲" else ("#60a5fa" if mark == " ▼" else T["text"])
            tk.Label(r, text=BX.STAT_KEYS[k] + mark, bg=T["panel"], fg=col, font=(FONT, 9), width=12, anchor="w").pack(side="left")
            v = p["stats"][k] if not p.get("egg") else p["ivs"][k] * 13
            tk.Label(r, text=str(v) if not p.get("egg") else "", bg=T["panel"], fg=T["text"], font=(FONT_B, 10), width=4, anchor="e").pack(side="left", padx=(0, 8))
            ev, iv = p["evs"][k], p["ivs"][k]
            tk.Label(r, text=str(ev), bg=T["panel"], fg=T["dim"], font=(FONT, 9), width=4).pack(side="right")
            tk.Label(r, text=str(iv), bg=T["panel"], fg=GOLD if iv == 31 else T["text"], font=(FONT_B, 9), width=4).pack(side="right")
            cv = tk.Canvas(r, height=10, bg=T["panel"], highlightthickness=0)
            cv.pack(side="left", fill="x", expand=True)
            colr = BAR_COLORS[min(4, iv // 7)]
            cv.bind("<Configure>", lambda e, c=cv, v=v, cl=colr: (c.delete("all"), c.create_rectangle(0, 1, e.width, 9, fill=T["track"], outline=""),
                                                                    c.create_rectangle(0, 1, e.width * min(1, v / 400), 9, fill=cl, outline="")))
        tot = sum(p["stats"])
        fit(tk.Label(s, text=(f"IV {sum(p['ivs'])}/186 · la barre montre les IV (œuf)" if p.get("egg") else
                              f"Total {tot} · IV {sum(p['ivs'])}/186 · EV {sum(p['evs'])}/510" +
                              ("" if p.get("stats_game") else " · stats calculées (Pokémon en boîte)")), bg=T["panel"], fg=T["dim"],
                     font=(FONT, 8), anchor="w")).pack(fill="x", padx=14, pady=(6, 12))
        # -- attaques
        a = card(self.detail)
        a.pack(fill="x", pady=(0, 10))
        tk.Label(a, text="ATTAQUES", bg=T["panel"], fg=T["dim"], font=(FONT_B, 9), anchor="w").pack(fill="x", padx=14, pady=(10, 4))
        mg = tk.Frame(a, bg=T["panel"])
        mg.pack(fill="x", padx=14, pady=(0, 12))
        for i, (mv, pp) in enumerate(zip(p["moves"], p["pp"])):
            if not mv:
                continue
            c = tk.Frame(mg, bg=T["row"])
            c.grid(row=i // 2, column=i % 2, sticky="nsew", padx=2, pady=2)
            mg.columnconfigure(i % 2, weight=1, uniform="m")
            fit(tk.Label(c, text=BX.nm(647, mv), bg=T["row"], fg=T["text"], font=(FONT_B, 10), anchor="w"), wrap=False).pack(
                side="left", fill="x", expand=True, padx=8, pady=6)
            tk.Label(c, text=f"PP {pp}", bg=T["row"], fg=T["dim"], font=(FONT, 8)).pack(side="right", padx=8)
