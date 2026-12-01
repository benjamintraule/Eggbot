"""« Sur quel écran je suis ? » : UNE fonction qui reconnaît l'écran du jeu à partir d'une capture, pour que les modes puissent se débloquer
seuls au lieu de s'arrêter dès que quelque chose d'imprévu arrive.

Écrans reconnus (dans cet ordre) :
  "black"   écran (presque) noir : transition, chargement, entrée / sortie de combat -> on attend
  "battle"  menu de combat affiché (gros bouton rouge ATTAQUE)                         -> grasshunt.battle_menu
  "dialog"  boîte de dialogue en bas de l'écran (sur la carte ou en combat)             -> même test que vision.dialog_box_open
  "map"     carte : l'équipe est affichée en haut à gauche (barres de PV)              -> grasshunt.overworld
  "unknown" rien de tout ça (sac, menu, écran inattendu...)

Tout passe par les mêmes outils que le reste du bot (image ramenée au repère de référence, zones rattachées à un bord : layout.py),
donc ça marche à toutes les résolutions et tous les formats de fenêtre que le bot accepte déjà.
Ne dépend ni de Windows ni de tkinter : testable partout (tests/test_screens.py).
"""
import cv2
import numpy as np

from . import grasshunt as gh, layout, vision

BLACK_MEAN = 14.0           # luminosité moyenne (0-255) en dessous de laquelle l'écran est considéré noir
DIALOG_TOL = 10            # écart de couleur toléré autour de la couleur du fond de la boîte de dialogue
DIALOG_UNIFORM = 0.80      # part minimale de la zone qui a exactement cette couleur (le texte occupe le reste)
SCREENS = ("black", "battle", "dialog", "map", "unknown")


def gray_of(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2GRAY)


def is_black(gray: np.ndarray) -> bool:
    return float(gray[::4, ::4].mean()) < BLACK_MEAN


def dialog_open(rgb: np.ndarray, gray: np.ndarray = None) -> bool:
    """Boîte de dialogue en bas : grand rectangle sombre ET UNI (couleur ~ (21, 22, 28) partout, hors texte).
    Le « uni » compte : la page IV ou un menu laissent voir la carte assombrie derrière, sombre elle aussi mais texturée (vu sur captures réelles)."""
    gray = gray_of(rgb) if gray is None else gray
    area = vision._dlg_dark_area(gray)
    if area.size == 0 or float(np.mean(area < 60)) < 0.80:
        return False
    h = rgb.shape[0]
    x0, _y0, x1, _y1 = layout.box(rgb.shape, (0.15, 0.0, 0.85, 1.0), "center")
    px = rgb[int(h * 0.84):int(h * 0.94):2, x0:x1:2].reshape(-1, 3).astype(np.int16)
    med = np.median(px, axis=0)
    same = float(np.mean(np.abs(px - med).max(axis=1) <= DIALOG_TOL))
    return med.mean() < 45 and same >= DIALOG_UNIFORM


def what(rgb: np.ndarray, c=None) -> str:
    """Nom de l'écran affiché sur cette capture (voir SCREENS)."""
    gray = gray_of(rgb)
    if is_black(gray):
        return "black"
    if gh.battle_menu(rgb, c):
        return "battle"
    if dialog_open(rgb, gray):
        return "dialog"
    if gh.overworld(rgb):
        return "map"
    return "unknown"
