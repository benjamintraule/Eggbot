"""Scènes animées en fond de la carte de chasseur (onglet Profil) : étoiles, vagues, bulles, braises, neige, pétales, pluie d'or,
aurore, galaxie, rayons, reflet holographique, grille rétro, éclairs, glitch, flammes, lune, poussière, nébuleuse, et dégradé
dont les couleurs défilent. Chaque style de carte en combine plusieurs (profile.CARD_FX).

Les objets du canvas sont créés une fois par dessin de la carte, puis seulement déplacés / recolorés à chaque image."""
import math
import random

from . import profile as PR
from .ui_common import FONT, FONT_B


class CardScene:
    def __init__(self, cv, W, H, motifs, grad, frame):
        self.cv, self.W, self.H = cv, W, H
        self.grad, self.frame = grad, frame
        self.bg = PR.lerp(grad[0], grad[1], 0.5)
        self.rnd = random.Random(7)
        self.ups = []
        for m in motifs:
            fn = getattr(self, "_m_" + m, None)
            if fn:
                up = fn()
                if up:
                    self.ups.append(up)

    # couleur du motif : celle du cadre (ou arc-en-ciel), un peu fondue dans le fond pour garder le texte lisible
    def col(self, u, k=0.0, light=0.0):
        c = PR.rainbow(u) if self.frame == "rainbow" else self.frame
        if light:
            c = PR.lerp(c, "#ffffff", light)
        return PR.lerp(c, self.bg, min(0.95, max(0.0, k)))

    def step(self, t):
        for up in self.ups:
            try:
                up(t)
            except Exception:
                pass

    # ------------------------------------------------------------------ motifs
    def _m_hue(self):
        """Dégradé du fond dont la teinte tourne doucement."""
        cv, g = self.cv, self.grad
        rects = cv.find_withtag("grad")
        n = len(rects)

        def up(t):
            if t % 2:
                return
            shift = PR.rainbow(t / 400)
            for i, it in enumerate(rects):
                base = PR.lerp(g[0], g[1], i / max(1, n))
                cv.itemconfigure(it, fill=PR.lerp(base, shift, 0.22 * (1 - i / max(1, n))))
        return up

    def _m_etoiles(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = []
        for i in range(26):
            x, y = r.uniform(8, W - 8), r.uniform(8, H - 8)
            its.append((cv.create_text(x, y, text="✦" if i % 3 else "·", font=(FONT, 7 + i % 4 * 3), fill=self.bg, tags="cfx"),
                        r.uniform(0, 6.3), r.uniform(0.05, 0.16)))

        def up(t):
            for i, (it, ph, sp) in enumerate(its):
                k = 0.5 + 0.5 * math.sin(t * sp + ph)
                cv.itemconfigure(it, fill=PR.lerp(self.bg, self.col(t / 200 + i / 26, 0, 0.6), 0.15 + 0.7 * k * k))
        return up

    def _m_poussiere(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [(cv.create_oval(0, 0, 0, 0, fill=self.bg, outline="", tags="cfx"), r.uniform(0, W), r.uniform(0, H), r.uniform(0.2, 0.6),
                r.uniform(0, 6)) for _ in range(22)]

        def up(t):
            for it, x0, y0, sp, ph in its:
                x = (x0 + t * sp) % (self.W + 20) - 10
                y = y0 + 8 * math.sin(t / 40 + ph)
                rr = 1.2 + 0.8 * math.sin(t / 15 + ph)
                cv.coords(it, x - rr, y - rr, x + rr, y + rr)
                cv.itemconfigure(it, fill=self.col(ph, 0.45, 0.3))
        return up

    def _m_vagues(self):
        cv, W, H = self.cv, self.W, self.H
        its = [cv.create_line(0, 0, 1, 1, width=3 - j // 2, smooth=True, fill=self.bg, tags="cfx") for j in range(4)]

        def up(t):
            for j, it in enumerate(its):
                pts = []
                for k in range(0, 41):
                    x = W * k / 40
                    pts += [x, H - 70 + j * 16 + 8 * math.sin(x / (55 + j * 9) + t / (9 + j) + j) + 4 * math.sin(x / 23 - t / 7)]
                cv.coords(it, *pts)
                cv.itemconfigure(it, fill=self.col(t / 150 + j / 6, 0.35 + 0.12 * j, 0.15))
        return up

    def _m_bulles(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [[cv.create_oval(0, 0, 0, 0, outline=self.bg, width=1, tags="cfx"), r.uniform(0, 1), r.uniform(10, W - 10),
                r.uniform(0.004, 0.009)] for _ in range(16)]

        def up(t):
            for b in its:
                it, ph0, x0, sp = b
                ph = (ph0 + t * sp) % 1
                y = H + 10 - ph * (H + 30)
                x = x0 + 10 * math.sin(t / 12 + x0)
                rr = 2 + 7 * ph
                cv.coords(it, x - rr, y - rr, x + rr, y + rr)
                cv.itemconfigure(it, outline=self.col(ph + x0 / W, 0.2 + 0.6 * ph * ph, 0.4))
        return up

    def _m_braises(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        fire = ("#fde047", "#fb923c", "#ef4444", "#7f1d1d")
        its = [[cv.create_oval(0, 0, 0, 0, fill=self.bg, outline="", tags="cfx"), r.uniform(0, 1), r.uniform(0, W),
                r.uniform(0.006, 0.014)] for _ in range(34)]

        def up(t):
            for it, ph0, x0, sp in its:
                ph = (ph0 + t * sp) % 1
                y = H + 4 - ph * (H + 10)
                x = x0 + 14 * math.sin(t / 10 + x0) * ph
                rr = 2.4 * (1 - ph) + 0.6
                c = fire[min(3, int(ph * 4))] if self.frame != "rainbow" else PR.rainbow(ph + t / 200)
                cv.coords(it, x - rr, y - rr, x + rr, y + rr)
                cv.itemconfigure(it, fill=PR.lerp(c, self.bg, 0.15 + 0.7 * ph))
        return up

    def _m_flammes(self):
        cv, W, H = self.cv, self.W, self.H
        n = max(12, W // 40)
        its = [cv.create_polygon(0, 0, 0, 0, 0, 0, smooth=True, fill=self.bg, outline="", tags="cfx") for _ in range(n * 2)]
        fire = ("#7f1d1d", "#dc2626", "#f97316", "#fbbf24")

        def up(t):
            for i, it in enumerate(its):
                row = i // n
                k = i % n
                x = W * (k + 0.5 * row) / n
                h = (26 - row * 10) + 16 * (0.5 + 0.5 * math.sin(t / (3 + k % 3) + k * 1.7)) + 8 * math.sin(t / 5.3 + k)
                w = W / n * 0.7
                cv.coords(it, x - w, H, x - w * 0.4, H - h * 0.6, x, H - h, x + w * 0.4, H - h * 0.6, x + w, H)
                c = fire[min(3, row * 2 + (k + t // 6) % 2)] if self.frame != "rainbow" else PR.rainbow(k / n + t / 120)
                cv.itemconfigure(it, fill=PR.lerp(c, self.bg, 0.35))
        return up

    def _m_neige(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [[cv.create_text(0, 0, text="❄" if i % 4 == 0 else "•", font=(FONT, 6 + i % 3 * 3), fill=self.bg, tags="cfx"),
                r.uniform(0, 1), r.uniform(0, W), r.uniform(0.003, 0.008)] for i in range(34)]

        def up(t):
            for it, ph0, x0, sp in its:
                ph = (ph0 + t * sp) % 1
                cv.coords(it, x0 + 18 * math.sin(t / 25 + x0), ph * (H + 20) - 10)
                cv.itemconfigure(it, fill=PR.lerp("#ffffff", self.bg, 0.25 + 0.35 * ph))
        return up

    def _m_feuilles(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        glyphs = ("❀", "✿", "❁", "✾")
        its = [[cv.create_text(0, 0, text=glyphs[i % 4], font=(FONT, 9 + i % 3 * 3), fill=self.bg, tags="cfx"),
                r.uniform(0, 1), r.uniform(0, W), r.uniform(0.002, 0.005)] for i in range(18)]

        def up(t):
            for i, (it, ph0, x0, sp) in enumerate(its):
                ph = (ph0 + t * sp) % 1
                cv.coords(it, x0 + 40 * math.sin(t / 30 + i) + ph * 60, ph * (H + 30) - 15)
                cv.itemconfigure(it, fill=self.col(i / 18 + t / 300, 0.35, 0.25))
        return up

    def _m_pluie_or(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [[cv.create_oval(0, 0, 0, 0, fill=self.bg, outline="", tags="cfx"), r.uniform(0, 1), r.uniform(0, W),
                r.uniform(0.006, 0.012), r.uniform(0, 6)] for _ in range(22)]

        def up(t):
            for it, ph0, x0, sp, sh in its:
                ph = (ph0 + t * sp) % 1
                y = ph * (H + 20) - 10
                w = 4.5 * abs(math.cos(t / 4 + sh)) + 0.6                # la pièce tourne sur elle-même
                cv.coords(it, x0 - w, y - 4.5, x0 + w, y + 4.5)
                gold = PR.lerp("#fbbf24", "#fff7d6", 0.5 + 0.5 * math.cos(t / 4 + sh))
                cv.itemconfigure(it, fill=PR.lerp(gold if self.frame != "rainbow" else PR.rainbow(sh), self.bg, 0.3))
        return up

    def _m_aurore(self):
        cv, W = self.cv, self.W
        its = [cv.create_line(0, 0, 1, 1, width=7 - j * 2, smooth=True, fill=self.bg, capstyle="round", tags="cfx") for j in range(3)]

        def up(t):
            for j, it in enumerate(its):
                pts = []
                for k in range(0, 31):
                    x = W * k / 30
                    pts += [x, 22 + j * 14 + 12 * math.sin(x / (90 + j * 20) + t / (16 + j * 4) + j * 2) + 5 * math.sin(x / 31 + t / 9)]
                cv.coords(it, *pts)
                pal = ("#22c55e", "#2dd4bf", "#a78bfa", "#f0abfc")
                u = (t / 180 + j / 3) % 1 * 4
                c = PR.lerp(pal[int(u) % 4], pal[(int(u) + 1) % 4], u - int(u)) if self.frame != "rainbow" else PR.rainbow(t / 150 + j / 3)
                cv.itemconfigure(it, fill=PR.lerp(c, self.bg, 0.5 + 0.12 * j))
        return up

    def _m_galaxie(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        cx, cy = W * 0.62, H * 0.5
        its = []
        for i in range(70):
            arm = i % 3
            d = r.uniform(8, min(W * 0.45, 190))
            its.append((cv.create_oval(0, 0, 0, 0, fill=self.bg, outline="", tags="cfx"), d, arm * 2.094 + d / 38 + r.uniform(-0.3, 0.3),
                        r.uniform(0.8, 2.2)))

        def up(t):
            for i, (it, d, a0, sz) in enumerate(its):
                a = a0 + t * 0.6 / (d + 20)
                x, y = cx + d * math.cos(a), cy + d * math.sin(a) * 0.45
                cv.coords(it, x - sz, y - sz, x + sz, y + sz)
                cv.itemconfigure(it, fill=self.col(d / 200 + t / 300, 0.05 + d / 700, 0.55))
        return up

    def _m_nebuleuse(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [(cv.create_oval(0, 0, 0, 0, fill=self.bg, outline="", tags="cfx"), r.uniform(0, W), r.uniform(0, H), r.uniform(50, 110),
                r.uniform(0, 6)) for _ in range(6)]

        def up(t):
            for i, (it, x0, y0, rad, ph) in enumerate(its):
                x = x0 + 40 * math.sin(t / 90 + ph)
                y = y0 + 20 * math.cos(t / 70 + ph)
                rr = rad * (0.9 + 0.1 * math.sin(t / 30 + ph))
                cv.coords(it, x - rr, y - rr * 0.6, x + rr, y + rr * 0.6)
                cv.itemconfigure(it, fill=self.col(i / 6 + t / 400, 0.82))
        return up

    def _m_rayons(self):
        cv, W, H = self.cv, self.W, self.H
        cx, cy = W - 120, -30
        its = [cv.create_polygon(0, 0, 0, 0, 0, 0, fill=self.bg, outline="", tags="cfx") for _ in range(12)]

        def up(t):
            for i, it in enumerate(its):
                a = i * math.pi / 6 + t / 160
                L = W
                cv.coords(it, cx, cy, cx + L * math.cos(a - 0.06), cy + L * math.sin(a - 0.06), cx + L * math.cos(a + 0.06),
                          cy + L * math.sin(a + 0.06))
                cv.itemconfigure(it, fill=self.col(i / 12 + t / 250, 0.86 + 0.05 * math.sin(t / 10 + i), 0.4))
        return up

    def _m_holo(self):
        """Reflet holographique : une bande de lumière qui traverse la carte en diagonale."""
        cv, W, H = self.cv, self.W, self.H
        its = [cv.create_polygon(0, 0, 0, 0, 0, 0, 0, 0, fill=self.bg, outline="", tags="cfx") for _ in range(2)]

        def up(t):
            for j, it in enumerate(its):
                x = (t * (9 + j * 4) + j * 300) % (W + 500) - 250
                w = 40 - j * 25
                cv.coords(it, x, 0, x + w, 0, x + w - 120, H, x - 120, H)
                cv.itemconfigure(it, fill=PR.lerp(PR.rainbow(t / 80 + j / 2) if j else "#ffffff", self.bg, 0.86 - 0.04 * j))
        return up

    def _m_grille(self):
        """Grille rétro (synthwave) qui défile vers toi en bas de la carte."""
        cv, W, H = self.cv, self.W, self.H
        hz = H * 0.55
        hl = [cv.create_line(0, 0, 1, 1, fill=self.bg, tags="cfx") for _ in range(8)]
        vl = []
        for k in range(-10, 11):
            vl.append(cv.create_line(W / 2 + k * 14, hz, W / 2 + k * W / 7, H, fill=self.bg, tags="cfx"))

        def up(t):
            c = self.col(t / 200, 0.55, 0.1)
            for it in vl:
                cv.itemconfigure(it, fill=c)
            for i, it in enumerate(hl):
                q = ((i + (t % 20) / 20) / 8) ** 2
                y = hz + (H - hz) * q
                cv.coords(it, 0, y, W, y)
                cv.itemconfigure(it, fill=self.col(t / 200, 0.85 - 0.4 * q, 0.1))
        return up

    def _m_eclairs(self):
        cv, W, H = self.cv, self.W, self.H
        glow = cv.create_line(0, 0, 1, 1, width=6, fill=self.bg, state="hidden", tags="cfx")
        core = cv.create_line(0, 0, 1, 1, width=2, fill=self.bg, state="hidden", tags="cfx")

        def up(t):
            cyc = t // 45
            k = t % 45
            if k > 5 or k == 2:
                cv.itemconfigure(glow, state="hidden")
                cv.itemconfigure(core, state="hidden")
                return
            r = random.Random(cyc * 13)
            x = r.uniform(W * 0.3, W - 40)
            pts, y = [x, 0], 0
            while y < H:
                y += r.uniform(14, 30)
                x += r.uniform(-22, 22)
                pts += [x, y]
            c = self.col(cyc * 0.37, 0, 0.6)
            cv.coords(glow, *pts)
            cv.coords(core, *pts)
            cv.itemconfigure(glow, state="normal", fill=PR.lerp(c, self.bg, 0.6))
            cv.itemconfigure(core, state="normal", fill=PR.lerp("#ffffff", c, 0.3))
        return up

    def _m_glitch(self):
        cv, W, H = self.cv, self.W, self.H
        its = [cv.create_rectangle(0, 0, 0, 0, fill=self.bg, outline="", state="hidden", tags="cfx") for _ in range(7)]

        def up(t):
            on = (t // 3) % 17 in (0, 1, 5)
            r = random.Random(t // 3)
            for i, it in enumerate(its):
                if not on:
                    cv.itemconfigure(it, state="hidden")
                    continue
                y = r.uniform(0, H)
                x = r.uniform(-50, W)
                cv.coords(it, x, y, x + r.uniform(60, 260), y + r.uniform(2, 7))
                cv.itemconfigure(it, state="normal", fill=PR.lerp(("#22d3ee", "#f0abfc", "#ffffff")[i % 3], self.bg, 0.45))
        return up

    def _m_lune(self):
        cv, W = self.cv, self.W
        cx, cy, R = W - 150, 64, 40
        halo = cv.create_oval(0, 0, 0, 0, fill=self.bg, outline="", tags="cfx")
        disc = cv.create_oval(cx - R, cy - R, cx + R, cy + R, fill=self.bg, outline="", tags="cfx")
        bite = cv.create_oval(cx - R + 18, cy - R - 6, cx + R + 18, cy + R - 6, fill=self.bg, outline="", tags="cfx")

        def up(t):
            k = 0.5 + 0.5 * math.sin(t / 18)
            hr = R + 10 + 8 * k
            cv.coords(halo, cx - hr, cy - hr, cx + hr, cy + hr)
            c = self.col(t / 300, 0, 0.2)
            cv.itemconfigure(halo, fill=PR.lerp(c, self.bg, 0.8 - 0.08 * k))
            cv.itemconfigure(disc, fill=PR.lerp(c, self.bg, 0.45))
            cv.itemconfigure(bite, fill=PR.lerp(self.grad[0], self.bg, 0.3))
            d = 18 + 10 * math.sin(t / 60)                              # la lune croît et décroît
            cv.coords(bite, cx - R + d, cy - R - 6, cx + R + d, cy + R - 6)
        return up


# =====================================================================================================================================
# SCÈNES POKÉMON : un vrai décor vivant, avec des Pokémon animés qui le traversent et un ciel qui suit l'HEURE RÉELLE
# (aube, jour, coucher de soleil, nuit étoilée ; certains Pokémon ne sortent que le jour ou que la nuit, comme dans le jeu).
# =====================================================================================================================================
import datetime as _dt

FAST_DAY = {"on": False, "t0": 0}          # « Journée accélérée » (aperçu) : 24 h en 36 s

_SKY = ((0, "#050816", "#141a3a"), (5, "#1e1b4b", "#6b3a6b"), (6.5, "#3b4a8a", "#e8956b"), (8, "#1f5f9e", "#7fb6d9"),
        (12, "#1a5fa8", "#6fa8dc"), (17, "#2c4a8a", "#e0a060"), (19, "#3a2160", "#e2683c"), (20.5, "#1a1540", "#5a2a6a"),
        (22, "#070a1c", "#1a1d40"), (24, "#050816", "#141a3a"))


def _sky_at(h):
    for (h0, a0, b0), (h1, a1, b1) in zip(_SKY, _SKY[1:]):
        if h0 <= h <= h1:
            q = (h - h0) / max(0.01, h1 - h0)
            return PR.lerp(a0, a1, q), PR.lerp(b0, b1, q)
    return _SKY[0][1], _SKY[0][2]


def _night(h):
    """1 la nuit, 0 le jour, en douceur à l'aube et au crépuscule."""
    if 8 <= h <= 17:
        return 0.0
    if h >= 21 or h <= 5:
        return 1.0
    if h < 8:
        return (8 - h) / 3
    return (h - 17) / 4


def time_label(h):
    return ("Nuit" if h < 5 or h >= 21.5 else "Aube" if h < 7 else "Matin" if h < 11 else "Midi" if h < 14 else "Après-midi" if h < 17
            else "Coucher de soleil" if h < 20 else "Crépuscule")


class _Actor:
    """Un Pokémon animé (GIF) posé sur le canvas, qui suit un chemin."""

    def __init__(self, scene, sid, size, path, shiny=False, hours=None, **kw):
        from .anim import Animated, CanvasImage
        self.s, self.path, self.hours, self.kw = scene, path, hours, kw
        cv = scene.cv
        self.item = cv.create_image(-200, -200, tags="cfx")
        self.anim = Animated(CanvasImage(cv, self.item), scene.images, size=size, shiny=shiny)
        self.anim.set(sid)
        self.size = size

    def stop(self):
        a = self.anim
        a.fr, a.sid = [], None
        try:
            if a._job:
                a.l.after_cancel(a._job)
        except Exception:
            pass

    def up(self, t):
        s, k = self.s, self.kw
        cv = s.cv
        h = s.h
        if self.hours and not (self.hours[0] <= h < self.hours[1] if self.hours[0] < self.hours[1]
                               else (h >= self.hours[0] or h < self.hours[1])):
            cv.coords(self.item, -300, -300)
            return
        W, H = s.W, s.H
        ph, sp = k.get("ph", 0.0), k.get("sp", 1.0)
        p = self.path
        if p == "fly":                                   # traverse la carte de droite à gauche en ondulant
            span = W + 2 * self.size + k.get("gap", 300)
            x = W + self.size - ((t * 1.6 * sp + ph * span) % span)
            y = k.get("y", H * 0.35) + k.get("amp", 12) * math.sin(t / k.get("wave", 14) + ph * 6)
        elif p == "swim":                                # nage à la surface (la vague de devant le cache à moitié)
            span = W + 2 * self.size + k.get("gap", 400)
            x = W + self.size - ((t * 0.7 * sp + ph * span) % span)
            y = k.get("y", H * 0.8) + 3 * math.sin(t / 9 + ph * 5)
        elif p == "jump":                                # saute hors de l'eau en cloche, avec des éclaboussures
            per = k.get("per", 90)
            q = ((t * sp + ph * per) % per) / per
            x0 = k.get("x", W * 0.6) + 140 * math.sin(int((t * sp + ph * per) / per) * 2.3)
            if q > 0.45:
                cv.coords(self.item, -300, -300)
                return
            qq = q / 0.45
            x = x0 - 50 * qq
            y = k.get("y", H * 0.82) - k.get("hgt", 90) * 4 * qq * (1 - qq)
            if qq < 0.08 or qq > 0.92:
                s.splash(x, k.get("y", H * 0.82))
        elif p == "float":                               # flotte sur place, dérive un peu
            x = k.get("x", W * 0.7) + k.get("dx", 18) * math.sin(t / 37 + ph * 4)
            y = k.get("y", H * 0.4) + k.get("dy", 8) * math.sin(t / 19 + ph * 3)
        elif p == "orbit":                               # tourne autour d'un point
            a = t * 0.012 * sp + ph * 6.283
            x = k.get("x", W * 0.65) + k.get("rx", 150) * math.cos(a)
            y = k.get("y", H * 0.5) + k.get("ry", 45) * math.sin(a)
        elif p == "ghost":                               # apparaît, clignote, disparaît, réapparaît ailleurs
            per = k.get("per", 110)
            cyc, q = divmod(t * sp + ph * per, per)
            q /= per
            rnd = random.Random(int(cyc) * 7 + int(ph * 100))
            if q > 0.6 or (q > 0.5 and int(t) % 2) or (q < 0.08 and int(t) % 2):
                cv.coords(self.item, -300, -300)
                return
            x = rnd.uniform(W * 0.42, W - 60) + 8 * math.sin(t / 8)
            y = rnd.uniform(H * 0.3, H * 0.7) + 6 * math.sin(t / 11)
        elif p == "teleport":                            # Deoxys : téléportation avec un flash
            per = k.get("per", 70)
            cyc, q = divmod(t * sp + ph * per, per)
            rnd = random.Random(int(cyc) * 13)
            x, y = rnd.uniform(W * 0.45, W - 70), rnd.uniform(H * 0.25, H * 0.7)
            if q < 4:
                s.flashdot(x, y)
                cv.coords(self.item, -300, -300)
                return
        else:                                            # « stand » : posé au sol, respire
            x = k.get("x", W * 0.8)
            y = k.get("y", H * 0.75) + 1.5 * math.sin(t / 10 + ph)
        cv.coords(self.item, x, y)


def _pk(scene, name):
    """Construit la scène Pokémon `name` (l'ordre de création = l'ordre d'empilement : fond -> devant)."""
    S, W, H = scene, scene.W, scene.H
    A = S.actor
    if name == "foret":                                    # Forêt Vestigion : papillons le jour, lucioles et Hoothoot la nuit
        S.sky(); S.stars(30); S.celestial()
        S.ridge("#173d2a", H * 0.55, 18, 0.012, 0.0, 3, "trees")
        A("BUTTERFREE", 56, "fly", y=H * 0.32, sp=0.8, hours=(6, 19), gap=200)
        A("BEAUTIFLY", 52, "fly", y=H * 0.5, sp=0.6, ph=0.5, hours=(7, 18))
        A("NOCTOWL", 64, "fly", y=H * 0.3, sp=0.7, hours=(19, 6), wave=22)
        A("CELEBI", 48, "float", x=W * 0.72, y=H * 0.45, ph=0.3, shiny=True)
        S.ridge("#0f2a1c", H * 0.72, 22, 0.02, 0.15, 7, "trees")
        S.fireflies(26, "#d9f99d", night_only=True); S.leaves(12, ("#4ade80", "#a3e635", "#fde047")); S.fog(3, H * 0.75)
    elif name == "ocean":                                  # Océan : Magicarpe qui saute, Lokhlass qui nage, Goélise / Loupio la nuit
        S.sky(); S.stars(30); S.celestial(); S.clouds(5, (12, 60))
        S.ridge("#1c3d63", H * 0.62, 10, 0.01, 0.0, 2, "mountains")
        A("WINGULL", 46, "fly", y=H * 0.25, sp=1.3, hours=(6, 20))
        A("MAGIKARP", 48, "jump", x=W * 0.62, y=H * 0.8, hgt=95, per=80)
        A("MAGIKARP", 44, "jump", x=W * 0.82, y=H * 0.82, hgt=70, per=80, ph=0.5, shiny=True)
        A("LAPRAS", 70, "swim", y=H * 0.77, sp=0.8)
        S.ridge("#13507a", H * 0.78, 6, 0.03, 1.2, 11, "waves")
        S.glowdots(10, "#fde047", H * 0.82, H * 0.98, night_only=True)        # Loupio qui brillent sous l'eau
        S.ridge("#0d3a5c", H * 0.86, 7, 0.022, 2.0, 5, "waves")
    elif name == "orage":                                  # Orage : pluie, éclairs, Électhor dans les éclairs, Pikachu
        S.sky(dark=0.55); S.clouds(9, (0, 70), dark=True, speed=1.6)
        S.ridge("#202634", H * 0.68, 25, 0.01, 0.0, 4, "mountains")
        A("ZAPDOS", 96, "fly", y=H * 0.32, sp=1.4, gap=150, shiny=True)
        A("RAIKOU", 72, "stand", x=W * 0.9, y=H * 0.68)
        A("PIKACHU", 50, "stand", x=W * 0.72, y=H * 0.78, ph=1)
        S.ridge("#151a24", H * 0.82, 6, 0.02, 0.0, 9, "hills")
        S.rain(70, slant=0.35); S.lightning(per=55)
    elif name == "volcan":                                 # Volcan : coulées de lave, braises, Sulfura, Groudon
        S.sky(warm=0.6); S.stars(20); S.celestial()
        S.volcano(); S.embers(40)
        A("MOLTRES", 90, "fly", y=H * 0.28, sp=1.0, shiny=True, gap=180)
        A("GROUDON", 110, "stand", x=W * 0.86, y=H * 0.64)
        A("MAGMAR", 56, "stand", x=W * 0.66, y=H * 0.8, ph=2)
        S.ridge("#2a0c06", H * 0.88, 5, 0.03, 0.0, 6, "hills", glow="#f97316")
    elif name == "grotte":                                 # Grotte : stalactites, cristaux qui brillent, nuée de Nosferapti
        S.cave(); S.crystals(9)
        for i in range(5):
            A("ZUBAT" if i % 2 else "GOLBAT", 40 if i % 2 else 52, "fly", y=H * (0.3 + 0.08 * i), sp=1.6 + 0.2 * i, ph=i * 0.21, amp=20,
              wave=6, gap=120)
        A("ONIX", 110, "stand", x=W * 0.86, y=H * 0.66)
        A("GEODUDE", 46, "stand", x=W * 0.68, y=H * 0.82, ph=3)
        S.ridge("#120f1c", H * 0.9, 6, 0.04, 0.0, 3, "rocks")
    elif name == "neige":                                  # Frimapic : montagnes enneigées, Artikodin, aurore la nuit
        S.sky(cold=0.5); S.stars(40); S.aurora(night_only=True); S.celestial()
        S.ridge("#cfd8e8", H * 0.55, 45, 0.006, 0.0, 5, "mountains", snowcap=True)
        A("ARTICUNO", 92, "fly", y=H * 0.3, sp=0.9, shiny=True)
        A("GLACEON", 58, "stand", x=W * 0.74, y=H * 0.78)
        A("SNOVER", 58, "stand", x=W * 0.9, y=H * 0.76, ph=2)
        S.ridge("#e6edf7", H * 0.84, 8, 0.02, 0.0, 8, "hills")
        S.snow(60)
    elif name == "hante":                                  # Manoir hanté : pleine lune, brume, Ectoplasma qui apparaît et disparaît
        S.sky(dark=0.75); S.stars(30); S.moon_big()
        S.manor()
        A("GENGAR", 72, "ghost", per=120)
        A("MISDREAVUS", 50, "ghost", per=90, ph=0.4)
        A("DUSKULL", 50, "float", x=W * 0.58, y=H * 0.45, ph=0.7)
        A("DRIFLOON", 50, "fly", y=H * 0.3, sp=0.4, amp=25, wave=30)
        S.bats(6); S.fog(5, H * 0.8, color="#8b7fb8")
    elif name == "ciel":                                   # Pilier céleste : mer de nuages, Rayquaza qui ondule, Altaria
        S.sky(); S.stars(25); S.celestial(); S.clouds(6, (20, 80), speed=0.6)
        A("RAYQUAZA", 120, "fly", y=H * 0.42, sp=0.9, amp=30, wave=18, shiny=True, gap=250)
        A("ALTARIA", 60, "fly", y=H * 0.25, sp=0.6, ph=0.5)
        A("PIDGEOT", 60, "fly", y=H * 0.6, sp=1.2, ph=0.2, hours=(6, 20))
        S.cloudsea()
    elif name == "espace":                                 # Espace : planète, étoiles filantes, Jirachi, Deoxys qui se téléporte
        S.space(); S.planet(); S.shooting(4)
        A("JIRACHI", 56, "float", x=W * 0.6, y=H * 0.4, shiny=True)
        A("DEOXYS", 84, "teleport", per=80)
        A("CLEFAIRY", 46, "orbit", x=W * 0.75, y=H * 0.62, rx=60, ry=14, sp=1.5)
    elif name == "lac":                                    # Lac Vérité : reflet dans l'eau, brume, le trio des lacs
        S.sky(); S.stars(30); S.celestial()
        S.ridge("#24344f", H * 0.58, 30, 0.008, 0.0, 12, "mountains")
        S.lake()
        A("AZELF", 50, "float", x=W * 0.55, y=H * 0.42, ph=0.0)
        A("MESPRIT", 50, "float", x=W * 0.72, y=H * 0.36, ph=0.33)
        A("UXIE", 50, "float", x=W * 0.88, y=H * 0.44, ph=0.66)
        S.fog(4, H * 0.66, color="#c7d2fe"); S.fireflies(14, "#c4b5fd", night_only=False)
    elif name == "abysses":                                # Abysses : sous l'eau, rayons de lumière, Kyogre, Wailord, Lanturn
        S.underwater(); S.lightrays(7)
        A("WAILORD", 120, "swim", y=H * 0.42, sp=0.35, gap=200)
        A("KYOGRE", 110, "fly", y=H * 0.62, sp=0.6, amp=10, wave=30, shiny=True, gap=300)
        A("LANTURN", 50, "float", x=W * 0.6, y=H * 0.78)
        A("LUVDISC", 36, "fly", y=H * 0.3, sp=1.4, ph=0.3, amp=8)
        A("MANTINE", 64, "fly", y=H * 0.2, sp=0.8, ph=0.7, amp=6, wave=40)
        S.seaweed(); S.bubbles(30)
    elif name == "temps":                                  # Dialga & Palkia : horloges qui tournent, distorsion de l'espace
        S.space(); S.clockrings()
        A("DIALGA", 110, "float", x=W * 0.62, y=H * 0.48, dx=10, dy=6)
        A("PALKIA", 110, "float", x=W * 0.86, y=H * 0.5, dx=10, dy=6, ph=0.5)
        S.shooting(3)
    elif name == "distorsion":                             # Monde Distorsion : îles flottantes, glitch, Giratina
        S.sky(dark=0.6, tint="#3b0764"); S.islands()
        A("GIRATINA", 130, "fly", y=H * 0.48, sp=0.5, amp=20, wave=25, gap=200, shiny=True)
        A("DARKRAI", 70, "ghost", per=140)
        S.glitch_lines()
    elif name == "hooh":                                   # Ho-Oh : arc-en-ciel, flammes sacrées, plumes arc-en-ciel
        S.sky(warm=0.4); S.celestial(); S.rainbow(); S.clouds(5, (10, 70), speed=0.8)
        A("HO_OH", 120, "fly", y=H * 0.4, sp=0.8, amp=18, wave=20, gap=220, shiny=True)
        A("SUICUNE", 64, "stand", x=W * 0.7, y=H * 0.8)
        A("ENTEI", 64, "stand", x=W * 0.82, y=H * 0.8, ph=1)
        A("RAIKOU", 64, "stand", x=W * 0.94, y=H * 0.8, ph=2)
        S.feathers(20)
    elif name == "lugia":                                  # Lugia : tempête en mer la nuit, vagues énormes
        S.sky(dark=0.7); S.stars(20); S.moon_big(); S.clouds(7, (0, 50), dark=True, speed=1.2)
        A("LUGIA", 130, "fly", y=H * 0.38, sp=0.7, amp=16, wave=24, gap=220, shiny=True)
        S.ridge("#0b2a45", H * 0.74, 14, 0.02, 1.5, 4, "waves")
        A("LAPRAS", 64, "swim", y=H * 0.8, sp=0.5, ph=0.5)
        S.ridge("#081d33", H * 0.84, 16, 0.014, 2.4, 9, "waves", foam=True)
        S.rain(50, slant=0.5); S.lightning(per=80)
    elif name == "arceus":                                 # Arceus : anneaux d'or, rayons divins, les légendaires en orbite
        S.space(gold=True); S.godrays(); S.clockrings(gold=True)
        A("ARCEUS", 120, "float", x=W * 0.72, y=H * 0.5, dx=6, dy=8, shiny=True)
        for i, sid in enumerate(("DIALGA", "PALKIA", "GIRATINA", "RAYQUAZA", "LUGIA", "HO_OH")):
            A(sid, 44, "orbit", x=W * 0.72, y=H * 0.52, rx=170, ry=60, sp=0.8, ph=i / 6)
        S.feathers(25, gold=True)


class _PKMixin:
    """Les briques des scènes Pokémon (ciel à l'heure, astres, reliefs, météo, effets) ajoutées à CardScene."""

    def _init_pk(self, name, images):
        self.images = images
        self.actors = []
        self.h = self.hour(0)
        self.nf = _night(self.h)
        self._flash = 0
        self._fx_splash = []
        _pk(self, name)

    def hour(self, t):
        if FAST_DAY["on"]:
            return (FAST_DAY.get("h0", 6.0) + t * 0.04) % 24
        n = _dt.datetime.now()
        return n.hour + n.minute / 60

    def actor(self, sid, size, path, **kw):
        a = _Actor(self, sid, size, path, **kw)
        self.actors.append(a)
        self.ups.append(a.up)

    def destroy(self):
        for a in getattr(self, "actors", ()):
            a.stop()

    def lit(self, c, k=1.0):
        """Couleur d'un décor éclairée selon l'heure (plus sombre et bleutée la nuit)."""
        return PR.lerp(c, "#0a0f24", 0.62 * self.nf * k)

    # ---- ciel, astres
    def sky(self, dark=0.0, warm=0.0, cold=0.0, tint=None):
        cv = self.cv
        rects = cv.find_withtag("grad")
        n = len(rects)
        S = self

        def up(t):
            S.h = S.hour(t)
            S.nf = _night(S.h)
            if t % (2 if FAST_DAY["on"] else 15) and not S._flash and t > 1:
                return
            a, b = _sky_at(S.h)
            if warm:
                a, b = PR.lerp(a, "#7c2d12", warm * 0.5), PR.lerp(b, "#f97316", warm * 0.45)
            if cold:
                a, b = PR.lerp(a, "#0c4a6e", cold * 0.3), PR.lerp(b, "#bae6fd", cold * 0.25)
            if tint:
                a, b = PR.lerp(a, tint, 0.5), PR.lerp(b, tint, 0.35)
            if dark:
                a, b = PR.lerp(a, "#05060d", dark), PR.lerp(b, "#0b0d1a", dark * 0.8)
            fl = S._flash
            if fl:
                S._flash -= 1
            for i, it in enumerate(rects):
                c = PR.lerp(a, b, i / max(1, n))
                if fl:
                    c = PR.lerp(c, "#e0e7ff", 0.55 if fl > 1 else 0.25)
                cv.itemconfigure(it, fill=c)
        self.ups.append(up)

    def stars(self, n):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [(cv.create_oval(0, 0, 0, 0, fill="#000000", outline="", state="hidden", tags="cfx"), r.uniform(0, W), r.uniform(0, H * 0.6),
                r.uniform(0.6, 1.6), r.uniform(0, 6)) for _ in range(n)]

        def up(t):
            nf = self.nf
            for it, x, y, s, ph in its:
                if nf < 0.15:
                    cv.itemconfigure(it, state="hidden")
                    continue
                k = 0.5 + 0.5 * math.sin(t / 6 + ph)
                rr = s * (0.6 + 0.6 * k)
                cv.coords(it, x - rr, y - rr, x + rr, y + rr)
                cv.itemconfigure(it, state="normal", fill=PR.lerp(self.sky_c(y), "#ffffff", nf * (0.4 + 0.6 * k)))
        self.ups.append(up)

    def sky_c(self, y):
        a, b = _sky_at(self.h)
        return PR.lerp(a, b, y / self.H)

    def celestial(self):
        """Soleil de 6 h à 20 h, lune de 19 h à 7 h, qui suivent l'heure réelle d'un bord à l'autre de la carte."""
        cv, W, H = self.cv, self.W, self.H
        sh = cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx")
        sd = cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx")
        mh = cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx")
        md = cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx")
        mb = cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx")

        def place(q, r, halo, disc, col, hcol, k):
            x = W * 0.25 + (W * 0.75 + 60) * q - 30 if q >= 0 else -999
            y = H * 0.78 - math.sin(math.pi * max(0.0, min(1.0, q))) * H * 0.62
            hr = r * (1.9 + 0.15 * math.sin(k))
            cv.coords(halo, x - hr, y - hr, x + hr, y + hr)
            cv.coords(disc, x - r, y - r, x + r, y + r)
            cv.itemconfigure(halo, fill=PR.lerp(hcol, self.sky_c(y), 0.75))
            cv.itemconfigure(disc, fill=col)
            return x, y

        def up(t):
            h = self.h
            if 6 <= h <= 20:
                q = (h - 6) / 14
                low = 1 - math.sin(math.pi * q)
                place(q, 16, sh, sd, PR.lerp("#fff7c2", "#fb923c", low), PR.lerp("#fde68a", "#f97316", low), t / 9)
            else:
                cv.coords(sh, -99, -99, -98, -98)
                cv.coords(sd, -99, -99, -98, -98)
            if h >= 19 or h <= 7:
                q = ((h - 19) % 24) / 12
                x, y = place(q, 12, mh, md, "#f1f5f9", "#c7d2fe", t / 14)
                cv.coords(mb, x - 6, y - 13, x + 18, y + 11)              # croissant
                cv.itemconfigure(mb, fill=self.sky_c(y))
            else:
                for it in (mh, md, mb):
                    cv.coords(it, -99, -99, -98, -98)
        self.ups.append(up)

    def moon_big(self):
        cv, W, H = self.cv, self.W, self.H
        cx, cy, R = W - 170, 58, 36
        halos = [cv.create_oval(cx - R - d, cy - R - d, cx + R + d, cy + R + d, fill="#000", outline="", tags="cfx") for d in (34, 20, 9)]
        disc = cv.create_oval(cx - R, cy - R, cx + R, cy + R, fill="#e5e7eb", outline="", tags="cfx")
        craters = [cv.create_oval(cx + dx - rr, cy + dy - rr, cx + dx + rr, cy + dy + rr, fill="#cbd5e1", outline="", tags="cfx")
                   for dx, dy, rr in ((-10, -8, 7), (12, 6, 5), (-4, 14, 4), (14, -14, 3))]

        def up(t):
            k = 0.5 + 0.5 * math.sin(t / 25)
            for i, it in enumerate(halos):
                cv.itemconfigure(it, fill=PR.lerp("#c7d2fe", self.sky_c(cy), 0.88 - 0.1 * i - 0.04 * k))
        self.ups.append(up)

    # ---- reliefs
    def ridge(self, color, base, amp, freq, speed, seed, kind="hills", snowcap=False, glow=None, foam=False):
        cv, W, H = self.cv, self.W, self.H
        r = random.Random(seed)
        ph = [r.uniform(0, 6) for _ in range(4)]
        poly = cv.create_polygon(0, 0, 0, 0, 0, 0, fill=color, outline="", smooth=kind in ("hills", "waves"), tags="cfx")
        cap = cv.create_polygon(0, 0, 0, 0, 0, 0, fill="#ffffff", outline="", tags="cfx") if snowcap else None
        foam_it = cv.create_line(0, 0, 1, 1, fill="#ffffff", width=2, smooth=True, tags="cfx") if foam else None
        trees = kind == "trees"
        rocks = kind == "rocks"
        step = 6 if kind == "waves" else (14 if trees else 10)
        static = speed == 0

        def y_at(x, t):
            off = t * speed
            xx = x + off
            if kind == "mountains":
                v = abs(math.sin(xx * freq + ph[0])) * amp * 1.2 + math.sin(xx * freq * 2.7 + ph[1]) * amp * 0.35
                return base - v
            if trees:
                k = (xx // 14)
                hh = amp * (0.6 + 0.4 * abs(math.sin(k * 1.7 + ph[0])))
                return base - (hh if int(xx) % 14 < 7 else hh * 0.3) - amp * 0.4 * math.sin(xx * freq + ph[1])
            if rocks:
                return base - abs(math.sin(xx * freq * 3 + ph[0])) * amp * 2
            if kind == "waves":
                return base - amp * math.sin(xx * freq + ph[0] + t * 0.05 * speed) - amp * 0.4 * math.sin(xx * freq * 2.3 - t * 0.07)
            return base - amp * math.sin(xx * freq + ph[0]) - amp * 0.5 * math.sin(xx * freq * 2.1 + ph[1])

        last = {"nf": None}

        def up(t):
            if static and last["nf"] is not None and abs(last["nf"] - self.nf) < 0.02 and not foam:
                return
            last["nf"] = self.nf
            pts = [0, H]
            top = []
            for x in range(-step, int(W) + 2 * step, step):
                y = y_at(x, t)
                pts += [x, y]
                top.append((x, y))
            pts += [W, H]
            cv.coords(poly, *pts)
            c = self.lit(color)
            if glow:
                c = PR.lerp(c, glow, 0.15 + 0.1 * math.sin(t / 7))
            cv.itemconfigure(poly, fill=c)
            if cap:
                cpts = []
                for x, y in top:
                    cpts += [x, y]
                for x, y in reversed(top):
                    cpts += [x, min(base - amp * 0.55, y + 10)]
                cv.coords(cap, *cpts)
                cv.itemconfigure(cap, fill=self.lit("#f8fafc"))
            if foam_it:
                fp = []
                for x, y in top:
                    fp += [x, y]
                cv.coords(foam_it, *fp)
                cv.itemconfigure(foam_it, fill=self.lit("#e0f2fe", 0.6))
        self.ups.append(up)

    def volcano(self):
        cv, W, H = self.cv, self.W, self.H
        cx = W * 0.55
        body = cv.create_polygon(cx - 260, H, cx - 40, H * 0.32, cx + 40, H * 0.32, cx + 260, H, fill="#3b1a10", outline="", tags="cfx")
        lava = [cv.create_line(0, 0, 1, 1, fill="#f97316", width=4 - i, smooth=True, tags="cfx") for i in range(3)]
        crater = cv.create_oval(cx - 44, H * 0.32 - 10, cx + 44, H * 0.32 + 8, fill="#f97316", outline="", tags="cfx")

        def up(t):
            cv.itemconfigure(body, fill=self.lit("#3b1a10", 0.5))
            k = 0.5 + 0.5 * math.sin(t / 6)
            cv.itemconfigure(crater, fill=PR.lerp("#fde047", "#dc2626", k))
            for i, it in enumerate(lava):                         # coulées qui descendent le long des pentes
                side = -1 if i == 0 else (1 if i == 1 else -0.35)
                pts = []
                for j in range(14):
                    q = j / 13
                    pts += [cx + side * (36 + 215 * q) + 6 * math.sin(j * 1.3 + t / 9 + i), H * 0.32 + q * H * 0.68 + 2]
                cv.coords(it, *pts)
                cv.itemconfigure(it, fill=PR.lerp("#fbbf24", "#dc2626", 0.5 + 0.5 * math.sin(t / 5 + i)))
        self.ups.append(up)

    def cave(self):
        cv, W, H = self.cv, self.W, self.H
        for it in cv.find_withtag("grad"):
            cv.itemconfigure(it, fill="#0d0b16")
        r = random.Random(4)
        top = [0, 0]
        for x in range(0, int(W) + 20, 20):
            top += [x, r.uniform(8, 26) if x % 40 else r.uniform(35, 70)]
        top += [W, 0]
        cv.create_polygon(*top, fill="#1a1626", outline="", tags="cfx")

    def crystals(self, n):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = []
        for i in range(n):
            x, y, s = r.uniform(W * 0.35, W - 20), r.choice((H - 6, r.uniform(20, 50))), r.uniform(8, 16)
            d = -1 if y > H / 2 else 1
            its.append((cv.create_polygon(x - s / 2, y, x, y + d * s * 2.2, x + s / 2, y, fill="#000", outline="", tags="cfx"),
                        r.uniform(0, 6), r.choice(("#a78bfa", "#22d3ee", "#f0abfc", "#4ade80"))))

        def up(t):
            for it, ph, c in its:
                cv.itemconfigure(it, fill=PR.lerp(c, "#0d0b16", 0.35 + 0.35 * math.sin(t / 9 + ph)))
        self.ups.append(up)

    def manor(self):
        cv, W, H = self.cv, self.W, self.H
        x0 = W - 330
        cv.create_polygon(x0, H, x0, H * 0.5, x0 + 40, H * 0.32, x0 + 80, H * 0.5, x0 + 80, H * 0.42, x0 + 200, H * 0.42, x0 + 200, H * 0.55,
                          x0 + 240, H * 0.36, x0 + 280, H * 0.55, x0 + 280, H, fill="#0b0a12", outline="", tags="cfx")
        wins = [cv.create_rectangle(x0 + dx, H * dy, x0 + dx + 10, H * dy + 14, fill="#000", outline="", tags="cfx")
                for dx, dy in ((30, 0.58), (110, 0.55), (150, 0.55), (230, 0.62), (110, 0.75), (230, 0.8))]
        cv.create_polygon(0, H, 0, H * 0.85, W * 0.4, H * 0.8, W, H * 0.88, W, H, fill="#08070d", outline="", tags="cfx")

        def up(t):
            for i, it in enumerate(wins):
                on = (t // 20 + i * 3) % 7 != 0
                cv.itemconfigure(it, fill=PR.lerp("#fbbf24", "#f97316", 0.5 + 0.5 * math.sin(t / 3 + i)) if on else "#1a1208")
        self.ups.append(up)

    def lake(self):
        cv, W, H = self.cv, self.W, self.H
        water = cv.create_rectangle(0, H * 0.66, W, H, fill="#000", outline="", tags="cfx")
        shimmer = [cv.create_line(0, 0, 1, 1, fill="#000", width=1, tags="cfx") for _ in range(14)]

        def up(t):
            a, b = _sky_at(self.h)
            cv.itemconfigure(water, fill=PR.lerp(b, "#0b1a33", 0.5))
            for i, it in enumerate(shimmer):
                y = H * 0.7 + i * 5
                x = (i * 97 + t * (0.6 + i % 3 * 0.3)) % (W + 120) - 60
                cv.coords(it, x, y, x + 40 + 20 * math.sin(t / 10 + i), y)
                cv.itemconfigure(it, fill=PR.lerp(a, "#ffffff", 0.35 + 0.2 * math.sin(t / 7 + i)))
        self.ups.append(up)

    def islands(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = []
        for i in range(5):
            x, y, s = r.uniform(W * 0.3, W - 40), r.uniform(H * 0.2, H * 0.85), r.uniform(18, 40)
            its.append((cv.create_polygon(0, 0, 0, 0, 0, 0, fill="#2e1065", outline="", tags="cfx"),
                        cv.create_rectangle(0, 0, 0, 0, fill="#4c1d95", outline="", tags="cfx"), x, y, s, r.uniform(0, 6)))

        def up(t):
            for poly, grass, x, y, s, ph in its:
                yy = y + 8 * math.sin(t / 30 + ph)
                inv = i_inv = (int(ph * 10) % 2 == 0)              # certaines îles sont à l'envers (Monde Distorsion)
                d = -1 if inv else 1
                cv.coords(poly, x - s, yy, x + s, yy, x, yy + d * s * 1.3)
                cv.coords(grass, x - s, yy - d * 3, x + s, yy)
        self.ups.append(up)

    def space(self, gold=False):
        cv, W, H = self.cv, self.W, self.H
        rects = cv.find_withtag("grad")
        for i, it in enumerate(rects):
            cv.itemconfigure(it, fill=PR.lerp("#1a1405" if gold else "#0b0420", "#000000", i / max(1, len(rects))))
        self.nf = 1.0
        self.h = 0.0
        self.stars(60)
        r = random.Random(9)
        neb = [(cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx"), r.uniform(0, W), r.uniform(0, H), r.uniform(60, 120),
                r.choice(("#4c1d95", "#1e3a8a", "#831843") if not gold else ("#713f12", "#78350f")), r.uniform(0, 6)) for _ in range(4)]

        def up(t):
            self.nf, self.h = 1.0, 0.0
            for it, x, y, rad, c, ph in neb:
                xx = x + 30 * math.sin(t / 120 + ph)
                cv.coords(it, xx - rad, y - rad * 0.5, xx + rad, y + rad * 0.5)
                cv.itemconfigure(it, fill=PR.lerp(c, "#000000", 0.55 + 0.1 * math.sin(t / 40 + ph)))
        self.ups.insert(0, up)
        cv.tag_lower("cfx")
        cv.tag_lower("grad")

    def planet(self):
        cv, W, H = self.cv, self.W, self.H
        cx, cy, R = W - 120, H * 0.75, 70
        cv.create_oval(cx - R, cy - R, cx + R, cy + R, fill="#1e3a8a", outline="", tags="cfx")
        cv.create_oval(cx - R + 14, cy - R + 8, cx + R - 4, cy + R - 20, fill="#2563eb", outline="", tags="cfx")
        ring = cv.create_oval(cx - R - 50, cy - 14, cx + R + 50, cy + 14, outline="#93c5fd", width=3, tags="cfx")

        def up(t):
            cv.itemconfigure(ring, outline=PR.lerp("#93c5fd", "#f0abfc", 0.5 + 0.5 * math.sin(t / 30)))
        self.ups.append(up)

    def underwater(self):
        cv = self.cv
        rects = cv.find_withtag("grad")

        def up(t):
            self.h = self.hour(t)
            self.nf = _night(self.h)
            if t % 15 and t > 1:
                return
            top = PR.lerp("#0e7490", "#082f49", self.nf * 0.7)
            for i, it in enumerate(rects):
                cv.itemconfigure(it, fill=PR.lerp(top, "#020b18", i / max(1, len(rects))))
        self.ups.append(up)

    def lightrays(self, n):
        cv, W, H = self.cv, self.W, self.H
        its = [cv.create_polygon(0, 0, 0, 0, 0, 0, 0, 0, fill="#000", outline="", tags="cfx") for _ in range(n)]

        def up(t):
            for i, it in enumerate(its):
                x = W * (0.2 + 0.12 * i) + 20 * math.sin(t / 50 + i)
                w = 14 + 10 * math.sin(t / 30 + i * 2)
                cv.coords(it, x, 0, x + w, 0, x + w + 80, H, x + 40, H)
                cv.itemconfigure(it, fill=PR.lerp("#67e8f9", "#062a3c", 0.82 + 0.06 * math.sin(t / 15 + i) + 0.1 * self.nf))
        self.ups.append(up)

    def seaweed(self):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [(cv.create_line(0, 0, 1, 1, fill="#14532d", width=5, smooth=True, capstyle="round", tags="cfx"), r.uniform(W * 0.3, W),
                r.uniform(30, 70), r.uniform(0, 6)) for _ in range(10)]

        def up(t):
            for it, x, hgt, ph in its:
                pts = []
                for j in range(7):
                    q = j / 6
                    pts += [x + 10 * q * math.sin(t / 14 + ph + q * 3), H - hgt * q]
                cv.coords(it, *pts)
        self.ups.append(up)

    def clockrings(self, gold=False):
        cv, W, H = self.cv, self.W, self.H
        cx, cy = W * 0.72, H * 0.5
        its = []
        for i, rr in enumerate((60, 90, 120, 160)):
            its.append((cv.create_arc(cx - rr, cy - rr * 0.6, cx + rr, cy + rr * 0.6, start=0, extent=250, style="arc", width=3 - i % 2,
                                      outline="#000", tags="cfx"), i))
        ticks = [cv.create_line(0, 0, 1, 1, fill="#000", width=2, tags="cfx") for _ in range(12)]

        def up(t):
            for it, i in its:
                d = 1 if i % 2 else -1
                cv.itemconfigure(it, start=(t * (1.5 + i * 0.6) * d) % 360,
                                 outline=PR.lerp(("#fbbf24" if gold else ("#60a5fa", "#f472b6")[i % 2]), "#000000", 0.45))
            for k, it in enumerate(ticks):
                a = k * math.pi / 6 + t * 0.01
                cv.coords(it, cx + 120 * math.cos(a), cy + 72 * math.sin(a), cx + 132 * math.cos(a), cy + 79 * math.sin(a))
                cv.itemconfigure(it, fill=PR.lerp("#fde68a" if gold else "#c7d2fe", "#000000", 0.4))
        self.ups.append(up)

    def godrays(self):
        cv, W, H = self.cv, self.W, self.H
        cx, cy = W * 0.72, H * 0.5
        its = [cv.create_polygon(0, 0, 0, 0, 0, 0, fill="#000", outline="", tags="cfx") for _ in range(16)]

        def up(t):
            for i, it in enumerate(its):
                a = i * math.pi / 8 + t / 200
                cv.coords(it, cx, cy, cx + 700 * math.cos(a - 0.05), cy + 700 * math.sin(a - 0.05), cx + 700 * math.cos(a + 0.05),
                          cy + 700 * math.sin(a + 0.05))
                cv.itemconfigure(it, fill=PR.lerp("#fbbf24", "#0d0a02", 0.8 + 0.08 * math.sin(t / 12 + i)))
        self.ups.append(up)

    def rainbow(self):
        cv, W, H = self.cv, self.W, self.H
        cols = ("#ef4444", "#f97316", "#facc15", "#22c55e", "#3b82f6", "#8b5cf6")
        its = [cv.create_arc(W * 0.3 - 0, H * 0.25 + i * 7, W + 120 - i * 7 * 2, H * 1.9 - i * 7, start=0, extent=180, style="arc", width=7,
                             outline="#000", tags="cfx") for i in range(6)]

        def up(t):
            for i, it in enumerate(its):
                cv.itemconfigure(it, outline=PR.lerp(cols[i], self.sky_c(H * 0.4), 0.45 + 0.15 * math.sin(t / 20) + 0.3 * self.nf))
        self.ups.append(up)

    def cloudsea(self):
        cv, W, H = self.cv, self.W, self.H
        its = [cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx") for _ in range(16)]

        def up(t):
            for i, it in enumerate(its):
                x = (i * 70 + t * (0.4 + (i % 3) * 0.2)) % (W + 160) - 80
                y = H * 0.86 + (i % 3) * 8
                cv.coords(it, x - 60, y - 22, x + 60, y + 22)
                cv.itemconfigure(it, fill=self.lit(PR.lerp("#f8fafc", "#cbd5e1", (i % 3) / 3), 0.8))
        self.ups.append(up)

    # ---- météo et particules
    def clouds(self, n, yr, dark=False, speed=1.0):
        cv, W, r = self.cv, self.W, self.rnd
        its = [[cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx") for _ in range(3)] + [r.uniform(0, W), r.uniform(*yr),
               r.uniform(30, 60), r.uniform(0.2, 0.5)] for _ in range(n)]

        def up(t):
            for c in its:
                a, b, d, x0, y, s, sp = c
                x = (x0 - t * sp * speed) % (W + 200) - 100
                base = "#334155" if dark else "#f1f5f9"
                col = PR.lerp(self.lit(base, 0.9), self.sky_c(y), 0.35)
                for k, it in enumerate((a, b, d)):
                    dx = (k - 1) * s * 0.6
                    rr = s * (0.55 if k != 1 else 0.75)
                    cv.coords(it, x + dx - rr, y - rr * 0.55, x + dx + rr, y + rr * 0.55)
                    cv.itemconfigure(it, fill=col)
        self.ups.append(up)

    def fog(self, n, y, color="#e2e8f0"):
        cv, W = self.cv, self.W
        its = [cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx") for _ in range(n)]

        def up(t):
            for i, it in enumerate(its):
                x = (i * 220 + t * 0.5) % (W + 300) - 150
                cv.coords(it, x - 140, y - 12 + 6 * math.sin(t / 30 + i), x + 140, y + 12)
                cv.itemconfigure(it, fill=PR.lerp(color, self.sky_c(y), 0.75))
        self.ups.append(up)

    def rain(self, n, slant=0.3):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [(cv.create_line(0, 0, 1, 1, fill="#94a3b8", width=1, tags="cfx"), r.uniform(0, W + 100), r.uniform(0, 1), r.uniform(0.03, 0.05))
               for _ in range(n)]

        def up(t):
            for it, x0, ph, sp in its:
                q = (ph + t * sp) % 1
                y = q * (H + 20) - 10
                x = x0 - y * slant
                cv.coords(it, x, y, x - 10 * slant, y + 10)
        self.ups.append(up)

    def snow(self, n):
        self._m_neige_n = n
        for _ in range(1):
            cv, W, H, r = self.cv, self.W, self.H, self.rnd
            its = [[cv.create_oval(0, 0, 0, 0, fill="#ffffff", outline="", tags="cfx"), r.uniform(0, 1), r.uniform(0, W), r.uniform(0.003, 0.008),
                    r.uniform(1, 2.6)] for _ in range(n)]

            def up(t):
                for it, ph0, x0, sp, s in its:
                    ph = (ph0 + t * sp) % 1
                    x, y = x0 + 15 * math.sin(t / 25 + x0), ph * (H + 20) - 10
                    cv.coords(it, x - s, y - s, x + s, y + s)
            self.ups.append(up)

    def fireflies(self, n, color, night_only=True):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [(cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx"), r.uniform(W * 0.2, W), r.uniform(H * 0.3, H), r.uniform(0, 6))
               for _ in range(n)]

        def up(t):
            v = self.nf if night_only else max(0.4, self.nf)
            for it, x0, y0, ph in its:
                if v < 0.2:
                    cv.coords(it, -9, -9, -8, -8)
                    continue
                k = 0.5 + 0.5 * math.sin(t / 5 + ph)
                x, y = x0 + 20 * math.sin(t / 40 + ph), y0 + 12 * math.cos(t / 33 + ph)
                rr = 1 + 1.6 * k
                cv.coords(it, x - rr, y - rr, x + rr, y + rr)
                cv.itemconfigure(it, fill=PR.lerp(color, self.sky_c(y), (1 - k) * 0.8 + (1 - v) * 0.2))
        self.ups.append(up)

    def glowdots(self, n, color, y0, y1, night_only=True):
        cv, W, r = self.cv, self.W, self.rnd
        its = [(cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx"), r.uniform(W * 0.3, W), r.uniform(y0, y1), r.uniform(0, 6))
               for _ in range(n)]

        def up(t):
            for it, x, y, ph in its:
                if night_only and self.nf < 0.3:
                    cv.coords(it, -9, -9, -8, -8)
                    continue
                k = 0.5 + 0.5 * math.sin(t / 7 + ph)
                rr = 1.5 + 2 * k
                xx = x + 10 * math.sin(t / 50 + ph)
                cv.coords(it, xx - rr, y - rr, xx + rr, y + rr)
                cv.itemconfigure(it, fill=PR.lerp(color, "#0d3a5c", 0.6 - 0.5 * k))
        self.ups.append(up)

    def leaves(self, n, cols):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [(cv.create_oval(0, 0, 0, 0, fill="#000", outline="", tags="cfx"), r.uniform(0, 1), r.uniform(0, W), r.uniform(0.003, 0.006),
                r.choice(cols)) for _ in range(n)]

        def up(t):
            for it, ph0, x0, sp, c in its:
                ph = (ph0 + t * sp) % 1
                x, y = x0 + 30 * math.sin(t / 20 + x0) + ph * 60, ph * (H + 20) - 10
                w = 4 * abs(math.cos(t / 6 + x0))
                cv.coords(it, x - w - 1, y - 2.5, x + w + 1, y + 2.5)
                cv.itemconfigure(it, fill=self.lit(c, 0.7))
        self.ups.append(up)

    def feathers(self, n, gold=False):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [(cv.create_text(0, 0, text="❦" if i % 2 else "✦", font=(FONT, 9 + i % 3 * 2), fill="#000", tags="cfx"), r.uniform(0, 1),
                r.uniform(0, W), r.uniform(0.003, 0.006)) for i in range(n)]

        def up(t):
            for i, (it, ph0, x0, sp) in enumerate(its):
                ph = (ph0 + t * sp) % 1
                cv.coords(it, x0 + 30 * math.sin(t / 22 + i), ph * (H + 20) - 10)
                cv.itemconfigure(it, fill="#fbbf24" if gold and i % 2 else PR.rainbow(i / n + t / 200))
        self.ups.append(up)

    def embers(self, n):
        self._m_braises_n = n
        up = self._m_braises()
        if up:
            self.ups.append(up)

    def bubbles(self, n):
        up = self._m_bulles()
        if up:
            self.ups.append(up)

    def bats(self, n):
        cv, W, H, r = self.cv, self.W, self.H, self.rnd
        its = [(cv.create_text(0, 0, text="︶", font=(FONT_B, 10), fill="#000000", tags="cfx"), r.uniform(0, 1), r.uniform(20, H * 0.5),
                r.uniform(0.004, 0.008)) for _ in range(n)]

        def up(t):
            for i, (it, ph0, y0, sp) in enumerate(its):
                ph = (ph0 + t * sp) % 1
                cv.coords(it, W + 20 - ph * (W + 40), y0 + 10 * math.sin(t / 5 + i))
                cv.itemconfigure(it, text="︶" if (t // 3 + i) % 2 else "︵", fill="#05040a")
        self.ups.append(up)

    def shooting(self, n):
        cv, W, H = self.cv, self.W, self.H
        its = [cv.create_line(0, 0, 1, 1, fill="#ffffff", width=2, capstyle="round", tags="cfx") for _ in range(n)]

        def up(t):
            for i, it in enumerate(its):
                per = 70 + i * 23
                q = ((t + i * 37) % per) / per
                if q > 0.3:
                    cv.coords(it, -9, -9, -8, -8)
                    continue
                cyc = (t + i * 37) // per
                x0 = (cyc * 173 + i * 91) % W + 100
                x, y = x0 - q * 900, q * 330 - 10
                cv.coords(it, x, y, x + 40, y - 15)
                cv.itemconfigure(it, fill=PR.lerp("#ffffff", "#000000", q * 2))
        self.ups.append(up)

    def aurora(self, night_only=True):
        """Aurore boréale qui n'apparaît que la nuit."""
        cv = self.cv
        before = set(cv.find_withtag("cfx"))
        up = self._m_aurore()
        mine = [i for i in cv.find_withtag("cfx") if i not in before]

        def wrap(t):
            if night_only and self.nf < 0.35:
                for it in mine:
                    cv.itemconfigure(it, state="hidden")
                return
            for it in mine:
                cv.itemconfigure(it, state="normal")
            up(t)
        self.ups.append(wrap)

    def lightning(self, per=60):
        cv, W, H = self.cv, self.W, self.H
        glow = cv.create_line(0, 0, 1, 1, width=7, fill="#000", state="hidden", tags="cfx")
        core = cv.create_line(0, 0, 1, 1, width=2, fill="#ffffff", state="hidden", tags="cfx")

        def up(t):
            cyc, k = divmod(t, per)
            if k > 5 or k == 2:
                cv.itemconfigure(glow, state="hidden")
                cv.itemconfigure(core, state="hidden")
                return
            if k == 0:
                self._flash = 3                                 # le ciel s'illumine
            rr = random.Random(cyc * 11)
            x = rr.uniform(W * 0.35, W - 40)
            pts, y = [x, 0], 0
            while y < H * 0.85:
                y += rr.uniform(12, 26)
                x += rr.uniform(-20, 20)
                pts += [x, y]
            cv.coords(glow, *pts)
            cv.coords(core, *pts)
            cv.itemconfigure(glow, state="normal", fill="#a5b4fc")
            cv.itemconfigure(core, state="normal")
        self.ups.append(up)

    def glitch_lines(self):
        up = self._m_glitch()
        if up:
            self.ups.append(up)

    def splash(self, x, y):
        cv = self.cv
        for k in range(5):
            it = cv.create_oval(0, 0, 0, 0, fill="#e0f2fe", outline="", tags="cfx")
            self._fx_splash.append([it, x, y, (k - 2) * 1.4, -2.5 - (k % 2), 10])

    def flashdot(self, x, y):
        cv = self.cv
        it = cv.create_oval(x - 30, y - 30, x + 30, y + 30, fill="#f0abfc", outline="", tags="cfx")
        self._fx_splash.append([it, x, y, 0, 0, 3])

    def step_extra(self):
        cv = self.cv
        keep = []
        for sp in self._fx_splash:
            it, x, y, vx, vy, life = sp
            if life <= 0:
                cv.delete(it)
                continue
            x, y = x + vx, y + vy
            vy += 0.5
            cv.coords(it, x - 2, y - 2, x + 2, y + 2) if vx or vy else None
            sp[1:] = [x, y, vx, vy, life - 1]
            keep.append(sp)
        self._fx_splash = keep


for _k, _v in list(_PKMixin.__dict__.items()):
    if not _k.startswith("__"):
        setattr(CardScene, _k, _v)

_orig_init = CardScene.__init__


def _scene_init(self, cv, W, H, motifs, grad, frame, images=None):
    pk = [m[3:] for m in motifs if str(m).startswith("pk:")]
    _orig_init(self, cv, W, H, [m for m in motifs if not str(m).startswith("pk:")], grad, frame)
    self.actors = []
    self._fx_splash = []
    if pk:
        self._init_pk(pk[0], images)
        self.ups.append(lambda t: self.step_extra())


def _destroy(self):
    for a in getattr(self, "actors", ()):
        a.stop()


CardScene.__init__ = _scene_init
CardScene.destroy = _destroy
