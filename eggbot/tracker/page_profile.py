"""Onglet Profil : la carte de chasseur (avatar shiny animé, pseudo, titre, niveau, XP, badges mis en avant), les badges à paliers,
la personnalisation (pseudo, titre, style de carte, avatar) et les récompenses par niveau. Ça ne sert à rien dans le jeu : c'est pour
le plaisir de voir sa progression de chasseur."""
import tkinter as tk

from . import data
from . import profile as PR
from .anim import Animated, CanvasImage
from .ui_common import FONT, FONT_B, GOLD, Button, Scroll, T, card, fit

CARD_H = 230


class Fold:
    """Section repliable (menu déroulant) : un en-tête « ▸ Titre   résumé » qui ouvre/ferme son contenu. Le contenu n'est construit
    qu'à l'ouverture, et la page se souvient des sections ouvertes."""

    def __init__(self, page, parent, key, title, info, build, bg=None):
        bg = bg or T["panel"]
        self.page, self.key, self.build = page, key, build
        self.box = tk.Frame(parent, bg=bg)
        self.box.pack(fill="x", pady=2)
        self.hd = tk.Frame(self.box, bg=T["row"], cursor="hand2", highlightthickness=1, highlightbackground=T["line"])
        self.hd.pack(fill="x")
        self.ar = tk.Label(self.hd, text="", bg=T["row"], fg=T["acc1"], font=(FONT_B, 10), width=2)
        self.ar.pack(side="left", padx=(6, 0), pady=4)
        self.tl = tk.Label(self.hd, text=title, bg=T["row"], fg=T["text"], font=(FONT_B, 10), anchor="w")
        self.tl.pack(side="left")
        self.il = tk.Label(self.hd, text=info, bg=T["row"], fg=T["dim"], font=(FONT, 8))
        self.il.pack(side="right", padx=10)
        self.body = tk.Frame(self.box, bg=bg)
        for w in (self.hd, self.ar, self.tl, self.il):
            w.bind("<Button-1>", lambda e: self.toggle())
            w.bind("<Enter>", lambda e: self.tl.configure(fg=T["acc1"]))
            w.bind("<Leave>", lambda e: self.tl.configure(fg=T["text"]))
        self._show(key in page._open)

    def _show(self, on):
        self.ar.configure(text="▾" if on else "▸")
        if on:
            if not self.body.winfo_children():
                self.build(self.body)
            self.body.pack(fill="x", padx=(10, 0), pady=(4, 6))
        else:
            self.body.pack_forget()

    def toggle(self):
        on = self.key not in self.page._open
        (self.page._open.add if on else self.page._open.discard)(self.key)
        self._show(on)


class ProfilePage:
    def __init__(self, win):
        self.w, self.st = win, win.st
        self._open = set()                               # sections dépliées (gardées quand la page se redessine)
        self.frame = tk.Frame(win.body, bg=T["bg"])
        self._build_preview()                            # colonne de droite : aperçu en direct, toujours visible
        self.sc = Scroll(self.frame, bg=T["bg"])
        self.sc.pack(side="left", fill="both", expand=True)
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
        r = tk.Frame(c, bg=T["panel"])
        r.pack(fill="x", padx=16, pady=3)
        tk.Label(r, text="Heure", bg=T["panel"], fg=T["text"], font=(FONT_B, 10), width=12, anchor="w").pack(side="left")
        self.b_day = Button(r, "", small=True, command=self._toggle_day)
        self.b_day.pack(side="left")
        self.l_hour = tk.Label(r, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 8))
        self.l_hour.pack(side="left", padx=8)
        self.sgrid = tk.Frame(c, bg=T["panel"])            # « Style de carte » : section repliable
        self.sgrid.pack(fill="x", padx=16, pady=(8, 14))
        # ---- récompenses qui changent les HUD
        h = card(L)
        h.pack(fill="x", pady=(0, 10))
        tk.Label(h, text="RÉCOMPENSES DU HUD", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 2))
        fit(tk.Label(h, text="Débloquées avec ton niveau de chasseur. Ouvre une section, puis choisis dans le menu ▾ : le HUD, le "
                             "tracker, le compteur et l'écran shiny changent tout de suite.", bg=T["panel"], fg=T["dim"], font=(FONT, 8),
                     anchor="w")).pack(fill="x", padx=16)
        self.hud = tk.Frame(h, bg=T["panel"])
        self.hud.pack(fill="x", padx=16, pady=(6, 14))
        # ---- récompenses + XP
        two = tk.Frame(L, bg=T["bg"])
        two.pack(fill="x", pady=(0, 10))
        self.rew = card(two)
        self.rew.pack(side="left", fill="both", expand=True, padx=(0, 5))
        self.xpc = card(two)
        self.xpc.pack(side="left", fill="both", expand=True, padx=(5, 0))
        self.stt = None
        self.frame.after(60, self._anim_tick)

    # ------------------------------------------------------------------ aperçu en direct
    def _build_preview(self):
        from .compact import Compact
        side = tk.Frame(self.frame, bg=T["bg"], width=Compact.W + 26)
        side.pack(side="right", fill="y", padx=(10, 0))
        side.pack_propagate(False)                       # largeur fixe : l'aperçu qui bouge ne fait plus trembler la page
        c = card(side)
        c.pack(fill="x")
        tk.Label(c, text="APERÇU EN DIRECT", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 11), anchor="w").pack(fill="x", padx=12,
                                                                                                         pady=(10, 0))
        self.pv_info = tk.Label(c, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 8), anchor="nw", justify="left",
                                wraplength=Compact.W, height=3)
        self.pv_info.pack(fill="x", padx=12, pady=(2, 6))
        box = tk.Frame(c, bg=T["panel"])
        box.pack(padx=10)
        self.pv = Compact(self.w, parent=box, preview=True)
        self.pv.frame.update_idletasks()
        box.configure(width=Compact.W, height=self.pv.frame.winfo_reqheight() + 14)
        box.pack_propagate(False)                        # taille fixe : le +1 qui rebondit ou le sprite qui grandit ne bougent rien
        self.pv.frame.pack(fill="both", expand=True)
        tk.Label(c, text="Barre du HUD et grand panneau", bg=T["panel"], fg=T["dim"], font=(FONT, 8), anchor="w").pack(
            fill="x", padx=12, pady=(10, 2))
        self.pv_hud = tk.Canvas(c, width=Compact.W, height=74, bg=T["panel"], highlightthickness=0)
        self.pv_hud.pack(padx=10, pady=(0, 6))
        r = tk.Frame(c, bg=T["panel"])
        r.pack(fill="x", padx=10, pady=(0, 10))
        Button(r, "▶ Rencontres", small=True, command=lambda: self._pv_hits(5)).pack(side="left", padx=(0, 3))
        Button(r, "✕ Mon équipement", small=True, command=self._pv_clear).pack(side="left")
        self._pv_tok = 0
        self._pv_clear()
        self._pv_t = 0
        self.frame.after(150, self._pv_tick)

    def _pv_hits(self, n):
        for i in range(n):
            self.frame.after(i * 700, self.pv.preview_hit)

    def _pv_clear(self):
        self.pv.override = {}
        self.pv_info.configure(text="Ce que tu as équipé. Survole ou clique un choix dans un menu ▾ pour le voir ici, même "
                                    "ceux encore verrouillés 🔒.", fg=T["dim"])

    def _preview(self, kind, item, hold=0):
        """Montre un objet dans l'aperçu (sans l'équiper si on ne l'a pas encore). hold : durée en ms avant de revenir."""
        self.pv.override = {kind: item}
        lv = self.stt["level"] if self.stt else 1
        lock = f"  ·  🔒 niveau {item[2]}" if lv < item[2] else ""
        self.pv_info.configure(text=f"Aperçu : {PR.COSMETICS[kind][0]} · {item[1]}{lock}", fg=GOLD if lock else T["acc1"])
        if kind == "pop":
            self._pv_hits(4)
        elif kind == "confetti":
            self.pv.preview_shiny()
        self._pv_tok += 1
        if hold:
            tok = self._pv_tok
            self.frame.after(hold, lambda: tok == self._pv_tok and self._pv_clear())

    def _pv_tick(self):
        try:
            if not self.frame.winfo_exists():
                return
        except tk.TclError:
            return
        try:
            if self.frame.winfo_ismapped():
                import math
                self._pv_t += 1
                t = self._pv_t
                lv = self.stt["level"] if self.stt else PR.cached_level(self.st)
                cv, W = self.pv_hud, self.pv.W
                cv.delete("all")
                b = self.pv._eq("panel_border", lv)[3]
                bc = PR.rainbow(t / 40) if b == "rainbow" else (PR.lerp(T["acc1"], "#ffffff", 0.5 + 0.5 * math.sin(t / 5))
                                                                if b == "pulse" else (b or T["line"]))
                ac = self.pv._eq("accent", lv)[3]
                a1 = T["acc1"]
                if ac == "rainbow":
                    a1 = PR.rainbow(t / 60)
                elif ac:
                    a1 = PR.lerp(T["acc1"], "#ffffff", 0.35 * (0.5 + 0.5 * math.sin(t / 9)))
                bb = self.pv._eq("bar_badge", lv)[3]
                lab = bb.format(lv=lv, rank=PR.rank_of(lv)) if bb else "★"
                cv.create_rectangle(1, 1, W - 1, 30, fill=T["bg"], outline=T["line"])                 # la barre du HUD
                cv.create_rectangle(8, 7, 8 + 12 + 7 * len(lab), 24, fill=a1, outline="")
                cv.create_text(14, 15, text=lab, anchor="w", fill=T.get("on_acc", "#000000"), font=(FONT_B, 9))
                x = 30 + 7 * len(lab)
                for word in ("Lancer", "Réglages"):
                    cv.create_text(x, 15, text=word, anchor="w", fill=T["text"], font=(FONT, 8))
                    x += 8 + 7 * len(word)
                cv.create_rectangle(1, 38, W - 1, 73, fill=bc, outline="")                             # le grand panneau
                cv.create_rectangle(4, 41, W - 4, 70, fill=T["bg"], outline="")
                cv.create_text(12, 55, text="★ TRACKER SHINY", anchor="w", fill=a1, font=(FONT_B, 9))
                cv.create_rectangle(W - 90, 50, W - 14, 60, fill=T["track"], outline="")
                cv.create_rectangle(W - 90, 50, W - 90 + 76 * (0.5 + 0.5 * math.sin(t / 20)), 60, fill=a1, outline="")
        except Exception:
            pass
        self.frame.after(150, self._pv_tick)

    # ------------------------------------------------------------------ réglages
    def _set(self, **kw):
        PR.settings(self.st).update(kw)
        self.st.touch(True)
        self._draw_card()

    def _title_menu(self):
        lv = self.stt["level"] if self.stt else 1
        m = tk.Menu(self.frame, tearoff=0, bg=T["panel"], fg=T["text"], activebackground=T["row_hi"], activeforeground=T["acc1"])
        m.add_command(label="Automatique (le plus haut)", command=lambda: (self._set(title=None), self.refresh(force=True)))
        locked = [t for t in PR.TITLES if lv < t[0]]
        for need, name in PR.TITLES:
            if lv >= need:
                m.add_command(label=name, command=lambda n=name: (self._set(title=n), self.refresh(force=True)))
        if locked:
            m.add_separator()
            for need, name in locked[:4]:
                m.add_command(label=f"🔒 {name}  (niveau {need})", state="disabled")
            if len(locked) > 4:
                m.add_command(label=f"… et {len(locked) - 4} autres titres à débloquer", state="disabled")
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
        p0 = PR.settings(self.st)
        # Ce qui change la MISE EN PAGE (niveau, style, titre, badges...) -> tout est redessiné. L'XP, les rencontres et les heures
        # bougent à chaque rencontre pendant une chasse : avant, la page entière était reconstruite toutes les quelques secondes
        # (saut d'image, glitch) ; maintenant seuls ces chiffres sont mis à jour, sans rien reconstruire.
        try:
            tiers = tuple(b[4] for b in PR.badges({**stt, "level": stt["level"]}))
        except Exception:
            tiers = ()
        sig = (stt["level"], tuple(p0["showcase"]), p0["style"], p0["title"], p0.get("pseudo"), p0.get("avatar"), stt["shinies"],
               stt["species"], tiers)
        if not force and self.stt and sig == getattr(self, "_sig", None):
            if stt["xp"] != self.stt.get("xp") or stt["encounters"] != self.stt.get("encounters") or stt["hours"] != self.stt.get("hours"):
                self.stt = stt
                self._numbers()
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
        self._day_label()
        try:                                             # un thème au-dessus du vrai niveau (ex. ancien mode test) repasse au thème de base
            from ..ui.theme import CURRENT, theme_locked
            if CURRENT.get("theme") and theme_locked(CURRENT["theme"]):
                self._set_theme("neon")
        except Exception:
            pass
        self._draw_card()
        self._badges()
        self._styles()
        self._hud_rewards()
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
                pad=2).pack(fill="x")                    # se replie sur 2 lignes au lieu d'être coupée (« Attraper son pre... »)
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
        got = sum(1 for c in PR.CARD_STYLES if lv >= c[2])
        name = next((c[1] for c in PR.CARD_STYLES if c[0] == cur), "Nuit")
        Fold(self, self.sgrid, "styles", "Style de carte", f"{name}  ·  {got} / {len(PR.CARD_STYLES)} débloqués", self._styles_grid)

    def _toggle_day(self):
        from . import cardfx
        import datetime
        on = not cardfx.FAST_DAY["on"]
        if on:                                           # repart de l'heure qu'il est vraiment
            n = datetime.datetime.now()
            cardfx.FAST_DAY["h0"] = n.hour + n.minute / 60 - self._t * 0.04
        cardfx.FAST_DAY["on"] = on
        self._day_label()

    def _day_label(self):
        from . import cardfx
        on = cardfx.FAST_DAY["on"]
        self.b_day.configure(text="⏸ Revenir à l'heure réelle" if on else "⏩ Journée accélérée")
        self.b_day.set_active(on)

    def _preview_style(self, key):
        """Montre un style verrouillé sur la carte pendant 8 s (la page remonte en haut pour le voir)."""
        self._style_pv = key
        self._pv_style_tok = getattr(self, "_pv_style_tok", 0) + 1
        tok = self._pv_style_tok
        try:
            self.sc.cv.yview_moveto(0)
        except Exception:
            pass
        self._draw_card()

        def back():
            if tok == self._pv_style_tok:
                self._style_pv = None
                self._draw_card()
        self.frame.after(8000, back)

    def _styles_grid(self, box):
        lv = self.stt["level"]
        cur = self._style()[0] if lv >= self._style()[2] else "nuit"
        shown = [c for c in PR.CARD_STYLES if lv >= c[2]]
        shown += [c for c in PR.CARD_STYLES if lv < c[2]][:3]          # + les 3 prochains, pas les 50 à la fois
        for i, (key, name, need, grad, frame, animated) in enumerate(shown):
            ok = lv >= need
            cv = tk.Canvas(box, width=96, height=52, bg=T["panel"], highlightthickness=2,
                           highlightbackground=T["acc1"] if key == cur else T["panel"], cursor="hand2" if ok else "")
            cv.grid(row=i // 6, column=i % 6, padx=3, pady=3)
            for y in range(0, 52, 4):
                cv.create_rectangle(0, y, 96, y + 4, fill=PR.lerp(grad[0], grad[1], y / 52), outline="")
            fc = PR.rainbow(0.1) if frame == "rainbow" else frame
            cv.create_rectangle(2, 2, 94, 50, outline=fc, width=2)
            cv.create_text(48, 20, text=name, fill="#ffffff" if ok else "#888888", font=(FONT_B, 9))
            mot = PR.CARD_FX.get(key, ())
            pk = mot[0][3:] if mot and str(mot[0]).startswith("pk:") else None
            cv.create_text(48, 37, text=("✓ choisi" if key == cur else ("scène Pokémon" if pk else f"✨ {len(mot)} effets")) if ok
                           else f"🔒 niveau {need} · aperçu",
                           fill=GOLD if key == cur else "#bbbbbb", font=(FONT, 7))
            tip = PR.PK_SCENE_INFO.get(pk, "") + " · le ciel suit l'heure réelle" if pk else \
                ", ".join(PR.CARD_MOTIF_NAMES.get(m, m) for m in mot)
            cv.bind("<Enter>", lambda e, t=tip, n=name: self.pv_info.configure(text=f"Carte « {n} » : {t}", fg=T["acc1"]))
            if ok:
                cv.bind("<Button-1>", lambda e, k=key: (self._set(style=k), self._styles()))
            else:
                cv.configure(cursor="hand2")
                cv.bind("<Button-1>", lambda e, k=key: self._preview_style(k))

    def _rewards(self):
        for c in self.rew.winfo_children():
            c.destroy()
        lv = self.stt["level"]
        rows = PR.all_rewards()
        got = sum(1 for r in rows if r[0] <= lv)
        tk.Label(self.rew, text=f"RÉCOMPENSES  ·  {got} / {len(rows)}", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12),
                 anchor="w").pack(fill="x", padx=16, pady=(12, 6))
        nxt = [r for r in rows if r[0] > lv][:9]
        done = [r for r in rows if r[0] <= lv][-3:]
        for need, cat, txt in done + nxt:
            ok = lv >= need
            r = tk.Frame(self.rew, bg=T["panel"])
            r.pack(fill="x", padx=16, pady=1)
            tk.Label(r, text=f"Nv {need}", bg=T["panel"], fg=GOLD if ok else T["dim"], font=(FONT_B, 9), width=6, anchor="w").pack(side="left")
            fit(tk.Label(r, text=("✓ " if ok else "🔒 ") + f"{cat} : {txt}", bg=T["panel"], fg=T["text"] if ok else T["dim"],
                         font=(FONT, 9), anchor="w"), wrap=False).pack(side="left", fill="x", expand=True)
        tk.Frame(self.rew, bg=T["panel"], height=10).pack()

    def _hub(self):
        import sys
        ui = sys.modules.get(__name__.rsplit(".", 2)[0] + ".ui")
        return getattr(ui, "_hub", None) if ui else None

    def _hud_rewards(self):
        for c in self.hud.winfo_children():
            c.destroy()
        lv = self.stt["level"]
        try:
            from ..ui.theme import REWARD_THEMES, THEMES, CURRENT
        except Exception:
            REWARD_THEMES, THEMES, CURRENT = (), {}, {}
        if REWARD_THEMES:
            got = sum(1 for _k, need in REWARD_THEMES if lv >= need)
            cur = THEMES.get(CURRENT.get("theme"), {}).get("name", "")
            Fold(self, self.hud, "themes", "🎨  Thèmes du HUD", f"{cur}  ·  {got} / {len(REWARD_THEMES)} débloqués",
                 lambda box: self._themes_grid(box, lv, REWARD_THEMES, THEMES, CURRENT))
        for gname, kinds in PR.COSMETIC_GROUPS:
            n_ok = sum(1 for k in kinds for it in PR.COSMETICS[k][2] if lv >= it[2])
            n_all = sum(len(PR.COSMETICS[k][2]) for k in kinds)
            icon = {"Barre du HUD et tracker": "🖥", "Compteur": "⏱", "Animations et effets": "✨", "Écran shiny": "🎉"}.get(gname, "•")
            Fold(self, self.hud, gname, f"{icon}  {gname}", f"{n_ok} / {n_all} débloqués",
                 lambda box, ks=kinds: [self._kind_row(box, k, lv) for k in ks])

    def _themes_grid(self, box, lv, REWARD_THEMES, THEMES, CURRENT):
        shown = [x for x in REWARD_THEMES if lv >= x[1]] + [x for x in REWARD_THEMES if lv < x[1]][:3]
        for i, (k, need) in enumerate(shown):
            th = THEMES[k]
            ok = lv >= need
            on = CURRENT.get("theme") == k
            cv = tk.Canvas(box, width=104, height=50, bg=th["bg"], highlightthickness=2,
                           highlightbackground=T["acc1"] if on else th["line"], cursor="hand2" if ok else "")
            cv.grid(row=i // 6, column=i % 6, padx=3, pady=3)
            cv.create_rectangle(8, 34, 96, 39, fill=th["acc1"], outline="")
            cv.create_rectangle(52, 34, 96, 39, fill=th["acc2"], outline="")
            cv.create_text(52, 15, text=th["name"] if ok else f"🔒 Nv {need}", fill=th["text"] if ok else "#9ca3af", font=(FONT_B, 8))
            cv.create_text(52, 26, text="✓ équipé" if on else (th["name"] if not ok else ""), fill=th["dim"], font=(FONT, 7))
            if ok:
                cv.bind("<Button-1>", lambda e, k=k: self._set_theme(k))

    def _kind_row(self, box, kind, lv):
        """Une ligne par récompense : nom, description, et un menu déroulant ▾ avec tout ce qui est débloqué (+ les prochains)."""
        title, desc, items = PR.COSMETICS[kind]
        cur = PR.equipped(self.st, kind, lv)
        got = sum(1 for it in items if lv >= it[2])
        r = tk.Frame(box, bg=T["panel"])
        r.pack(fill="x", pady=3)
        left = tk.Frame(r, bg=T["panel"])
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=title, bg=T["panel"], fg=T["text"], font=(FONT_B, 10), anchor="w").pack(fill="x")
        fit(tk.Label(left, text=f"{desc}  ·  {got}/{len(items)}", bg=T["panel"], fg=T["dim"], font=(FONT, 8), anchor="w"),
            wrap=False).pack(fill="x")
        nxt = next((it for it in items if lv < it[2]), None)
        tk.Label(r, text=f"prochain : Nv {nxt[2]}" if nxt else "tout débloqué ✓", bg=T["panel"], fg=T["faint"], font=(FONT, 8),
                 width=17, anchor="e").pack(side="right", padx=(6, 0))
        b = Button(r, f"{cur[1]}  ▾", small=True, width=22)
        b.command = lambda k=kind, bb=b: self._kind_menu(k, bb)
        b.pack(side="right")

    def _kind_menu(self, kind, b):
        lv = self.stt["level"]
        items = PR.COSMETICS[kind][2]
        cur = PR.equipped(self.st, kind, lv)[0]
        m = tk.Menu(self.frame, tearoff=0, bg=T["panel"], fg=T["text"], activebackground=T["row_hi"], activeforeground=T["acc1"])
        rows = {}
        ok = [it for it in items if lv >= it[2]]
        for it in ok:
            m.add_command(label=("✓  " if it[0] == cur else "     ") + it[1], command=lambda k=it[0]: self._equip(kind, k))
            rows[m.index("end")] = it
        locked = [it for it in items if lv < it[2]]
        if locked:
            m.add_separator()
            for it in locked[:4]:
                m.add_command(label=f"🔒  {it[1]}  ·  niveau {it[2]}   (aperçu)", foreground=T["faint"],
                              command=lambda i=it: self._preview(kind, i, hold=8000))
                rows[m.index("end")] = it
            if len(locked) > 4:
                m.add_command(label=f"     … et {len(locked) - 4} autres à débloquer", state="disabled")

        def hover(_e=None):
            try:
                i = m.index("active")
            except tk.TclError:
                i = None
            it = rows.get(i)
            if it is not None and kind not in ("pop", "confetti"):     # ceux-là se rejouent au clic, pas au survol
                self._preview(kind, it)
        m.bind("<<MenuSelect>>", hover)
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def _equip(self, kind, key):
        PR.equip(self.st, kind, key)
        it = next((i for i in PR.COSMETICS[kind][2] if i[0] == key), None)
        if it:
            self._preview(kind, it, hold=6000)
        self._hud_rewards()
        hub = self._hub()
        if hub is not None:
            hub._ver += 1                                # la barre se redessine (puce ★, couleurs)

    def _set_theme(self, k):
        hub = self._hub()
        if hub is not None:
            hub.set_theme(k)
        else:
            from ..ui.theme import apply_theme
            apply_theme(k)
        self._hud_rewards()

    def _numbers(self):
        """Mise à jour légère : seulement les chiffres qui bougent pendant une chasse (XP, barre, rencontres, heures)."""
        stt, cv = self.stt, self.cv
        try:
            frac = 1.0 if stt["level"] >= PR.MAX_LEVEL else stt["xp_in"] / max(1, stt["xp_need"])
            x0, bw = getattr(self, "_xpbar", (0, 0))
            if bw:
                cv.coords("xpbar", x0, 102, x0 + bw * frac, 112)
            for tg in ("xptxt", "xptxt_sh"):
                cv.itemconfigure(tg, text=PR.level_progress_text(stt))
            vals = (("★", stt["shinies"]), ("▦", stt["species"]), ("∞", stt["encounters"]), ("◷", stt["hours"]))
            for n_, (ic, v) in enumerate(vals):
                for tg in (f"stat{n_}", f"stat{n_}_sh"):
                    cv.itemconfigure(tg, text=f"{ic} {PR.fmt_big(v)}")
        except tk.TclError:
            pass
        labs = getattr(self, "_xp_labs", None)
        if labs and [k for k, _v in stt["xp_parts"]] == labs["keys"]:
            for (_k, v), l in zip(stt["xp_parts"], labs["vals"]):
                l.configure(text=f"{PR.fmt_big(v)} XP", fg=GOLD if v else T["dim"])
            labs["total"].configure(text=f"Total : {PR.fmt_big(stt['xp'])} XP")
        else:
            self._xp()

    def _xp(self):
        for c in self.xpc.winfo_children():
            c.destroy()
        tk.Label(self.xpc, text="TON EXPÉRIENCE", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
        vals = []
        for k, v in self.stt["xp_parts"]:
            r = tk.Frame(self.xpc, bg=T["panel"])
            r.pack(fill="x", padx=16, pady=1)
            tk.Label(r, text=k, bg=T["panel"], fg=T["text"], font=(FONT, 9), anchor="w").pack(side="left")
            l = tk.Label(r, text=f"{PR.fmt_big(v)} XP", bg=T["panel"], fg=GOLD if v else T["dim"], font=(FONT_B, 9))
            l.pack(side="right")
            vals.append(l)
        tot = tk.Label(self.xpc, text=f"Total : {PR.fmt_big(self.stt['xp'])} XP", bg=T["panel"], fg=T["text"], font=(FONT_B, 10),
                       anchor="w")
        tot.pack(fill="x", padx=16, pady=(6, 2))
        self._xp_labs = {"keys": [k for k, _v in self.stt["xp_parts"]], "vals": vals, "total": tot}
        fit(tk.Label(self.xpc, text="Équilibrée selon la méthode : chasser rapporte environ 150 XP par heure, que ce soit en herbes rares, "
                                    "en promenade ou en Breed. Un shiny vaut 300 + 150 XP par heure de chasse qu'il demande en moyenne "
                                    "(un shiny d'œuf vaut donc bien plus qu'un shiny d'herbe rare). + 200 par nouvelle espèce, "
                                    "+ 400 pour un coup de chance ou une longue persévérance. Niveau 1000 : environ 2 mois à ton rythme.", bg=T["panel"], fg=T["dim"],
                     font=(FONT, 8), anchor="w")).pack(fill="x", padx=16, pady=(0, 12))

    # ------------------------------------------------------------------ la carte (dessinée)
    def _style(self):
        pv = getattr(self, "_style_pv", None)            # aperçu d'un style encore verrouillé (8 s)
        key = pv if pv else PR.settings(self.st)["style"]
        return next((c for c in PR.CARD_STYLES if c[0] == key), PR.CARD_STYLES[0])

    def _draw_card(self):
        if not self.stt:
            return
        cv = self.cv
        W = max(400, cv.winfo_width())
        H = CARD_H
        old = getattr(self, "_scene", None)
        if old is not None:
            old.destroy()                                # arrête les Pokémon animés de l'ancienne scène
        if self._anim is not None:
            self._anim.fr, self._anim.sid = [], None
        cv.delete("all")
        key, name, need, grad, frame, animated = self._style()
        if self.stt["level"] < need and not getattr(self, "_style_pv", None):
            key, name, need, grad, frame, animated = PR.CARD_STYLES[0]
        if key.startswith("pk_"):
            H = 310                                    # scène Pokémon : la carte s'agrandit, le décor vit sous les infos
        if int(cv.cget("height")) != H:
            cv.configure(height=H)
        for y in range(0, H, 3):
            cv.create_rectangle(0, y, W, y + 3, fill=PR.lerp(grad[0], grad[1], y / H), outline="", tags="grad")
        from .cardfx import CardScene                          # scène animée du style (vagues, braises, galaxie, éclairs...)
        PR._fill_gaps()
        self._scene = CardScene(cv, W, H, PR.CARD_FX.get(key, ("etoiles",)), grad, frame, images=self.w.img)
        self._scene.step(self._t)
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
        def txt(x, y, **kw):                                   # texte avec une ombre : lisible sur n'importe quel décor
            if kw.get("fill") not in (None, "#1b170d"):
                sh = dict(kw)
                sh["fill"] = "#000000"
                tg = sh.pop("tags", None)
                if tg:
                    sh["tags"] = tg + "_sh"                    # l'ombre suit le texte quand les chiffres changent
                cv.create_text(x + 1, y + 1, **sh)
            return cv.create_text(x, y, **kw)

        x0 = 220
        txt(x0, 44, text=(p["pseudo"] or "Chasseur").upper(), anchor="w", fill="#ffffff", font=(FONT_B, 22))
        tcol = GOLD if frame == "rainbow" else PR.lerp(fc, "#ffffff", 0.45)       # toujours lisible, même avec un cadre sombre
        txt(x0, 76, text=p["title"] or PR.title_for(stt["level"]), anchor="w", fill=tcol, font=(FONT_B, 12), tags="title")
        # niveau
        txt(W - 30, 40, text=f"SAISON {PR.SEASON} · NIVEAU", anchor="e", fill="#dddddd", font=(FONT_B, 9))
        txt(W - 30, 72, text=str(stt["level"]), anchor="e", fill="#ffffff", font=(FONT_B, 30), tags="lvl")
        bw = W - 30 - x0
        cv.create_rectangle(x0, 102, x0 + bw, 112, fill=PR.lerp(grad[1], "#000000", 0.3), outline="")
        frac = 1.0 if stt["level"] >= PR.MAX_LEVEL else stt["xp_in"] / max(1, stt["xp_need"])
        cv.create_rectangle(x0, 102, x0 + bw * frac, 112, fill=tcol, outline="", tags="xpbar")
        self._xpbar = (x0, bw)
        txt(x0, 124, text=PR.level_progress_text(stt), anchor="w", fill="#dddddd", font=(FONT, 9), tags="xptxt")
        # stats
        items = (("★", PR.fmt_big(stt["shinies"]), "shinies"), ("▦", PR.fmt_big(stt["species"]), "espèces"),
                 ("∞", PR.fmt_big(stt["encounters"]), "rencontres"), ("◷", PR.fmt_big(stt["hours"]), "heures"))
        sx = x0
        for n_, (ic, v, lab) in enumerate(items):
            txt(sx, 154, text=f"{ic} {v}", anchor="w", fill="#ffffff", font=(FONT_B, 12), tags=f"stat{n_}")
            txt(sx, 172, text=lab, anchor="w", fill="#cccccc", font=(FONT, 8))
            sx += max(110, bw // 4)
        # badges mis en avant
        sel = [b for b in self._badge_list() if b[0] in p["showcase"] and b[4] >= 0][:PR.showcase_slots(stt["level"])]
        bx = x0
        for key_, name_, icon, _d, tier, *_r in sel:
            col = PR.TIER_COLORS[min(tier, 3)]
            cv.create_oval(bx, 186, bx + 30, 216, fill=col, outline="#ffffff", width=1)
            txt(bx + 15, 201, text=icon, fill="#1b170d", font=(FONT_B, 12))
            bx += 38
        if not sel:
            txt(x0, 201, text="Mets tes plus beaux badges en avant (clic sur un badge plus bas)", anchor="w", fill="#bbbbbb",
                           font=(FONT, 8))
        self._frame_c = fc

    def _anim_tick(self):
        """Carte animée : la scène du style (vagues, braises, galaxie...), cadre arc-en-ciel qui tourne ou qui pulse."""
        try:
            if not self.frame.winfo_exists():
                return
        except tk.TclError:
            return
        try:
            if self.frame.winfo_ismapped() and self.stt and self.cv.winfo_ismapped():
                self._t += 1
                sc = getattr(self, "_scene", None)
                if sc is not None:
                    sc.step(self._t)
                    if self._t % 8 == 0 and hasattr(sc, "hour"):
                        from .cardfx import time_label
                        h = sc.hour(self._t)
                        self.l_hour.configure(text=f"{int(h):02d} h {int(h % 1 * 60):02d} · {time_label(h)}"
                                                   " · les scènes Pokémon suivent l'heure (jour, coucher de soleil, nuit)")
                key, name, need, grad, frame, animated = self._style()
                if frame == "rainbow":
                    c = PR.rainbow(self._t / 90)
                    self.cv.itemconfigure("frame", outline=c)
                    self.cv.itemconfigure("ring", outline=c)
                else:
                    k = 0.5 + 0.5 * __import__("math").sin(self._t / 12)
                    self.cv.itemconfigure("frame", outline=PR.lerp(frame, "#ffffff", 0.35 * k))
        except tk.TclError:
            pass
        self.frame.after(60, self._anim_tick)
