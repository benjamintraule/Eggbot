"""Outils de dessin partagés (canvas tkinter) et petites fonctions Windows pour la fenêtre du HUD."""
import math

from .theme import T, lerp


def no_focus(root):
    """Fenêtre qui ne prend jamais le focus et reste hors de la barre des tâches. Retourne son hwnd (ou None)."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        style = user32.GetWindowLongW(hwnd, -20) | 0x08000000 | 0x00000080   # NOACTIVATE | TOOLWINDOW
        user32.SetWindowLongW(hwnd, -20, style)
        return hwnd
    except Exception:
        return None


def take_focus(hwnd):
    """Le temps d'une saisie au clavier : la fenêtre peut prendre le focus. Retourne la fenêtre qui l'avait (pour la lui rendre)."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        prev = user32.GetForegroundWindow()
        user32.SetWindowLongW(hwnd, -20, user32.GetWindowLongW(hwnd, -20) & ~0x08000000)       # on retire NOACTIVATE
        user32.SetForegroundWindow(hwnd)
        return prev if prev and prev != hwnd else None
    except Exception:
        return None


def give_focus_back(hwnd, prev) -> None:
    """Fin de saisie : NOACTIVATE de nouveau, et le focus retourne à la fenêtre précédente (le jeu)."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        user32.SetWindowLongW(hwnd, -20, user32.GetWindowLongW(hwnd, -20) | 0x08000000)
        if prev and user32.IsWindow(prev):
            user32.SetForegroundWindow(prev)
    except Exception:
        pass


def keep_top(hwnd) -> None:
    """Remet la fenêtre au-dessus des autres sans focus ni déplacement (Windows peut la laisser passer derrière le jeu)."""
    try:
        import ctypes
        ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0040)
    except Exception:
        pass


def is_visible(hwnd) -> bool:
    """False si Windows considère la fenêtre comme cachée ou réduite (le HUD l'ignorerait sinon). True si on ne peut pas le savoir."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        return bool(user32.IsWindowVisible(hwnd)) and not user32.IsIconic(hwnd)
    except Exception:
        return True


class ScaledCanvas:
    """Enveloppe d'un tk.Canvas qui dessine à l'échelle k : tout le dessin du HUD est écrit pour une mise en page de 400 px de large (coordonnées
    « de conception ») ; sur un écran mis à l'échelle (125 %, 150 %, 4K...) cette enveloppe multiplie les coordonnées, les épaisseurs de trait et
    la taille des polices par k, sans qu'il faille toucher aux ~130 appels de dessin. Les mesures de texte (font.measure) restent faites avec les
    polices de conception : la mise en page est identique à toute échelle, seule la résolution change.

    k = 1 : strictement équivalent à un canvas ordinaire. Testable sans tkinter (tests/test_hudscale.py)."""
    _DRAW = {"create_arc", "create_line", "create_oval", "create_polygon", "create_rectangle", "create_text"}

    def __init__(self, cv, k: float = 1.0, font_map=None):
        self._cv, self.k, self._fonts = cv, float(k), font_map or {}
        self.ox = self.oy = 0.0          # origine du dessin (coordonnées de conception) : décalage optionnel du dessin

    def set_origin(self, ox: float, oy: float = 0.0) -> None:
        self.ox, self.oy = float(ox), float(oy)

    def _shift(self, args):
        """Ajoute l'origine aux coordonnées (x, y, x, y...). Sans effet quand l'origine est (0, 0) : le HUD classique est inchangé."""
        if not (self.ox or self.oy):
            return args
        num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)      # noqa: E731
        out, i = [], 0
        for a in args:
            if isinstance(a, (list, tuple)):
                out.append(type(a)(v + (self.ox if j % 2 == 0 else self.oy) if num(v) else v for j, v in enumerate(a)))
            elif num(a):
                out.append(a + (self.ox if i % 2 == 0 else self.oy))
                i += 1
            else:
                out.append(a)
        return tuple(out)

    def set_scale(self, k: float, font_map=None) -> None:
        self.k = float(k)
        if font_map is not None:
            self._fonts = font_map

    def _num(self, a):
        if isinstance(a, bool):
            return a
        if isinstance(a, (int, float)):
            return a * self.k
        if isinstance(a, (list, tuple)):
            return type(a)(self._num(v) for v in a)
        return a

    def _kw(self, kw: dict) -> dict:
        out = dict(kw)
        if "width" in out and isinstance(out["width"], (int, float)) and not isinstance(out["width"], bool):
            out["width"] = max(1, out["width"] * self.k) if out["width"] else out["width"]
        f = out.get("font")
        if f is not None and id(f) in self._fonts:
            out["font"] = self._fonts[id(f)]
        return out

    layer_tag = None     # couche en cours de dessin (bar.py) : chaque élément créé reçoit cette étiquette -> on ne redessine que la couche qui change

    def __getattr__(self, name):
        attr = getattr(self._cv, name)
        if name in self._DRAW:
            def draw(*args, **kw):
                if self.layer_tag:
                    kw = dict(kw, tags=self.layer_tag)
                return attr(*[self._num(a) for a in self._shift(args)], **self._kw(kw))
            return draw
        return attr


def scaled_font(base, k: float, tkfont, root):
    """Police `base` (en points, avec tk scaling = 96/72) refaite à l'échelle k, en pixels (taille négative = pixels pour tkinter)."""
    a = base.actual()
    size = a["size"]
    px = abs(size) * (96.0 / 72.0 if size > 0 else 1.0) * k
    return tkfont.Font(root=root, family=a["family"], size=-max(5, int(round(px))), weight=a["weight"], slant=a["slant"])


class Draw:
    """Petits outils de dessin : rectangles arrondis, texte tronqué, barres dégradées."""

    def __init__(self, cv, fonts):
        self.cv, self.f = cv, fonts

    def rrect(self, x1, y1, x2, y2, r, **kw):
        """Rectangle aux coins VRAIMENT arrondis : chaque coin est un quart de cercle calculé point par point
        (l'ancien polygone « smooth » de tkinter donnait des coins mous, ni ronds ni carrés). r = demi-hauteur -> pilule parfaite."""
        r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
        k = getattr(self.cv, "k", 1.0) or 1.0
        n = max(3, min(24, int(r * k * 0.9) + 2))           # assez de points pour un arc lisse à l'échelle d'affichage
        pts = []
        for cx, cy, a0 in ((x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0), (x1 + r, y2 - r, 90), (x1 + r, y1 + r, 180)):
            for i in range(n + 1):
                a = math.radians(a0 + 90 * i / n)
                pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
        return self.cv.create_polygon(pts, **kw)

    def fit(self, text, font, maxw):
        if font.measure(text) <= maxw:
            return text
        while text and font.measure(text + "…") > maxw:
            text = text[:-1]
        return text.rstrip() + "…"

    def gradient_h(self, x1, y1, x2, y2, c1, c2, steps=24):
        w = x2 - x1
        if w <= 0:
            return
        steps = max(2, min(steps, int(w)))
        for i in range(steps):
            a = x1 + w * i / steps
            b = x1 + w * (i + 1) / steps + 1
            self.cv.create_rectangle(a, y1, min(b, x2), y2, fill=lerp(c1, c2, i / (steps - 1)), outline="")

    def pill_bar(self, x1, y, x2, h, frac, c1, c2, track, bg=None, phase=None):
        """Barre arrondie dégradée avec lueur. phase (0..1) = reflet qui balaie la barre (None = pas d'animation)."""
        bg = bg or T["bg"]
        self.rrect(x1, y, x2, y + h, h / 2, fill=track, outline="")
        bw = (x2 - x1) * max(0.0, min(1.0, frac))
        if bw < h:
            if bw > 1:
                self.rrect(x1, y, x1 + max(bw, h * 0.9), y + h, h / 2, fill=c1, outline="")
            return
        self.rrect(x1 - 2, y - 2, x1 + bw + 2, y + h + 2, h / 2 + 2, fill=lerp(bg, c2, 0.22), outline="")
        self.rrect(x1, y, x2, y + h, h / 2, fill=track, outline="")
        r = h / 2
        self.cv.create_oval(x1, y, x1 + h, y + h, fill=c1, outline="")
        self.cv.create_oval(x1 + bw - h, y, x1 + bw, y + h, fill=c2, outline="")
        self.gradient_h(x1 + r, y, x1 + bw - r, y + h, c1, c2)
        xa, xb = x1 + r, x1 + bw - r
        span = xb - xa
        if phase is not None and span > 24:
            cx, half = xa + span * phase, 16
            for i in range(-half, half, 2):
                px = cx + i
                if px < xa or px + 2 > xb:
                    continue
                base = lerp(c1, c2, (px - xa) / span)
                self.cv.create_rectangle(px, y + 1, px + 2, y + h - 1,
                                         fill=lerp(base, "#ffffff", 0.30 * (1 - abs(i) / half)), outline="")
        self.cv.create_line(xa, y + 2, xb, y + 2, fill=lerp(c2, "#ffffff", 0.45))
        self.cv.create_oval(x1 + bw - h * 0.72, y + h * 0.28, x1 + bw - h * 0.28, y + h * 0.72,
                            fill=lerp(c2, "#ffffff", 0.7), outline="")
