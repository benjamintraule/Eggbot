"""Onglet Carte, comme Shiny Tracker : 4 vues (Grande carte, Grottes, Ruines, Zones à part). Molette = zoom autour de la souris, glisser
= déplacer. Grande carte = images de la minimap du jeu ; les autres vues = chaque étage / salle posé sur une planche (layers.py).
Clic sur une route, une ville, un étage : ses Pokémon par méthode (taux matin / jour / nuit, Poké Radar), ses herbes rares du jour,
ses objets. Clic sur une pastille de grotte de la grande carte = on entre dedans. Sprites des herbes rares posés sur leurs vraies cases
(◀ ▶ = autre jour). Clic sur un Pokémon = sa fiche Pokédex."""
import datetime
import os
import tkinter as tk

from . import data
from . import layers
from . import maprender
from . import raregrass
from .ui_common import (FONT, FONT_B, GOLD, Button, T, fmt_day)

try:
    from PIL import ImageTk
except Exception:
    ImageTk = None

ZMIN, ZMAX = 0.4, 24.0
ENTRANCE_COLORS = {"cave": "#d97706", "ruins": "#8b5cf6", "side": "#16a34a"}       # comme Shiny Tracker
LAYER_BG = "#11121a"


class MapPage:
    def __init__(self, win):
        self.w, self.st = win, win.st
        self.frame = f = tk.Frame(win.body, bg=T["bg"])
        self.day = raregrass.paris_today()
        self.grids = {"over": maprender.type_grid(maprender_path())}
        for k in layers.KEYS:
            self.grids[k] = layers.grid(k)
        self.mm = _minimap(self.grids["over"])            # vraie carte du jeu (images de sa minimap), comme Shiny Tracker
        self.layer = "over"
        self.views = {}                                   # vue -> (cx, cy, z) mémorisés
        self._fitted = set()
        self.sel = None              # ("zone", id) grande carte · ("part", zone) étage · ("marker", groupe)
        self.hover = None
        self.only_radar = False
        self.show_extra = True
        self.show_rare = True
        self._drag = None
        self._job = None
        self.photo = None
        self._spr = {}
        self._mons = []
        self.cx = self.cy = 0.0
        self.z = 1.0
        # ---- panneau de droite
        side = tk.Frame(f, bg=T["panel"], width=430, highlightthickness=1, highlightbackground=T["line"])
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        # petit écran : le panneau de droite rétrécit pour laisser de la place à la carte
        f.bind("<Configure>", lambda e: side.configure(width=int(max(300, min(430, e.width * 0.36)))), add="+")
        # ---- carte
        wrap = tk.Frame(f, bg=T["bg"])
        wrap.pack(side="left", fill="both", expand=True, padx=(0, 10))
        bar = tk.Frame(wrap, bg=T["bg"])
        bar.pack(fill="x", pady=(0, 4))
        self.lbtns = {}
        for k in ("over",) + layers.KEYS:
            b = Button(bar, layers.NAMES[k], small=True, command=lambda k=k: self.set_layer(k))
            b.pack(side="left", padx=(0, 3))
            self.lbtns[k] = b
        Button(bar, "Ajuster", small=True, command=self.fit).pack(side="right")
        Button(bar, "−", small=True, command=lambda: self.zoom_at(0.8)).pack(side="right", padx=2)
        Button(bar, "+", small=True, command=lambda: self.zoom_at(1.25)).pack(side="right")
        bar2 = tk.Frame(wrap, bg=T["bg"])
        bar2.pack(fill="x", pady=(0, 6))
        self.q = tk.StringVar(master=win.top)
        e = tk.Entry(bar2, textvariable=self.q, bg=T["row"], fg=T["text"], insertbackground=T["text"], relief="flat", width=20,
                     font=(FONT, 10), highlightthickness=1, highlightbackground=T["line"], highlightcolor=T["acc1"])
        e.pack(side="left", ipady=3)
        win.typing(e)
        e.bind("<Return>", lambda ev: self._search())
        Button(bar2, "Chercher", small=True, command=self._search).pack(side="left", padx=4)
        # herbes rares + date : sur la même ligne que la recherche si la place le permet, sinon sur une ligne à elle
        rbox = tk.Frame(wrap, bg=T["bg"])
        self.b_rare = Button(rbox, "✿ Herbes rares", small=True, command=self._toggle_rare)
        self.b_rare.pack(side="left", padx=(0, 2))
        Button(rbox, "◀", small=True, command=lambda: self.set_day(self.day - datetime.timedelta(1), sync=True)).pack(side="left")
        self.l_day = tk.Label(rbox, text="", bg=T["bg"], fg=T["text"], font=(FONT_B, 9))
        self.l_day.pack(side="left", padx=6)
        Button(rbox, "▶", small=True, command=lambda: self.set_day(self.day + datetime.timedelta(1), sync=True)).pack(side="left")
        self._rbox_mode = None

        def place_rbox(width):
            mode = "inline" if width >= 700 else "row"
            if mode == self._rbox_mode:
                return
            self._rbox_mode = mode
            rbox.pack_forget()
            if mode == "inline":
                rbox.pack(in_=bar2, side="left", padx=(10, 0))
            else:
                rbox.pack(fill="x", pady=(0, 6), after=bar2)
        wrap.bind("<Configure>", lambda e: place_rbox(e.width), add="+")
        place_rbox(800)
        self.cv = tk.Canvas(wrap, bg="#26608c", highlightthickness=1, highlightbackground=T["line"], cursor="fleur")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self._first_fit())
        self.cv.bind("<Motion>", self._motion)
        self.cv.bind("<Leave>", lambda e: self._set_hover(None))
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._dragging)
        self.cv.bind("<ButtonRelease-1>", self._release)
        self.cv.bind("<Double-Button-1>", self._double)
        self.cv.bind("<MouseWheel>", self._wheel)                          # Windows
        self.cv._wheel_own = True                                           # la molette zoome ici (pas de défilement)
        self.cv.bind("<Button-4>", lambda e: self.zoom_at(1.25, e.x, e.y))  # Linux
        self.cv.bind("<Button-5>", lambda e: self.zoom_at(0.8, e.x, e.y))
        opts = tk.Frame(side, bg=T["panel"])
        opts.pack(fill="x", padx=12, pady=(10, 0))
        self.b_radar = Button(opts, "Poké Radar seulement", small=True, command=self._toggle_radar)
        self.b_radar.pack(side="left", padx=(0, 4))
        self.b_extra = Button(opts, "Pokémon modernes", small=True, command=self._toggle_extra)
        self.b_extra.pack(side="left")
        self.text = tk.Text(side, bg=T["panel"], fg=T["text"], relief="flat", wrap="word", font=(FONT, 10), cursor="arrow",
                            padx=12, pady=8, highlightthickness=0, spacing1=1, spacing3=1)
        self.text.pack(fill="both", expand=True)
        t = self.text
        t.tag_configure("h1", font=(FONT_B, 15), foreground=T["text"], spacing3=2)
        t.tag_configure("sub", font=(FONT, 9), foreground=T["faint"])
        t.tag_configure("h2", font=(FONT_B, 10), foreground=T["acc1"], spacing1=10, spacing3=3)
        t.tag_configure("rare", font=(FONT_B, 10), foreground="#4ade80", spacing1=8, spacing3=3)
        t.tag_configure("dim", foreground=T["dim"], font=(FONT, 9))
        t.tag_configure("gold", foreground=GOLD, font=(FONT_B, 9))
        t.tag_configure("radar", foreground="#f472b6", font=(FONT_B, 9))
        t.tag_configure("item", foreground=T["text"], font=(FONT, 9))
        t.tag_configure("target", background=T["row_hi"])
        t._imgs = []
        self._intro()

    # ================================================================== vues
    @property
    def grid(self):
        return self.grids[self.layer]

    def set_layer(self, key, box=None):
        """Change de vue. box = (x0, y0, x1, y1) à cadrer (cases de la vue)."""
        if key != self.layer:
            self.views[self.layer] = (self.cx, self.cy, self.z)
            self.layer = key
            self.hover = None
            if key in self.views:
                self.cx, self.cy, self.z = self.views[key]
            else:
                self.fit(redraw=False)
        if box:
            self.frame_box(*box)
        for k, b in self.lbtns.items():
            b.set_active(k == key)
        self.cv.configure(bg="#26608c" if key == "over" else LAYER_BG)
        self.redraw()

    def frame_box(self, x0, y0, x1, y1, margin=1.15):
        cw, ch = max(50, self.cv.winfo_width()), max(50, self.cv.winfo_height())
        self.z = max(ZMIN, min(ZMAX, min(cw / ((x1 - x0) * margin), ch / ((y1 - y0) * margin))))
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2

    def _first_fit(self):
        if self.layer not in self._fitted and self.cv.winfo_width() > 50:
            self._fitted.add(self.layer)
            self.fit()
        else:
            self.redraw()

    def fit(self, redraw=True):
        H, W = self.grid.shape
        self.frame_box(0, 0, W, H, margin=1.02)
        if redraw:
            self.redraw()

    def to_screen(self, x, y):
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        return (x - self.cx) * self.z + cw / 2, (y - self.cy) * self.z + ch / 2

    def to_map(self, sx, sy):
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        return (sx - cw / 2) / self.z + self.cx, (sy - ch / 2) / self.z + self.cy

    def center_on(self, x, y, z=None):
        if z:
            self.z = max(ZMIN, min(ZMAX, z))
        self.cx, self.cy = x, y
        self.redraw()

    def zoom_at(self, k, sx=None, sy=None):
        if sx is None:
            sx, sy = self.cv.winfo_width() / 2, self.cv.winfo_height() / 2
        mx, my = self.to_map(sx, sy)
        nz = max(ZMIN, min(ZMAX, self.z * k))
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        self.cx, self.cy = mx - (sx - cw / 2) / nz, my - (sy - ch / 2) / nz        # le point sous la souris ne bouge pas
        self.z = nz
        self.redraw()

    def _wheel(self, e):
        self.zoom_at(1.25 if e.delta > 0 else 0.8, e.x, e.y)

    def _press(self, e):
        self._drag = (e.x, e.y, self.cx, self.cy, False)

    def _dragging(self, e):
        if not self._drag:
            return
        x0, y0, cx0, cy0, moved = self._drag
        if not moved and abs(e.x - x0) + abs(e.y - y0) < 5:
            return
        self._drag = (x0, y0, cx0, cy0, True)
        self.cx, self.cy = cx0 - (e.x - x0) / self.z, cy0 - (e.y - y0) / self.z
        self.redraw()

    def _release(self, e):
        d, self._drag = self._drag, None
        if d and d[4]:
            return
        hit = self._hit(e.x, e.y)
        if hit and hit[0] == "mon":
            self.w.goto_dex(hit[1])
        elif hit and hit[0] == "ent":
            self.enter_at(layers.entrances()[hit[1]])
        elif hit and hit[0] == "marker":
            self.enter(hit[1])
        elif hit:
            self.select(hit)

    def _double(self, e):
        """Double-clic sur une zone de la grande carte qui cache une grotte / une forêt : on entre dedans."""
        hit = self._hit(e.x, e.y)
        if hit and hit[0] == "zone":
            mx, my = self.to_map(e.x, e.y)
            ens = [en for en in layers.entrances() if data.zone_at(en["x"], en["y"]) == hit[1]]
            if ens:
                return self.enter_at(min(ens, key=lambda en: (en["x"] - mx) ** 2 + (en["y"] - my) ** 2))
            for grp in self._markers_in_zone(hit[1]):
                return self.enter(grp)

    def enter_at(self, en):
        """Passe une porte : la vue de l'intérieur, centrée sur l'endroit où l'on arrive, étage sélectionné."""
        self.set_layer(en["layer"])
        part = next((p for p in layers.layer(en["layer"])["parts"] if p["zone"] == en["zone"]), None)
        if part:                                        # tout l'étage où l'on arrive, cadré
            self.frame_box(part["x"], part["y"], part["x"] + part["w"], part["y"] + part["h"], margin=1.25)
            self.z = min(self.z, 14)
        else:
            self.center_on(en["lx"] + 0.5, en["ly"] + 0.5, 6)
        self.select(("part", en["zone"]))

    def enter(self, group_en):
        """Entre dans un lieu à part (grotte, ruines, forêt...) : sa vue, cadrée sur lui."""
        found = layers.place_box(group_en)
        if not found:
            areas = data.places_for_marker(group_en)
            if areas:
                return self.select(("marker", group_en))
            return
        key, (name, x0, y0, x1, y1) = found
        self.set_layer(key, box=(x0, y0, x1, y1))
        parts = [p for p in layers.layer(key)["parts"] if x0 <= p["x"] < x1 and y0 <= p["y"] < y1]
        entry = [p for p in parts if data.areas_for_zone(p["zone"])]
        if entry:
            self.select(("part", entry[0]["zone"]))

    def redraw(self):
        if self._job is None:
            self._job = self.cv.after_idle(self._draw)

    # ================================================================== dessin
    def _draw(self):
        self._job = None
        try:
            self._draw_all()
        except Exception as e:                           # une erreur de dessin ne doit jamais figer la carte
            try:
                self.cv.create_text(10, 10, text=f"(erreur de dessin : {e!r})", anchor="nw", fill="#f87171", font=(FONT, 8))
            except tk.TclError:
                pass

    def _draw_all(self):
        cv = self.cv
        cw, ch = cv.winfo_width(), cv.winfo_height()
        if cw < 20 or ImageTk is None:
            return
        x0, y0 = self.to_map(0, 0)
        x1, y1 = self.to_map(cw, ch)
        img = None
        if self.layer == "over":
            try:
                img = self.mm.render(x0, y0, x1, y1, cw, ch) if self.mm else None
            except Exception:                            # jamais de carte figée : la carte dessinée prend le relais
                img = None
            if img is None:                              # carte du jeu absente ou pas encore prête : carte dessinée en attendant
                img = maprender.render(self.grid, x0, y0, x1, y1, cw, ch)
                if self.mm and self.mm.available and not self.mm.ready and not self.mm.error:
                    self.mm.prepare()
                    self.cv.after(700, self.redraw)
        else:
            img = maprender.render(self.grid, x0, y0, x1, y1, cw, ch, bg=maprender.VOID)
        self.photo = ImageTk.PhotoImage(img, master=cv)
        cv.delete("all")
        cv.create_image(0, 0, image=self.photo, anchor="nw")
        self._mons = []
        if self.layer == "over":
            self._draw_over(cw, ch)
        else:
            self._draw_layer(cw, ch)
        if self.show_rare:
            self._draw_rare(cw, ch)
        if self.hover and self.hover[0] != "mon":
            txt = self._label(self.hover)
            if txt:
                cv.create_rectangle(8, 8, 16 + 7.4 * len(txt), 32, fill=T["panel"], outline=T["line"])
                cv.create_text(12, 20, text=txt, anchor="w", fill=T["text"], font=(FONT_B, 10))
        hint = "molette = zoom, glisser = déplacer" + ("  ·  clic sur une pastille = entrer" if self.layer == "over" else "")
        cv.create_text(cw - 8, ch - 8, text=f"×{self.z:.1f}  ·  {hint}", anchor="se", fill="#dbe8f5", font=(FONT, 8))

    def _chunk_rect(self, kx, ky, col, wd):
        c = data.load()["grid"]["chunk"]
        ax, ay = self.to_screen(kx * c, ky * c)
        bx, by = self.to_screen((kx + 1) * c, (ky + 1) * c)
        self.cv.create_rectangle(ax, ay, bx, by, outline=col, width=wd)

    def _draw_over(self, cw, ch):
        cv = self.cv
        tzones, tmarkers = self._target_spots()
        for z in tzones:
            for kx, ky in data.zone_chunks(z):
                self._chunk_rect(kx, ky, GOLD, 2)
        for which, col, wd in ((self.hover, "#ffffff", 1), (self.sel, T["acc2"], 3)):
            if which and which[0] == "zone":
                for kx, ky in data.zone_chunks(which[1]):
                    self._chunk_rect(kx, ky, col, wd)
        for z, (mx, my, name, town) in _zone_labels().items():
            if not town and self.z < 1.6:
                continue
            sx, sy = self.to_screen(mx, my)
            if -80 < sx < cw + 80 and -20 < sy < ch + 20:
                self._outlined(sx, sy, name, (FONT_B, 9 if town else 8))
        # entrées des lieux à part, sur leur vraie porte (orange = grotte, violet = ruines, vert = zone à part) ; clic = entrer.
        # Pastille verte : herbes rares du jour à l'intérieur. Les lieux sans porte sur la grande carte gardent une pastille ronde.
        rare_in = self._rare_counts_by_group()
        r = max(6, min(13, 3.2 * self.z))
        badge_done = set()
        for i, en in enumerate(layers.entrances()):
            sx, sy = self.to_screen(en["x"], en["y"])
            if not (-20 < sx < cw + 20 and -20 < sy < ch + 20):
                continue
            hov = self.hover == ("ent", i)
            col = ENTRANCE_COLORS.get(en["layer"], "#999")
            gold = en["group"] in tmarkers
            cv.create_oval(sx - r, sy - r, sx + r, sy + r, fill=col, outline=GOLD if gold else ("#ffffff" if not hov else T["acc2"]),
                           width=3 if (gold or hov) else 1.5)
            a = r * 0.5                                  # petite arche (porte)
            cv.create_arc(sx - a, sy - a, sx + a, sy + a * 1.2, start=0, extent=180, style="arc", outline="#ffffff", width=max(1.5, r / 5))
            cv.create_line(sx - a, sy + 0.1 * a, sx - a, sy + a * 0.9, fill="#ffffff", width=max(1.5, r / 5))
            cv.create_line(sx + a, sy + 0.1 * a, sx + a, sy + a * 0.9, fill="#ffffff", width=max(1.5, r / 5))
            n = rare_in.get(en["group"])
            if n and en["group"] not in badge_done:
                badge_done.add(en["group"])
                cv.create_oval(sx + r - 6, sy - r - 6, sx + r + 8, sy - r + 8, fill="#16a34a", outline="#ffffff")
                cv.create_text(sx + r + 1, sy - r + 1, text=str(n), fill="#ffffff", font=(FONT_B, 7))
            if hov or (self.z >= 3 and en["group"] not in badge_done):
                m = data.load()["markers"].get(en["group"])
                self._outlined(sx, sy + r + 9, m["name"] if m else en["group"], (FONT_B, 8))
        with_door = layers.groups_with_entrance()
        rr = max(6, min(12, 4 * self.z))
        for grp, m in data.load()["markers"].items():
            if grp in with_door or not (layers.place_box(grp) or data.places_for_marker(grp)):
                continue
            sx, sy = self.to_screen(m["x"], m["y"])
            if not (-20 < sx < cw + 20 and -20 < sy < ch + 20):
                continue
            hov = self.hover == ("marker", grp)
            fill = ENTRANCE_COLORS.get(layers.KIND_LAYER.get(m["kind"], ""), "#777")
            cv.create_oval(sx - rr, sy - rr, sx + rr, sy + rr, fill=fill, outline=GOLD if grp in tmarkers else ("#ffffff" if not hov else T["acc2"]),
                           width=3 if (grp in tmarkers or hov) else 1.5)
            n = rare_in.get(grp)
            if n:
                cv.create_oval(sx + rr - 6, sy - rr - 6, sx + rr + 8, sy - rr + 8, fill="#16a34a", outline="#ffffff")
                cv.create_text(sx + rr + 1, sy - rr + 1, text=str(n), fill="#ffffff", font=(FONT_B, 7))
            if self.z >= 2.5 or hov:
                self._outlined(sx, sy + rr + 9, m["name"], (FONT_B, 8))

    def _draw_layer(self, cw, ch):
        cv = self.cv
        L = layers.layer(self.layer)
        tz = self._target_parts()
        # cadres des lieux + leur nom
        for name, x0, y0, x1, y1 in L["places"]:
            ax, ay = self.to_screen(x0, y0)
            bx, by = self.to_screen(x1, y1)
            cv.create_rectangle(ax, ay, bx, by, outline="#6b7280", width=1)
            m = data.load()["markers"].get(name)
            self._outlined((ax + bx) / 2, ay - 9, m["name"] if m else name, (FONT_B, 10 if self.z < 3 else 11))
        # chemins entre étages
        for line in L["links"]:
            pts = []
            for i in range(0, len(line) - 1, 2):
                pts += list(self.to_screen(line[i] + 0.5, line[i + 1] + 0.5))
            if len(pts) >= 4:
                cv.create_line(*pts, fill="#60a5fa", dash=(2, 4), width=2)
        # étages : survol, sélection, cible
        for p in L["parts"]:
            on = self.sel == ("part", p["zone"])
            hov = self.hover == ("part", p["zone"])
            if on or hov or p["zone"] in tz:
                ax, ay = self.to_screen(p["x"], p["y"])
                bx, by = self.to_screen(p["x"] + p["w"], p["y"] + p["h"])
                cv.create_rectangle(ax - 2, ay - 2, bx + 2, by + 2, outline=T["acc2"] if on else (GOLD if p["zone"] in tz else "#ffffff"),
                                    width=3 if on else 2)
        # portes et objets
        if self.z >= 0.9:
            for x, y, w, h, outside in L["doors"]:
                ax, ay = self.to_screen(x, y)
                bx, by = self.to_screen(x + w, y + h)
                if bx - ax < 5:                          # vue lointaine : un point
                    cx_, cy_ = (ax + bx) / 2, (ay + by) / 2
                    ax, ay, bx, by = cx_ - 2.5, cy_ - 2.5, cx_ + 2.5, cy_ + 2.5
                col = "#78cc7e" if outside else "#6fb6e0"
                self._rounded(ax + 0.5, ay + 0.5, bx - 0.5, by - 0.5, max(1, (bx - ax) / 5), col, "#1f2430")
            if self.z >= 2:
                rr = max(3, min(7, self.z * 0.38))
                for x, y, _z, _name, _need in L["items"]:          # objets : petites Poké Balls
                    sx, sy = self.to_screen(x + 0.5, y + 0.5)
                    cv.create_arc(sx - rr, sy - rr, sx + rr, sy + rr, start=0, extent=180, fill="#e5484d", outline="#1f2430")
                    cv.create_arc(sx - rr, sy - rr, sx + rr, sy + rr, start=180, extent=180, fill="#f4f4f5", outline="#1f2430")
                    cv.create_line(sx - rr, sy, sx + rr, sy, fill="#1f2430")
        # noms des étages
        if self.z >= 1.4:
            for p in L["parts"]:
                sx, sy = self.to_screen(p["x"] + 1, p["y"] - 0.5)
                if -100 < sx < cw + 50 and -20 < sy < ch + 20:
                    self._outlined(sx, sy - 5, layers.part_label(p["zone"]), (FONT_B, 8), anchor="w")

    def _rounded(self, x0, y0, x1, y1, r, fill, outline):
        r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        self.cv.create_polygon(pts, smooth=True, fill=fill, outline=outline, width=1.5)

    def _outlined(self, x, y, text, fnt, anchor="center"):
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            self.cv.create_text(x + dx, y + dy, text=text, fill="#0b1420", font=fnt, anchor=anchor)
        self.cv.create_text(x, y, text=text, fill="#ffffff", font=fnt, anchor=anchor)

    # ---- herbes rares : sur leurs vraies cases, dans la bonne vue
    def _rare_spots(self):
        """[(vue, x, y, espèce, nb de cases, zone, index du lieu)] pour le jour choisi (une touffe = un sprite)."""
        key = ("spots", self.day)
        if key in self._spr:
            return self._spr[key]
        out = []
        for i, p in enumerate(raregrass.day(self.day)["places"]):
            if not p["cells"]:
                continue
            if p["map"] == 0:
                for x, y, sid, n in raregrass.clusters(p):
                    out.append(("over", x, y, sid, n, data.zone_at(x, y), i))
                continue
            moved = []
            for x, y, sid in p["cells"]:
                loc = layers.locate(p["map"], x, y)
                if loc:
                    moved.append((loc, sid))
            groups = []
            for (lk, lx, ly, zone), sid in moved:
                for g in groups:
                    if g[0] == lk and g[3] == sid and abs(g[1] / g[5] - lx) <= 4 and abs(g[2] / g[5] - ly) <= 4:
                        g[1] += lx
                        g[2] += ly
                        g[5] += 1
                        break
                else:
                    groups.append([lk, lx, ly, sid, zone, 1])
            out += [(g[0], g[1] / g[5], g[2] / g[5], g[3], g[5], g[4], i) for g in groups]
        self._spr[key] = out
        return out

    def _rare_counts_by_group(self):
        """Nombre de cases d'herbe rare dans chaque lieu à part (pour la pastille verte de la grande carte)."""
        out = {}
        for lk, x, y, sid, n, zone, i in self._rare_spots():
            if lk == "over":
                continue
            for name, x0, y0, x1, y1 in layers.layer(lk)["places"]:
                if x0 <= x <= x1 and y0 <= y <= y1:
                    out[name] = out.get(name, 0) + n
        return out

    def _draw_rare(self, cw, ch):
        cv = self.cv
        dex = self.st.dex()
        size = 26 if self.z < 1.5 else (34 if self.z < 4 else 44)
        tgt = self.st.hunt.get("target")
        dayd = raregrass.day(self.day)
        if self.layer == "over" and self.z >= 5:                 # les cases rares elles-mêmes
            for p in dayd["places"]:
                if p["map"] == 0:
                    for x, y, _sid in p["cells"]:
                        ax, ay = self.to_screen(x, y)
                        cv.create_rectangle(ax, ay, ax + self.z, ay + self.z, outline="#facc15", width=2)
        elif self.layer != "over" and self.z >= 3:
            for p in dayd["places"]:
                if p["map"] != 0:
                    for x, y, _sid in p["cells"]:
                        loc = layers.locate(p["map"], x, y)
                        if loc and loc[0] == self.layer:
                            ax, ay = self.to_screen(loc[1], loc[2])
                            cv.create_rectangle(ax, ay, ax + self.z, ay + self.z, outline="#facc15", width=2)
        for lk, x, y, sid, n, zone, i in self._rare_spots():
            if lk != self.layer:
                continue
            sx, sy = self.to_screen(x + 0.5, y + 0.5)
            if not (-40 < sx < cw + 40 and -40 < sy < ch + 40):
                continue
            img = self._sprite(sid, size)
            ring = GOLD if sid == tgt else ("#4ade80" if sid in dex else "#ffffff")
            cv.create_oval(sx - size / 2, sy - size / 2, sx + size / 2, sy + size / 2, fill="#1d2a44", outline=ring, width=2)
            if img:
                cv.create_image(sx, sy, image=img)
            bx, by = sx + size / 2 - 3, sy - size / 2 + 3
            cv.create_oval(bx - 8, by - 8, bx + 8, by + 8, fill="#facc15", outline="#7c5a00")
            cv.create_text(bx, by, text=str(n), fill="#1d1a0e", font=(FONT_B, 7))
            self._mons.append((sx, sy, size / 2, sid, i))

    def _sprite(self, sid, size):
        key = (sid, size)
        if key not in self._spr:
            self._spr[key] = self.w.img.get(sid, size - 6, shiny=False)
        return self._spr[key]

    def _target_spots(self):
        tgt = self.st.hunt.get("target")
        tz, tm = set(), set()
        if tgt:
            for area, _m in data.where(tgt):
                p = data.load()["places"].get(area) or {}
                tz.update(p.get("chunk_zones") or [])
                if p.get("marker"):
                    tm.add(p["marker"])
        return tz, tm

    def _target_parts(self):
        tgt = self.st.hunt.get("target")
        out = set()
        if tgt:
            for area, _m in data.where(tgt):
                out.update((data.load()["places"].get(area) or {}).get("zones") or [])
        return out

    def _markers_in_zone(self, zone):
        c = data.load()["grid"]["chunk"]
        chunks = set(data.zone_chunks(zone))
        return [g for g, m in data.load()["markers"].items() if (int(m["x"]) // c, int(m["y"]) // c) in chunks and layers.place_box(g)]

    def _label(self, what):
        if what[0] == "zone":
            nm = data.load()["zone_names"].get(what[1], "")
            return nm + ("" if data.places_for_zone(what[1]) else "  (pas de Pokémon sauvage)")
        if what[0] == "marker":
            m = data.load()["markers"].get(what[1])
            return (m["name"] + "  — clic pour entrer") if m else ""
        if what[0] == "ent":
            en = layers.entrances()[what[1]]
            m = data.load()["markers"].get(en["group"])
            return f"{m['name'] if m else en['group']} : {layers.part_label(en['zone'])}  — clic pour entrer"
        if what[0] == "part":
            names = [data.load()["places"][a]["name"] for a in data.areas_for_zone(what[1])]
            return names[0] if names else data.load()["zone_names"].get(what[1], "")
        return ""

    def _hit(self, ex, ey):
        for sx, sy, r, sid, _i in reversed(self._mons):
            if (ex - sx) ** 2 + (ey - sy) ** 2 <= r * r:
                return ("mon", sid)
        mx, my = self.to_map(ex, ey)
        if self.layer == "over":
            r = max(8, min(15, 3.6 * self.z))
            for i, en in enumerate(layers.entrances()):
                sx, sy = self.to_screen(en["x"], en["y"])
                if (ex - sx) ** 2 + (ey - sy) ** 2 <= r * r:
                    return ("ent", i)
            rr = max(8, min(14, 5 * self.z))
            with_door = layers.groups_with_entrance()
            for grp, m in data.load()["markers"].items():
                if grp in with_door or not (layers.place_box(grp) or data.places_for_marker(grp)):
                    continue
                sx, sy = self.to_screen(m["x"], m["y"])
                if (ex - sx) ** 2 + (ey - sy) ** 2 <= rr * rr:
                    return ("marker", grp)
            z = data.zone_at(mx, my)
            return ("zone", z) if z else None
        p = layers.part_at(self.layer, mx, my)
        return ("part", p["zone"]) if p else None

    def _set_hover(self, h):
        if h != self.hover:
            self.hover = h
            self.cv.configure(cursor="hand2" if h and h[0] in ("mon", "marker", "part", "ent") else "fleur")
            self.redraw()

    def _motion(self, e):
        if not self._drag:
            self._set_hover(self._hit(e.x, e.y))

    # ================================================================== sélection
    def select(self, what):
        self.sel = what
        self.redraw()
        self._panel()

    def select_area(self, area):
        self._fitted.update(layers.KEYS)                             # idem : pas de « vue d'ensemble » qui écrase le centrage
        self._fitted.add("over")
        p = data.load()["places"].get(area) or {}
        if p.get("chunk_zones"):
            if self.layer != "over":
                self.set_layer("over")
            z = p["chunk_zones"][0]
            ch = data.zone_chunks(z)
            if ch:
                c = data.load()["grid"]["chunk"]
                self.center_on(sum(k[0] for k in ch) / len(ch) * c + c / 2, sum(k[1] for k in ch) / len(ch) * c + c / 2, max(self.z, 3))
            return self.select(("zone", z))
        for zone in p.get("zones") or []:
            for key in layers.KEYS:
                parts = layers.parts_of_zone(key, zone)
                if parts:
                    q = parts[0]
                    self.set_layer(key)
                    self.center_on(q["x"] + q["w"] / 2, q["y"] + q["h"] / 2, max(self.z, 4))
                    return self.select(("part", zone))
        if p.get("marker"):
            self.enter(p["marker"])

    def select_rare(self, idx, want_sid=None):
        """Centre et zoome la carte sur une touffe d'herbes rares (index dans raregrass.day()["places"]) ; si l'espèce est donnée,
        sur la touffe de CE Pokémon. Retourne True si trouvé."""
        spots = [s for s in self._rare_spots() if s[6] == idx]
        if want_sid:
            spots = [s for s in spots if s[3] == want_sid] or spots
        if not spots:
            return False
        lk, x, y, sid, n, zone, i = spots[0]
        self._fitted.add(lk)                                         # la 1re ouverture de la carte ne doit pas re-dézoomer après
        if lk != self.layer:
            self.set_layer(lk)
        self._fitted.add(self.layer)
        self.center_on(x, y, max(self.z, 7 if lk == "over" else 6))
        if zone:
            self.select(("zone" if lk == "over" else "part", zone))
        self._flash_spot = (x, y, lk, 0)                            # petit cercle qui pulse sur la touffe pour la repérer
        self._flash_tick()
        return True

    def _flash_spot_draw(self):
        fs = getattr(self, "_flash_spot", None)
        self.cv.delete("flashspot")
        if not fs or fs[2] != self.layer:
            return
        x, y, _lk, k = fs
        sx, sy = self.to_screen(x, y)
        for j in range(2):
            r = 14 + ((k * 3 + j * 14) % 28)
            self.cv.create_oval(sx - r, sy - r, sx + r, sy + r, outline=T["acc1"], width=3 - j, tags="flashspot")

    def _flash_tick(self):
        fs = getattr(self, "_flash_spot", None)
        if not fs:
            return
        x, y, lk, k = fs
        if k > 40:                                                    # ≈ 3 s puis disparaît
            self._flash_spot = None
            self.cv.delete("flashspot")
            return
        self._flash_spot = (x, y, lk, k + 1)
        try:
            self._flash_spot_draw()
            self.cv.after(70, self._flash_tick)
        except tk.TclError:
            pass

    def set_day(self, day, sync=False):
        self.day = day
        self.refresh()
        if sync:
            hp = self.w.pages.get("hunt")
            if hp:
                hp.day = day
        if self.sel:
            self._panel()

    def _search(self):
        q = self.q.get().strip().lower()
        if not q:
            return
        for key, p in data.load()["places"].items():
            if q in p["name"].lower() or q in p["en"].lower():
                return self.select_area(key)
        sp = data.find(q)
        if sp:
            rare = raregrass.where_today(sp[0]["id"], self.day)
            if rare:
                return self.select_rare(rare[0][2])
            spots = data.where(sp[0]["id"])
            if spots:
                return self.select_area(spots[0][0])

    def _toggle_radar(self):
        self.only_radar = not self.only_radar
        self.refresh()
        self._panel()

    def _toggle_extra(self):
        self.show_extra = not self.show_extra
        self.refresh()
        self._panel()

    def _toggle_rare(self):
        self.show_rare = not self.show_rare
        self.refresh()

    def refresh(self, force=False):
        self.b_radar.set_active(self.only_radar)
        self.b_extra.set_active(self.show_extra)
        self.b_rare.set_active(self.show_rare)
        for k, b in self.lbtns.items():
            b.set_active(k == self.layer)
        today = raregrass.paris_today()
        self.l_day.configure(text=fmt_day(self.day) + ("  (aujourd'hui)" if self.day == today else ""))
        self.redraw()

    # ================================================================== panneau de droite
    def _intro(self):
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("end", "Carte de Sinnoh\n", "h1")
        t.insert("end", "Molette : zoom. Glisser : se déplacer. Clic sur une route, une ville ou un étage pour voir ses Pokémon. "
                        "Clic sur une pastille (grotte, ruines, forêt, lac) : on entre dedans. Clic sur un Pokémon : sa fiche.\n\n", "sub")
        t.insert("end", "Grottes, Ruines, Zones à part", "h2")
        t.insert("end", " : chaque étage est une zone à part, avec ses chemins (pointillés bleus), ses portes et ses objets.\n", "dim")
        t.insert("end", "✿ Sprites ronds", "rare")
        t.insert("end", " : herbes rares du jour choisi, sur leurs vraies cases, avec leur nombre de cases (◀ ▶ = autre jour). "
                        "Pastille verte sur la grande carte = herbes rares à l'intérieur.\n", "dim")
        t.insert("end", "Cadre doré", "gold")
        t.insert("end", " : là où vit la cible de ta chasse.\n", "dim")
        t.insert("end", "Poké Radar", "radar")
        t.insert("end", " : Pokémon des herbes qui bougent (après la Ligue). ★ = seulement au Poké Radar dans tout le jeu.\n", "dim")
        t.configure(state="disabled")

    def _mon_line(self, t, sid, dex):
        img = self.w.img.get(sid, 30, silhouette=False, shiny=False)
        start = t.index("end-1c")
        if img:
            t.image_create("end", image=img, padx=2)
            t._imgs.append(img)
        tag = f"mon_{sid}"
        t.tag_configure(tag, font=(FONT_B, 10), foreground=T["text"], underline=False)
        t.tag_bind(tag, "<Button-1>", lambda e, s=sid: self.w.goto_dex(s))
        t.tag_bind(tag, "<Enter>", lambda e, tg=tag: (t.tag_configure(tg, foreground=T["acc1"], underline=True), t.configure(cursor="hand2")))
        t.tag_bind(tag, "<Leave>", lambda e, tg=tag: (t.tag_configure(tg, foreground=T["text"], underline=False), t.configure(cursor="arrow")))
        t.insert("end", " " + data.name(sid), (tag,))
        if sid in dex:
            t.insert("end", "  ★", "gold")
        return start

    def _panel(self):
        if not self.sel:
            return self._intro()
        kind, key = self.sel
        if kind == "zone":
            areas = data.places_for_zone(key)
            zones = {key}
        elif kind == "part":
            areas = data.areas_for_zone(key)
            zones = {key}
        else:
            areas = data.places_for_marker(key)
            zones = set()
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        t._imgs = []
        t.insert("end", self._label(self.sel).replace("  (pas de Pokémon sauvage)", "").replace("  — clic pour entrer", "") + "\n", "h1")
        if kind == "zone":
            ens, seen = [], set()
            for en in layers.entrances():
                if data.zone_at(en["x"], en["y"]) == key and en["group"] not in seen:
                    seen.add(en["group"])
                    ens.append(en)
            for en in ens:
                m = data.load()["markers"].get(en["group"])
                b = Button(t, f"Entrer : {m['name'] if m else en['group']}", small=True, command=lambda en=en: self.enter_at(en))
                t.window_create("end", window=b)
                t.insert("end", "  ")
            if ens:
                t.insert("end", "\n")
        dex = self.st.dex()
        # herbes rares de cette zone ce jour-là
        rare_here = {}
        for lk, x, y, sid, n, zone, i in self._rare_spots():
            if zone in zones or (kind == "zone" and lk == "over" and data.zone_at(x, y) == key):
                rare_here[sid] = rare_here.get(sid, 0) + n
        if rare_here:
            t.insert("end", f"✿ HERBES RARES — {fmt_day(self.day)}\n", "rare")
            for sid, n in sorted(rare_here.items(), key=lambda kv: -kv[1]):
                self._mon_line(t, sid, dex)
                t.insert("end", f"   {n} case{'s' if n > 1 else ''}   ", "dim")
                b = Button(t, "Chasser", small=True, accent=True, command=lambda s=sid: self.w.hunt(s, "rare"))
                t.window_create("end", window=b)
                t.insert("end", "\n")
        tgt = self.st.hunt.get("target")
        if not areas:
            t.insert("end", "\nPas de Pokémon sauvage ici.\n", "sub")
        radar_excl = set(data.radar_only())
        ok = ("modern", "more", None) if self.show_extra else (None,)
        for area in areas:
            p = data.load()["places"][area]
            rows = data.wild(area, setting_ok=ok)
            if self.only_radar:
                rows = [w for w in rows if w["m"] == "radar"]
            if len(areas) > 1:
                t.insert("end", "\n" + p["name"] + "\n", "h2")
            t.insert("end", f"Accessible : {data.load()['stages_fr'].get(p['stage'], p['stage'])}\n", "sub")
            if not rows:
                t.insert("end", "Rien avec ces filtres.\n", "dim")
            cur = None
            for w in rows:
                if w["m"] != cur:
                    cur = w["m"]
                    lab = data.METHODS.get(cur, (cur, 0))[0]
                    t.insert("end", f"\n{lab.upper()}\n", "radar" if cur == "radar" else "h2")
                start = self._mon_line(t, w["s"], dex)
                if w["s"] in radar_excl and w["m"] == "radar":
                    t.insert("end", "  ★ radar seulement", "radar")
                extra = f"   N.{w['lv']}   {w['c'][0]} / {w['c'][1]} / {w['c'][2]} %"
                if w["set"]:
                    extra += f"   {data.SETTINGS[w['set']]}"
                if w["note"]:
                    extra += f"   ({w['note']})"
                t.insert("end", extra + "\n", "dim")
                if w["s"] == tgt:
                    t.tag_add("target", start, "end-1c")
        # objets ramassables de l'étage
        if kind == "part":                   # l'étage choisi peut être d'une autre vue que celle affichée (retour sur la grande carte)
            items = [it for lk in layers.KEYS for it in layers.layer(lk).get("items", []) if it[2] == key]
            if items:
                t.insert("end", f"\nOBJETS ({len(items)})\n", "h2")
                for _x, _y, _z, name, need in items:
                    t.insert("end", f"● {name}" + (f"   ({need})" if need else "") + "\n", "item")
        t.insert("end", "\nTaux : matin / jour / nuit. Clic sur un nom : sa fiche Pokédex.\n", "sub")
        t.configure(state="disabled")


_mm = {}


def _minimap(grid):
    """Une seule MiniMap pour tout le bot (ses images réduites sont préparées une fois, en fond)."""
    if "m" not in _mm:
        try:
            from .minimap import MiniMap
            try:
                from ..config import DATA_DIR
                cache = os.path.join(DATA_DIR, "cache")
            except Exception:
                cache = None
            m = MiniMap(grid, tuple(data.load()["grid"].get("origin_chunk") or (0, 5)), cache_dir=cache)
            _mm["m"] = m if m.available else None
        except Exception:
            _mm["m"] = None
    return _mm["m"]


def maprender_path():
    return os.path.join(data.DATA_DIR, "map_types.png")


_labels = {}
_TOWNS = {"Bonaugure", "Littorella", "Floraville", "Bonville", "Célestia", "Féli-Cité", "Joliberges", "Charbourg", "Vestigion",
          "Unionpolis", "Verchamps", "Voilaroc", "Rivamar", "Frimapic", "Ligue Pokémon", "Aire de Combat", "Aire de Survie", "Aire de Détente"}


def _zone_labels() -> dict:
    """{zone: (x, y, nom, ville ?)} au centre de la zone (en cases)."""
    if not _labels:
        c = data.load()["grid"]["chunk"]
        seen = set()
        for z, nm in data.load()["zone_names"].items():
            ch = data.zone_chunks(z)
            if not ch or (nm, len(ch)) in seen:
                continue
            seen.add((nm, len(ch)))
            _labels[z] = (sum(k[0] for k in ch) / len(ch) * c + c / 2, sum(k[1] for k in ch) / len(ch) * c + c / 2, nm, nm in _TOWNS)
    return _labels
