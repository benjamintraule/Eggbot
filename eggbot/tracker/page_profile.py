"""Onglet Profil : la carte de chasseur (avatar shiny animé, pseudo, titre, niveau, XP, badges mis en avant), les badges à paliers,
la personnalisation (pseudo, titre, style de carte, avatar) et les récompenses par niveau. Ça ne sert à rien dans le jeu : c'est pour
le plaisir de voir sa progression de chasseur."""
import tkinter as tk

from . import data
from . import profile as PR
from .anim import Animated, CanvasImage
from .ui_common import FONT, FONT_B, GOLD, Button, Scroll, T, card, fit

CARD_H = 230


class ProfilePage:
    def __init__(self, win):
        self.w, self.st = win, win.st
        self.frame = tk.Frame(win.body, bg=T["bg"])
        self.sc = Scroll(self.frame, bg=T["bg"])
        self.sc.pack(fill="both", expand=True)
        L = self.sc.inner
        # ---- la carte
        self.cv = tk.Canvas(L, height=CARD_H, bg=T["bg"], highlightthickness=0)
        self.cv.pack(fill="x", pady=(0, 10))
        self.cv.bind("<Configure>", lambda e: self._draw_card())
        self._anim = None
        self._t = 0
        # ---- badges
        b = card(L)
        b.pack(fill="x", pady=(0, 10))
        hd = tk.Frame(b, bg=T["panel"])
        hd.pack(fill="x", padx=16, pady=(12, 6))
        tk.Label(hd, text="BADGES", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12)).pack(side="left")
        self.l_badges = tk.Label(hd, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 9))
        self.l_badges.pack(side="left", padx=10)
        fit(tk.Label(b, text="Clique sur un badge obtenu pour le mettre en avant sur ta carte.", bg=T["panel"], fg=T["dim"],
                     font=(FONT, 8), anchor="w")).pack(fill="x", padx=16)
        self.bgrid = tk.Frame(b, bg=T["panel"])
        self.bgrid.pack(fill="x", padx=12, pady=(6, 12))
        # ---- personnaliser
        c = card(L)
        c.pack(fill="x", pady=(0, 10))
        tk.Label(c, text="PERSONNALISER", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
        r = tk.Frame(c, bg=T["panel"])
        r.pack(fill="x", padx=16, pady=3)
        tk.Label(r, text="Pseudo", bg=T["panel"], fg=T["text"], font=(FONT_B, 10), width=12, anchor="w").pack(side="left")
        self.v_pseudo = tk.StringVar(master=win.top, value=PR.settings(self.st)["pseudo"])
        e = tk.Entry(r, textvariable=self.v_pseudo, bg=T["row"], fg=T["text"], insertbackground=T["text"], relief="flat", font=(FONT, 10),
                     highlightthickness=1, highlightbackground=T["line"], highlightcolor=T["acc1"], width=22)
        e.pack(side="left", ipady=3)
        win.typing(e)
        self.v_pseudo.trace_add("write", lambda *_: self._set(pseudo=self.v_pseudo.get()[:18]))
        r = tk.Frame(c, bg=T["panel"])
        r.pack(fill="x", padx=16, pady=3)
        tk.Label(r, text="Titre", bg=T["panel"], fg=T["text"], font=(FONT_B, 10), width=12, anchor="w").pack(side="left")
        self.b_title = Button(r, "", small=True, command=self._title_menu)
        self.b_title.pack(side="left")
        r = tk.Frame(c, bg=T["panel"])
        r.pack(fill="x", padx=16, pady=3)
        tk.Label(r, text="Avatar", bg=T["panel"], fg=T["text"], font=(FONT_B, 10), width=12, anchor="w").pack(side="left")
        Button(r, "Choisir un shiny…", small=True, command=self._avatar_picker).pack(side="left")
        tk.Label(r, text="  (un Pokémon de ton shiny dex)", bg=T["panel"], fg=T["dim"], font=(FONT, 8)).pack(side="left")
        tk.Label(c, text="Style de carte", bg=T["panel"], fg=T["text"], font=(FONT_B, 10), anchor="w").pack(fill="x", padx=16, pady=(8, 2))
        self.sgrid = tk.Frame(c, bg=T["panel"])
        self.sgrid.pack(fill="x", padx=16, pady=(0, 14))
        # ---- récompenses + XP
        two = tk.Frame(L, bg=T["bg"])
        two.pack(fill="x", pady=(0, 10))
        self.rew = card(two)
        self.rew.pack(side="left", fill="both", expand=True, padx=(0, 5))
        self.xpc = card(two)
        self.xpc.pack(side="left", fill="both", expand=True, padx=(5, 0))
        self.stt = None
        self.frame.after(60, self._anim_tick)

    # ------------------------------------------------------------------ réglages
    def _set(self, **kw):
        PR.settings(self.st).update(kw)
        self.st.touch(True)
        self._draw_card()

    def _title_menu(self):
        lv = self.stt["level"] if self.stt else 1
        m = tk.Menu(self.frame, tearoff=0, bg=T["panel"], fg=T["text"], activebackground=T["row_hi"], activeforeground=T["acc1"])
        m.add_command(label="Automatique (le plus haut)", command=lambda: (self._set(title=None), self.refresh(force=True)))
        for need, name in PR.TITLES:
            if lv >= need:
                m.add_command(label=name, command=lambda n=name: (self._set(title=n), self.refresh(force=True)))
            else:
                m.add_command(label=f"🔒 {name}  (niveau {need})", state="disabled")
        b = self.b_title
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def _avatar_picker(self):
        dex = sorted(self.st.dex(), key=lambda s: (data.species(s) or {}).get("dex", 9999))
        t = tk.Toplevel(self.w.top)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg=T["acc1"])
        inner = tk.Frame(t, bg=T["panel"])
        inner.pack(fill="both", expand=True, padx=2, pady=2)
        hd = tk.Frame(inner, bg=T["panel"])
        hd.pack(fill="x", padx=10, pady=8)
        tk.Label(hd, text="Ton avatar : un shiny de ton dex", bg=T["panel"], fg=GOLD, font=(FONT_B, 11)).pack(side="left")
        Button(hd, "✕", small=True, command=t.destroy).pack(side="right")
        sc = Scroll(inner, bg=T["panel"])
        sc.configure(width=8 * 62 + 20, height=min(420, (len(dex) // 8 + 1) * 62 + 10))
        sc.pack_propagate(False)
        sc.pack(padx=8, pady=(0, 8))
        if not dex:
            tk.Label(sc.inner, text="Ton shiny dex est vide pour l'instant.", bg=T["panel"], fg=T["dim"], font=(FONT, 9)).pack(pady=10)
        for i, sid in enumerate(dex):
            img = self.w.img.get(sid, 52)
            b = tk.Label(sc.inner, image=img or "", text="" if img else data.name(sid)[:6], bg=T["row"], cursor="hand2", width=56, height=56)
            b.image = img
            b.grid(row=i // 8, column=i % 8, padx=2, pady=2)
            b.bind("<Button-1>", lambda e, s=sid: (self._set(avatar=s), t.destroy(), self._draw_card()))
        t.update_idletasks()
        x = self.w.top.winfo_rootx() + 120
        y = self.w.top.winfo_rooty() + 80
        t.geometry(f"+{x}+{y}")

    def _toggle_showcase(self, key, tier):
        if tier < 0:
            return
        p = PR.settings(self.st)
        sel = list(p["showcase"])
        if key in sel:
            sel.remove(key)
        else:
            sel.append(key)
            sel = sel[-PR.showcase_slots(self.stt["level"]):]
        self._set(showcase=sel)
        self._badges()

    # ------------------------------------------------------------------ affichage
    def refresh(self, force=False):
        stt = PR.stats(self.st)
        sig = (stt["xp"], tuple(PR.settings(self.st)["showcase"]), PR.settings(self.st)["style"], PR.settings(self.st)["title"])
        if not force and self.stt and sig == getattr(self, "_sig", None):
            return
        self._sig = sig
        self.stt = stt
        p = PR.settings(self.st)
        if not p["pseudo"]:                                  # pseudo par défaut : le nom de dresseur de la sauvegarde
            try:
                from . import boxes as BX
                sv = BX.read()
                ot = next((q.get("ot") for q in sv.get("party") or [] if q.get("ot")), "")
                if ot:
                    p["pseudo"] = ot
                    self.v_pseudo.set(ot)
            except Exception:
                pass
        self.b_title.configure(text=p["title"] or f"{PR.title_for(stt['level'])} (auto)")
        self._draw_card()
        self._badges()
        self._styles()
        self._rewards()
        self._xp()

    def _badge_list(self):
        return PR.badges({**self.stt, "level": self.stt["level"]})

    def _badges(self):
        for c in self.bgrid.winfo_children():
            c.destroy()
        bl = self._badge_list()
        got = sum(1 for b in bl if b[4] >= 0)
        self.l_badges.configure(text=f"{got} / {len(bl)} obtenus")
        sel = PR.settings(self.st)["showcase"]
        cols = 4
        for i, (key, name, icon, desc, tier, v, nxt, tiers) in enumerate(bl):
            on = tier >= 0
            col = PR.TIER_COLORS[min(tier, 3)] if on else T["track"]
            cell = tk.Frame(self.bgrid, bg=T["row_hi"] if key in sel else T["row"], highlightthickness=2 if key in sel else 0,
                            highlightbackground=GOLD, cursor="hand2" if on else "")
            cell.grid(row=i // cols, column=i % cols, sticky="nsew", padx=3, pady=3)
            self.bgrid.columnconfigure(i % cols, weight=1, uniform="b")
            bg = cell.cget("bg")
            ic = tk.Canvas(cell, width=44, height=44, bg=bg, highlightthickness=0)
            ic.pack(side="left", padx=6, pady=6)
            ic.create_oval(3, 3, 41, 41, fill=col if on else T["panel"], outline=col, width=2)
            ic.create_text(22, 22, text=icon, fill="#1b170d" if on else T["faint"], font=(FONT_B, 15))
            tx = tk.Frame(cell, bg=bg)
            tx.pack(side="left", fill="x", expand=True, padx=(0, 6))
            fit(tk.Label(tx, text=name, bg=bg, fg=T["text"] if on else T["dim"], font=(FONT_B, 10), anchor="w"), wrap=False).pack(fill="x")
            tname = ("Obtenu" if len(tiers) == 1 else PR.TIER_NAMES[tier]) if on else "Pas encore"
            fit(tk.Label(tx, text=tname + " · " + desc, bg=bg, fg=col if on else T["faint"], font=(FONT, 8), anchor="w"),
                wrap=False).pack(fill="x")
            bar = tk.Canvas(tx, height=6, bg=bg, highlightthickness=0)
            bar.pack(fill="x", pady=(3, 0))
            prev = tiers[tier] if (on and len(tiers) > 1 and tier < len(tiers)) else 0
            frac = 1.0 if nxt is None else max(0.0, min(1.0, (v - (prev if on else 0)) / max(1, nxt - (prev if on else 0))))
            bar.bind("<Configure>", lambda e, b=bar, f=frac, c=col: (b.delete("all"), b.create_rectangle(0, 0, e.width, 6, fill=T["track"], outline=""),
                                                                    b.create_rectangle(0, 0, e.width * f, 6, fill=c if c != T["track"] else T["dim"], outline="")))
            nx = f"{PR.fmt_big(v)} / {PR.fmt_big(nxt)}" if nxt is not None else f"{PR.fmt_big(v)} · palier max"
            tk.Label(tx, text=nx, bg=bg, fg=T["dim"], font=(FONT, 7), anchor="w").pack(fill="x")
            for wdg in (cell, ic, tx):
                wdg.bind("<Button-1>", lambda e, k=key, t=tier: self._toggle_showcase(k, t))

    def _styles(self):
        for c in self.sgrid.winfo_children():
            c.destroy()
        lv = self.stt["level"]
        cur = self._style()[0] if lv >= self._style()[2] else "nuit"
        for i, (key, name, need, grad, frame, animated) in enumerate(PR.CARD_STYLES):
            ok = lv >= need
            cv = tk.Canvas(self.sgrid, width=96, height=52, bg=T["panel"], highlightthickness=2,
                           highlightbackground=T["acc1"] if key == cur else T["panel"], cursor="hand2" if ok else "")
            cv.grid(row=i // 6, column=i % 6, padx=3, pady=3)
            for y in range(0, 52, 4):
                cv.create_rectangle(0, y, 96, y + 4, fill=PR.lerp(grad[0], grad[1], y / 52), outline="")
            fc = PR.rainbow(0.1) if frame == "rainbow" else frame
            cv.create_rectangle(2, 2, 94, 50, outline=fc, width=2)
            cv.create_text(48, 20, text=name, fill="#ffffff" if ok else "#888888", font=(FONT_B, 9))
            cv.create_text(48, 37, text=("✓ choisi" if key == cur else ("animé" if animated else "")) if ok else f"🔒 niveau {need}",
                           fill=GOLD if key == cur else "#bbbbbb", font=(FONT, 7))
            if ok:
                cv.bind("<Button-1>", lambda e, k=key: (self._set(style=k), self._styles()))

    def _rewards(self):
        for c in self.rew.winfo_children():
            c.destroy()
        lv = self.stt["level"]
        tk.Label(self.rew, text="RÉCOMPENSES PAR NIVEAU", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
        rows = PR.rewards()
        nxt = [r for r in rows if r[0] > lv][:6]
        done = [r for r in rows if r[0] <= lv][-4:]
        for need, txt in done + nxt:
            ok = lv >= need
            r = tk.Frame(self.rew, bg=T["panel"])
            r.pack(fill="x", padx=16, pady=1)
            tk.Label(r, text=f"Nv {need}", bg=T["panel"], fg=GOLD if ok else T["dim"], font=(FONT_B, 9), width=6, anchor="w").pack(side="left")
            fit(tk.Label(r, text=("✓ " if ok else "🔒 ") + txt, bg=T["panel"], fg=T["text"] if ok else T["dim"], font=(FONT, 9),
                         anchor="w"), wrap=False).pack(side="left", fill="x", expand=True)
        tk.Frame(self.rew, bg=T["panel"], height=10).pack()

    def _xp(self):
        for c in self.xpc.winfo_children():
            c.destroy()
        tk.Label(self.xpc, text="TON EXPÉRIENCE", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
        for k, v in self.stt["xp_parts"]:
            r = tk.Frame(self.xpc, bg=T["panel"])
            r.pack(fill="x", padx=16, pady=1)
            tk.Label(r, text=k, bg=T["panel"], fg=T["text"], font=(FONT, 9), anchor="w").pack(side="left")
            tk.Label(r, text=f"{PR.fmt_big(v)} XP", bg=T["panel"], fg=GOLD if v else T["dim"], font=(FONT_B, 9)).pack(side="right")
        tk.Label(self.xpc, text=f"Total : {PR.fmt_big(self.stt['xp'])} XP", bg=T["panel"], fg=T["text"], font=(FONT_B, 10),
                 anchor="w").pack(fill="x", padx=16, pady=(6, 2))
        fit(tk.Label(self.xpc, text="Gagne de l'XP en chassant : shinies (500), phases (300), nouvelles espèces (150), herbes rares "
                                    "(+150), coups de chance (+250), rencontres, œufs et temps de chasse.", bg=T["panel"], fg=T["dim"],
                     font=(FONT, 8), anchor="w")).pack(fill="x", padx=16, pady=(0, 12))

    # ------------------------------------------------------------------ la carte (dessinée)
    def _style(self):
        key = PR.settings(self.st)["style"]
        return next((c for c in PR.CARD_STYLES if c[0] == key), PR.CARD_STYLES[0])

    def _draw_card(self):
        if not self.stt:
            return
        cv = self.cv
        W = max(400, cv.winfo_width())
        H = CARD_H
        cv.delete("all")
        key, name, need, grad, frame, animated = self._style()
        if self.stt["level"] < need:
            key, name, need, grad, frame, animated = PR.CARD_STYLES[0]
        for y in range(0, H, 3):
            cv.create_rectangle(0, y, W, y + 3, fill=PR.lerp(grad[0], grad[1], y / H), outline="")
        for i in range(14):                                    # petites étoiles en fond
            x, y = (i * 137 + 40) % (W - 20) + 10, (i * 71 + 20) % (H - 20) + 10
            cv.create_text(x, y, text="✦", fill=PR.lerp(grad[0], "#ffffff", 0.18), font=(FONT, 8 + i % 3 * 3), tags="star")
        fc = PR.rainbow(0) if frame == "rainbow" else frame
        cv.create_rectangle(3, 3, W - 3, H - 3, outline=fc, width=3, tags="frame")
        p = PR.settings(self.st)
        stt = self.stt
        # avatar
        cv.create_oval(24, 30, 194, 200, fill=PR.lerp(grad[0], "#000000", 0.35), outline=fc, width=3, tags="ring")
        av = p["avatar"] if p["avatar"] in self.st.dex() else next(iter(sorted(self.st.dex())), None)
        if av:
            it = cv.create_image(109, 115)
            self._anim = Animated(CanvasImage(cv, it), self.w.img, size=130, shiny=True)
            self._anim.set(av)
        else:
            cv.create_text(109, 115, text="?", fill="#ffffff", font=(FONT_B, 40))
        x0 = 220
        cv.create_text(x0, 44, text=(p["pseudo"] or "Chasseur").upper(), anchor="w", fill="#ffffff", font=(FONT_B, 22))
        tcol = GOLD if frame == "rainbow" else PR.lerp(fc, "#ffffff", 0.45)       # toujours lisible, même avec un cadre sombre
        cv.create_text(x0, 76, text=p["title"] or PR.title_for(stt["level"]), anchor="w", fill=tcol, font=(FONT_B, 12), tags="title")
        # niveau
        cv.create_text(W - 30, 40, text="NIVEAU", anchor="e", fill="#dddddd", font=(FONT_B, 9))
        cv.create_text(W - 30, 72, text=str(stt["level"]), anchor="e", fill="#ffffff", font=(FONT_B, 30))
        bw = W - 30 - x0
        cv.create_rectangle(x0, 102, x0 + bw, 112, fill=PR.lerp(grad[1], "#000000", 0.3), outline="")
        frac = 1.0 if stt["level"] >= PR.MAX_LEVEL else stt["xp_in"] / max(1, stt["xp_need"])
        cv.create_rectangle(x0, 102, x0 + bw * frac, 112, fill=tcol, outline="", tags="xpbar")
        cv.create_text(x0, 124, text=PR.level_progress_text(stt), anchor="w", fill="#dddddd", font=(FONT, 9))
        # stats
        items = (("★", PR.fmt_big(stt["shinies"]), "shinies"), ("▦", PR.fmt_big(stt["species"]), "espèces"),
                 ("∞", PR.fmt_big(stt["encounters"]), "rencontres"), ("◷", PR.fmt_big(stt["hours"]), "heures"))
        sx = x0
        for ic, v, lab in items:
            cv.create_text(sx, 154, text=f"{ic} {v}", anchor="w", fill="#ffffff", font=(FONT_B, 12))
            cv.create_text(sx, 172, text=lab, anchor="w", fill="#cccccc", font=(FONT, 8))
            sx += max(110, bw // 4)
        # badges mis en avant
        sel = [b for b in self._badge_list() if b[0] in p["showcase"] and b[4] >= 0][:PR.showcase_slots(stt["level"])]
        bx = x0
        for key_, name_, icon, _d, tier, *_r in sel:
            col = PR.TIER_COLORS[min(tier, 3)]
            cv.create_oval(bx, 186, bx + 30, 216, fill=col, outline="#ffffff", width=1)
            cv.create_text(bx + 15, 201, text=icon, fill="#1b170d", font=(FONT_B, 12))
            bx += 38
        if not sel:
            cv.create_text(x0, 201, text="Mets tes plus beaux badges en avant (clic sur un badge plus bas)", anchor="w", fill="#bbbbbb",
                           font=(FONT, 8))
        self._frame_c = fc

    def _anim_tick(self):
        """Styles animés : cadre arc-en-ciel qui tourne, étoiles qui scintillent."""
        try:
            if not self.frame.winfo_exists():
                return
        except tk.TclError:
            return
        try:
            if self.frame.winfo_ismapped() and self.stt:
                key, name, need, grad, frame, animated = self._style()
                if animated and self.stt["level"] >= need:
                    self._t += 1
                    if frame == "rainbow":
                        c = PR.rainbow(self._t / 90)
                        self.cv.itemconfigure("frame", outline=c)
                        self.cv.itemconfigure("ring", outline=c)
                    else:
                        k = 0.5 + 0.5 * __import__("math").sin(self._t / 12)
                        self.cv.itemconfigure("frame", outline=PR.lerp(frame, "#ffffff", 0.35 * k))
                    tw = 0.12 + 0.18 * (0.5 + 0.5 * __import__("math").sin(self._t / 7))
                    self.cv.itemconfigure("star", fill=PR.lerp(grad[0], "#ffffff", tw))
        except tk.TclError:
            pass
        self.frame.after(60, self._anim_tick)
