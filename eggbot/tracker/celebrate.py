"""Écran « Shiny trouvé ! » : sprite shiny animé, message, confettis qui tombent et la musique choisie.

Petite fenêtre sans bordure posée au-dessus du jeu (comme le HUD, elle ne vole jamais le focus). Le compteur reste ouvert derrière
(la chasse repart à 0 sur la même cible). « Continuer » ou un clic n'importe où la ferme ; elle se ferme seule au bout de 45 s.
"""
import math
import random
import tkinter as tk

from . import data
from . import progress as P
from . import raregrass
from .anim import Animated, CanvasImage as _CanvasImage
from .ui_common import FONT, FONT_B, T, fmt_n, fmt_t

W, H = 440, 470
GOLD_C = "#fbbf24"
COLORS = ("#fde68a", "#d97706", "#f472b6", "#38bdf8", "#4ade80", "#a78bfa", "#fff9e8")


class Celebration:
    def __init__(self, win, entry):
        from .window import no_focus
        from . import sound
        self.w, self.e = win, entry
        self.top = t = tk.Toplevel(win.top)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg=T["acc1"])
        self.cv = cv = tk.Canvas(t, width=W, height=H, bg=T["panel"], highlightthickness=0)
        cv.pack(padx=2, pady=2)
        sid = entry.get("target")
        # --- texte
        seen = entry.get("kind") == "seen"                  # vu en combat (pas encore capturé) / capturé (ou œuf, ou « Capturé ! »)
        title = "SHINY TROUVÉ !" if seen else ("PHASE CAPTURÉE !" if entry.get("phase") else "SHINY CAPTURÉ !")
        cv.create_text(W / 2, 34, text=title, fill=T["acc1"], font=(FONT_B, 22))
        place = entry.get("place") or entry.get("method") or ""
        cv.create_text(W / 2, 64, text=place.upper(), fill=T["dim"], font=(FONT_B, 8))
        self.glow = cv.create_oval(W / 2 - 92, 86, W / 2 + 92, 270, fill=T["row"], outline="")
        self.spr_lab = _CanvasImage(cv, cv.create_image(W / 2, 178))      # sprite posé sur le canvas : pas de carré autour
        self.anim = Animated(self.spr_lab, win.img, size=150, shiny=True)
        self.anim.set(sid)
        cv.create_text(W / 2, 296, text=data.name(sid) if sid else "Shiny", fill=T["text"], font=(FONT_B, 18))
        rel = ""
        tgt = win.st.hunt.get("target")
        if entry.get("phase") and tgt:
            r = raregrass.relation(tgt, sid)
            rel = {"évolution": f"évolution de {data.name(tgt)}", "pré-évolution": f"pré-évolution de {data.name(tgt)}",
                   "même famille": f"famille de {data.name(tgt)}"}.get(r, f"pendant la chasse de {data.name(tgt)}")
        chips = [f"{fmt_n(entry.get('count'))} rencontres"]
        if entry.get("odds") and entry.get("count"):
            chips.append(f"{entry['count'] / entry['odds']:.1f}× les chances".replace(".", ","))
        if entry.get("secs"):
            chips.append(fmt_t(entry["secs"]))
        cv.create_text(W / 2, 326, text="   ·   ".join(chips), fill=T["dim"], font=(FONT, 10))
        if seen:
            sub = (rel + " · " if rel else "") + "attrape-le !"
            cv.create_text(W / 2, 350, text=sub, fill=T["text"], font=(FONT_B, 10))
            cv.create_text(W / 2, 370, text="Il entre dans le shiny dex quand il est capturé.", fill=T["faint"], font=(FONT, 9))
        else:
            sub = (rel + " · " if rel else "") + "ajouté au shiny dex"
            cv.create_text(W / 2, 350, text=sub, fill=T["faint"], font=(FONT, 9))
            if not entry.get("phase"):
                cv.create_text(W / 2, 370, text="La chasse repart à 0 : le compteur reste ouvert.", fill=T["faint"], font=(FONT, 9))
        # --- boutons (dessinés sur le canvas : les confettis passent derrière)
        self._button(W / 2 - 78, 420, "Voir la fiche", False, lambda: (self.close(), sid and win.goto_dex(sid)))
        self._button(W / 2 + 70, 420, "OK" if seen else "Continuer", True, self.close)
        # --- confettis
        rnd = random.Random()
        self.bits = []
        for _ in range(70):
            x, y = rnd.uniform(0, W), rnd.uniform(-H, 0)
            w_, h_ = rnd.uniform(5, 9), rnd.uniform(8, 14)
            item = cv.create_polygon(0, 0, 0, 0, 0, 0, 0, 0, fill=rnd.choice(COLORS), outline="")
            self.bits.append([item, x, y, w_, h_, rnd.uniform(1.6, 3.6), rnd.uniform(-0.8, 0.8), rnd.uniform(0, 6.3),
                              rnd.uniform(-0.18, 0.18)])
        self.frame = 0
        # --- place : au centre du jeu (ou du panneau)
        t.update_idletasks()
        try:
            hud = win._hud
            if hud:
                hx, hy, hw, _hh = hud
                x, y = hx + hw // 2 - W // 2, hy + 60
            else:
                x, y = win.top.winfo_rootx() + 20, win.top.winfo_rooty() + 20
        except Exception:
            x, y = 200, 120
        from .window import monitor_at
        l, tp, r, b = monitor_at(x + W // 2, y + 20, (0, 0, t.winfo_screenwidth(), t.winfo_screenheight()))   # son écran
        t.geometry(f"+{max(l, min(x, r - W - 4))}+{max(tp, min(y, b - H - 4))}")
        no_focus(t)
        cv.bind("<Button-1>", lambda e: None)
        sound.play()
        self._tick()
        t.after(45000, self.close)

    def _button(self, cx, cy, text, accent, cmd):
        cv = self.cv
        bw = 132 if accent else 132
        r = cv.create_rectangle(cx - bw / 2, cy - 20, cx + bw / 2, cy + 20, fill=T["acc1"] if accent else T["row"], outline="")
        tx = cv.create_text(cx, cy, text=text, fill=T["on_acc"] if accent else T["text"], font=(FONT_B, 11))
        for it in (r, tx):
            cv.tag_bind(it, "<Button-1>", lambda e: cmd())
            cv.tag_bind(it, "<Enter>", lambda e: cv.configure(cursor="hand2"))
            cv.tag_bind(it, "<Leave>", lambda e: cv.configure(cursor=""))

    def _tick(self):
        try:
            if not self.top.winfo_exists():
                return
        except tk.TclError:
            return
        self.frame += 1
        f = self.frame
        cv = self.cv
        pulse = 0.5 + 0.5 * math.sin(f / 9)
        k = 92 + 6 * pulse
        cv.coords(self.glow, W / 2 - k, 178 - k, W / 2 + k, 178 + k)
        falling = f < 150                                   # ~5 s de confettis, puis ils finissent de tomber
        for b in self.bits:
            item, x, y, w_, h_, vy, vx, ang, spin = b
            y += vy
            x += vx + 0.6 * math.sin((f + x) / 18)
            ang += spin
            if y > H + 20 and falling:
                y, x = -20, (x * 7.3) % W
            b[1], b[2], b[7] = x, y, ang
            c, s = math.cos(ang), math.sin(ang)
            pts = []
            for dx, dy in ((-w_ / 2, -h_ / 2), (w_ / 2, -h_ / 2), (w_ / 2, h_ / 2), (-w_ / 2, h_ / 2)):
                sx = dx * c                                     # rotation « à plat » : le confetti a l'air de tourner sur lui-même
                pts += [x + sx - dy * s * 0.35, y + dx * s * 0.35 + dy * c]
            cv.coords(item, *pts)
        if falling or any(b[2] < H + 20 for b in self.bits):
            self.top.after(33, self._tick)

    def close(self):
        try:
            self.top.destroy()
        except tk.TclError:
            pass


class LevelUp:
    """Annonce d'un niveau de chasseur gagné : nouveau niveau, titre et récompenses débloquées, confettis. Se ferme seule (8 s)."""

    def __init__(self, win, old, new):
        from .window import no_focus, monitor_at
        from . import profile as PR
        from . import sound
        self.w = win
        self.top = t = tk.Toplevel(win.top)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg=GOLD_C)
        w, h = 360, 220
        self.cv = cv = tk.Canvas(t, width=w, height=h, bg=T["panel"], highlightthickness=0, cursor="hand2")
        cv.pack(padx=2, pady=2)
        cv.create_text(w / 2, 34, text="NIVEAU " + str(new) + " !", fill=GOLD_C, font=(FONT_B, 24))
        cv.create_text(w / 2, 64, text=PR.title_for(new), fill=T["text"], font=(FONT_B, 12))
        news = [txt for need, txt in PR.rewards() if old < need <= new]
        y = 96
        for txt in (news or ["Continue comme ça !"])[:4]:
            cv.create_text(w / 2, y, text=("Débloqué : " if news else "") + txt, fill=T["dim"], font=(FONT, 9))
            y += 20
        cv.create_text(w / 2, h - 22, text="Voir mon profil ›", fill=T["acc1"], font=(FONT_B, 10))
        cv.bind("<Button-1>", lambda e: (self.close(), win.show("profile")))
        rnd = random.Random()
        self.bits = []
        for _ in range(40):
            it = cv.create_rectangle(0, 0, 0, 0, fill=rnd.choice(COLORS), outline="")
            self.bits.append([it, rnd.uniform(0, w), rnd.uniform(-h, 0), rnd.uniform(1.5, 3.2), rnd.uniform(4, 7)])
        self.h, self.n = h, 0
        t.update_idletasks()
        try:
            hx, hy, hw, _hh = win._hud or (200, 100, 400, 40)
        except Exception:
            hx, hy, hw = 200, 100, 400
        x, y0 = hx + hw // 2 - w // 2, hy + 80
        l, tp, r, b = monitor_at(x + w // 2, y0, (0, 0, t.winfo_screenwidth(), t.winfo_screenheight()))
        t.geometry(f"+{max(l, min(x, r - w - 4))}+{max(tp, min(y0, b - h - 4))}")
        no_focus(t)
        sound.play(force=True)
        self._tick()
        t.after(8000, self.close)

    def _tick(self):
        try:
            if not self.top.winfo_exists():
                return
        except tk.TclError:
            return
        self.n += 1
        for bt in self.bits:
            it, x, y, vy, s = bt
            y += vy
            if y > self.h + 10 and self.n < 120:
                y = -10
            bt[2] = y
            self.cv.coords(it, x, y, x + s, y + s * 1.6)
        if self.n < 260:
            self.top.after(33, self._tick)

    def close(self):
        try:
            self.top.destroy()
        except tk.TclError:
            pass
