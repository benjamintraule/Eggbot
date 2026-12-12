"""Petit compteur de la chasse lancée (comme l'overlay de Shiny Tracker) : la fenêtre Tracker se réduit à ça pendant une chasse.

Rencontres (2 par combat en double, lues dans le journal du jeu), chances et part de chance, rythme à l'heure, temps, −1 / +1 (un combat),
pause / reprise, « Capturé ! ». ⤢ rouvre le tracker complet, ■ termine la chasse (elle part dans les chasses en pause).
"""
import time
import tkinter as tk

from . import data
from . import progress as P
from . import raregrass
from .anim import Animated, CanvasImage
from .ui_common import FONT, FONT_B, GOLD, Button, T, fit, fmt_n, fmt_t


class Compact:
    """Petit compteur « carte » : sprite animé avec l'anneau des chances, rencontres, phases de la famille en herbes rares,
    dernière rencontre (cible / évolution), 3 tuiles (chances, part de chance, rythme) et les boutons."""
    W = 272

    def __init__(self, win, parent=None, preview=False):
        self.w, self.st = win, win.st
        self.preview = preview                          # aperçu de la page Profil : faux compteur, objets « survolés » dans self.override
        self.override = {}
        self._pv_cnt = 1234
        bg = T["panel"]
        self.frame = f = tk.Frame(parent or win.top, bg=bg, highlightthickness=1, highlightbackground=T["line"])
        # --- en-tête : point d'état, temps, méthode ; ⤢ ✕ ■
        top = tk.Frame(f, bg=bg)
        top.pack(fill="x", padx=8, pady=(6, 0))
        self.dot = tk.Label(top, text="●", bg=bg, fg=T["green"], font=(FONT, 8))
        self.dot.pack(side="left")
        self.head = fit(tk.Label(top, text="", bg=bg, fg=T["dim"], font=(FONT_B, 8), anchor="w"), wrap=False)   # se coupe avant les boutons
        self.head.pack(side="left", fill="x", expand=True, padx=(3, 0))
        self.grab = (top, self.head, self.dot)          # glisser ici = déplacer le compteur ; double-clic = retour sous la barre
        if not preview:
            Button(top, "✕", small=True, command=self.w.hide, bg=bg).pack(side="right")
            Button(top, "■", small=True, danger=True, command=self.end, bg=bg).pack(side="right", padx=2)
            Button(top, "☰ Menu", small=True, accent=True, command=self.open_full).pack(side="right", padx=(0, 2))   # retour au grand menu
        # --- sprite + anneau, nom, compteur
        mid = tk.Frame(f, bg=bg)
        mid.pack(fill="x", padx=8, pady=(4, 0))
        self.ring = tk.Canvas(mid, width=88, height=88, bg=bg, highlightthickness=0)
        self.ring.pack(side="left")
        self.aura = self.ring.create_oval(14, 14, 74, 74, fill=bg, outline="", state="hidden")   # récompense « Aura »
        self.ring.create_oval(5, 5, 83, 83, outline=T["track"], width=5, tags="ringbase")
        self.arc = self.ring.create_arc(5, 5, 83, 83, start=90, extent=0, style="arc", outline=T["amber"], width=5)
        item = self.ring.create_image(44, 44)               # sprite posé sur le canvas : pas de carré par-dessus l'anneau
        self.sparks = [self.ring.create_text(0, 0, text="", font=(FONT_B, 8), state="hidden") for _ in range(4)]   # « Particules »
        self.stars = [[self.ring.create_line(0, 0, 0, 0, fill="#ffffff", width=2, state="hidden"), 0.0, 0.0] for _ in range(6)]  # filantes
        self._sprite_item = item
        self._fx_t = 0
        self.frame.after(90, self._fx)
        self.sprite = CanvasImage(self.ring, item)
        self.anim = Animated(self.sprite, win.img, size=60, shiny=True, solid=True)    # tout ou rien : pas de carré noir
        self.ring.bind("<Map>", lambda e: self.ring.after(60, self._ring_repaint), add="+")
        self.ring.tag_bind(item, "<Button-1>", lambda e: self.st.hunt.get("target") and self.w.goto_dex(self.st.hunt["target"]))
        col = tk.Frame(mid, bg=bg)
        col.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.name = fit(tk.Label(col, text="", bg=bg, fg=T["text"], font=(FONT_B, 11), anchor="w"), wrap=False)
        self.name.pack(fill="x")
        self.count = tk.Label(col, text="0", bg=bg, fg=T["text"], font=(FONT_B, 26), anchor="w")
        self.count.pack(fill="x")
        self.sub = fit(tk.Label(col, text="", bg=bg, fg=T["dim"], font=(FONT, 8), anchor="w"), wrap=False)
        self.sub.pack(fill="x")
        # --- phases de la famille (herbes rares) + dernière rencontre
        self.ph = tk.Frame(f, bg=bg)
        self.ph_key = None
        self.last = fit(tk.Label(f, text="", bg=bg, fg=T["dim"], font=(FONT, 8), anchor="w"), pad=2)
        # (affichée seulement quand elle a un message : shiny en combat, « Encore ■ »...)
        # les 3 meilleures Balls pour la cible, en gros (à la place de « Dernière rencontre »)
        self.ballrow = tk.Frame(f, bg=bg)                 # posée au premier calcul (cachée sans cible ou en chasse aux œufs)
        self.ballcells = []
        for i in range(3):
            cell = tk.Frame(self.ballrow, bg=T["row"], padx=6, pady=3)
            cell.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0))
            self.ballrow.columnconfigure(i, weight=1, uniform="ball")
            n = tk.Label(cell, text="", bg=T["row"], fg=T["dim"], font=(FONT, 7), anchor="w")
            n.pack(fill="x")
            v = tk.Label(cell, text="", bg=T["row"], fg=T["text"], font=(FONT_B, 14), anchor="w")
            v.pack(fill="x")
            self.ballcells.append((cell, n, v))
        self._ball_key = None
        # --- 3 tuiles
        tiles = self.tiles_f = tk.Frame(f, bg=bg)
        tiles.pack(fill="x", padx=8, pady=(6, 0))
        self.t = []
        for i, lab in enumerate(("Chances", "L'auraient eu", "Rythme")):
            c = tk.Frame(tiles, bg=T["row"])
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 4, 0))
            tiles.columnconfigure(i, weight=1, uniform="t")
            tk.Label(c, text=lab, bg=T["row"], fg=T["dim"], font=(FONT, 7), anchor="w").pack(fill="x", padx=6, pady=(4, 0))
            v = tk.Label(c, text="", bg=T["row"], fg=T["text"], font=(FONT_B, 10), anchor="w")
            v.pack(fill="x", padx=6)
            n = tk.Label(c, text="", bg=T["row"], fg=T["dim"], font=(FONT, 7), anchor="w")
            n.pack(fill="x", padx=6, pady=(0, 4))
            self.t.append((v, n))
        self.radar = tk.Label(f, text="", bg=bg, fg="#f472b6", font=(FONT, 8), anchor="w")
        self.warn = fit(tk.Label(f, text="", bg=bg, fg=T["amber"], font=(FONT, 8), anchor="w"), pad=2)
        # --- boutons
        self.btns = btns = tk.Frame(f, bg=bg)
        btns.pack(fill="x", padx=8, pady=(6, 8))
        if preview:
            self._preview_fill()
            return
        Button(btns, "−1", command=lambda: self.st.adjust(-1), width=2).pack(side="left", padx=(0, 3))
        self.b_plus = Button(btns, "+1", command=lambda: self.st.adjust(1), width=2)
        self.b_plus.pack(side="left", padx=(0, 3))
        self.b_run = Button(btns, "", command=self.st.toggle_run, width=3, icon="pause")      # icône dessinée, plus « ❚❚ »
        self.b_run.pack(side="left", padx=(0, 3))
        Button(btns, "★ Capturé !", accent=True, command=self.caught).pack(side="left", fill="x", expand=True)

    def _ring_repaint(self):
        """Le canvas vient d'apparaître : il est entièrement redessiné (fond, anneau puis sprite), au cas où Windows aurait
        affiché le sprite avant le reste."""
        try:
            self.ring.configure(bg=self.ring.cget("bg"))
            self.anim.redraw()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ aperçu (page Profil)
    def _target(self):
        if not self.preview:
            return self.st.hunt.get("target")
        from . import profile as PR
        av = PR.settings(self.st).get("avatar")
        return self.st.hunt.get("target") or av or "GIBLE"

    def _preview_fill(self):
        sid = self._target()
        self.anim.set(sid)
        self.dot.configure(fg=T["green"])
        self.head.configure(text="APERÇU  ·  Herbes rares  ·  1 h 12")
        self.name.configure(text=data.name(sid) if sid else "Pokémon")
        self.count.configure(text=fmt_n(self._pv_cnt))
        self.sub.configure(text="rencontres")
        for (v, n), (a, b) in zip(self.t, (("1/4 096", "0,3× · sous"), ("26 %", "des chasseurs"), ("412/h", "≈ 9 h 56"))):
            v.configure(text=a)
            n.configure(text=b)
        Button(self.btns, "+1  rencontre", command=self.preview_hit).pack(side="left", padx=(0, 3))
        Button(self.btns, "★ Écran shiny", accent=True, command=self.preview_shiny).pack(side="left", fill="x", expand=True)

    def preview_hit(self):
        self._pv_cnt += 1
        self.count.configure(text=fmt_n(self._pv_cnt))

    def preview_shiny(self):
        sid = self._target()
        return _ShinyOverlay(self, {"target": sid, "kind": "seen", "count": self._pv_cnt, "odds": 4096})

    def _eq(self, kind, lv):
        it = self.override.get(kind)
        if it is not None:
            return it
        from . import profile as PR
        return PR.equipped(self.st, kind, lv)

    def _fx_layers(self, layers, t, PR, math):
        """Récompense « Animations » : jusqu'à 7 couches d'effets entre l'anneau et le sprite, chacune avec SA palette de couleurs
        qui défile. Particules avec halo lumineux, traînées, éclairs, aurores, étoiles qui scintillent... Les objets du canvas sont
        créés une fois puis réutilisés (rien n'est recréé à chaque image)."""
        cv = self.ring
        if getattr(self, "_fxo", None) is None:
            if not layers:
                return
            self._fxo = [cv.create_oval(0, 0, 0, 0, state="hidden", width=0) for _ in range(170)]
            self._fxl = [cv.create_line(0, 0, 0, 0, state="hidden", capstyle="round") for _ in range(50)]
            for it in self._fxo + self._fxl:
                cv.tag_lower(it, self._sprite_item)
        O, L = self._fxo, self._fxl
        st = {"o": 0, "l": 0}
        bg = T["panel"]
        sin, cos, pi = math.sin, math.cos, math.pi

        def pcol(pal, u):
            if pal == "rainbow":
                return PR.rainbow(u)
            if not pal:
                pal = (T["acc1"], GOLD, T.get("acc2", T["acc1"]))
            k = len(pal)
            x = (u % 1.0) * k
            i = int(x)
            return PR.lerp(pal[i % k], pal[(i + 1) % k], x - i)

        def dot(x, y, r, col, fade=0.0, glow=True, ring=False, w=1):
            if st["o"] + (2 if glow else 1) > len(O):
                return
            c = PR.lerp(col, bg, min(0.92, max(0.0, fade)))
            if glow and not ring and r >= 1.5:                       # halo : un disque plus grand et plus pâle derrière
                h = O[st["o"]]
                st["o"] += 1
                rr = r * 2.2
                cv.coords(h, x - rr, y - rr, x + rr, y + rr)
                cv.itemconfigure(h, state="normal", fill=PR.lerp(c, bg, 0.84), outline="", width=0)
            it = O[st["o"]]
            st["o"] += 1
            cv.coords(it, x - r, y - r, x + r, y + r)
            if ring:
                cv.itemconfigure(it, state="normal", fill="", outline=c, width=w)
            else:
                cv.itemconfigure(it, state="normal", fill=c, outline="", width=0)

        def line(pts, col, w=2, fade=0.0, smooth=False):
            if st["l"] >= len(L):
                return
            it = L[st["l"]]
            st["l"] += 1
            cv.coords(it, *pts)
            cv.itemconfigure(it, state="normal", fill=PR.lerp(col, bg, min(0.92, max(0.0, fade))), width=w, smooth=smooth)

        for li, lay in enumerate(layers or ()):
            mode, n, sp = lay[0], lay[1], lay[2]
            pal = lay[3] if len(lay) > 3 else None
            tt = t * sp
            u0 = t / 70 * sp + li / 7                                    # la palette défile dans le temps
            if mode == "lucioles":
                for i in range(n):
                    x = 44 + 37 * sin(tt * 0.021 * (1 + i % 3 * 0.35) + i * 2.1)
                    y = 44 + 37 * cos(tt * 0.017 * (1 + i % 2 * 0.4) + i * 1.7)
                    b = 0.5 + 0.5 * sin(tt / 4 + i * 1.3)
                    dot(x, y, 1.2 + 1.1 * b, pcol(pal, u0 + i / n), 0.7 * (1 - b))
            elif mode == "etoiles":                                      # petites croix qui naissent, brillent et s'éteignent
                for i in range(n):
                    ph = (tt * 0.012 + i / n) % 1
                    cyc = int(tt * 0.012 + i / n)
                    a, rr = (cyc * 2.7 + i * 1.9), 30 + 12 * ((cyc * 7 + i * 3) % 10) / 10
                    x, y = 44 + rr * cos(a), 44 + rr * sin(a)
                    k = sin(ph * pi) * 4.5
                    c = pcol(pal, u0 + i / n)
                    line((x - k, y, x + k, y), c, 1)
                    line((x, y - k, x, y + k), c, 1)
                    dot(x, y, 0.6 + k / 5, c, 0, glow=k > 2.5)
            elif mode == "neige":
                for i in range(n):
                    y = (tt * 0.9 + i * 97.0 / n) % 96 - 4
                    x = 4 + (i * 37) % 80 + 4 * sin(tt / 9 + i)
                    dot(x, y, 1.2 + (i % 3) * 0.5, pcol(pal, u0 + i / n), 0.0, glow=i % 2 == 0)
            elif mode == "bulles":                                       # bulles qui gonflent en montant puis éclatent
                for i in range(n):
                    ph = (tt * 0.008 + i / n) % 1
                    y = 92 - ph * 100
                    x = 6 + (i * 29) % 76 + 5 * sin(tt / 7 + i)
                    c = pcol(pal, u0 + i / n)
                    if ph < 0.85:
                        dot(x, y, 1.5 + 3.5 * ph, c, 0.15, ring=True, w=1)
                        dot(x - 1.2 * ph, y - 1.4 * ph, 0.7, "#ffffff", 0.3, glow=False)
                    else:
                        q = (ph - 0.85) / 0.15
                        for k in range(4):
                            a = k * pi / 2 + i
                            dot(x + 6 * q * cos(a), y + 6 * q * sin(a), 1.0, c, q, glow=False)
            elif mode == "comete":                                       # 1 ou 2 comètes avec une longue traînée qui change de couleur
                heads = 2 if n >= 8 else 1
                seg = max(3, n // heads)
                for hd in range(heads):
                    for i in range(seg):
                        a = tt * 0.09 - i * 0.16 + hd * pi
                        rr = 39 - 2 * sin(tt * 0.05 + hd)
                        x, y = 44 + rr * cos(a), 44 + rr * sin(a)
                        dot(x, y, 3.6 - 3.0 * i / seg, pcol(pal, u0 + i / seg * 0.6 + hd / 2), i / seg * 0.85, glow=i < 2)
            elif mode == "onde":
                for i in range(n):
                    ph = (tt * 0.018 + i / n) % 1
                    dot(44, 44, 24 + 20 * ph, pcol(pal, u0 + ph), ph, ring=True, w=3 if ph < 0.3 else (2 if ph < 0.6 else 1))
            elif mode == "tourbillon":                                   # 2 bras en spirale aspirés vers le centre
                for i in range(n):
                    ph = (tt * 0.011 + i / n) % 1
                    a = ph * 9 + (i % 2) * pi + tt * 0.02
                    rr = 24 + 20 * (1 - ph)
                    dot(44 + rr * cos(a), 44 + rr * sin(a), 0.8 + 2.2 * (1 - ph), pcol(pal, u0 + ph), ph * 0.5, glow=i % 2 == 0)
            elif mode == "artifice":                                     # gerbes de 8 étincelles, flash au départ, retombée
                for i in range(n):
                    b, k = divmod(i, 8)
                    v = tt * 0.022 + b * 0.37
                    ph, cyc = v % 1, int(v)
                    th = cyc * 2.39 + b * 2.1                            # les gerbes éclatent sur l'anneau, pas derrière le sprite
                    cx, cy = 44 + 33 * cos(th), 44 + 33 * sin(th)
                    a = k * pi / 4 + cyc
                    d = 20 * (1 - (1 - ph) ** 2)
                    c = pcol(pal, cyc * 0.31 + b * 0.17)
                    if k == 0 and ph < 0.12:
                        dot(cx, cy, 5 * (1 - ph / 0.12) + 1, "#ffffff", 0.2)
                    dot(cx + d * cos(a), cy + d * sin(a) + 10 * ph * ph, 2.4 * (1 - ph) + 0.4, c, ph * 0.9, glow=ph < 0.5)
            elif mode == "orbites":                                      # 2 ou 3 orbites inclinées qui tournent sur elles-mêmes
                no = 3 if n >= 9 else 2
                for i in range(n):
                    o = i % no
                    a = tt * 0.06 + (i // no) * 2 * pi / max(1, n // no)
                    tilt = o * pi / no + tt * 0.004
                    ex, ey = 40 * cos(a), 13 * sin(a)
                    x, y = 44 + ex * cos(tilt) - ey * sin(tilt), 44 + ex * sin(tilt) + ey * cos(tilt)
                    dot(x, y, 2.2 + 0.8 * sin(a), pcol(pal, u0 + o / no), 0.4 - 0.4 * sin(a))
            elif mode == "rayons":
                for i in range(n):
                    ph = (tt * 0.03 + i * 0.13) % 1
                    a = i * 2 * pi / n + tt * 0.006
                    r0, r1 = 26 + 18 * ph, 26 + 18 * ph + 5
                    c = pcol(pal, u0 + i / n)
                    line((44 + r0 * cos(a), 44 + r0 * sin(a), 44 + r1 * cos(a), 44 + r1 * sin(a)), c, 2, ph)
                    dot(44 + r1 * cos(a), 44 + r1 * sin(a), 1.6 * (1 - ph) + 0.4, c, ph, glow=False)
            elif mode == "helice":                                       # double brin d'ADN qui fait le tour de l'anneau
                for i in range(n):
                    a = i * 2 * pi / n + tt * 0.035
                    s2 = 1 if i % 2 else -1
                    w = s2 * sin(3 * a + tt * 0.12)
                    rr = 36 + 6 * w
                    dot(44 + rr * cos(a), 44 + rr * sin(a), 1.4 + 1.1 * (w + 1) / 2, pcol(pal, u0 + (i % 2) / 2 + i / n / 3),
                        0.55 * (1 - (w + 1) / 2))
            elif mode == "aurore":                                       # rubans ondulants autour du sprite
                for j in range(n):
                    pts = []
                    for k in range(25):
                        a = k * 2 * pi / 24
                        rr = 31 + j * 4 + 3.5 * sin(5 * a + tt * 0.08 + j * 1.7) + 2 * sin(3 * a - tt * 0.05)
                        pts += [44 + rr * cos(a), 44 + rr * sin(a)]
                    line(pts, pcol(pal, u0 + j / max(1, n)), 2, 0.25 + 0.25 * sin(tt / 9 + j), smooth=True)
            elif mode == "eclairs":                                      # éclairs en zigzag qui claquent entre deux points
                for j in range(n):
                    fr = int(tt / 3) + j * 5
                    if fr % 4 == 0:
                        continue
                    import random as _r
                    rnd = _r.Random(fr * 31 + j)
                    a0 = rnd.uniform(0, 2 * pi)
                    a1 = a0 + rnd.choice((-1, 1)) * rnd.uniform(0.9, 1.8)    # d'un point de l'anneau à un autre
                    x0, y0, x1, y1 = 44 + 41 * cos(a0), 44 + 41 * sin(a0), 44 + 36 * cos(a1), 44 + 36 * sin(a1)
                    pts = [x0, y0]
                    for k in range(1, 6):
                        q = k / 6
                        pts += [x0 + (x1 - x0) * q + rnd.uniform(-6, 6), y0 + (y1 - y0) * q + rnd.uniform(-6, 6)]
                    pts += [x1, y1]
                    c = pcol(pal, u0 + j / max(1, n))
                    line(pts, PR.lerp(c, bg, 0.55), 4)                   # lueur
                    line(pts, c, 2 if fr % 4 == 1 else 1)
                    dot(x1, y1, 2.2, "#ffffff", 0.1)
        for it in O[st["o"]:]:
            if cv.itemcget(it, "state") != "hidden":
                cv.itemconfigure(it, state="hidden")
        for it in L[st["l"]:]:
            if cv.itemcget(it, "state") != "hidden":
                cv.itemconfigure(it, state="hidden")

    def _fx(self):
        """Récompenses du profil de chasseur sur le compteur : cadre, aura qui pulse, particules qui tournent, couleur du nombre."""
        try:
            if not self.frame.winfo_exists():
                return
        except tk.TclError:
            return
        try:
            if self.frame.winfo_ismapped():
                import math
                from . import profile as PR
                self._fx_t += 1
                t = self._fx_t
                lv = PR.cached_level(self.st)
                fr = self._eq("counter_frame", lv)[3]
                if fr:
                    c = PR.rainbow(t / 60) if fr == "rainbow" else fr
                    self.frame.configure(highlightbackground=c, highlightthickness=2)
                    self.ring.itemconfigure("ringbase", outline=PR.lerp(T["track"], c, 0.55))
                else:
                    self.frame.configure(highlightbackground=T["line"], highlightthickness=1)
                    self.ring.itemconfigure("ringbase", outline=T["track"])
                au = self._eq("aura", lv)[3]
                if au:
                    c = PR.rainbow(t / 80) if au == "rainbow" else au
                    k = 0.5 + 0.5 * math.sin(t / 6)
                    r = 26 + 5 * k
                    self.ring.coords(self.aura, 44 - r, 44 - r, 44 + r, 44 + r)
                    self.ring.itemconfigure(self.aura, state="normal", fill=PR.lerp(T["panel"], c, 0.25 + 0.25 * k))
                else:
                    self.ring.itemconfigure(self.aura, state="hidden")
                sp = self._eq("sparkle", lv)[3]
                for i, it in enumerate(self.sparks):
                    if not sp:
                        self.ring.itemconfigure(it, state="hidden")
                        continue
                    a = t / 14 + i * math.pi / 2
                    self.ring.coords(it, 44 + 36 * math.cos(a), 44 + 36 * math.sin(a))
                    self.ring.itemconfigure(it, text=sp, state="normal", fill=PR.rainbow(t / 50 + i / 4) if i % 2 else T["acc1"])
                dg = self._eq("digits", lv)[3]
                base_fg = (PR.rainbow(t / 70) if dg == "rainbow" else dg) if dg else T["text"]
                rg = self._eq("ring", lv)[3]
                if rg:
                    self.ring.itemconfigure(self.arc, outline=PR.rainbow(t / 50) if rg == "rainbow" else rg)
                nc = self._eq("name_color", lv)[3]
                self.name.configure(fg=(PR.rainbow(t / 60 + 0.5) if nc == "rainbow" else nc) if nc else T["text"])
                sz = self._eq("sprite_size", lv)[3] or 60
                if sz != self.anim.size:
                    self.anim.size, self.anim._memo, self.anim.fr = sz, {}, []
                    self.anim.sid = None
                    self.anim.set(self._target())
                fl = self._eq("float", lv)[3]               # sprite vivant
                if fl == "float":
                    self.ring.coords(self._sprite_item, 44, 44 + 3 * math.sin(t / 8))
                elif fl == "dance":
                    self.ring.coords(self._sprite_item, 44 + 3 * math.sin(t / 5), 44 + 2 * math.cos(t / 2.5))
                elif fl == "orbit":
                    self.ring.coords(self._sprite_item, 44 + 5 * math.cos(t / 7), 44 + 5 * math.sin(t / 7))
                else:
                    self.ring.coords(self._sprite_item, 44, 44)
                nst = self._eq("shooting", lv)[3] or 0       # étoiles filantes
                for i, stt in enumerate(self.stars):
                    it = stt[0]
                    if i >= nst:
                        self.ring.itemconfigure(it, state="hidden")
                        continue
                    if stt[1] <= 0 or stt[2] > 120:
                        stt[1], stt[2] = 1.0, -((t * 37 + i * 53) % 60)   # départ décalé
                    stt[2] += 6
                    x0 = stt[2] + i * 9
                    y0 = stt[2] * 0.6 - 10 + i * 7
                    self.ring.coords(it, x0, y0, x0 - 12, y0 - 7)
                    self.ring.itemconfigure(it, state="normal", fill=PR.rainbow(t / 30 + i / 6) if i % 2 else "#ffffff")
                self._fx_layers(self._eq("effet", lv)[3], t, PR, math)
                # animation à chaque nouvelle rencontre
                cnt = self._pv_cnt if self.preview else self.st.hunt.get("count")
                if getattr(self, "_last_cnt", None) is not None and cnt != self._last_cnt:
                    self._pop_t = 8
                self._last_cnt = cnt
                pop = self._eq("pop", lv)[3]
                pt = getattr(self, "_pop_t", 0)
                if pt > 0:
                    self._pop_t = pt - 1
                    if pop == "flash":
                        base_fg = T["acc1"] if pt % 2 else base_fg
                    elif pop == "bounce":
                        self.count.configure(font=(FONT_B, 26 + (4 if pt > 4 else pt)))
                    elif pop == "burst":
                        base_fg = PR.lerp(T["acc1"], base_fg, 1 - pt / 8)
                        for i, it in enumerate(self.sparks):
                            a = i * math.pi / 2 + pt / 3
                            rr = 20 + (8 - pt) * 3
                            self.ring.coords(it, 44 + rr * math.cos(a), 44 + rr * math.sin(a))
                            self.ring.itemconfigure(it, text="✦", state="normal", fill=T["acc1"])
                    elif pop == "shake":
                        self.count.pack_configure(padx=(4 if pt % 2 else 0, 0))
                    elif pop == "rainbowpop":
                        base_fg = PR.rainbow(pt / 8)
                elif pop == "bounce":
                    self.count.configure(font=(FONT_B, 26))
                elif pop == "shake":
                    self.count.pack_configure(padx=0)
                self.count.configure(fg=base_fg)
        except Exception:
            pass
        self.frame.after(90, self._fx)

    # ------------------------------------------------------------------ écran shiny DANS le compteur
    def show_shiny(self, entry):
        """« Shiny trouvé / capturé ! » affiché dans le compteur lui-même (sprite animé, confettis, son), par-dessus les chiffres.
        Un clic sur « OK » / « Continuer » (ou 45 s) remet le compteur."""
        return _ShinyOverlay(self, entry)

    def size(self):
        self.frame.update_idletasks()
        return self.W, max(200, self.frame.winfo_reqheight(), getattr(self, "overlay_h", 0) or 0)

    # ------------------------------------------------------------------ actions
    def open_full(self):
        self.w.wanted_full = True
        self.w.to_full()

    def end(self):
        if getattr(self, "_end_armed", 0) and time.time() - self._end_armed < 3:
            self._end_armed = 0
            self.st.end_hunt()
            return
        self._end_armed = time.time()
        self._say("Encore ■ pour terminer la chasse (elle reste dans « En pause »)", T["amber"])

    def caught(self):
        ShinyDialog(self.w, self.st.hunt.get("target"))

    # ------------------------------------------------------------------ affichage
    def tick(self):
        self._pace()
        self._read_foe()
        if self.st.s.get("pending"):                     # le tour du combat avance : la Rapide Ball ne vaut plus ×4 après le 1er
            try:
                self._ball_hint(self.st.hunt, self.st.s.get("last_encounter"))
            except Exception:
                pass

    def _read_foe(self):
        """Shiny en combat : toutes les 1,5 s, PV (%) et statut du shiny lus à l'écran (battlehud) -> les chances suivent.
        Seulement dans le bot (capture du jeu) ; sinon PV pleins et sans statut, comme avant."""
        import time as _t
        p = self.st.s.get("pending")
        if not p or self.preview:
            self.foe = None
            self._dbg_n = 0
            return
        now = _t.time()
        if now - getattr(self, "_foe_t", 0) < 1.5:
            return
        self._foe_t = now
        try:
            from .. import grasshunt as gh
            from . import battlehud
            rgb = gh._grab()
            if not gh.battle_menu(rgb, gh._cfg()):
                return                                   # pas le menu de combat (sac, résumé, attaques...) : on garde la dernière lecture
            foes = battlehud.read(rgb)
            if not foes:
                return                                   # plus l'écran de combat (sac ouvert...) : on garde la dernière lecture
            stars = gh.battle_stars(rgb)
            f = battlehud.pick(foes, min(s[1] for s in stars) if stars else None)
            seen = (tuple((x["hp"], x["status"]) for x in foes), bool(stars), f["y"] if f else None)
            if seen != getattr(self, "_foe_seen", None):   # chaque lecture différente est notée dans le journal du bot (diagnostic)
                self._foe_seen = seen
                self._foe_log("combat lu : " + ", ".join(f"{x['hp']} % {x['status']}" for x in foes)
                              + f" · étoile {'vue' if stars else 'pas vue'} · shiny = "
                              + (f"{f['hp']} % {f['status']}" if f else "cadre inconnu (PV pleins supposés)")
                              + f" · image {rgb.shape[1]}x{rgb.shape[0]}")
                self._dbg_n = getattr(self, "_dbg_n", 0) + 1
                if self._dbg_n <= 4:                     # au plus 4 images par shiny
                    try:                                 # image gardée pour comprendre une lecture ratée (dossier debug du bot)
                        from ..vision import save_debug
                        save_debug("tracker_combat")
                    except Exception:
                        pass
            # combat double : le cadre sous l'étoile dit QUEL Pokémon est shiny (1re ligne WILD du journal = cadre du haut).
            # Sur une herbe rare à évolutions, la dernière rencontre du journal peut être l'autre (Anchwatt au lieu de Lampéroie).
            bf = self.st.s.get("battle_foes") or []
            if f and len(foes) == 2 and len(bf) == 2 and bf[0] != bf[1]:
                real = bf[foes.index(f)]
                if real and real != (self.st.s.get("pending") or {}).get("sid"):
                    self._foe_log(f"shiny corrigé d'après l'étoile : {data.name(real)}")
                    self.st.fix_pending(real)
                    self._ball_key = None
            if f:
                foe = (f["hp"], f["status"])
                if foe != getattr(self, "foe", None):
                    self.foe = foe
                    self._ball_hint(self.st.hunt, self.st.s.get("last_encounter"))
        except Exception as e:
            if not getattr(self, "_foe_err", False):     # une seule fois : pourquoi la lecture de l'écran ne marche pas
                self._foe_err = True
                self._foe_log(f"lecture de l'écran de combat impossible : {e!r}")

    def _foe_log(self, msg):
        try:
            from ..logger import log
            log("Tracker : " + msg)
        except Exception:
            pass

    def _phases(self, h):
        sid = h.get("target")
        ph = raregrass.phases(sid) if sid and h.get("method") in ("rare", "sweet") else []
        ph = [p for p in ph if p["pct"] >= 0.01][:5]
        key = (sid, tuple(p["sid"] for p in ph))
        if len(ph) < 2:
            self.ph.pack_forget()
            self.ph_key = None
            return
        if key != self.ph_key:
            self.ph_key = key
            for c in self.ph.winfo_children():
                c.destroy()
            self.ph_cells = {}
            for i, p in enumerate(ph):
                on = p["sid"] == sid
                c = tk.Frame(self.ph, bg=T["row_hi"] if on else T["row"], highlightthickness=1,
                             highlightbackground=T["acc1"] if on else T["row"], cursor="hand2")
                c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0))
                self.ph.columnconfigure(i, weight=1, uniform="p")
                img = self.w.img.get(p["sid"], 30)
                a = tk.Label(c, image=img or "", text="" if img else "?", bg=c.cget("bg"))
                a.image = img
                a.pack(pady=(2, 0))
                n = tk.Label(c, text="", bg=c.cget("bg"), fg=T["text"], font=(FONT_B, 8))
                n.pack()
                pc = f"{p['pct'] * 100:.0f} %" if p["pct"] >= 0.1 else f"{p['pct'] * 100:.0f} %"
                tk.Label(c, text=("≈ " if not p["sure"] else "") + pc, bg=c.cget("bg"), fg=T["dim"], font=(FONT, 7)).pack(pady=(0, 2))
                for wdg in (c, a, n):
                    wdg.bind("<Button-1>", lambda e, s=p["sid"]: self.w.goto_dex(s))
                self.ph_cells[p["sid"]] = n
            self.ph.pack(fill="x", padx=8, pady=(6, 0), after=self.ph_anchor())
        seen = h.get("species") or {}
        for s, lab in self.ph_cells.items():
            lab.configure(text=fmt_n(seen.get(s, 0)))

    def ph_anchor(self):
        return self.frame.winfo_children()[1]            # juste sous la ligne sprite / compteur

    def refresh(self):
        h = self.st.hunt
        sid = h.get("target")
        self.anim.set(sid)
        self.name.configure(text=data.name(sid) if sid else "Toutes rencontres")
        self.count.configure(text=fmt_n(h.get("count")))
        egg = P.is_egg(h)
        unit = "œufs" if egg else "rencontres"
        sub = unit
        if h.get("battles") == "double" and not egg and h.get("battles_n"):
            sub += f" · {fmt_n(h['battles_n'])} combats"
        self.sub.configure(text=sub)
        running = h.get("status") == "running"
        self.dot.configure(fg=T["green"] if running else T["amber"])
        m = P.METHODS[h["method"]][0]
        state = ""
        if not running:
            state = " · en pause"
        elif self.st.idle():
            state = " · ⏸ pause auto"            # aucune rencontre depuis quelques secondes : le chrono ne tourne plus
        self.head.configure(text=(fmt_t(h.get("secs")) + " · " if h.get("secs") else "") + m + state)
        if getattr(self, "_run_icon", None) != running:            # en pause : ▶ violet qui invite à reprendre
            self._run_icon = running
            self.b_run.accent = not running
            self.b_run.configure(icon="pause" if running else "play")
        chain = self.st.chain()
        o = P.odds(h, chain)
        n = P.progress_n(h)
        xo = n / o
        self.ring.itemconfigure(self.arc, extent=-359.9 * min(1.0, xo), outline=T["amber"] if xo >= 1 else "#38bdf8")
        pb = P.per_battle(h, chain)
        odds_txt = f"1/{fmt_n(round(pb))}" if h.get("battles") == "double" and not egg else f"1/{fmt_n(round(o))}"
        self.t[0][0].configure(text=odds_txt)
        self.t[0][1].configure(text=(f"{xo:.1f}×" if xo < 10 else f"{xo:.0f}×").replace(".", ",") + (" · sous" if xo < 1 else " · au-dessus"),
                               fg=T["green"] if xo < 1 else T["amber"])
        self.t[1][0].configure(text=f"{P.luck(h, chain) * 100:.0f} %")
        self.t[1][1].configure(text="des chasseurs")
        self.b_plus.configure(text="+2" if P.step(h) == 2 else "+1")
        self._phases(h)
        if not (getattr(self, "_end_armed", 0) and time.time() - self._end_armed < 3):
            self._last(h)
        if h["method"] == "radar":
            self.radar.configure(text=f"Chaîne Poké Radar : {chain}" + (f" ({data.name(self.st.s['radar'].get('species'))})" if chain else ""))
            self.radar.pack(fill="x", padx=8, before=self.btns)
        else:
            self.radar.pack_forget()
        warn = self.st.st_paused_warning()
        self.warn.configure(text=warn)
        if warn:
            self.warn.pack(fill="x", padx=8, pady=(4, 0), before=self.btns)
        else:
            self.warn.pack_forget()
        self._pace()
        self.w._geom = None                               # la hauteur a pu changer : le panneau se recale

    def _say(self, text, fg=None):
        """Ligne de message sous le compteur : visible seulement quand il y a quelque chose à dire."""
        self.last.configure(text=text, fg=fg or T["dim"])
        if text and not self.last.winfo_ismapped():
            self.last.pack(fill="x", padx=8, pady=(4, 0), before=self.ballrow if self.ballrow.winfo_ismapped() else self.tiles_f)
        elif not text and self.last.winfo_ismapped():
            self.last.pack_forget()

    def _foe_text(self, foe):
        hp, stt = foe
        s = {"sleep": " · endormi / gelé", "para": " · paralysé / empoisonné / brûlé"}.get(stt, "")
        t = int(self.st.s.get("battle_turn") or 1)
        return f"★ Shiny · tour {t} : {hp} % de PV{s} — chances mises à jour"

    def _ball_hint(self, h, last):
        """Les 3 meilleures Balls (PV pleins, sans statut), SEULEMENT quand un shiny est en combat : sans shiny, on ne capture
        rien, la ligne reste cachée. Espèce = le shiny vu ; niveau = celui de la dernière rencontre avec cette espèce."""
        p = self.st.s.get("pending")
        sid = p.get("sid") if p else None
        if not sid:
            key = None
        else:
            bf = self.st.s.get("battle_foes") or []
            lv = last[1] if last and last[1] and (last[0] == sid or sid in bf) else None    # même combat : même niveau
            key = (sid, lv, getattr(self, "foe", None), int(self.st.s.get("battle_turn") or 1))
        tgt = sid
        if key == self._ball_key:
            return
        self._ball_key = key
        rows = []
        if key:
            from . import catchcalc
            hp, stt = key[2] if key[2] else (100, "none")
            rows = catchcalc.top3(tgt, key[1], hp_pct=hp, status=stt, turn=key[3])
            if key[2]:
                self._say(self._foe_text(key[2]), T["acc1"])
        if not rows:
            self.ballrow.pack_forget()
            return
        if not self.ballrow.winfo_ismapped():
            self.ballrow.pack(fill="x", padx=8, pady=(4, 0), before=self.tiles_f)
        for (cell, n, v), (name, p, note) in zip(self.ballcells, rows):
            col = T["green"] if p >= 0.5 else (T["amber"] if p >= 0.1 else T["red"])
            n.configure(text=name.replace(" Ball", "") + (" · 1er tour" if note else "").replace(" · 1er tour", " (1er)"))
            pct = "100 %" if p >= 1 else (f"{p * 100:.1f} %" if p >= 0.01 else f"{p * 100:.2f} %").replace(".", ",")
            v.configure(text=pct, fg=col)

    def _last(self, h):
        try:
            self._ball_hint(h, self.st.s.get("last_encounter"))
        except Exception:
            pass
        p = self.st.s.get("pending")
        if p:
            foe = getattr(self, "foe", None)
            self._say(self._foe_text(foe) if foe else
                      f"★ Shiny en combat : {data.name(p.get('sid'))} ! Il entre dans le dex à la capture.", T["acc1"])
            return
        last = self.st.s.get("last_encounter")
        tgt = h.get("target")
        if not last or not last[0] or not tgt:
            self._say("")
            return
        sid = last[0]
        rel = raregrass.relation(tgt, sid)
        txt = {"cible": "ta cible", "évolution": "évolution de ta cible", "pré-évolution": "pré-évolution de ta cible",
               "même famille": "même famille"}.get(rel, "autre Pokémon")
        col = {"cible": T["acc1"], "évolution": T["green"], "pré-évolution": T["green"], "même famille": T["green"]}.get(rel, T["dim"])
        self._say("")                    # « Dernière rencontre » remplacée par les 3 meilleures Balls

    def _pace(self):
        h = self.st.hunt
        r = P.rate(h)
        if r:
            self.t[2][0].configure(text=f"{fmt_n(round(r))}/h")
            o = P.odds(h, self.st.chain())
            n = P.progress_n(h)
            share = (n / h["count"]) if h.get("count") and h.get("target_only") and not P.is_egg(h) else 1.0
            import math
            need = math.log(0.5) / math.log(1 - 1 / o)
            if n < need and share > 0:
                left_h = (need - n) / (r * share)
                self.t[2][1].configure(text=f"50 % ≈ {fmt_t(left_h * 3600)}")
            else:
                self.t[2][1].configure(text="50 % dépassé")
        else:
            self.t[2][0].configure(text="—")
            self.t[2][1].configure(text="après quelques min")


class ShinyDialog:
    """« Capturé ! » / « Shiny trouvé ! » à la main : choisir l'espèce (la cible par défaut). Petite fenêtre sans bordure, collée au
    panneau, qui ne prend le focus que le temps de taper un nom."""

    def __init__(self, win, default):
        from .window import no_focus
        self.w = win
        self.top = t = tk.Toplevel(win.top)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg=T["acc2"])
        inner = tk.Frame(t, bg=T["panel"])
        inner.pack(fill="both", expand=True, padx=2, pady=2)
        head = tk.Frame(inner, bg=T["panel"])
        head.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(head, text="★ Quel Pokémon ?", bg=T["panel"], fg=GOLD, font=(FONT_B, 12)).pack(side="left")
        Button(head, "✕", small=True, command=self.close, bg=T["panel"]).pack(side="right")
        self.q = tk.StringVar(master=t, value=data.name(default) if default else "")
        e = tk.Entry(inner, textvariable=self.q, bg=T["row"], fg=T["text"], insertbackground=T["text"], relief="flat", font=(FONT, 11), width=28)
        e.pack(padx=12, ipady=4)
        self.list = tk.Frame(inner, bg=T["panel"])
        self.list.pack(padx=12, pady=8, fill="x")
        self.q.trace_add("write", lambda *_: self._fill())
        self._fill()
        t.update_idletasks()
        x = win.top.winfo_rootx() + 10
        y = win.top.winfo_rooty() + 40
        t.geometry(f"+{x}+{y}")
        win.typing(e, hwnd=no_focus(t))

    def _fill(self):
        for c in self.list.winfo_children():
            c.destroy()
        for sp in data.find(self.q.get())[:6]:
            Button(self.list, f"★  {sp['name']}", command=lambda sid=sp["id"]: self._ok(sid)).pack(fill="x", pady=1)

    def _ok(self, sid):
        self.w.st.shiny_found(sid, source="EggBot (à la main)")
        self.close()

    def close(self):
        if self.w._prev_focus is not None:
            from .window import give_focus_back
            prev, self.w._prev_focus = self.w._prev_focus, None
            give_focus_back(None, prev or None)
        self.top.destroy()


class _ShinyOverlay:
    def __init__(self, compact, entry):
        import math
        from . import sound
        from .anim import Animated, CanvasImage
        from .celebrate import Confetti, _confetti_style
        self.c, self.e = compact, entry
        win = compact.w
        f = compact.frame
        f.update_idletasks()
        # taille FIXE du compteur : si le grand menu était ouvert, le cadre mesurait encore sa hauteur (~800 px) -> écran géant, noir
        W, H = int(getattr(compact, "W", 272) or 272), 300
        compact.overlay_h = H                           # le compteur grandit le temps de l'annonce : les boutons du bas ne sont plus coupés
        win._geom = None
        try:
            win.top.geometry(f"{max(win.top.winfo_width(), W)}x{H}")
        except tk.TclError:
            pass
        self.cv = cv = tk.Canvas(f, width=W, height=H, bg=T["panel"], highlightthickness=0)
        cv.place(x=0, y=0, relwidth=1, relheight=1)
        seen = entry.get("kind") == "seen"
        sid = entry.get("target")
        title = "SHINY TROUVÉ !" if seen else ("PHASE CAPTURÉE !" if entry.get("phase") else "SHINY CAPTURÉ !")
        cv.create_text(W / 2, 26, text=title, fill=T["acc1"], font=(FONT_B, 16))
        self.glow = cv.create_oval(W / 2 - 62, 50, W / 2 + 62, 174, fill=T["row"], outline="")
        self.anim = Animated(CanvasImage(cv, cv.create_image(W / 2, 112)), win.img, size=104, shiny=True)
        self.anim.set(sid)
        cv.create_text(W / 2, 192, text=data.name(sid) if sid else "Shiny", fill=T["text"], font=(FONT_B, 14))
        chips = [f"{fmt_n(entry.get('count'))} rencontres"]
        if entry.get("odds") and entry.get("count"):
            x = entry['count'] / entry['odds']
            chips.append(f"{x:.2f}× les chances".replace(".", ",") if x < 0.1 else f"{x:.1f}× les chances".replace(".", ","))
        cv.create_text(W / 2, 214, text="  ·  ".join(chips), fill=T["dim"], font=(FONT, 9))
        sub = "Attrape-le ! Il entre dans le dex à la capture." if seen else "Ajouté au shiny dex · la chasse repart à 0"
        cv.create_text(W / 2, 234, text=sub, fill=T["text"] if seen else T["faint"], font=(FONT_B if seen else FONT, 8), width=W - 20)
        if seen and sid:                                 # shiny à attraper : les 3 meilleures Balls tout de suite (PV pleins, sans statut)
            try:
                from . import catchcalc
                last = compact.st.s.get("last_encounter")
                lv = last[1] if last and last[0] == sid else None
                parts = []
                for name, p, note in catchcalc.top3(sid, lv):
                    pct = "100 %" if p >= 1 else (f"{p * 100:.1f} %" if p >= 0.01 else f"{p * 100:.2f} %").replace(".", ",")
                    parts.append(f"{name.replace(' Ball', '')}{' (1er tour)' if note else ''} {pct}")
                if parts:
                    cv.create_text(W / 2, 252, text="  ·  ".join(parts), fill=GOLD, font=(FONT_B, 8), width=W - 16)
            except Exception:
                pass
        if getattr(compact, "preview", False):          # aperçu : pas de boutons, un clic ferme
            cv.bind("<Button-1>", lambda e: self.close())
        else:
            by = H - 30
            self._btn(W / 2 - 62, by, 108, "Voir la fiche", False, lambda: (self.close(), sid and win.goto_dex(sid)))
            self._btn(W / 2 + 62, by, 108, "OK" if seen else "Continuer", True, self.close)
        sty = compact._eq("confetti", None)[0] if getattr(compact, "preview", False) else _confetti_style(win)
        self.conf = Confetti(cv, W, H, sty, n=45, frames=140)
        self.n, self.W = 0, W
        self._math = math
        if not getattr(compact, "preview", False):      # aperçu (page Profil : confettis, styles...) : sans musique
            sound.play()
        self._tick()
        # « Shiny trouvé ! » reste (il faut l'attraper : Balls conseillées) ; « Shiny / phase capturé(e) ! » part tout seul après 5 s
        cv.after(7000 if getattr(compact, "preview", False) else (45000 if seen else 5000), self.close)

    def _btn(self, cx, cy, w, text, accent, cmd):
        cv = self.cv
        r = cv.create_rectangle(cx - w / 2, cy - 15, cx + w / 2, cy + 15, fill=T["acc1"] if accent else T["row"], outline="")
        t = cv.create_text(cx, cy, text=text, fill=T["on_acc"] if accent else T["text"], font=(FONT_B, 10))
        for it in (r, t):
            cv.tag_bind(it, "<Button-1>", lambda e: cmd())

    def _tick(self):
        try:
            if not self.cv.winfo_exists():
                return
        except tk.TclError:
            return
        self.n += 1
        k = 58 + 5 * (0.5 + 0.5 * self._math.sin(self.n / 9))
        W = self.W
        self.cv.coords(self.glow, W / 2 - k, 112 - k, W / 2 + k, 112 + k)
        self.conf.step()
        self.cv.after(33, self._tick)

    def close(self):
        self.c.overlay_h = 0
        self.c.w._geom = None                           # le compteur reprend sa taille normale
        try:
            self.cv.destroy()
        except tk.TclError:
            pass
        try:
            self.c.refresh()
        except Exception:
            pass
