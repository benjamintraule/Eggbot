"""Placement / taille du HUD, et branchement de la capture sur la mise à l'échelle.   python tests/test_hud_and_winio.py"""
import os
import sys
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from eggbot.ui import placement as P  # noqa: E402
from eggbot.ui.draw import ScaledCanvas  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "ECHEC"), name, detail)
    if not ok:
        FAILS.append(name)


# ---------- placement ----------
SCREEN_1080 = [(0, 0, 1920, 1040)]                       # 1920x1080 moins la barre des tâches
OLD_OFFSET = (1957, 426)                                 # position enregistrée sur l'écran 2560x1440 de l'auteur
win_1080 = (0, 0, 1920, 1040)
check("ancien décalage hors fenêtre -> abandonné", P.legacy_offset_to_rel(OLD_OFFSET, win_1080, 400, 600) is None)
win_1440 = (100, 50, 2472, 1400)
rel = P.legacy_offset_to_rel(OLD_OFFSET, win_1440, 400, 600)
check("ancien décalage valable sur le même écran -> converti", rel is not None and abs(P.pos_from_rel(rel, win_1440)[0] - 2057) <= 1)
x, y = P.default_position((0, 31, 1920, 1040), 400, 600, "top-right", 14, 14)
check("position par défaut : haut-droite DANS la zone de jeu", (x, y) == (1506, 45), f"{(x, y)}")
x, y = P.ensure_visible(5000, 3000, 400, 600, SCREEN_1080)
check("hors écran -> ramené dans l'écran", x + 400 <= 1920 and y + 600 <= 1040 and x >= 0 and y >= 0, f"{(x, y)}")
two = [(0, 0, 1920, 1040), (1920, 0, 3840, 1040)]
x, y = P.ensure_visible(1800, 100, 400, 600, two)
check("deux écrans : choisit l'écran qui contient le plus", x >= 1920 or x + 400 <= 1920, f"x={x}")
x, y = P.ensure_visible(-900, 100, 400, 600, SCREEN_1080)
check("écran débranché (x négatif) -> ramené", x == 4, f"x={x}")
check("position relative aberrante refusée", P.clean_rel([9, 9]) is None and P.clean_rel("x") is None and P.clean_rel([0.8, 0.05]) == (0.8, 0.05))
a1, a2 = (0, 31, 1920, 1040), (0, 31, 1280, 720)
r = P.rel_from_pos(1506, 45, a1)
check("la position relative suit une fenêtre plus petite", P.pos_from_rel(r, a2)[0] < 1280 - 50, f"{P.pos_from_rel(r, a2)}")
check("taille auto : Windows 150 % -> 1.5 ; bornée", P.auto_scale(1.5) == 1.5 and P.auto_scale(9) == 3.0 and P.auto_scale(0.2) == 0.75)

# ---------- canvas à l'échelle ----------
class FakeCanvas:
    def __init__(self):
        self.calls = []

    def create_rectangle(self, *a, **kw):
        self.calls.append(("rect", a, kw))

    def create_polygon(self, *a, **kw):
        self.calls.append(("poly", a, kw))

    def create_text(self, *a, **kw):
        self.calls.append(("text", a, kw))

    def delete(self, *a):
        self.calls.append(("delete", a, {}))


fc = FakeCanvas()
base_font, big_font = object(), object()
cv = ScaledCanvas(fc, 1.5, {id(base_font): "FONT_1.5"})
cv.create_rectangle(10, 20, 110, 60, fill="#fff", width=2)
cv.create_polygon([0, 0, 10, 10, 20, 0], smooth=True)
cv.create_text(40, 8, text="abc", font=base_font, anchor="w")
cv.delete("all")
check("rectangle : coordonnées et trait x1.5", fc.calls[0][1] == (15.0, 30.0, 165.0, 90.0) and fc.calls[0][2]["width"] == 3.0, f"{fc.calls[0]}")
check("polygone (liste de points) mis à l'échelle", fc.calls[1][1][0] == [0.0, 0.0, 15.0, 15.0, 30.0, 0.0])
check("police remplacée, texte et ancre intacts", fc.calls[2][2] == {"text": "abc", "font": "FONT_1.5", "anchor": "w"} and fc.calls[2][1] == (60.0, 12.0))
check("delete passe tel quel", fc.calls[3] == ("delete", ("all",), {}))
cv.set_scale(1.0)
cv.create_rectangle(1, 2, 3, 4)
check("échelle 1 = canvas ordinaire", fc.calls[-1][1] == (1.0, 2.0, 3.0, 4.0))

# ---------- winio : capture normalisée + clic ----------
import eggbot.winio as W  # noqa: E402
from eggbot import framing as F  # noqa: E402

REF = Image.open(os.path.join(_mocks.ROOT, "tests", "data", "reference_frame.png")).convert("RGB")
raw_1080 = Image.fromarray(np.asarray(REF.resize((1936, 1119)))[0:1119, 0:1936])              # fenêtre 1936x1119 : bordures 8, barre 31, bas 8
fake_win = mock.MagicMock(_hWnd=1234, left=100, top=50, width=1936, height=1119, isMinimized=False)
with mock.patch.object(W, "game_window", return_value=fake_win), \
        mock.patch.object(W, "_grab_raw", return_value=(raw_1080, (100, 50, 2036, 1169), 1234)), \
        mock.patch.object(W.win32gui, "GetClientRect", return_value=(0, 0, 1920, 1080)), \
        mock.patch.object(W.win32gui, "ClientToScreen", return_value=(108, 81)), \
        mock.patch.object(W.win32gui, "GetWindowRect", return_value=(100, 50, 2036, 1169)):
    img = W.grab_window()
    check("grab_window : hauteur de référence", img.height == 1350, f"{img.size}")
    check("grab_window avec zone : taille demandée", W.grab_window((900, 300, 400, 300)).size == (400, 300))
    check("frame_size = taille de l'image rendue", W.frame_size() == img.size)
    hwnd, sx, sy = W.frac_to_screen(0.5, 0.5)
    g = W.current_geometry()
    exp_x = 108 + (g.out_size[0] / 2 - 8) / g.scale
    check("clic : position écran cohérente avec la fenêtre réelle", hwnd == 1234 and abs(sx - exp_x) < 2 and 108 < sx < 2028 and 81 < sy < 1161, f"({sx},{sy})")

# ---------- config / exe ----------
import eggbot.config as C  # noqa: E402
check("dossier de données isolé pour les tests", C.DATA_DIR == os.environ["EGGBOT_DATA_DIR"])
check("fichiers par défaut copiés au premier lancement", os.path.exists(os.path.join(C.DATA_DIR, "targets.json")))
check("gabarits trouvés", os.path.exists(os.path.join(C.TEMPLATES_DIR, "pokecenter.png")))
check("source de config disponible (vitesse du jeu dans le HUD)", os.path.exists(C.SOURCE_FILE))
from eggbot import settings  # noqa: E402
check("réglages dérivés de la vitesse recalculables", len(settings._derived()) > 0)

print("\n" + ("TOUT EST OK" if not FAILS else f"{len(FAILS)} ÉCHEC(S) : {FAILS}"))
sys.exit(1 if FAILS else 0)
