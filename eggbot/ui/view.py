"""Dessine le HUD sur un canvas et garde les zones cliquables. draw() retourne la hauteur de la fenêtre.
Ne dépend pas de tkinter : testable avec un faux canvas (voir tests/test_ui.py).

Disposition :  en-tête  ·  action en cours  ·  CARTE DU HAUT (selon le mode : oeufs / rencontres / simple)  ·  onglets de GROUPES  ·  page  ·  commandes.
"""
import math
import time

from ..config import *      # noqa: F401,F403
from .. import config as C_
from .. import __version__, legend_cfg, modes, settings, targets
from ..logger import stats
from ..winio import PAUSE_KEY, _stop_flag, is_paused, pause_available, set_console_visible, toggle_pause
from .draw import Draw
from .pages import PagesMixin
from .theme import (BADGE, DEFAULT_ACCENT, GROUP_COLORS, PHASE_PAL, PHASE_SHORT, STATE, T, bar_colors, fmt_time, lerp)


class HubView(PagesMixin):
    def __init__(self, hub, cv, fonts):
        self.hub, self.cv, self.f = hub, cv, fonts
        self.d = Draw(cv, fonts)
        self.s = {"hover": None, "hits": [], "disp": 0.0}
        self.a1, self.a2 = DEFAULT_ACCENT          # accent du groupe affiché (mis à jour à chaque dessin)
        self._anim = False                         # vrai quand quelque chose bouge à l'écran (pulsations, chrono)
        self._note = False

    # ------------------------------------------------------------ zones cliquables
    def zone(self, name, x1, y1, x2, y2):
        self.s["hits"].append((name, x1, y1, x2, y2))

    def hit(self, x, y):
        for name, x1, y1, x2, y2 in self.s["hits"]:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return name
        return None

    # ------------------------------------------------------------ redessin seulement si nécessaire
    def signature(self):
        """Tout ce qui change l'image. Si identique à la précédente, inutile de redessiner (le HUD reste léger au repos)."""
        hub, now = self.hub, time.time()
        bucket = int(now * 6) if self._anim else (int(now) if self._note else 0)
        return (hub._ver, settings.version(), self.s["hover"], hub._grp, hub._page, tuple(sorted(hub._sub.items())), hub._collapsed,
                hub._busy, hub._status, hub.count, self.speed_note(), self.speed_seen(), self.s.get("edit"), is_paused(), bucket, RUNTIME.get("console"), bool(hub._confirm_reset_t),
                tuple(sorted((k, bool(v)) for k, v in RUNTIME.items() if isinstance(v, bool))))

    # ------------------------------------------------------------ actions
    def act(self, name: str) -> None:
        hub = self.hub
        k, _, rest = name.partition(":")
        if k == "grp":
            hub._grp, hub._page = rest, None
            hub.save_pos()
        elif k == "back":
            hub._page = None
        elif k == "open":
            hub._page = rest
            gs = modes.groups_of(rest)
            if gs and hub._grp not in gs:
                hub._grp = gs[0]
            hub.save_pos()
        elif k == "run":
            hub.pick(rest, hub.count)
        elif k == "sub":
            page, _, tab = rest.partition(":")
            hub._sub[page] = tab
        elif k == "collapse":
            hub._collapsed = not hub._collapsed
            hub.save_pos()
        elif k == "hudhome":
            hub.reset_position()
        elif k == "hudsize":
            if rest == "auto":
                hub.auto_scale_pref()
            else:
                hub.bump_scale(0.1 if rest == "+" else -0.1)
        elif k == "speed":
            if rest == "auto":
                self.read_speed()
            else:
                settings.set_speed(int(rest))
        elif k == "minus" and not hub._busy:
            hub.count = max(1, hub.count - 1)
        elif k == "plus" and not hub._busy:
            hub.count = min(99, hub.count + 1)
        elif k == "p":                                       # réglage : p:<opération>:<clé>
            op, _, key = rest.partition(":")
            if op == "tog":
                settings.toggle(key)
            elif op == "cyc":
                settings.cycle(key)
            elif op == "-":
                settings.bump(key, -1)
            elif op == "+":
                settings.bump(key, +1)
            elif op == "rst":
                settings.reset(key)
        elif k == "rsttab":
            settings.reset_tab(rest)
        elif k == "stat":
            legend_cfg.toggle_stat(int(rest))
            settings._bump_version()
        elif k == "nostat":
            legend_cfg.clear_stats()
            settings._bump_version()
        elif k == "opt":
            if rest == "console":
                want = not RUNTIME.get("console", True)
                if set_console_visible(want):
                    RUNTIME["console"] = want
            else:
                RUNTIME[rest] = not RUNTIME.get(rest, settings._RT_DEFAULTS.get(rest, True))
        elif k == "resetall":
            if time.time() - hub._confirm_reset_t < 4.0:             # 2e clic dans les 4 s : on confirme
                settings.reset_all()
                hub._confirm_reset_t = 0.0
            else:
                hub._confirm_reset_t = time.time()
        elif k == "pause":
            toggle_pause()
        elif k == "stop":
            _stop_flag.set()
        elif k == "quit":
            RUNTIME["quit"] = True
            hub._status = "Fermeture..."
            _stop_flag.set()
        # --- règles d'arrêt (enregistrées tout de suite dans iv_rules.json) ---
        elif k == "add":
            targets.add_rule()
        elif k == "shiny":
            targets.toggle_shiny()
        elif k == "del":
            targets.delete_rule(int(rest))
        elif k == "sex":
            i, _, code = rest.partition(":")
            targets.set_sex(int(i), code)
        elif k in ("nm", "np"):
            i = int(rest)
            rules = targets.get_rules()
            if 0 <= i < len(rules):
                targets.set_n(i, rules[i]["n"] + (1 if k == "np" else -1))
        elif k == "req":
            i, _, st_ = rest.partition(":")
            targets.toggle_req(int(i), int(st_))
        hub._ver += 1

    def wheel(self, name: str, direction: int) -> bool:
        """Molette : sur un réglage = ± un pas ; sur le compteur d'un mode = ± 1. Retourne True si quelque chose a changé."""
        hub = self.hub
        if name.startswith("p:"):
            _, op, key = name.split(":", 2)
            if op in ("-", "+", "row", "edit"):
                p = settings.spec(key)
                if p.kind in ("int", "float"):
                    settings.bump(key, direction)
                    return True
                if p.kind == "choice":
                    settings.cycle(key)
                    return True
            return False
        if not hub._busy and (name in ("minus", "plus") or name == "count"):
            hub.count = max(1, min(99, hub.count + direction))
            return True
        return False

    # ------------------------------------------------------------ petits éléments partagés
    def button(self, name, x1, y1, x2, y2, label, on=False, font="small", r=7, dim=False, accent=False):
        lit = self.s["hover"] == name and not dim
        fill = self.a1 if on else (T["row_hi"] if lit else T["bg"])
        self.d.rrect(x1, y1, x2, y2, r, fill=fill, outline=self.a1 if (on or lit or accent) else T["line"])
        self.cv.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=label, font=self.f[font],
                            fill=T["bg"] if on else (T["faint"] if dim else T["text"]))
        self.zone(name, x1, y1, x2, y2)

    def toggle_row(self, name, y, label, on, hint=""):
        cv, d, f, W = self.cv, self.d, self.f, self.hub.W
        h = 36 if hint else 30
        d.rrect(12, y, W - 12, y + h, 9, fill=T["row_hi"] if self.s["hover"] == name else T["row"], outline=T["line"])
        cv.create_text(24, y + (12 if hint else 15), text=d.fit(label, f["text"], W - 110), anchor="w", fill=T["text"], font=f["text"])
        if hint:
            cv.create_text(24, y + 26, text=d.fit(hint, f["tag"], W - 110), anchor="w", fill=T["faint"], font=f["tag"])
        px, my = W - 56, y + h / 2
        d.rrect(px, my - 7, px + 34, my + 7, 7, fill=self.a1 if on else T["bg"], outline=self.a2 if on else T["line"])
        kx = px + (21 if on else 3)
        cv.create_oval(kx, my - 5, kx + 10, my + 5, fill=T["bg"] if on else T["dim"], outline="")
        self.zone(name, 12, y, W - 12, y + h)
        return h

    def section(self, y, text, right=None, right_color=None):
        cv, f, W = self.cv, self.f, self.hub.W
        cv.create_text(16, y + 6, text=text, anchor="w", fill=T["faint"], font=f["tag"])
        x = 16 + f["tag"].measure(text) + 8
        end = W - 14
        if right:
            r = self.d.fit(right, f["small"], max(40, W - 14 - x - 40))
            cv.create_text(W - 16, y + 6, text=r, anchor="e", fill=right_color or T["dim"], font=f["small"])
            end = W - 16 - f["small"].measure(r) - 8
        cv.create_line(x, y + 6, max(x + 4, end), y + 6, fill=T["line"])

    def chip(self, x, y, label, value, color):
        cv, f = self.cv, self.f
        lw, vw = f["tag"].measure(label), f["chip"].measure(str(value))
        w = 16 + lw + 6 + vw + 10
        self.d.rrect(x, y, x + w, y + 18, 9, fill=T["row"], outline=T["line"])
        cv.create_oval(x + 7, y + 7, x + 11, y + 11, fill=color, outline="")
        cv.create_text(x + 16, y + 9, text=label, anchor="w", fill=T["faint"], font=f["tag"])
        cv.create_text(x + 16 + lw + 6, y + 9, text=str(value), anchor="w", fill=T["text"], font=f["chip"])
        return w + 6

    def state_icon(self, state, cx, cy, main):
        cv = self.cv
        if state == "run":
            r = 8 + 2.5 * math.sin(time.time() * 4)
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline=lerp(T["bg"], main, 0.55), width=1)
        cv.create_oval(cx - 7, cy - 7, cx + 7, cy + 7, fill=lerp(T["bg"], main, 0.22), outline=main)
        if state == "done":
            cv.create_line(cx - 3.5, cy, cx - 1, cy + 3, cx + 4, cy - 3, fill=main, width=2)
        elif state == "pause":
            cv.create_rectangle(cx - 3, cy - 3.5, cx - 1, cy + 3.5, fill=main, outline="")
            cv.create_rectangle(cx + 1, cy - 3.5, cx + 3, cy + 3.5, fill=main, outline="")
        elif state == "stop":
            cv.create_line(cx - 3, cy - 3, cx + 3, cy + 3, fill=main, width=2)
            cv.create_line(cx - 3, cy + 3, cx + 3, cy - 3, fill=main, width=2)
        else:
            cv.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=main, outline="")

    def eggs_row(self, x0, ey, n, filled, c1, c2, pulse_color, pulse, step, unknown=False):
        """n oeufs, les 'filled' premiers remplis (dégradé c1 -> c2) ; le suivant pulse si 'pulse'. unknown : lecture impossible, tout en pointillé."""
        cv = self.cv
        for i in range(n):
            ex = x0 + i * step
            if i < filled and not unknown:
                ec = lerp(c1, c2, i / max(1, n - 1))
                cv.create_oval(ex + 2, ey, ex + 12, ey + 13, fill=ec, outline="")
                cv.create_oval(ex, ey + 6, ex + 14, ey + 20, fill=ec, outline="")
                cv.create_oval(ex + 3.5, ey + 8, ex + 6.5, ey + 11, fill=lerp(ec, "#ffffff", 0.6), outline="")
            else:
                oc = lerp(T["line"], pulse_color, 0.55 + 0.45 * math.sin(time.time() * 5)) if (pulse and i == filled and not unknown) else T["line"]
                cv.create_oval(ex + 2, ey, ex + 12, ey + 13, fill=T["bg"], outline=oc)
                cv.create_oval(ex, ey + 6, ex + 14, ey + 20, fill=T["bg"], outline=oc)
                cv.create_oval(ex + 3, ey + 7, ex + 11, ey + 13, fill=T["bg"], outline="")

    @staticmethod
    def match(r, rules):
        """Index de la règle remplie par cette ligne du tableau, ou None."""
        n, vals = r.get("n"), r.get("s") or []
        if n is None:
            return None
        for k, rule in enumerate(rules):
            if n < rule["n"]:
                continue
            if rule["req"] and (len(vals) < 6 or any(vals[i] != 31 for i in rule["req"])):
                continue
            if rule["sex"] == "*" or rule["sex"] == r.get("g"):
                return k
        return None

    # ------------------------------------------------------------ dessin complet
    def draw(self) -> int:
        hub, cv, d, f, s = self.hub, self.cv, self.d, self.f, self.s
        W, now = hub.W, time.time()
        s["hits"] = []
        s["edit_rect"] = None
        with hub._lock:
            st = dict(hub._s)
            elapsed = hub._elapsed(now)
            eta, per = hub._eta(st)
        cv.delete("all")
        view_grp = hub._grp
        self.a1, self.a2 = GROUP_COLORS.get(view_grp, DEFAULT_ACCENT)            # accent du groupe affiché
        run_mode = modes.get(hub._last_mode)
        run_acc = GROUP_COLORS.get(run_mode.group, (self.a1, self.a2)) if run_mode else (self.a1, self.a2)   # barre = couleur du mode en cours
        main = STATE.get(st["state"], T["dim"])
        c1, c2 = bar_colors(st["state"], run_acc)
        ivs = st["ivs"] or []
        rules = targets.get_rules()
        matches = [self.match(r, rules) for r in ivs]
        gold = any(r.get("n") == 6 or r.get("sh") for r in ivs) or any(m is not None for m in matches)
        pulse = 0.55 + 0.45 * math.sin(now * 5)
        top_c1, top_c2 = (T["amber"], T["amber"]) if gold else (c1, c2)
        frame = lerp(T["line"], T["amber"], pulse) if gold else lerp(T["line"], top_c1, 0.40)
        self._anim = st["state"] == "run" or gold
        self._note = bool(st["party_note"]) and now - st["party_note_t"] < 8.0
        self._gold = gold

        # ================= en-tête (zone de déplacement) =================
        self.state_icon(st["state"], 25, 24, main)
        badge = BADGE.get(st["state"], "")
        bw_ = f["tag"].measure(badge) + 14
        timer_txt = fmt_time(elapsed) if elapsed is not None else ""
        timer_w = (f["mono"].measure(timer_txt) + 16) if timer_txt else 0
        cx1, cx2 = W - 40, W - 14
        right_edge = cx1 - 8
        avail = right_edge - (timer_w + 8 if timer_w else 0) - 44 - 6
        show_badge = bool(badge) and f["title"].measure(st["title"]) + 10 + bw_ <= avail
        title = d.fit(st["title"], f["title"], avail - (10 + bw_ if show_badge else 0))
        cv.create_text(44, 24, text=title, anchor="w", fill=T["text"], font=f["title"])
        if show_badge:
            bx = 44 + f["title"].measure(title) + 10
            d.rrect(bx, 16, bx + bw_, 32, 8, fill=lerp(T["bg"], main, 0.16), outline=lerp(T["bg"], main, 0.45))
            cv.create_text(bx + bw_ / 2, 24, text=badge, fill=main, font=f["tag"])
        if timer_w:
            d.rrect(right_edge - timer_w, 13, right_edge, 35, 8, fill=T["row"], outline=T["line"])
            cv.create_text(right_edge - timer_w / 2, 24, text=timer_txt, fill=T["text"], font=f["mono"])
        d.rrect(cx1, 14, cx2, 36, 7, fill=T["row_hi"] if s["hover"] == "collapse" else T["row"], outline=T["line"])
        cv.create_text((cx1 + cx2) / 2, 25, text="+" if hub._collapsed else "–", fill=T["dim"], font=f["title"])
        self.zone("collapse", cx1, 14, cx2, 36)
        self.zone("header", 0, 0, W, 46)
        cv.create_line(16, 44, W - 16, 44, fill=T["line"])

        # ================= vitesse du jeu (toujours visible) =================
        self.speed_row(49)

        # ================= action en cours =================
        if not getattr(hub, "_game_found", True) and getattr(hub, "anchor_title", None):
            st = dict(st)
            st["action"] = f"Jeu non détecté : ouvre « {hub.anchor_title} »"
        if st["action"]:
            cv.create_text(20, 87, text="›", anchor="w", fill=main, font=f["title"])
            cv.create_text(32, 87, text=d.fit(st["action"], f["text"], W - 52), anchor="w", fill=T["dim"], font=f["text"])

        # ================= carte du haut : dépend du MODE (oeufs / rencontres / simple) =================
        cy0 = 100
        if run_mode is not None and run_mode.group == "hunt":
            y = self.card_hunt(cy0, st, main, c1, c2, elapsed)
        else:
            y = self.card_progress(cy0, st, main, c1, c2, eta, per, elapsed, show_party=bool(run_mode and run_mode.eggs), run_mode=run_mode)

        # ================= onglets de groupes + page =================
        if not hub._collapsed:
            y = self.nav(y + 8, gold)
            y = self.page(y, st, ivs, matches, rules)
            y = self.controls(y + 4, st, egg_mode=bool(run_mode and run_mode.eggs))
        h = int(y + 8)

        # ================= cadre (dessiné en dernier puis envoyé derrière) =================
        bg = d.rrect(1, 1, W - 1, h - 1, 14, fill=T["bg"], outline=frame)
        cv.tag_lower(bg)
        d.gradient_h(16, 2, W - 16, 4, top_c1, top_c2)
        return h

    # ------------------------------------------------------------ vitesse du jeu
    SPEEDS = (1, 2, 3, 4)

    def speed_row(self, y):
        """Sélecteur x1..x4 : dit au bot à quelle vitesse tourne le jeu (il ne change PAS la vitesse du jeu lui-même).
        Déplacements et pauses du bot sont recalculés tout de suite."""
        cv, d, f, W, hv = self.cv, self.d, self.f, self.hub.W, self.s["hover"]
        cur = settings.speed()
        bw, gap, aw = 42, 4, 52
        x0 = W - 14 - len(self.SPEEDS) * bw - (len(self.SPEEDS) - 1) * gap
        xa = x0 - gap - aw                                                    # bouton « LIRE » : lit la vitesse à l'écran (badge sous l'équipe)
        tk = getattr(C_, "TIME_K", 1.0)
        title = f"VITESSE x{cur}" if cur not in self.SPEEDS else "VITESSE DU JEU"
        cv.create_text(16, y + 7, text=title, anchor="w", fill=T["faint"], font=f["tag"])
        note = self.speed_note()
        try:
            from .. import speedread
            seen = speedread.watch_status()                                   # « jeu x4 » = ce que la surveillance lit dans le jeu (vide si elle ne tourne pas)
        except Exception:
            seen = ""
        base = f"trajets ×{tk:.2f} · pauses ×{settings.pause_factor():.2f}"
        info = d.fit(note or (f"{seen} · {base}" if seen else base), f["tag"], xa - 16 - 8)
        cv.create_text(16, y + 19, text=info, anchor="w", fill=T["text"] if note else T["dim"], font=f["tag"])
        self.button("speed:auto", xa, y, xa + aw, y + 26, "LIRE", on=False, font="row", r=8)
        for i, n in enumerate(self.SPEEDS):
            x1 = x0 + i * (bw + gap)
            self.button(f"speed:{n}", x1, y, x1 + bw, y + 26, f"x{n}", on=(n == cur), font="row", r=8)

    def speed_seen(self) -> str:
        try:
            from .. import speedread
            return speedread.watch_status()
        except Exception:
            return ""

    def speed_note(self) -> str:
        """Message du bouton LIRE (affiché ~6 s à la place de « trajets ×... »)."""
        text, until = getattr(self.hub, "_speed_msg", ("", 0.0))
        if text and time.time() < until:
            return text
        from .. import speedread                                             # message de la surveillance (« Vitesse du jeu changée : x3 -> x4 »)
        return speedread.current_note()

    def read_speed(self) -> None:
        """Bouton LIRE : lit le badge de vitesse du jeu et règle le sélecteur dessus. Dans un fil à part : l'interface ne se fige pas pendant les captures."""
        import threading
        hub = self.hub
        if getattr(hub, "_speed_reading", False):
            return
        hub._speed_reading = True
        hub._speed_msg = ("Lecture de la vitesse du jeu...", time.time() + 30)

        def work():
            try:
                from .. import speedread
                speedread.sync(announce=lambda m: setattr(hub, "_speed_msg", (m, time.time() + 6)))
            except BaseException as e:                                        # SystemExit (arrêt demandé) compris : jamais d'erreur dans le HUD
                hub._speed_msg = (f"Lecture impossible : {e}", time.time() + 6)
            finally:
                hub._speed_reading = False
                hub._ver = getattr(hub, "_ver", 0) + 1
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ cartes du haut
    def card_progress(self, cy0, st, main, c1, c2, eta, per, elapsed, show_party, run_mode):
        """Progression générale ; la rangée « ÉQUIPE » (oeufs) n'existe QUE pour les modes d'élevage."""
        hub, cv, d, f, s, W, now = self.hub, self.cv, self.d, self.f, self.s, self.hub.W, time.time()
        card_h = 108 if show_party else 74
        total = st["total"]
        v = min(st["value"], total) if total else 0
        pct = int(100 * v / total) if total else 0
        s["disp"] += ((min(1.0, v / total) if total else 0.0) - s["disp"]) * 0.25
        d.rrect(10, cy0, W - 10, cy0 + card_h, 12, fill=T["row"], outline=T["line"])
        pw = f["num"].measure(f"{pct}%")
        cv.create_text(22, cy0 + 16, text=f"{pct}%", anchor="w", fill=main, font=f["num"])
        label = (st["label"] or ("PROGRESSION GÉNÉRALE" if not total else "")).upper()
        if total and st["show_count"]:
            cnt = f"/{total}"
            cv.create_text(W - 22, cy0 + 17, text=cnt, anchor="e", fill=T["faint"], font=f["text"])
            cv.create_text(W - 22 - f["text"].measure(cnt) - 1, cy0 + 16, text=str(v), anchor="e", fill=T["text"], font=f["num"])
            label_w = W - 22 - f["text"].measure(cnt) - f["num"].measure(str(v)) - 34 - (22 + pw + 8)
        else:
            label_w = W - 44 - pw - 8
        cv.create_text(22 + pw + 8, cy0 + 18, text=d.fit(label, f["tag"], max(30, label_w)), anchor="w", fill=T["faint"], font=f["tag"])
        by = cy0 + 32
        d.pill_bar(22, by, W - 22, 12, s["disp"], c1, c2, T["bg"], bg=T["row"], phase=(now * 0.5) % 1.0 if st["state"] == "run" else None)
        if total and 1 < total <= 14:
            for i in range(1, total):
                gx = 22 + (W - 44) * i / total
                cv.create_line(gx, by + 1, gx, by + 11, fill=T["row"])
        if total and eta is not None:
            cv.create_text(22, by + 24, text=f"restant {fmt_time(eta)}", anchor="w", fill=T["dim"], font=f["small"])
            cv.create_text(W - 22, by + 24, text=f"{per * st['steps_per_egg']:.1f} s / oeuf", anchor="e", fill=T["faint"], font=f["small"])
        elif total and st["state"] == "run":
            cv.create_text(22, by + 24, text="restant --:--", anchor="w", fill=T["faint"], font=f["small"])
        elif total and st["state"] == "done" and elapsed is not None:
            cv.create_text(22, by + 24, text=f"terminé en {fmt_time(elapsed)}", anchor="w", fill=T["dim"], font=f["small"])
        elif st["state"] == "pause":
            cv.create_text(22, by + 24, text="en pause", anchor="w", fill=T["dim"], font=f["small"])
        elif not total:
            cv.create_text(22, by + 24, text="lance un mode pour démarrer", anchor="w", fill=T["faint"], font=f["small"])
        if show_party:
            self.party_row(cy0 + 68, st)
        return cy0 + card_h

    def party_row(self, ly, st):
        """Rangée des oeufs de l'équipe (lus à l'écran quand c'est possible)."""
        cv, d, f, W, now = self.cv, self.d, self.f, self.hub.W, time.time()
        cv.create_line(22, ly, W - 22, ly, fill=T["line"])
        n_eggs = max(1, int(st["party_target"] or 5))
        read, counted = st["party_read"], st["party_counted"]
        shown = read if read is not None else counted
        ph = st["phase"] if st["p_total"] else None
        pc1, pc2, pmain = PHASE_PAL.get(ph, PHASE_PAL["collect"])
        cv.create_text(22, ly + 20, text="ÉQUIPE", anchor="w", fill=T["faint"], font=f["tag"])
        step = min(26.0, 150.0 / n_eggs)
        ex0 = 66
        self.eggs_row(ex0, ly + 10, n_eggs, int(shown or 0), pc1, pc2, pmain, st["state"] == "run" and ph == "collect", step, unknown=shown is None)
        tx = ex0 + n_eggs * step + 10
        cv.create_text(tx, ly + 20, text=("?" if shown is None else str(shown)) + f"/{n_eggs}", anchor="w", fill=T["text"], font=f["row"])
        if st["party_note"] and now - st["party_note_t"] < 8.0:
            src, src_c = st["party_note"], T["amber"]
        elif read is not None:
            src, src_c = "lu à l'écran", T["green"]
        elif counted is not None:
            src, src_c = "compté par le bot", T["faint"]
        else:
            src, src_c = "", T["faint"]
        if ph:
            cv.create_text(W - 22, ly + 14, text=f"{PHASE_SHORT[ph]}  {min(st['p_value'], st['p_total'])}/{st['p_total']}", anchor="e", fill=pmain, font=f["tag"])
        if src:
            cv.create_text(W - 22, ly + 27, text=d.fit(src, f["small"], 150), anchor="e", fill=src_c, font=f["small"])

    def card_hunt(self, cy0, st, main, c1, c2, elapsed):
        """Carte des chasses : gros compteur de rencontres + cadence, et fin de la barre = distance à la limite de sécurité. Aucun oeuf."""
        cv, d, f, W, now = self.cv, self.d, self.f, self.hub.W, time.time()
        card_h = 84
        v, total = int(st["value"] or 0), st["total"]
        d.rrect(10, cy0, W - 10, cy0 + card_h, 12, fill=T["row"], outline=T["line"])
        cv.create_text(22, cy0 + 26, text=f"{v:,}".replace(",", " "), anchor="w", fill=T["text"], font=f["big"])
        nw = f["big"].measure(f"{v:,}".replace(",", " "))
        label = (st["label"] or "Rencontres").upper()
        cv.create_text(22 + nw + 10, cy0 + 30, text=d.fit(label, f["tag"], max(40, W - 44 - nw - 130)), anchor="w", fill=T["faint"], font=f["tag"])
        if elapsed and elapsed > 20 and v > 0:
            cv.create_text(W - 22, cy0 + 22, text=f"≈ {v / elapsed * 3600:,.0f} / h".replace(",", " "), anchor="e", fill=self.a1, font=f["row"])
        if elapsed is not None:
            cv.create_text(W - 22, cy0 + 40, text=f"depuis {fmt_time(elapsed)}", anchor="e", fill=T["dim"], font=f["small"])
        frac = (v / total) if total else 0.0
        self.s["disp"] += (min(1.0, frac) - self.s["disp"]) * 0.25
        d.pill_bar(22, cy0 + 54, W - 22, 8, self.s["disp"], c1, c2, T["bg"], bg=T["row"], phase=(now * 0.5) % 1.0 if st["state"] == "run" else None)
        cv.create_text(22, cy0 + 72, text=("limite de sécurité : " + f"{total:,}".replace(",", " ")) if total else "", anchor="w", fill=T["faint"], font=f["tag"])
        if st["state"] == "pause":
            cv.create_text(W - 22, cy0 + 72, text="en pause", anchor="e", fill=T["amber"], font=f["tag"])
        return cy0 + card_h

    # ------------------------------------------------------------ navigation par groupes
    def nav(self, y, gold):
        hub, cv, d, f, s, W = self.hub, self.cv, self.d, self.f, self.s, self.hub.W
        n = len(modes.GROUPS)
        tw = (W - 24 - (n - 1) * 4) / n
        running_g = modes.group_of(hub._mode) if hub._busy else None
        last_m = modes.get(hub._last_mode)
        last_g = last_m.group if last_m else "tools"      # pastille dorée : sur l'onglet du dernier contrôle (résultats à voir)
        for i, (g, lab) in enumerate(modes.GROUPS):
            g1, g2 = GROUP_COLORS[g]
            x1 = 12 + i * (tw + 4)
            on, lit = hub._grp == g, s["hover"] == f"grp:{g}"
            d.rrect(x1, y, x1 + tw, y + 28, 8, fill=g1 if on else (T["row_hi"] if lit else T["row"]), outline=g1 if on else T["line"])
            if not on:
                cv.create_oval(x1 + 8, y + 11, x1 + 14, y + 17, fill=g1, outline="")
            cv.create_text(x1 + tw / 2 + (0 if on else 5), y + 14, text=lab, fill=T["bg"] if on else T["dim"], font=f["chip"])
            if running_g == g:                                                  # mode en cours dans ce groupe : point qui pulse
                r = 2.5 + 1.2 * math.sin(time.time() * 5)
                cx_, cy_ = x1 + tw - 9, y + 8
                cv.create_oval(cx_ - r, cy_ - r, cx_ + r, cy_ + r, fill=T["bg"] if on else T["green"], outline="")
            elif gold and not on and g == last_g:
                cv.create_oval(x1 + tw - 12, y + 5, x1 + tw - 5, y + 12, fill=T["amber"], outline="")
            self.zone(f"grp:{g}", x1, y, x1 + tw, y + 28)
        return y + 38

    # ------------------------------------------------------------ bas de fenêtre : pause / stop / quitter + statut
    def controls(self, y, st, egg_mode):
        hub, cv, d, f, s, W = self.hub, self.cv, self.d, self.f, self.s, self.hub.W
        hv = s["hover"]
        cv.create_line(16, y, W - 16, y, fill=T["line"])
        y += 8
        paused = is_paused()
        can = paused or pause_available()
        litp = (hv == "pause") and can
        if paused:
            bg_p, line_p, txt_p = ("#3a2a0c" if litp else "#2e220a"), T["amber"], "#fde68a"
        elif can:
            bg_p, line_p, txt_p = (T["row_hi"] if litp else T["row"]), "#b45309", T["text"]
        else:
            bg_p, line_p, txt_p = T["row"], T["line"], T["faint"]
        d.rrect(12, y, 176, y + 34, 10, fill=bg_p, outline=line_p)
        if paused:
            cv.create_polygon(26, y + 10, 26, y + 24, 37, y + 17, fill=txt_p, outline="")
        else:
            cv.create_rectangle(26, y + 10, 30, y + 24, fill=txt_p, outline="")
            cv.create_rectangle(34, y + 10, 38, y + 24, fill=txt_p, outline="")
        cv.create_text(48, y + 17, text="REPRENDRE" if paused else "PAUSE", anchor="w", fill=txt_p, font=f["row"])
        cw_ = f["tag"].measure(PAUSE_KEY.upper()) + 12
        d.rrect(170 - cw_, y + 9, 170, y + 25, 6, fill=T["bg"], outline=line_p)
        cv.create_text(170 - cw_ / 2, y + 17, text=PAUSE_KEY.upper(), fill=txt_p, font=f["tag"])
        self.zone("pause", 12, y, 176, y + 34)
        lit = hv == "stop"
        d.rrect(182, y, 284, y + 34, 10, fill="#3a1418" if lit else "#2a1014", outline=T["red"])
        cv.create_text(194, y + 17, text="STOP", anchor="w", fill="#fecaca", font=f["row"])
        cw_ = f["tag"].measure(STOP_KEY.upper()) + 12
        d.rrect(278 - cw_, y + 9, 278, y + 25, 6, fill=T["bg"], outline="#7f1d1d")
        cv.create_text(278 - cw_ / 2, y + 17, text=STOP_KEY.upper(), fill="#fca5a5", font=f["tag"])
        self.zone("stop", 182, y, 284, y + 34)
        litq = hv == "quit"
        d.rrect(290, y, W - 12, y + 34, 10, fill=T["row_hi"] if litq else T["row"], outline=T["line"])
        cv.create_text((290 + W - 12) / 2, y + 17, text="Quitter", fill=T["text"] if litq else T["dim"], font=f["text"])
        self.zone("quit", 290, y, W - 12, y + 34)
        y += 44
        x = 16
        if egg_mode and stats.get("t0") is not None:                           # compteurs d'éclosions : pour l'élevage seulement
            x += self.chip(x, y, "ÉCLOS", stats.get("hatched", 0), T["green"])
            x += self.chip(x, y, "PRIS", stats.get("eggs_taken", 0), self.a2)
        if st["footer"]:
            cv.create_text(W - 16, y + 9, text=d.fit(st["footer"], f["small"], max(40, W - x - 30)), anchor="e", fill=T["faint"], font=f["small"])
        y += 26
        dot = T["amber"] if paused else (T["green"] if hub._busy else self.a2)
        cv.create_oval(18, y + 5, 26, y + 13, fill=dot, outline="")
        vtxt = f"v{__version__}"                                                # version installée (en bas à droite) : utile pour savoir si la mise à jour est passée
        vw = f["small"].measure(vtxt)
        cv.create_text(W - 16, y + 9, text=vtxt, anchor="e", fill=T["faint"], font=f["small"])
        cv.create_text(34, y + 9, text=d.fit("En pause : clique sur Reprendre" if paused else hub._status, f["text"], W - 50 - vw - 8), anchor="w", fill=T["dim"], font=f["text"])
        return y + 22
