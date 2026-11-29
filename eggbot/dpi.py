"""Mise à l'échelle de Windows (125 %, 150 %, 200 %...).

Sans précaution, Windows « ment » à un programme qui ne se déclare pas compatible : il lui donne des coordonnées réduites (écran 1920x1080 à 150 %
= 1280x720 « logique ») et étire ensuite son affichage. Les captures du jeu et la position du HUD ne tombent alors plus au même endroit. On se
déclare donc « DPI-aware » TOUT DE SUITE (avant la création de la moindre fenêtre) : toutes les coordonnées sont alors de vrais pixels.
"""
import sys

_done = False


def enable_dpi_awareness() -> bool:
    """À appeler une seule fois, le plus tôt possible. Retourne True si une des méthodes a réussi (toujours False hors Windows)."""
    global _done
    if _done or sys.platform != "win32":
        return _done
    import ctypes
    ok = False
    try:                                                                   # Windows 10 1703+ : par écran, v2 (le mieux)
        ok = bool(ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)))
    except Exception:
        pass
    if not ok:
        try:                                                               # Windows 8.1+
            ok = ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0
        except Exception:
            pass
    if not ok:
        try:                                                               # Windows Vista+
            ok = bool(ctypes.windll.user32.SetProcessDPIAware())
        except Exception:
            pass
    _done = True      # même en cas d'échec ou si c'est déjà réglé (manifeste de l'exe) : inutile de réessayer
    return ok


def dpi_scale(hwnd: int = 0) -> float:
    """Facteur d'échelle de Windows pour cette fenêtre (ou le système) : 1.0 = 100 %, 1.5 = 150 %. 1.0 si inconnu."""
    if sys.platform != "win32":
        return 1.0
    import ctypes
    user32 = ctypes.windll.user32
    try:
        if hwnd:
            dpi = user32.GetDpiForWindow(ctypes.c_void_p(hwnd))
        else:
            dpi = user32.GetDpiForSystem()
        if dpi and dpi >= 48:
            return dpi / 96.0
    except Exception:
        pass
    try:
        hdc = user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)                   # LOGPIXELSX
        user32.ReleaseDC(0, hdc)
        if dpi and dpi >= 48:
            return dpi / 96.0
    except Exception:
        pass
    return 1.0
