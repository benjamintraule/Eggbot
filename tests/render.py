"""Rendu PNG du HUD (Pillow) pour contrôler la mise en page sans tkinter. python tests/render.py  -> ./render/*.png"""
import os, sys
sys.argv = [sys.argv[0]]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_ui as T          # réutilise les doublures et le faux hub (les tests s'exécutent à l'import)
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SPEC = {"title": (11, 1), "row": (10, 1), "text": (9, 0), "small": (8, 0), "tag": (7, 1), "mono": (10, 0), "monob": (12, 1), "num": (14, 1), "big": (22, 1), "chip": (8, 1)}

class PFont:
    def __init__(self, name):
        pt, b = SPEC[name]
        self.f = ImageFont.truetype(BOLD if b else FONT, round(pt * 1.18))   # DejaVu est ~15 % plus large que Segoe UI : rendu pessimiste
    def measure(self, t): return int(self.f.getlength(str(t)))

class PCanvas(T.Canvas):
    def __init__(self, fonts): super().__init__(); self.fonts = fonts
    def tag_lower(self, i, *_):
        self.items.insert(0, self.items.pop(i - 1))      # l'élément n° i passe à l'arrière-plan, comme dans tkinter

    def render(self, h, W=400):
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
                d.text((x0, y), txt, fill=k.get("fill"), font=fnt, anchor="lm" if anc in ("w", "center", "e") else "la")
        return img

def shot(name, setup):
    hub, cv, view = T.make()
    fonts = {k: PFont(k) for k in SPEC}
    cv2 = PCanvas(fonts); view.cv = cv2; view.f = fonts; view.d.cv = cv2; view.d.f = fonts
    setup(hub)
    h = view.draw()
    os.makedirs("render", exist_ok=True)
    cv2.render(h).save(f"render/{name}.png"); print(name, h)

def egg_run(hub):
    T.sim_run(hub, "hatch", label="Éclore seulement", value=6, total=10, phase="collect", p_value=3, p_total=5, party_read=3, party_counted=3, footer="Lot 2")
    hub._marks = [(0, 0), (6, 40)]
    hub._grp = "egg"
def egg_page(hub):
    egg_run(hub); hub._page = "hatch"; hub._sub["hatch"] = "hatch"; settings_mod(hub)
def settings_mod(hub):
    T.settings.set_value("EGG_RIDE_HITS", 3); T.settings.set_value("MAN_CONF", 0.55)
def hunt_run(hub):
    T.sim_run(hub, "shinyhunt", label="Tentatives", value=1284, total=5000); hub._grp = "hunt"; hub._t0 = __import__("time").time() - 900
def hunt_page(hub):
    hunt_run(hub); hub._page = "shinyhunt"; hub._sub["shinyhunt"] = "shunt"
def iv_res(hub):
    T.sim_run(hub, "express", label="Breed express", value=4, total=10); hub._grp = "egg"; hub._page = "res"
    hub._s["ivs"] = [{"g": "M", "s": [31, 31, 20, 31, 5, 31], "n": 4, "sh": False}, {"g": "F", "s": [31] * 6, "n": 6, "sh": True}, {"g": "F", "s": [12, 3, 20, 31, 5, 1], "n": 1, "sh": False}]
    hub._s["iv_head"] = ("CIBLE TROUVÉE : emplacement 2", "gold")
def idle(hub): pass
def egg_list(hub): hub._grp = "egg"
def sys_tab(hub): hub._grp = "sys"
def tools_read(hub):
    hub._grp = "tools"; hub._sub["tools"] = "read"
    hub._log = ["Analyse dans 3 secondes : affiche la boîte « Oh ? » (oeuf qui éclot).", "hatch_oh.png : confiance 0.93 (seuil 0.80) -> vu",
                "hatch_text.png : confiance 0.83 (seuil 0.85) -> pas vu", "« Oh ? » DÉTECTÉ : le bot réagira à l'éclosion."]
def tools_mods(hub): hub._grp = "tools"; hub._sub["tools"] = "mods"
def tools_center(hub): hub._grp = "tools"; hub._sub["tools"] = "center"
def opts(hub): hub._grp = "sys"
def sixiv_tabs(hub): hub._grp = "egg"; hub._page = "express"; hub._sub["express"] = "iv"
def speed2(hub):
    egg_run(hub); T.settings.set_speed(2)
for n, f in (("9_vitesse_x2", speed2), ("1_idle", idle), ("2_elevage_en_cours", egg_run), ("3_page_reglages_detection", egg_page), ("4_chasse_en_cours", hunt_run),
             ("5_chasse_page_arret", hunt_page), ("6_iv_resultats", iv_res), ("7_options", opts), ("8_sixiv_reglages", sixiv_tabs),
             ("10_elevage_liste", egg_list), ("11_systeme_direct", sys_tab), ("12_tools_lecture", tools_read), ("13_tools_outils", tools_mods), ("14_tools_centre", tools_center)):
    shot(n, f)

T.settings.set_speed(4)
