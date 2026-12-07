"""Onglet Réglages : musique du shiny trouvé (5 sons, aperçu au clic, volume, son perso .wav ou .mp3 choisi dans l'explorateur) et lecture de la sauvegarde du jeu."""
import os
import tkinter as tk

from . import data
from . import sound
from .ui_common import FONT, FONT_B, Button, Scroll, T, card, fit, section


class Slider(tk.Frame):
    """Curseur 0-100 aux couleurs du thème (piste, partie remplie, bouton rond, valeur à droite)."""

    def __init__(self, master, value, on_release=None, length=240):
        super().__init__(master, bg=master.cget("bg"))
        self.v, self.cb, self.L = int(value), on_release, length
        self.cv = tk.Canvas(self, width=length + 16, height=22, bg=master.cget("bg"), highlightthickness=0, cursor="hand2")
        self.cv.pack(side="left")
        self.lbl = tk.Label(self, text="", bg=master.cget("bg"), fg=T["text"], font=(FONT_B, 9), width=5)
        self.lbl.pack(side="left")
        for ev in ("<Button-1>", "<B1-Motion>"):
            self.cv.bind(ev, self._drag)
        self.cv.bind("<ButtonRelease-1>", lambda e: self.cb and self.cb(self.v))
        self._draw()

    def _drag(self, e):
        self.v = int(max(0, min(100, round((e.x - 8) / self.L * 100))))
        self._draw()

    def _draw(self):
        c, x = self.cv, 8 + self.L * self.v / 100
        c.delete("all")
        c.create_rectangle(8, 9, 8 + self.L, 13, fill=T["track"], outline="")
        c.create_rectangle(8, 9, x, 13, fill=T["acc1"], outline="")
        c.create_oval(x - 7, 4, x + 7, 18, fill=T["acc1"], outline=T["panel"], width=2)
        self.lbl.configure(text=f"{self.v} %")

    def get(self):
        return self.v


class SettingsPage:
    def __init__(self, win):
        self.w, self.st = win, win.st
        self.frame = tk.Frame(win.body, bg=T["bg"])
        sc = Scroll(self.frame, bg=T["bg"])
        sc.pack(fill="both", expand=True)
        L = sc.inner
        # ---- musique
        c = card(L)
        c.pack(fill="x", pady=(0, 10))
        tk.Label(c, text="MUSIQUE DU SHINY TROUVÉ", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(fill="x", padx=16, pady=(12, 2))
        fit(tk.Label(c, text="Clique sur un son pour l'écouter et le choisir. Il joue avec l'écran « Shiny trouvé ! ».", bg=T["panel"],
                     fg=T["dim"], font=(FONT, 9), anchor="w")).pack(fill="x", padx=16, pady=(0, 8))
        self.sbtn = {}
        try:
            from . import profile as _PR
            lv = _PR.cached_level(self.st)
        except Exception:
            lv = 1
        self._lv = lv
        for fam, title in (("grave", "Doux et graves"), ("recompense", "Récompenses du profil de chasseur")):
            section(c, title.upper(), bg=T["panel"]).pack(fill="x", padx=16, pady=(4, 2))
            row = tk.Frame(c, bg=T["panel"])
            row.pack(fill="x", padx=16)
            i = 0
            for key, name, f in sound.SOUNDS:
                if f != fam:
                    continue
                need = sound.REWARD_LEVEL.get(key, 0)
                if need > lv:                                    # son récompense pas encore débloqué
                    b = Button(row, f"🔒 {name} · Nv {need}", small=True,      # clic = écouter (sans le choisir)
                               command=lambda k=key: sound.play(k, sound.settings(self.st)["volume"], force=True))
                    b.muted = True
                    b._paint(False)
                    b.grid(row=i // 5, column=i % 5, sticky="ew", padx=(0, 4), pady=2)
                    row.columnconfigure(i % 5, weight=1, uniform="s")
                    i += 1
                    continue
                b = Button(row, name, small=True, command=lambda k=key: self._pick(k))
                b.grid(row=i // 5, column=i % 5, sticky="ew", padx=(0, 4), pady=2)
                row.columnconfigure(i % 5, weight=1, uniform="s")
                self.sbtn[key] = b
                i += 1
        other = tk.Frame(c, bg=T["panel"])
        other.pack(fill="x", padx=16, pady=(8, 0))
        self.sbtn["aucun"] = Button(other, "Aucun son", small=True, command=lambda: self._pick("aucun"))
        self.sbtn["aucun"].pack(side="left", padx=(0, 4))
        self.sbtn["perso"] = Button(other, "Mon fichier…", small=True, command=self._browse)
        self.sbtn["perso"].pack(side="left")
        self.l_file = fit(tk.Label(other, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w"), wrap=False)
        self.l_file.pack(side="left", fill="x", expand=True, padx=8)
        self._show_file()
        vol = tk.Frame(c, bg=T["panel"])
        vol.pack(fill="x", padx=16, pady=(10, 14))
        tk.Label(vol, text="Volume", bg=T["panel"], fg=T["text"], font=(FONT_B, 10)).pack(side="left")
        self.vol = Slider(vol, sound.settings(self.st)["volume"], on_release=lambda v: self._volume())
        self.vol.pack(side="left", padx=10)
        Button(vol, "▶ Écouter", small=True, command=lambda: sound.play(force=True)).pack(side="left")
        # ---- sauvegarde du jeu
        c2 = card(L)
        c2.pack(fill="x", pady=(0, 10))
        tk.Label(c2, text="SHINY DEX : SHINIES DÉJÀ DANS LE JEU", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(
            fill="x", padx=16, pady=(12, 2))
        fit(tk.Label(c2, text="Le tracker lit ta sauvegarde (équipe et boîtes du PC, sans jamais la modifier) et ajoute tes shinies au "
                              "shiny dex. Elle est relue toute seule quand le jeu sauvegarde.", bg=T["panel"], fg=T["dim"], font=(FONT, 9),
                     anchor="w")).pack(fill="x", padx=16)
        r = tk.Frame(c2, bg=T["panel"])
        r.pack(fill="x", padx=16, pady=(8, 14))
        Button(r, "Relire maintenant", small=True, command=self._rescan).pack(side="left")
        self.b_auto = Button(r, "", small=True, command=self._toggle_autoclose)
        self.b_auto.pack(side="left", padx=(6, 0))
        self._auto_label()
        self.scan_lbl = fit(tk.Label(r, text="", bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w"))
        self.scan_lbl.pack(side="left", fill="x", expand=True, padx=10)
        # ---- chasse lancée toute seule sur herbe rare
        c5 = card(L)
        c5.pack(fill="x", pady=(0, 10))
        tk.Label(c5, text="HERBES RARES : CHASSE LANCÉE TOUTE SEULE", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(
            fill="x", padx=16, pady=(12, 2))
        fit(tk.Label(c5, text="Après 3 combats d'affilée sur la même herbe rare, la chasse de ce Pokémon démarre toute seule (ou la "
                              "chasse en pause de sa famille reprend), avec ces 3 combats déjà comptés. Combats simples ou doubles : "
                              "vu tout seul. Une chasse Poké Radar, Masuda... ou mise en pause par toi n'est jamais touchée.",
                     bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w")).pack(fill="x", padx=16)
        r = tk.Frame(c5, bg=T["panel"])
        r.pack(fill="x", padx=16, pady=(8, 14))
        self.b_autorare = Button(r, "", small=True, command=self._toggle_autorare)
        self.b_autorare.pack(side="left")
        self._autorare_label()
        # ---- chrono de chasse : pause auto
        c4 = card(L)
        c4.pack(fill="x", pady=(0, 10))
        tk.Label(c4, text="CHRONO DE CHASSE : PAUSE AUTO", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(
            fill="x", padx=16, pady=(12, 2))
        fit(tk.Label(c4, text="Le chrono s'arrête tout seul quand aucune rencontre n'arrive pendant ce temps, et repart à la "
                              "rencontre suivante. Le temps de chasse et le rythme (rencontres / heure) restent justes même si tu "
                              "fais une pause sans le dire. Les chasses aux œufs ne sont pas concernées.",
                     bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w")).pack(fill="x", padx=16)
        r = tk.Frame(c4, bg=T["panel"])
        r.pack(fill="x", padx=16, pady=(8, 14))
        self.idle_btn = {}
        for v, lbl in ((10, "10 s"), (30, "30 s"), (60, "1 min"), (300, "5 min"), (0, "Jamais")):
            b = Button(r, lbl, small=True, command=lambda v=v: self._set_idle(v))
            b.pack(side="left", padx=(0, 4))
            self.idle_btn[v] = b
        self._idle_label()
        # ---- Shiny Tracker (l'appli à part)
        c3 = card(L)
        c3.pack(fill="x", pady=(0, 10))
        tk.Label(c3, text="SHINY TRACKER (L'APPLI)", bg=T["panel"], fg=T["acc1"], font=(FONT_B, 12), anchor="w").pack(
            fill="x", padx=16, pady=(12, 2))
        fit(tk.Label(c3, text="Le tracker du bot fait tout tout seul : la synchro avec l'appli Shiny Tracker est coupée. Les shinies et "
                              "le dex déjà importés restent et comptent toujours. Rallume-la seulement si tu chasses encore avec l'appli.",
                     bg=T["panel"], fg=T["dim"], font=(FONT, 9), anchor="w")).pack(fill="x", padx=16)
        r = tk.Frame(c3, bg=T["panel"])
        r.pack(fill="x", padx=16, pady=(8, 14))
        self.b_sync = Button(r, "", small=True, command=self._toggle_sync)
        self.b_sync.pack(side="left")
        self._sync_label()

    # ------------------------------------------------------------------ actions
    def _toggle_sync(self):
        s = self.st.s.setdefault("settings", {})
        s["st_sync"] = not s.get("st_sync", False)
        self.st.touch(True)
        if s["st_sync"]:
            self.st.sync_shiny_tracker(force=True)
        self._sync_label()

    def _toggle_autorare(self):
        s = self.st.s.setdefault("settings", {})
        s["auto_rare"] = not s.get("auto_rare", True)
        self.st.touch(True)
        self._autorare_label()

    def _autorare_label(self):
        on = (self.st.s.get("settings") or {}).get("auto_rare", True)
        self.b_autorare.configure(text="Activé (cliquer pour couper)" if on else "Coupé (cliquer pour activer)")
        self.b_autorare.set_active(on)

    def _toggle_autoclose(self):
        s = self.st.s.setdefault("settings", {})
        s["save_autoclose"] = not s.get("save_autoclose", True)
        self.st.touch(True)
        self._auto_label()

    def _auto_label(self):
        on = (self.st.s.get("settings") or {}).get("save_autoclose", True)
        self.b_auto.configure(text="Shiny de la cible attrapé : remettre sa chasse à 0 (activé)" if on
                              else "Shiny de la cible attrapé : ne rien faire (cliquer pour activer)")
        self.b_auto.set_active(on)

    def _set_idle(self, v):
        self.st.s.setdefault("settings", {})["idle_pause"] = int(v)
        self.st.touch(True)
        self._idle_label()

    def _idle_label(self):
        cur = self.st.idle_limit()
        for v, b in self.idle_btn.items():
            b.set_active(v == cur)

    def _sync_label(self):
        on = (self.st.s.get("settings") or {}).get("st_sync", False)
        self.b_sync.configure(text="Synchro Shiny Tracker : activée (cliquer pour couper)" if on else "Synchro Shiny Tracker : coupée (cliquer pour l'activer)")
        self.b_sync.set_active(on)

    def _show_file(self):
        f = sound.settings(self.st).get("sound_file", "")
        self.l_file.configure(text=(os.path.basename(f) if f and os.path.exists(f) else "aucun fichier choisi (.wav ou .mp3)"))

    def _browse(self):
        """Ouvre l'explorateur de fichiers pour choisir un son (.wav ou .mp3) ; il est copié avec le bot (cache/)."""
        from tkinter import filedialog
        start = os.path.join(os.path.expanduser("~"), "Music")
        p = filedialog.askopenfilename(parent=self.w.top, title="Son du shiny trouvé",
                                       initialdir=start if os.path.isdir(start) else os.path.expanduser("~"),
                                       filetypes=[("Sons", "*.wav *.mp3"), ("WAV", "*.wav"), ("MP3", "*.mp3")])
        if not p:
            return
        try:
            dst = sound.import_file(p)
        except Exception as e:
            self.l_file.configure(text=f"Impossible de lire ce fichier ({e})")
            return
        s = sound.settings(self.st)
        s["sound_file"] = dst
        self._show_file()
        self._pick("perso")

    def _pick(self, key):
        s = sound.settings(self.st)
        if key == "perso" and not (s.get("sound_file") and os.path.exists(s["sound_file"])):
            self._browse()
            return
        s["sound"] = key
        self.st.touch(True)
        self.refresh(force=True)
        if key == "aucun":
            sound.stop()
            return
        sound.play(key, s["volume"], s.get("sound_file", ""), force=True)

    def _volume(self):
        s = sound.settings(self.st)
        s["volume"] = int(self.vol.get())
        self.st.touch(True)
        sound.play(force=True)

    def _rescan(self):
        from . import savescan
        found = savescan.scan()
        if not found:
            self.scan_lbl.configure(text="Sauvegarde introuvable ou aucun shiny dedans (" + savescan.save_path() + ")")
            return
        new = self.st.import_save(found)
        got = self.st.target_in_save(savescan.scan_details())
        species = sorted({data.name(s) for _p, s in found})
        txt = f"{len(found)} shinies dans la sauvegarde ({len(species)} espèces)"
        txt += (" · nouveaux dans le dex : " + ", ".join(data.name(s) for s in new)) if new else " · déjà tous dans le dex"
        if got:
            txt += f" · chasse {data.name(got['target'])} terminée ({got['count']} rencontres)"
        self.scan_lbl.configure(text=txt)

    def refresh(self, force=False):
        cur = sound.settings(self.st)["sound"]
        for k, b in self.sbtn.items():
            b.set_active(k == cur)
