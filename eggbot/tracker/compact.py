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

    def __init__(self, win):
        self.w, self.st = win, win.st
        bg = T["panel"]
        self.frame = f = tk.Frame(win.top, bg=bg, highlightthickness=1, highlightbackground=T["line"])
        # --- en-tête : point d'état, temps, méthode ; ⤢ ✕ ■
        top = tk.Frame(f, bg=bg)
        top.pack(fill="x", padx=8, pady=(6, 0))
        self.dot = tk.Label(top, text="●", bg=bg, fg=T["green"], font=(FONT, 8))
        self.dot.pack(side="left")
        self.head = fit(tk.Label(top, text="", bg=bg, fg=T["dim"], font=(FONT_B, 8), anchor="w"), wrap=False)   # se coupe avant les boutons
        self.head.pack(side="left", fill="x", expand=True, padx=(3, 0))
        self.grab = (top, self.head, self.dot)          # glisser ici = déplacer le compteur ; double-clic = retour sous la barre
        Button(top, "✕", small=True, command=self.w.hide, bg=bg).pack(side="right")
        Button(top, "■", small=True, danger=True, command=self.end, bg=bg).pack(side="right", padx=2)
        Button(top, "☰ Menu", small=True, accent=True, command=self.open_full).pack(side="right", padx=(0, 2))   # retour au grand menu
        # --- sprite + anneau, nom, compteur
        mid = tk.Frame(f, bg=bg)
        mid.pack(fill="x", padx=8, pady=(4, 0))
        self.ring = tk.Canvas(mid, width=88, height=88, bg=bg, highlightthickness=0)
        self.ring.pack(side="left")
        self.ring.create_oval(5, 5, 83, 83, outline=T["track"], width=5)
        self.arc = self.ring.create_arc(5, 5, 83, 83, start=90, extent=0, style="arc", outline=T["amber"], width=5)
        item = self.ring.create_image(44, 44)               # sprite posé sur le canvas : pas de carré par-dessus l'anneau
        self.sprite = CanvasImage(self.ring, item)
        self.anim = Animated(self.sprite, win.img, size=60, shiny=True)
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
        self.last.pack(fill="x", padx=8, pady=(4, 0))
        # --- 3 tuiles
        tiles = tk.Frame(f, bg=bg)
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
        Button(btns, "−1", command=lambda: self.st.adjust(-1), width=2).pack(side="left", padx=(0, 3))
        self.b_plus = Button(btns, "+1", command=lambda: self.st.adjust(1), width=2)
        self.b_plus.pack(side="left", padx=(0, 3))
        self.b_run = Button(btns, "❚❚", command=self.st.toggle_run, width=2)
        self.b_run.pack(side="left", padx=(0, 3))
        Button(btns, "★ Capturé !", accent=True, command=self.caught).pack(side="left", fill="x", expand=True)

    def size(self):
        self.frame.update_idletasks()
        return self.W, max(200, self.frame.winfo_reqheight())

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
        self.last.configure(text="Encore ■ pour terminer la chasse (elle reste dans « En pause »)", fg=T["amber"])

    def caught(self):
        ShinyDialog(self.w, self.st.hunt.get("target"))

    # ------------------------------------------------------------------ affichage
    def tick(self):
        self._pace()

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
        self.head.configure(text=(fmt_t(h.get("secs")) + " · " if h.get("secs") else "") + m + ("" if running else " · en pause"))
        self.b_run.configure(text="❚❚" if running else "▶")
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

    def _last(self, h):
        p = self.st.s.get("pending")
        if p:
            self.last.configure(text=f"★ Shiny en combat : {data.name(p.get('sid'))} ! Il entre dans le dex à la capture.", fg=T["acc1"])
            return
        last = self.st.s.get("last_encounter")
        tgt = h.get("target")
        if not last or not last[0] or not tgt:
            self.last.configure(text="")
            return
        sid = last[0]
        rel = raregrass.relation(tgt, sid)
        txt = {"cible": "ta cible", "évolution": "évolution de ta cible", "pré-évolution": "pré-évolution de ta cible",
               "même famille": "même famille"}.get(rel, "autre Pokémon")
        col = {"cible": T["acc1"], "évolution": T["green"], "pré-évolution": T["green"], "même famille": T["green"]}.get(rel, T["dim"])
        lv = f" Nv {last[1]}" if last[1] else ""
        self.last.configure(text=f"Dernière rencontre : {data.name(sid)}{lv} · {txt}", fg=col)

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
