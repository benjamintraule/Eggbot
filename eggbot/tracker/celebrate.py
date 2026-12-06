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


class Confetti:
    """Confettis d'un canvas, au style choisi dans le Profil (récompense « Confettis ») : classiques, étoiles, cœurs, pluie d'or,
    arc-en-ciel, feu d'artifice, galaxie. step() fait avancer d'une image ; renvoie False quand tout est retombé."""

    def __init__(self, cv, w, h, style="classique", n=70, frames=150):
        self.cv, self.w, self.h, self.style, self.frames, self.f = cv, w, h, style, frames, 0
        rnd = self.rnd = random.Random()
        self.bits = []
        if style == "feu":
            self.bursts = []
            return
        pal = {"pluie_or": ("#fde68a", "#fbbf24", "#f59e0b", "#fff7d6"), "galaxie": ("#c084fc", "#22d3ee", "#a78bfa", "#ffffff", "#f0abfc"),
               "coeurs": ("#f472b6", "#fb7185", "#f9a8d4", "#ef4444"), "neige": ("#ffffff", "#e0f2fe", "#bae6fd"),
               "bulles": ("#7dd3fc", "#a5f3fc", "#c4b5fd"), "petales": ("#f9a8d4", "#fbcfe8", "#fda4af"),
               "pieces": ("#fbbf24", "#f59e0b", "#fde68a"), "eclairs": ("#fde047", "#facc15", "#ffffff"),
               "diamants": ("#67e8f9", "#a5f3fc", "#e0f2fe", "#c4b5fd"), "flammes": ("#f97316", "#ef4444", "#fbbf24"),
               "divin": ("#fde68a", "#ffffff", "#fbbf24", "#f0abfc")}.get(style, COLORS)
        if str(style).startswith("auto"):                            # confettis « teinte » débloqués par niveau : une couleur + ses nuances
            try:
                from . import profile as PR
                c = next(it[3] for it in PR.COSMETICS["confetti"][2] if it[0] == style)
                pal = (c, PR.lerp(c, "#ffffff", 0.45), PR.lerp(c, "#000000", 0.25), "#ffffff")
            except Exception:
                pass
        glyph = {"etoiles": "✦", "coeurs": "♥", "galaxie": "✦", "neige": "❄", "bulles": "○", "petales": "✿", "pieces": "●",
                 "eclairs": "⚡", "diamants": "◆", "flammes": "▲", "divin": "✦"}.get(style)
        self.up = style in ("bulles", "flammes")                     # bulles et flammes montent au lieu de tomber
        shiny_imgs = []
        if style == "pluie_shiny":                                   # les sprites shiny de TON dex tombent du ciel
            try:
                from .window import _win
                ww = _win["w"]
                for sid in list(ww.st.dex())[:40]:
                    im = ww.img.get(sid, 30)
                    if im:
                        shiny_imgs.append(im)
            except Exception:
                shiny_imgs = []
        self._keep = shiny_imgs
        for _ in range(n):
            x, y = rnd.uniform(0, w), rnd.uniform(-h, 0)
            if self.up:
                y = rnd.uniform(h, 2 * h)
            col = rnd.choice(pal)
            if shiny_imgs:
                it = cv.create_image(x, y, image=rnd.choice(shiny_imgs))
                self.bits.append([it, x, y, 0, 0, rnd.uniform(1.4, 3.0), rnd.uniform(-0.5, 0.5), 0, 0, True, rnd.random()])
                continue
            if glyph:
                it = cv.create_text(x, y, text=glyph if rnd.random() > 0.2 or style != "galaxie" else "•", fill=col,
                                    font=(FONT_B, rnd.choice((8, 10, 12, 14))))
            else:
                it = cv.create_polygon(0, 0, 0, 0, 0, 0, 0, 0, fill=col, outline="")
            self.bits.append([it, x, y, rnd.uniform(5, 9), rnd.uniform(8, 14), rnd.uniform(1.6, 3.6) * (1.4 if style == "pluie_or" else 1),
                              0 if style == "pluie_or" else rnd.uniform(-0.8, 0.8), rnd.uniform(0, 6.3), rnd.uniform(-0.18, 0.18),
                              bool(glyph), rnd.random()])

    def _burst(self):
        rnd, cv = self.rnd, self.cv
        cx, cy = rnd.uniform(self.w * 0.15, self.w * 0.85), rnd.uniform(self.h * 0.12, self.h * 0.5)
        col = rnd.choice(COLORS)
        parts = []
        for k in range(18):
            a = k / 18 * math.tau
            sp = rnd.uniform(2.2, 3.4)
            it = cv.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=col, outline="")
            parts.append([it, cx, cy, math.cos(a) * sp, math.sin(a) * sp])
        self.bursts.append([parts, 0])

    def step(self):
        self.f += 1
        f, cv = self.f, self.cv
        if self.style == "feu":
            if f < self.frames and f % 14 == 1:
                self._burst()
            alive = False
            for b in self.bursts:
                b[1] += 1
                for p in b[0]:
                    p[1] += p[3]
                    p[2] += p[4]
                    p[4] += 0.06
                    p[3] *= 0.98
                    cv.coords(p[0], p[1] - 2, p[2] - 2, p[1] + 2, p[2] + 2)
                    if b[1] > 38:
                        cv.itemconfigure(p[0], state="hidden")
                if b[1] <= 38:
                    alive = True
            return alive or f < self.frames
        falling = f < self.frames
        for b in self.bits:
            it, x, y, w_, h_, vy, vx, ang, spin, glyph, ph = b
            y += -vy if self.up else vy
            x += vx + (0 if self.style in ("pluie_or", "pieces") else 0.6 * math.sin((f + x) / 18))
            ang += spin
            if self.up and y < -20 and falling:
                y, x = self.h + 20, (x * 7.3) % self.w
            if not self.up and y > self.h + 20 and falling:
                y, x = -20, (x * 7.3) % self.w
            b[1], b[2], b[7] = x, y, ang
            if glyph:
                cv.coords(it, x, y)
                if self.style in ("galaxie", "divin") and cv.type(it) == "text":
                    cv.itemconfigure(it, fill=COLORS[int(f / 6 + ph * 7) % len(COLORS)] if ph > 0.7 else cv.itemcget(it, "fill"))
            else:
                if self.style == "arcenciel":
                    from . import profile as PR
                    cv.itemconfigure(it, fill=PR.rainbow(f / 60 + ph))
                c, sn = math.cos(ang), math.sin(ang)
                pts = []
                for dx, dy in ((-w_ / 2, -h_ / 2), (w_ / 2, -h_ / 2), (w_ / 2, h_ / 2), (-w_ / 2, h_ / 2)):
                    pts += [x + dx * c - dy * sn * 0.35, y + dx * sn * 0.35 + dy * c]
                cv.coords(it, *pts)
        if self.up:
            return falling or any(b[2] > -20 for b in self.bits)
        return falling or any(b[2] < self.h + 20 for b in self.bits)


def _confetti_style(win):
    try:
        from . import profile as PR
        return PR.equipped(win.st, "confetti")[0]
    except Exception:
        return "classique"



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
        # --- confettis (style choisi dans le Profil)
        self.conf = Confetti(cv, W, H, _confetti_style(win))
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
        if self.conf.step():
            self.top.after(33, self._tick)

    def close(self):
        try:
            self.top.destroy()
        except tk.TclError:
            pass


class LevelUp:
    """Résumé de fin de run : XP gagnée, niveau A -> B, récompenses débloquées (les premières), confettis. Se ferme seul (12 s)."""

    def __init__(self, win, old, new, gained=None):
        from .window import no_focus, monitor_at
        from . import profile as PR
        from . import sound
        self.w = win
        self.top = t = tk.Toplevel(win.top)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg=GOLD_C)
        news = [(need, cat, txt) for need, cat, txt in PR.all_rewards() if old < need <= new]
        w, h = 380, 200 + 18 * min(5, len(news))
        self.cv = cv = tk.Canvas(t, width=w, height=h, bg=T["panel"], highlightthickness=0, cursor="hand2")
        cv.pack(padx=2, pady=2)
        cv.create_text(w / 2, 22, text="FIN DE RUN" if new - old > 1 else "NIVEAU SUPÉRIEUR", fill=T["dim"], font=(FONT_B, 9))
        cv.create_text(w / 2, 52, text=f"Niveau {old}  →  {new}", fill=GOLD_C, font=(FONT_B, 22))
        sub = (f"+{PR.fmt_big(gained)} XP · " if gained else "") + f"+{new - old} niveau{'x' if new - old > 1 else ''}"
        cv.create_text(w / 2, 82, text=sub, fill=T["text"], font=(FONT_B, 11))
        cv.create_text(w / 2, 104, text=PR.title_for(new), fill=T["acc1"], font=(FONT_B, 10))
        y = 132
        if news:
            cv.create_text(w / 2, y, text=f"{len(news)} récompense{'s' if len(news) > 1 else ''} débloquée{'s' if len(news) > 1 else ''} :",
                           fill=T["dim"], font=(FONT_B, 9))
            y += 20
            for need, cat, txt in news[-5:]:
                cv.create_text(w / 2, y, text=f"{cat} : {txt}", fill=T["text"], font=(FONT, 9))
                y += 18
            if len(news) > 5:
                cv.create_text(w / 2, y, text=f"... et {len(news) - 5} autres dans le Profil", fill=T["faint"], font=(FONT, 8))
        else:
            cv.create_text(w / 2, y, text="Continue comme ça !", fill=T["dim"], font=(FONT, 9))
        cv.create_text(w / 2, h - 22, text="Voir mon profil ›", fill=T["acc1"], font=(FONT_B, 10))
        cv.bind("<Button-1>", lambda e: (self.close(), win.show("profile")))
        self.conf = Confetti(cv, w, h, _confetti_style(win), n=40, frames=120)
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
        t.after(12000, self.close)

    def _tick(self):
        try:
            if not self.top.winfo_exists():
                return
        except tk.TclError:
            return
        self.n += 1
        self.conf.step()
        if self.n < 260:
            self.top.after(33, self._tick)

    def close(self):
        try:
            self.top.destroy()
        except tk.TclError:
            pass
