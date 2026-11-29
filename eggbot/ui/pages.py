"""Pages affichées sous les onglets de groupes. Mélangées dans HubView (view.py) : elles utilisent ses outils de dessin (self.d, self.cv...).

  page_list  : les modes du groupe (clic = ouvrir ses réglages ; bouton ▶ = lancer tout de suite)
  page_tools : onglet TEST/OUTILS : modes avec réglages + tests / calibrations lancés d'un clic + cadre RÉSULTAT (plus besoin de console)
  page_mode  : réglages d'UN mode, rangés en sous-onglets ; tout s'applique immédiatement
  page_res   : tableau des IV du dernier contrôle         page_rules : règles d'arrêt du Breed express
  page_opts  : options, raccourcis : affichée DIRECTEMENT dans l'onglet SYSTÈME (aucun clic en plus)
"""
import math
import time

from ..config import *      # noqa: F401,F403
from .. import legend_cfg, modes, settings, targets
from ..winio import PAUSE_KEY
from .theme import GROUP_COLORS, T, lerp

TABS_PER_ROW = 4
ROW_H = 38


class PagesMixin:
    SEX = (("M", "♂ Mâle"), ("F", "♀ Femelle"), ("*", "Peu importe"))
    CARD = 108                     # hauteur d'une carte de règle

    # ------------------------------------------------------------ aiguillage
    def page(self, y, st, ivs, matches, rules):
        hub = self.hub
        if hub._grp == "sys":                                  # SYSTÈME : options et raccourcis visibles tout de suite, sans sous-menu
            hub._page = None
            return self.page_opts(y, back=False)
        p = hub._page
        if p and hub._grp not in modes.groups_of(p):
            p = hub._page = None                               # la page ne fait pas partie du groupe affiché
        if p == "res":
            return self.page_res(y, st, ivs, matches, rules)
        if p == "rules":
            return self.page_rules(y, rules)
        m = modes.get(p) if p else None
        if m is not None and m.tabs:
            return self.page_mode(y, m)
        if hub._grp == "tools":
            return self.page_tools(y)
        return self.page_list(y)

    # ------------------------------------------------------------ liste des modes d'un groupe
    def page_list(self, y):
        hub, cv, d, f, W = self.hub, self.cv, self.d, self.f, self.hub.W
        g = hub._grp
        title = dict(modes.GROUPS)[g]
        self.section(y, title, "clic = réglages · ▶ = lancer")
        y += 18
        for m in modes.in_group(g):
            y = self.list_row(y, m.title, m.sub, f"open:{m.id}", run=m.id, running=hub._busy and hub._mode == m.id)
        for pid, t, sub in modes.pages_in_group(g):
            y = self.list_row(y, t, sub, f"open:{pid}", run=None, running=False)
        return y

    def list_row(self, y, title, sub, open_name, run, running):
        hub, cv, d, f, W, hv = self.hub, self.cv, self.d, self.f, self.hub.W, self.s["hover"]
        busy = hub._busy
        lit_row, lit_run = hv == open_name, (run is not None and hv == f"run:{run}")
        d.rrect(12, y, W - 12, y + 40, 10, fill=T["row_hi"] if (lit_row or lit_run) else T["row"],
                outline=self.a1 if (lit_row or running) else T["line"])
        if lit_row or running:
            d.rrect(12, y + 8, 16, y + 32, 2, fill=self.a2, outline="")
        right = 24
        if run is not None:
            can = not busy
            bx = W - 24 - 30
            d.rrect(bx, y + 7, bx + 30, y + 33, 8, fill=self.a1 if (lit_run and can) else T["bg"],
                    outline=self.a1 if (can and lit_run) else T["line"])
            cv.create_polygon(bx + 11, y + 13, bx + 11, y + 27, bx + 21, y + 20,
                              fill=(T["bg"] if lit_run else self.a1) if can else T["faint"], outline="")
            self.zone(f"run:{run}", bx, y + 7, bx + 30, y + 33)
            right = 24 + 30 + 8
        if running:
            bw = f["tag"].measure("EN COURS") + 14
            rx = W - right - bw
            d.rrect(rx, y + 12, rx + bw, y + 28, 8, fill=lerp(T["bg"], T["green"], 0.16), outline=lerp(T["bg"], T["green"], 0.45))
            cv.create_text(rx + bw / 2, y + 20, text="EN COURS", fill=T["green"], font=f["tag"])
            right += bw + 8
        cv.create_text(26, y + 14, text=title, anchor="w", font=f["row"], fill=T["text"])
        cv.create_text(26, y + 29, text=d.fit(sub, f["small"], W - 26 - right - 12), anchor="w", font=f["small"], fill=T["dim"])
        self.zone(open_name, 12, y, W - 12, y + 40)
        return y + 44

    # ------------------------------------------------------------ onglet TEST/OUTILS
    def tool_row(self, y, tid, title, sub):
        """Ligne compacte d'un test : un clic (ou ▶) le lance ; son explication s'affiche en bas de liste quand on la survole."""
        hub, cv, d, f, W, hv = self.hub, self.cv, self.d, self.f, self.hub.W, self.s["hover"]
        running = hub._busy and hub._mode == tid
        lit = hv == f"run:{tid}"
        can = not hub._busy
        d.rrect(12, y, W - 12, y + 26, 8, fill=T["row_hi"] if lit else T["row"], outline=self.a1 if (lit or running) else T["line"])
        cv.create_text(24, y + 13, text=d.fit(title, f["text"], W - 24 - 90), anchor="w", fill=T["text"], font=f["text"])
        if running:
            cv.create_text(W - 24, y + 13, text="EN COURS", anchor="e", fill=T["green"], font=f["tag"])
        else:
            bx = W - 24 - 24
            cv.create_polygon(bx + 8, y + 7, bx + 8, y + 19, bx + 17, y + 13, fill=(self.a1 if can else T["faint"]), outline="")
        self.zone(f"run:{tid}", 12, y, W - 12, y + 26)
        return y + 29

    def page_tools(self, y):
        hub, cv, d, f, W, hv = self.hub, self.cv, self.d, self.f, self.hub.W, self.s["hover"]
        secs = modes.TOOL_SECTIONS
        active = hub._sub.get("tools")
        if active not in [s[0] for s in secs]:
            active = secs[1][0]                                # « Lecture » par défaut : ce qu'on utilise le plus pour régler le bot
        # -- puces des rubriques
        per = len(secs)
        cw = (W - 24 - (per - 1) * 4) / per
        for i, (sid, label, _help) in enumerate(secs):
            x1 = 12 + i * (cw + 4)
            on, lit = sid == active, hv == f"sub:tools:{sid}"
            d.rrect(x1, y, x1 + cw, y + 26, 8, fill=self.a1 if on else (T["row_hi"] if lit else T["bg"]), outline=self.a1 if on else T["line"])
            cv.create_text(x1 + cw / 2, y + 13, text=label, fill=T["bg"] if on else T["dim"], font=f["chip"])
            self.zone(f"sub:tools:{sid}", x1, y, x1 + cw, y + 26)
        y += 32
        help_txt = [h for sid, _l, h in secs if sid == active][0]
        info = help_txt
        # -- contenu de la rubrique
        if active == "mods":
            for m in modes.settings_modes_in_tools():
                y = self.list_row(y, m.title, m.sub, f"open:{m.id}", run=m.id, running=hub._busy and hub._mode == m.id)
            for pid, t, sub in modes.pages_in_group("tools"):
                y = self.list_row(y, t, sub, f"open:{pid}", run=None, running=False)
        else:
            for tid, t, sub in modes.tools_in_section(active):
                if hv == f"run:{tid}":
                    info = sub
                y = self.tool_row(y, tid, t, sub)
        cv.create_text(16, y + 7, text=d.fit(info, f["small"], W - 32), anchor="w", fill=T["faint"], font=f["small"])
        y += 20
        # -- résultat du dernier test (les lignes que le bot a écrites)
        log = getattr(hub, "_log", None)
        if log and active != "mods":
            y = self.result_box(y, log)
        return y

    def wrap(self, text, font, width):
        """Découpe un texte en lignes qui tiennent dans `width` (mesure faite avec la police du HUD)."""
        lines, cur = [], ""
        for word in text.split(" "):
            test = (cur + " " + word).strip()
            if cur and font.measure(test) > width:
                lines.append(cur)
                cur = word
            else:
                cur = test
        if cur:
            lines.append(cur)
        return lines

    def result_box(self, y, log, max_lines=9):
        """Cadre « RÉSULTAT » : les dernières lignes écrites par le test, retournées à la ligne."""
        cv, d, f, W = self.cv, self.d, self.f, self.hub.W
        wrapped = []
        for line in log[-14:]:
            wrapped += self.wrap(line, f["small"], W - 52)
        wrapped = wrapped[-max_lines:]
        h = 22 + 14 * len(wrapped) + 8
        d.rrect(12, y, W - 12, y + h, 10, fill=T["panel"], outline=T["line"])
        cv.create_text(24, y + 11, text="RÉSULTAT", anchor="w", fill=T["faint"], font=f["tag"])
        for i, line in enumerate(wrapped):
            last = i == len(wrapped) - 1
            cv.create_text(24, y + 26 + i * 14, text=line, anchor="w", fill=T["text"] if last else T["dim"], font=f["small"])
        return y + h + 6

    # ------------------------------------------------------------ page de réglages d'un mode
    def page_mode(self, y, m):
        hub, cv, d, f, W, hv = self.hub, self.cv, self.d, self.f, self.hub.W, self.s["hover"]
        running = hub._busy and hub._mode == m.id
        # -- ligne du haut : retour, titre, lancer
        self.button("back", 12, y, 80, y + 30, "‹  Retour", font="small", accent=True)
        cv.create_text(92, y + 15, text=d.fit(m.title, f["title"], W - 92 - 120), anchor="w", fill=T["text"], font=f["title"])
        bx1, bx2 = W - 12 - 104, W - 12
        if running:
            d.rrect(bx1, y, bx2, y + 30, 9, fill=lerp(T["bg"], T["green"], 0.16), outline=T["green"])
            cv.create_text((bx1 + bx2) / 2, y + 15, text="EN COURS", fill=T["green"], font=f["row"])
        elif hub._busy:
            d.rrect(bx1, y, bx2, y + 30, 9, fill=T["row"], outline=T["line"])
            cv.create_text((bx1 + bx2) / 2, y + 15, text="occupé", fill=T["faint"], font=f["text"])
        else:
            lit = hv == f"run:{m.id}"
            d.rrect(bx1, y, bx2, y + 30, 9, fill=self.a2 if lit else self.a1, outline="")
            cv.create_polygon(bx1 + 14, y + 9, bx1 + 14, y + 21, bx1 + 23, y + 15, fill=T["bg"], outline="")
            cv.create_text(bx1 + 32, y + 15, text="LANCER", anchor="w", fill=T["bg"], font=f["row"])
            self.zone(f"run:{m.id}", bx1, y, bx2, y + 30)
        y += 36
        cv.create_text(16, y + 2, text=d.fit(m.sub, f["small"], W - 32), anchor="w", fill=T["dim"], font=f["small"])
        y += 16
        # -- compteur du mode (nombre d'oeufs...)
        if m.count:
            busy = hub._busy
            d.rrect(12, y, W - 12, y + 40, 10, fill=T["row"], outline=T["line"])
            cv.create_text(24, y + 20, text=m.count, anchor="w", fill=T["faint"] if busy else T["text"], font=f["text"])
            for nm, bx, lab in (("minus", W - 106, "–"), ("plus", W - 46, "+")):
                lit = hv == nm and not busy
                d.rrect(bx, y + 7, bx + 28, y + 33, 7, fill=T["row_hi"] if lit else T["bg"], outline=self.a1 if lit else T["line"])
                cv.create_text(bx + 14, y + 20, text=lab, fill=T["faint"] if busy else T["text"], font=f["row"])
                self.zone(nm, bx, y + 7, bx + 28, y + 33)
            crect = (W - 77, y + 8, W - 47, y + 32)
            if self.s.get("edit") == ("count", "") and not busy:
                self.s["edit_rect"] = crect
            else:
                cv.create_text(W - 62, y + 20, text=str(hub.count), fill=T["faint"] if busy else self.a2, font=f["monob"])
            if not busy:
                self.zone("countedit", *crect)
            self.zone("count", 12, y, W - 12, y + 40)
            y += 46
        # -- sous-onglets
        tabs = [t for t in m.tabs if t in settings.SUBTABS]
        active = hub._sub.get(m.id)
        if active not in tabs:
            active = tabs[0]
        y = self.tab_chips(y, m.id, tabs, active)
        # -- réglages de l'onglet actif
        for p in settings.SUBTABS[active][1]:
            y = self.stats_block(y, p) if p.kind == "stats" else self.param_row(p, y)
        if active == "legstop":
            c = legend_cfg.snapshot()
            cv.create_text(16, y + 4, text=d.fit("Arrêt : " + (legend_cfg.describe(c) if c["iv"] else "IV ignorés") + (" ou shiny" if c["shiny"] else ""), f["small"], W - 32),
                           anchor="w", fill=T["amber"], font=f["small"])
            y += 20
        y += 2
        # -- pied : réinitialiser l'onglet + lien vers les règles d'arrêt
        self.button(f"rsttab:{active}", 12, y, 170, y + 26, "↺  Défauts de cet onglet", font="small")
        cv.create_text(W - 16, y + 13, text="appliqué tout de suite", anchor="e", fill=T["faint"], font=f["tag"])
        y += 32
        if m.id == "express":
            y = self.list_row(y, "Règles d'arrêt", targets.describe(), "open:rules", run=None, running=False)
        return y

    def tab_chips(self, y, page, tabs, active):
        cv, d, f, W = self.cv, self.d, self.f, self.hub.W
        per = min(TABS_PER_ROW, len(tabs))
        cw = (W - 24 - (per - 1) * 4) / per
        for i, t in enumerate(tabs):
            col, row = i % per, i // per
            x1, y1 = 12 + col * (cw + 4), y + row * 30
            on, lit = t == active, self.s["hover"] == f"sub:{page}:{t}"
            d.rrect(x1, y1, x1 + cw, y1 + 26, 8, fill=self.a1 if on else (T["row_hi"] if lit else T["bg"]), outline=self.a1 if on else T["line"])
            cv.create_text(x1 + cw / 2, y1 + 13, text=d.fit(settings.SUBTABS[t][0], f["chip"], cw - 12), fill=T["bg"] if on else T["dim"], font=f["chip"])
            if not on and any(settings.is_modified(p.key) for p in settings.SUBTABS[t][1] if p.kind != "stats"):
                cv.create_oval(x1 + cw - 10, y1 + 5, x1 + cw - 5, y1 + 10, fill=self.a2, outline="")      # un réglage de cet onglet a été modifié
            self.zone(f"sub:{page}:{t}", x1, y1, x1 + cw, y1 + 26)
        return y + ((len(tabs) - 1) // per + 1) * 30 + 4

    # ------------------------------------------------------------ une ligne de réglage
    def param_row(self, p, y):
        cv, d, f, W, hv = self.cv, self.d, self.f, self.hub.W, self.s["hover"]
        key = p.key
        mod, pend = settings.is_modified(key), settings.pending_restart(key)
        lit = bool(hv) and hv.startswith("p:") and hv.split(":", 2)[2] == key
        numeric = p.kind in ("int", "float")
        d.rrect(12, y, W - 12, y + ROW_H - 2, 9, fill=T["row_hi"] if lit else T["row"], outline=T["line"])
        reserve = 150 if numeric else (150 if p.kind == "choice" else 96)
        if mod:
            cv.create_oval(16, y + 9, 20, y + 13, fill=self.a2, outline="")
        cv.create_text(24, y + 12, text=d.fit(p.label, f["text"], W - 24 - reserve - 8), anchor="w", fill=T["text"], font=f["text"])
        hint, hcol = ("↻ au prochain lancement", T["amber"]) if pend else (p.hint, T["faint"])
        if hint:
            cv.create_text(24, y + 26, text=d.fit(hint, f["tag"], W - 24 - reserve - 8), anchor="w", fill=hcol, font=f["tag"])
        if mod and p.kind != "bool":                                   # ↺ : remet ce réglage à sa valeur par défaut
            rx = W - 150 if numeric else W - 142
            self.button(f"p:rst:{key}", rx, y + 8, rx + 18, y + 26, "↺", font="small", r=5)
        val = settings.get(key)
        if p.kind == "bool":
            if mod:
                self.button(f"p:rst:{key}", W - 84, y + 8, W - 66, y + 26, "↺", font="small", r=5)
            px, my = W - 56, y + (ROW_H - 2) / 2
            d.rrect(px, my - 7, px + 34, my + 7, 7, fill=self.a1 if val else T["bg"], outline=self.a2 if val else T["line"])
            kx = px + (21 if val else 3)
            cv.create_oval(kx, my - 5, kx + 10, my + 5, fill=T["bg"] if val else T["dim"], outline="")
            self.zone(f"p:tog:{key}", 12, y, W - 12, y + ROW_H - 2)
        elif p.kind == "choice":
            self.button(f"p:cyc:{key}", W - 120, y + 6, W - 20, y + ROW_H - 8, str(val), font="small", accent=True)
            self.zone(f"p:row:{key}", 12, y, W - 12, y + ROW_H - 2)
        else:
            for sign, bx, lab in (("-", W - 126, "–"), ("+", W - 46, "+")):
                self.button(f"p:{sign}:{key}", bx, y + 5, bx + 28, y + ROW_H - 7, lab, font="row")
            txt = settings.fmt(key)
            rect = (W - 98, y + 4, W - 48, y + ROW_H - 6)                  # zone de la valeur : un clic dessus = saisie au clavier
            if self.s.get("edit") == ("p", key):
                self.s["edit_rect"] = rect                                  # le champ de saisie (tkinter) se place par-dessus
            else:
                cv.create_text(W - 73, y + 15, text=txt, fill=T["amber"] if pend else self.a2, font=f["monob"] if len(txt) <= 4 else f["mono"])
                cv.create_line(rect[0] + 6, y + 26, rect[2] - 6, y + 26, fill=self.a1 if hv == f"p:edit:{key}" else T["line"])     # soulignement : « cliquable »
            self.zone(f"p:edit:{key}", *rect)
            self.zone(f"p:row:{key}", 12, y, W - 12, y + ROW_H - 2)
        return y + ROW_H

    def stats_block(self, y, p):
        """Choix des stats qui doivent être à 31 (Reset légendaire)."""
        cv, d, f, W = self.cv, self.d, self.f, self.hub.W
        c = legend_cfg.snapshot()
        cv.create_text(16, y + 6, text="STATS À 31 VOULUES", anchor="w", fill=T["faint"], font=f["tag"])
        cv.create_text(W - 16, y + 6, text="aucune imposée" if not c["stats"] else "", anchor="e", fill=T["dim"], font=f["small"])
        y += 16
        cw = (W - 24 - 2 * 6) / 3
        for i, n in enumerate(legend_cfg.STAT_NAMES):
            x1, y1 = 12 + (i % 3) * (cw + 6), y + (i // 3) * 34
            self.button(f"stat:{i}", x1, y1, x1 + cw, y1 + 28, n, on=n in c["stats"], font="row", dim=not c["iv"])
        y += 68
        self.button("nostat", 12, y, W - 12, y + 24, "Aucune stat imposée (utiliser le minimum)", on=not c["stats"], dim=not c["iv"])
        return y + 30

    # ------------------------------------------------------------ page : résultats du contrôle IV
    def back_bar(self, y, title):
        cv, f, W = self.cv, self.f, self.hub.W
        self.button("back", 12, y, 80, y + 30, "‹  Retour", font="small", accent=True)
        cv.create_text(92, y + 15, text=title, anchor="w", fill=T["text"], font=f["title"])
        return y + 38

    def page_res(self, y, st, ivs, matches, rules):
        cv, d, f, W = self.cv, self.d, self.f, self.hub.W
        y = self.back_bar(y, "Résultats du contrôle")
        head, hkind = st["iv_head"] or ("", "run")
        hcol = {"gold": T["amber"], "none": T["dim"], "error": T["red"], "run": self.a2}.get(hkind, T["dim"])
        pulse = 0.55 + 0.45 * math.sin(time.time() * 5)
        self.section(y, "TABLEAU DES IV", head or ("aucun contrôle pour l'instant" if not ivs else ""), hcol if head else T["faint"])
        y += 18
        cx0, cwid, cgap = 64, 40, 4
        for k, lab in enumerate(("PV", "ATQ", "DÉF", "A.SP", "D.SP", "VIT")):
            cv.create_text(cx0 + k * (cwid + cgap) + cwid / 2, y + 6, text=lab, fill=T["faint"], font=f["tag"])
        y += 14
        nrows = len(ivs) if ivs else int(globals().get("IV_CHECK_COUNT", 5))
        for i in range(nrows):
            r = ivs[i] if i < len(ivs) else {}
            m = matches[i] if i < len(matches) else None
            ry = y + i * 28
            done_row = r.get("n") is not None
            six = r.get("n") == 6 or bool(r.get("sh"))
            hot = six or m is not None
            if hot:
                d.rrect(8, ry - 1, W - 8, ry + 25, 9, fill=lerp(T["bg"], T["amber"], 0.10), outline=lerp(T["line"], T["amber"], pulse))
            cv.create_oval(19, ry + 3, 37, ry + 21, fill=lerp(T["bg"], T["amber"], 0.25) if hot else T["row"], outline=T["amber"] if hot else T["line"])
            if r.get("sh"):                                           # shiny : étoile dessinée (pas de dépendance à la police)
                pts = []
                for k in range(10):
                    ang = -math.pi / 2 + k * math.pi / 5
                    rad = 7.5 if k % 2 == 0 else 3.1
                    pts += [28 + rad * math.cos(ang), ry + 12.5 + rad * math.sin(ang)]
                cv.create_polygon(pts, fill=T["amber"], outline="")
            else:
                cv.create_text(28, ry + 12, text=str(i + 1), fill=T["amber"] if hot else T["dim"], font=f["tag"])
            gtxt, gcol = {"M": ("♂", "#60a5fa"), "F": ("♀", "#f472b6")}.get(r.get("g"), ("?" if done_row else "", T["faint"]))
            cv.create_text(50, ry + 12, text=gtxt, fill=gcol, font=f["title"])
            vals = r.get("s") or [None] * 6
            for k in range(6):
                x1 = cx0 + k * (cwid + cgap)
                val = vals[k] if k < len(vals) else None
                if val == 31:
                    d.rrect(x1, ry + 1, x1 + cwid, ry + 23, 6, fill=lerp(T["bg"], T["amber"], 0.22), outline=T["amber"])
                    cv.create_text(x1 + cwid / 2, ry + 12, text="31", fill=T["amber"], font=f["text"])
                else:
                    good = isinstance(val, int) and val >= 26
                    d.rrect(x1, ry + 1, x1 + cwid, ry + 23, 6, fill=lerp(T["bg"], T["green"], 0.10) if good else T["row"],
                            outline=lerp(T["line"], T["green"], 0.5) if good else T["line"])
                    if isinstance(val, int):
                        cv.create_text(x1 + cwid / 2, ry + 12, text=str(val), font=f["text"], fill=T["green"] if good else T["dim"])
            if m is not None:
                d.rrect(W - 52, ry + 4, W - 14, ry + 20, 8, fill=lerp(T["bg"], T["green"], 0.18), outline=T["green"])
                cv.create_text(W - 33, ry + 12, text=f"✓ R{m + 1}", fill=T["green"], font=f["tag"])
            elif done_row:
                cv.create_text(W - 16, ry + 12, text=f"{r['n']}×31", anchor="e", font=f["small"], fill=T["amber"] if six else T["dim"])
        y += nrows * 28 + 6
        return self.list_row(y, "Règles d'arrêt", targets.describe(), "open:rules", run=None, running=False)

    # ------------------------------------------------------------ page : règles d'arrêt
    def page_rules(self, y, rules):
        hub, cv, d, f, W, hv = self.hub, self.cv, self.d, self.f, self.hub.W, self.s["hover"]
        y = self.back_bar(y, "Règles d'arrêt")
        self.section(y, "RÈGLES DU BREED 6IV / EXPRESS", f"{len(rules)}/{targets.MAX_RULES}")
        y += 18
        if not rules:
            d.rrect(12, y, W - 12, y + 40, 10, fill=T["row"], outline=T["line"])
            cv.create_text(W / 2, y + 20, text="Aucune règle : le bot ne cherche que le 6 IV.", fill=T["dim"], font=f["text"])
            y += 46
        for k, r in enumerate(rules):
            d.rrect(12, y, W - 12, y + self.CARD, 10, fill=T["row"], outline=T["line"])
            cv.create_text(24, y + 19, text=f"Règle {k + 1}", anchor="w", fill=T["text"], font=f["row"])
            xs = 90
            for code, lab in self.SEX:
                bw = 66 if code == "M" else (74 if code == "F" else 86)
                self.button(f"sex:{k}:{code}", xs, y + 8, xs + bw, y + 31, lab, on=r["sex"] == code)
                xs += bw + 4
            lit = hv == f"del:{k}"
            d.rrect(W - 40, y + 8, W - 20, y + 31, 7, fill=T["row_hi"] if lit else T["bg"], outline=T["red"] if lit else T["line"])
            cv.create_text(W - 30, y + 19, text="×", fill=T["red"] if lit else T["dim"], font=f["row"])
            self.zone(f"del:{k}", W - 40, y + 8, W - 20, y + 31)
            cv.create_text(24, y + 52, text="Au moins", anchor="w", fill=T["dim"], font=f["text"])
            self.button(f"nm:{k}", 90, y + 40, 116, y + 64, "–", font="row")
            cv.create_text(135, y + 52, text=str(r["n"]), fill=self.a2, font=f["monob"])
            self.button(f"np:{k}", 154, y + 40, 180, y + 64, "+", font="row")
            cv.create_text(192, y + 52, text="IV à 31", anchor="w", fill=T["dim"], font=f["text"])
            cv.create_text(24, y + 76, text="STATS OBLIGATOIRES À 31 (facultatif)", anchor="w", fill=T["faint"], font=f["tag"])
            cw = (W - 48 - 5 * 4) / 6
            for i, nm in enumerate(targets.NAMES):
                x1 = 24 + i * (cw + 4)
                self.button(f"req:{k}:{i}", x1, y + 83, x1 + cw, y + 103, nm, on=i in r["req"])
            y += self.CARD + 6
        if len(rules) < targets.MAX_RULES:
            lit = hv == "add"
            d.rrect(12, y, W - 12, y + 30, 10, fill=T["row_hi"] if lit else T["panel"], outline=self.a1)
            cv.create_text(W / 2, y + 15, text="+  Ajouter une règle", fill=T["text"] if lit else self.a1, font=f["text"])
            self.zone("add", 12, y, W - 12, y + 30)
            y += 36
        on = targets.stop_on_shiny()
        y += self.toggle_row("shiny", y, "S'arrêter aussi sur un shiny", on) + 6
        d.rrect(12, y, W - 12, y + 86, 10, fill=T["row"], outline=self.a1)
        cv.create_text(24, y + 12, text="LE BOT S'ARRÊTE SI", anchor="w", fill=T["faint"], font=f["tag"])
        shown = "un 6 IV" + (" ou un shiny" if on else "")
        if rules:
            shown = "  ou  ".join(targets.describe_rule(r) for r in rules) + "  (ou un 6 IV" + (", ou un shiny)" if on else ")")
        cv.create_text(24, y + 22, text=shown, anchor="nw", width=W - 52, fill=T["text"], font=f["small"])
        cv.create_text(24, y + 74, text="Sinon il relâche le lot et continue.", anchor="w", fill=T["dim"], font=f["small"])
        return y + 90

    # ------------------------------------------------------------ page : options & raccourcis
    def page_opts(self, y, back=True):
        hub, cv, d, f, W = self.hub, self.cv, self.d, self.f, self.hub.W
        if back:
            y = self.back_bar(y, "Options & raccourcis")
        self.section(y, "OPTIONS")
        y += 18
        for nm, label in (("sound", "Sons de fin / alerte"), ("console", "Afficher la console"),
                          ("auto_iv", "Ouvrir les résultats IV après un contrôle"), ("egg_screen", "Compter les oeufs à l'écran"),
                          ("fly_menu", "Pokémon avec Vol (menu : Bas avant Résumé)")):
            y += self.toggle_row(f"opt:{nm}", y, label, RUNTIME.get(nm, settings._RT_DEFAULTS.get(nm, True))) + 4
        y += 2
        # --- taille et position du HUD ---
        k_now = getattr(hub, "_k", 1.0)
        auto = getattr(hub, "_scale_pref", None) is None
        d.rrect(12, y, W - 12, y + 44, 10, fill=T["row"], outline=T["line"])
        cv.create_text(24, y + 14, text="Taille du HUD", anchor="w", fill=T["text"], font=f["text"])
        cv.create_text(24, y + 30, text=("automatique (suit Windows) · " if auto else "manuelle · ") + f"{int(round(k_now * 100))} %", anchor="w",
                       fill=T["faint"], font=f["tag"])
        self.button("hudsize:-", W - 150, y + 9, W - 118, y + 35, "−", font="row")
        self.button("hudsize:+", W - 114, y + 9, W - 82, y + 35, "+", font="row")
        self.button("hudsize:auto", W - 78, y + 9, W - 20, y + 35, "auto", on=auto, font="small")
        y += 50
        d.rrect(12, y, W - 12, y + 40, 10, fill=T["row"], outline=T["line"])
        cv.create_text(24, y + 14, text="HUD perdu ou hors de l'écran ?", anchor="w", fill=T["text"], font=f["text"])
        cv.create_text(24, y + 29, text=f"Ramener au coin du jeu · touche {HUD_HOME_KEY.upper()}", anchor="w", fill=T["faint"], font=f["tag"])
        self.zone("hudhome", 12, y, W - 12, y + 40)
        y += 46
        d.rrect(12, y, W - 12, y + 128, 10, fill=T["row"], outline=T["line"])
        cv.create_text(24, y + 12, text="RACCOURCIS", anchor="w", fill=T["faint"], font=f["tag"])
        for i, (k, t) in enumerate(((PAUSE_KEY.upper(), "pause / reprise"), (RESTART_KEY.upper(), "relancer entre deux lots"),
                                    (STOP_KEY.upper(), "arrêt du bot"), (HUD_TOGGLE_KEY.upper(), "afficher / masquer le HUD"),
                                    (HUD_HOME_KEY.upper(), "ramener le HUD (s'il est perdu)"))):
            yy = y + 28 + i * 16
            kw = f["tag"].measure(k) + 14
            d.rrect(24, yy - 7, 24 + kw, yy + 7, 6, fill=T["bg"], outline=T["line"])
            cv.create_text(24 + kw / 2, yy, text=k, fill=T["text"], font=f["tag"])
            cv.create_text(24 + kw + 10, yy, text=t, anchor="w", fill=T["dim"], font=f["small"])
        cv.create_text(24, y + 116, text="Double-clic sur l'en-tête : retour au coin d'origine.", anchor="w", fill=T["faint"], font=f["small"])
        y += 134
        self.section(y, "RÉGLAGES DES MODES")
        y += 18
        armed = time.time() - hub._confirm_reset_t < 4.0
        n = len(settings._SAVED)
        d.rrect(12, y, W - 12, y + 40, 10, fill="#3a1418" if armed else T["row"], outline=T["red"] if armed else T["line"])
        cv.create_text(24, y + 14, text="Clique encore pour confirmer" if armed else "Tout remettre aux valeurs par défaut", anchor="w",
                       fill="#fecaca" if armed else T["text"], font=f["text"])
        cv.create_text(24, y + 29, text=f"{n} réglage(s) modifié(s) · fichier live_settings.json", anchor="w", fill=T["faint"], font=f["tag"])
        self.zone("resetall", 12, y, W - 12, y + 40)
        return y + 46
