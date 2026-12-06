"""Petit compteur de la chasse lancée (comme l'overlay de Shiny Tracker) : la fenêtre Tracker se réduit à ça pendant une chasse.

Rencontres (2 par combat en double, lues dans le journal du jeu), chances et part de chance, rythme à l'heure, temps, −1 / +1 (un combat),
pause / reprise, « Capturé ! ». ⤢ rouvre le tracker complet, ■ termine la chasse (elle part dans les chasses en pause).
"""
import time
import tkinter as tk

from . import data
from . import progress as P
from .ui_common import FONT, FONT_B, GOLD, Button, T, fmt_n, fmt_t


class Compact:
    W, H = 330, 450

    def __init__(self, win):
        self.w, self.st = win, win.st
        self.frame = f = tk.Frame(win.top, bg=T["panel"], highlightthickness=2, highlightbackground=T["acc2"])
        top = tk.Frame(f, bg=T["panel"])
        top.pack(fill="x", padx=10, pady=(8, 0))
        self.dot = tk.Label(top, text="●", bg=T["panel"], fg=T["green"], font=(FONT, 9))
        self.dot.pack(side="left")
        lab = tk.Label(top, text="CHASSE SHINY  ⠿", bg=T["panel"], fg=T["dim"], font=(FONT_B, 8))
        lab.pack(side="left", padx=(4, 0))
        self.grab = (top, lab, self.dot)                 # glisser ici = déplacer le compteur ; double-clic = retour sous la barre
        Button(top, "■", small=True, danger=True, command=self.end, bg=T["panel"]).pack(side="right")
        Button(top, "⤢", small=True, command=self.open_full, bg=T["panel"]).pack(side="right", padx=2)
        Button(top, "✕", small=True, command=self.w.hide, bg=T["panel"]).pack(side="right", padx=(0, 2))
        mid = tk.Frame(f, bg=T["panel"])
        mid.pack(fill="x", padx=10, pady=(6, 0))
        self.sprite = tk.Label(mid, bg=T["panel"], cursor="hand2")
        self.sprite.pack(side="left")
        self.sprite.bind("<Button-1>", lambda e: self.st.hunt.get("target") and self.w.goto_dex(self.st.hunt["target"]))
        col = tk.Frame(mid, bg=T["panel"])
        col.pack(side="left", fill="x", expand=True, padx=(8, 0))
        r = tk.Frame(col, bg=T["panel"])
        r.pack(fill="x")
        tk.Label(r, text="CHASSE", bg=T["panel"], fg=T["faint"], font=(FONT_B, 7)).pack(side="left")
        self.seen = tk.Label(r, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 8))
        self.seen.pack(side="right")
        self.name = tk.Label(col, text="", bg=T["panel"], fg=T["text"], font=(FONT_B, 15), anchor="w")
        self.name.pack(fill="x")
        self.count = tk.Label(col, text="0", bg=T["panel"], fg=T["text"], font=(FONT_B, 34), anchor="w")
        self.count.pack(fill="x")
        self.state = tk.Label(col, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 8), anchor="w")
        self.state.pack(fill="x")
        r = tk.Frame(f, bg=T["panel"])
        r.pack(fill="x", padx=10, pady=(6, 0))
        self.x = tk.Label(r, text="", bg=T["panel"], fg=T["text"], font=(FONT_B, 15))
        self.x.pack(side="left")
        tk.Label(r, text=" les chances", bg=T["panel"], fg=T["dim"], font=(FONT, 8)).pack(side="left", anchor="s", pady=(0, 3))
        rc = tk.Frame(r, bg=T["panel"])
        rc.pack(side="right")
        self.under = tk.Label(rc, text="", bg=T["panel"], fg=T["green"], font=(FONT_B, 7), anchor="e")
        self.under.pack(fill="x")
        self.per = tk.Label(rc, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 8), anchor="e")
        self.per.pack(fill="x")
        self.bar = tk.Canvas(f, height=8, bg=T["panel"], highlightthickness=0)
        self.bar.pack(fill="x", padx=10, pady=(4, 2))
        self.how = tk.Label(f, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 8), anchor="w")
        self.how.pack(fill="x", padx=10)
        tk.Label(f, text="CHANCE", bg=T["panel"], fg=T["faint"], font=(FONT_B, 7), anchor="w").pack(fill="x", padx=10, pady=(6, 0))
        self.luck = tk.Label(f, text="", bg=T["panel"], fg=T["green"], font=(FONT_B, 11), anchor="w")
        self.luck.pack(fill="x", padx=10)
        tk.Label(f, text="RYTHME", bg=T["panel"], fg=T["faint"], font=(FONT_B, 7), anchor="w").pack(fill="x", padx=10, pady=(4, 0))
        self.pace = tk.Label(f, text="", bg=T["panel"], fg=T["text"], font=(FONT, 9), anchor="w", justify="left")
        self.pace.pack(fill="x", padx=10)
        self.radar = tk.Label(f, text="", bg=T["panel"], fg="#f472b6", font=(FONT, 8), anchor="w")
        self.radar.pack(fill="x", padx=10)
        self.warn = tk.Label(f, text="", bg=T["panel"], fg=T["amber"], font=(FONT, 8), anchor="w", justify="left", wraplength=self.W - 24)
        self.warn.pack(fill="x", padx=10)
        btns = tk.Frame(f, bg=T["panel"])
        btns.pack(side="bottom", fill="x", padx=10, pady=(4, 10))
        Button(btns, "−1", command=lambda: self.st.adjust(-1), width=3).pack(side="left", padx=(0, 4))
        self.b_plus = Button(btns, "+1", command=lambda: self.st.adjust(1), width=3)
        self.b_plus.pack(side="left", padx=(0, 4))
        self.b_run = Button(btns, "❚❚", command=self.st.toggle_run, width=3)
        self.b_run.pack(side="left", padx=(0, 4))
        Button(btns, "Capturé !", accent=True, big=True, command=self.caught).pack(side="left", fill="x", expand=True)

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
        self.state.configure(text="Encore ■ pour terminer la chasse (elle reste dans « En pause »)", fg=T["amber"])

    def caught(self):
        ShinyDialog(self.w, self.st.hunt.get("target"))

    # ------------------------------------------------------------------ affichage
    def tick(self):
        self._pace()

    def refresh(self):
        h = self.st.hunt
        sid = h.get("target")
        img = self.w.img.get(sid, 84)
        self.sprite.configure(image=img or "", text="" if img else "?", fg=T["faint"], font=(FONT, 26), width=86 if img else 4)
        self.sprite.image = img
        self.name.configure(text=data.name(sid) if sid else "Toutes rencontres")
        self.count.configure(text=fmt_n(h.get("count")))
        egg = P.is_egg(h)
        self.seen.configure(text=("œufs" if egg else f"vus {fmt_n(h.get('target_seen'))}") if sid else "")
        running = h.get("status") == "running"
        self.dot.configure(fg=T["green"] if running else T["amber"])
        if not (getattr(self, "_end_armed", 0) and time.time() - self._end_armed < 3):
            self.state.configure(text="en cours" if running else "en pause", fg=T["dim"])
        self.b_run.configure(text="❚❚" if running else "▶")
        chain = self.st.chain()
        o = P.odds(h, chain)
        n = P.progress_n(h)
        xo = n / o
        self.x.configure(text=f"{xo:.1f}×" if xo < 10 else f"{xo:.0f}×")
        self.under.configure(text="SOUS LES CHANCES" if xo < 1 else "AU-DESSUS DES CHANCES", fg=T["green"] if xo < 1 else T["amber"])
        pb = P.per_battle(h, chain)
        self.per.configure(text=f"1/{fmt_n(round(pb))} par combat" if h.get("battles") == "double" and not egg else f"1/{fmt_n(round(o))}")
        self._bar(min(1.0, xo), xo >= 1)
        m = P.METHODS[h["method"]][0]
        parts = [m] + ([P.BATTLES[h["battles"]]] if not egg else []) + [f"1/{fmt_n(round(o))} chacun"]
        if h.get("charms"):
            parts.insert(1, f"{h['charms']} charme{'s' if h['charms'] > 1 else ''}")
        if h.get("lure"):
            parts.insert(1, "Lure")
        self.how.configure(text=" · ".join(parts))
        self.luck.configure(text=f"{P.luck(h, chain) * 100:.0f} % l'auraient déjà eu")
        self.b_plus.configure(text="+2" if P.step(h) == 2 else "+1")
        self.radar.configure(text=(f"Chaîne Poké Radar : {chain}" + (f" ({data.name(self.st.s['radar'].get('species'))})" if chain else ""))
                             if h["method"] == "radar" else "")
        self.warn.configure(text=self.st.st_paused_warning())
        self._pace()

    def _pace(self):
        h = self.st.hunt
        r = P.rate(h)
        lines = []
        if r:
            unit = "œufs" if P.is_egg(h) else "rencontres"
            line = f"{fmt_n(round(r))} {unit}/h"
            if h.get("battles") == "double" and not P.is_egg(h):
                line += f" · {fmt_n(round(r / 2))} combats/h"
            lines.append(line)
            o = P.odds(h, self.st.chain())
            n = P.progress_n(h)
            share = (n / h["count"]) if h.get("count") and h.get("target_only") and not P.is_egg(h) else 1.0
            import math
            need = math.log(0.5) / math.log(1 - 1 / o)
            if n < need and share > 0:
                left_h = (need - n) / (r * share)
                lines.append(f"50 % dans ~{fmt_t(left_h * 3600)}")
        else:
            lines.append("—  (après quelques minutes de chasse)")
        lines.append(f"Temps de chasse : {fmt_t(h.get('secs'))}")
        self.pace.configure(text="\n".join(lines))

    def _bar(self, frac, over):
        cv = self.bar
        cv.delete("all")
        w = max(10, cv.winfo_width())
        cv.create_rectangle(0, 1, w, 7, fill=T["track"], outline="")
        cv.create_rectangle(0, 1, max(2, w * frac), 7, fill=T["amber"] if over else "#38bdf8", outline="")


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
        self.q = tk.StringVar(value=data.name(default) if default else "")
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
