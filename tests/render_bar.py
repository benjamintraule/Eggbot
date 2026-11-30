"""Aperçu PNG du HUD (Pillow, sans tkinter ni Windows) dans les 5 thèmes.  python tests/render_bar.py  -> tests/render/bar_*.png
Rendu approximatif (police DejaVu, pas d'anticrénelage) : sert à vérifier la mise en page, pas le rendu final."""
import contextlib, io, os, sys, time
sys.argv = [sys.argv[0]]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
with contextlib.redirect_stdout(io.StringIO()):
    import test_ui as T                    # doublures Windows + faux hub (les tests s'exécutent à l'import)
from PIL import Image, ImageDraw, ImageFont
from eggbot.ui.bar import BarView
from eggbot.ui.theme import THEME_ORDER, apply_theme

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SPEC = {"title": (11, 1), "row": (10, 1), "text": (9, 0), "small": (8, 0), "tag": (7, 1), "mono": (10, 0), "monob": (12, 1), "num": (14, 1), "big": (22, 1), "chip": (8, 1)}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "render")


class PFont:
    def __init__(self, name):
        pt, b = SPEC[name]
        self.f = ImageFont.truetype(BOLD if b else FONT, round(pt * 1.18))
    def measure(self, t): return int(self.f.getlength(str(t)))


class PCanvas(T.Canvas):
    def tag_lower(self, i, *_):
        self.items.insert(0, self.items.pop(i - 1))

    def render(self, h, W):
        img = Image.new("RGB", (W, h), "#000000"); d = ImageDraw.Draw(img)
        for kind, a, k in self.items:
            fill, out = k.get("fill") or None, k.get("outline") or None
            if kind == "poly":
                pts = list(zip(a[0][0::2], a[0][1::2])) if len(a) == 1 and isinstance(a[0], (list, tuple)) else list(zip(a[0::2], a[1::2]))
                d.polygon(pts, fill=fill, outline=out)
            elif kind == "rect": d.rectangle(a[:4], fill=fill, outline=out)
            elif kind == "oval": d.ellipse(a[:4], fill=fill, outline=out)
            elif kind == "line": d.line(a, fill=k.get("fill"), width=int(k.get("width", 1)))
            elif kind == "text":
                x, y = a[0], a[1]; fnt = k["font"].f; anc = k.get("anchor", "center")
                txt = k.get("text", ""); w = fnt.getlength(txt)
                x0 = x - w / 2 if anc == "center" else (x - w if anc == "e" else x)
                d.text((x0, y), txt, fill=k.get("fill"), font=fnt, anchor="lm")
        return img


def shot(name, theme, setup):
    hub, _cv, _v = T.make()
    fonts = {k: PFont(k) for k in SPEC}
    cv = PCanvas()
    hub._theme = apply_theme(theme)
    view = BarView(hub, cv, fonts)
    view.ANIM = False
    setup(hub)
    h = view.draw()
    os.makedirs(OUT, exist_ok=True)
    img = cv.render(h, BarView.WIDTH)
    img.save(os.path.join(OUT, f"bar_{name}.png"))
    return img


def running(hub):
    T.sim_run(hub, "express", value=41, total=100)
    hub.set(title="Breed ♂ 3×31", action="Trajet 12 · regarde le monsieur")
    hub._t0 = time.time() - 2538
def reglages(hub):
    running(hub); hub._sel, hub._panel, hub._ptab = "express", "mode", "set"; hub._sub["express"] = "talk"
def regles(hub):
    running(hub); hub._sel, hub._panel, hub._ptab = "express", "mode", "rules"
def resultats(hub):
    running(hub); hub._sel, hub._panel, hub._ptab = "express", "mode", "res"
    hub._s["ivs"] = [{"g": "M", "s": [31, 31, 20, 31, 5, 31], "n": 4, "sh": False}, {"g": "F", "s": [12, 3, 20, 31, 5, 1], "n": 1, "sh": False}]
def outils(hub):
    running(hub); hub._panel = "tools"


if __name__ == "__main__":
    bars = [shot(f"theme_{t}", t, running) for t in THEME_ORDER]
    sheet = Image.new("RGB", (BarView.WIDTH, sum(b.height + 10 for b in bars)), "#111111")
    y = 0
    for b in bars:
        sheet.paste(b, (0, y)); y += b.height + 10
    sheet.save(os.path.join(OUT, "bar_0_themes.png"))
    for n, f in (("1_reglages", reglages), ("2_regles", regles), ("3_resultats", resultats), ("4_outils", outils)):
        shot(n, "neon", f)
    print("aperçus dans", OUT)
