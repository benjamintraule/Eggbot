"""Capture de la fenêtre du jeu (winio._grab_raw) : jamais deux captures en même temps, ressources Windows toujours rendues, refus passager réessayé.
Rejoue l'arrêt du 30/11 (« win32ui.error: CreateCompatibleDC failed » pendant la Chasse herbes miel, en même temps que la surveillance de la vitesse).
Sans jeu ni Windows.   Lancer :  python tests/test_capture.py"""
import os
import sys
import threading
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
from unittest import mock  # noqa: E402

from eggbot import winio  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  ECHEC ") + msg)
    if not cond:
        FAILS.append(msg)


class FakeWinErr(Exception):
    pass


# 1. deux fils capturent en même temps : le verrou les fait passer l'un après l'autre
inside, worst = [0], [0]


def slow_once():
    inside[0] += 1
    worst[0] = max(worst[0], inside[0])
    time.sleep(0.02)
    inside[0] -= 1
    return "img", (0, 0, 1, 1), 1


with mock.patch.object(winio, "_grab_raw_once", slow_once):
    ths = [threading.Thread(target=lambda: [winio._grab_raw() for _ in range(5)]) for _ in range(3)]
    [t.start() for t in ths]
    [t.join() for t in ths]
check(worst[0] == 1, f"captures depuis 3 fils (chasse + surveillance de la vitesse) : jamais deux à la fois (max simultané : {worst[0]})")

# 2. refus passager de Windows : réessayé, la chasse continue
calls = [0]


def flaky():
    calls[0] += 1
    if calls[0] <= 2:
        raise FakeWinErr("CreateCompatibleDC failed")
    return "img", (0, 0, 1, 1), 1


with mock.patch.object(winio, "_grab_raw_once", flaky), mock.patch.object(winio, "_GRAB_ERRORS", (FakeWinErr,)), mock.patch.object(winio.time, "sleep"):
    res = winio._grab_raw()
check(res[0] == "img" and calls[0] == 3, f"« CreateCompatibleDC failed » 2 fois : capture réussie au 3e essai ({calls[0]} essais)")

# 3. refus permanent : l'erreur remonte (le bot s'arrête proprement, pas de boucle infinie)
with mock.patch.object(winio, "_grab_raw_once", side_effect=FakeWinErr("CreateCompatibleDC failed")) as m, \
        mock.patch.object(winio, "_GRAB_ERRORS", (FakeWinErr,)), mock.patch.object(winio.time, "sleep"):
    try:
        winio._grab_raw()
        raised = False
    except FakeWinErr:
        raised = True
check(raised and m.call_count == winio._GRAB_TRIES, f"refus permanent : arrêt après {winio._GRAB_TRIES} essais")

# 4. une étape Windows échoue au milieu : tout ce qui a été créé est rendu (pas de fuite de ressources graphiques)
gui, ui = mock.MagicMock(), mock.MagicMock()
src = ui.CreateDCFromHandle.return_value
mem = src.CreateCompatibleDC.return_value
ui.CreateBitmap.return_value.CreateCompatibleBitmap.side_effect = FakeWinErr("CreateCompatibleBitmap failed")
gui.GetWindowRect.return_value = (0, 0, 100, 80)
gui.IsIconic.return_value = False
win = mock.MagicMock(_hWnd=42)
with mock.patch.object(winio, "win32gui", gui), mock.patch.object(winio, "win32ui", ui), mock.patch.object(winio, "game_window", lambda: win), \
        mock.patch.object(winio, "BACKGROUND_MODE", True):
    try:
        winio._grab_raw_once()
    except FakeWinErr:
        pass
check(mem.DeleteDC.called and src.DeleteDC.called and gui.ReleaseDC.called, "échec au milieu de la capture : DC mémoire, DC fenêtre et DC Windows tous rendus")

# 5. capture PARTAGÉE : 4 surveillances en même temps => bien moins de vraies captures, et jamais une image prise AVANT la demande
n_real, starts = [0], []


def counted_once():
    t0 = time.perf_counter()
    n_real[0] += 1
    time.sleep(0.03)                    # une capture PrintWindow prend quelques dizaines de ms
    return f"img{n_real[0]}", (0, 0, 1, 1), t0       # le 3e champ porte l'heure de début de la capture


stale = []


def watcher():
    for _ in range(10):
        t_req = time.perf_counter()
        img, _r, t_start = winio._grab_raw()
        if t_start < t_req:
            stale.append((t_req, t_start))


winio.CAPTURE_STATS.update(captures=0, shared=0)
with mock.patch.object(winio, "_grab_raw_once", counted_once):
    ths = [threading.Thread(target=watcher) for _ in range(4)]
    [t.start() for t in ths]
    [t.join() for t in ths]
check(n_real[0] < 40 and winio.CAPTURE_STATS["shared"] > 0,
      f"4 surveillances x 10 images : {n_real[0]} vraies captures au lieu de 40 ({winio.capture_stats_text()})")
check(not stale, f"aucune image prise avant la demande ({len(stale)} image(s) trop vieille(s))")

# 6. SHARED_CAPTURE = False : retour exact à l'ancien comportement (une capture par demande)
n_real[0] = 0
with mock.patch.object(winio, "_grab_raw_once", counted_once), mock.patch.object(winio, "SHARED_CAPTURE", False, create=True):
    ths = [threading.Thread(target=lambda: [winio._grab_raw() for _ in range(3)]) for _ in range(3)]
    [t.start() for t in ths]
    [t.join() for t in ths]
check(n_real[0] == 9, f"partage désactivé : une capture par demande ({n_real[0]}/9)")

# 7. une capture qui échoue ne bloque pas les autres surveillances qui l'attendaient
boom = [True]


def fail_then_ok():
    time.sleep(0.02)
    if boom[0]:
        boom[0] = False
        raise ValueError("capture ratée")
    return "ok", (0, 0, 1, 1), 1


res7 = []
with mock.patch.object(winio, "_grab_raw_once", fail_then_ok):
    def w7():
        try:
            res7.append(winio._grab_raw()[0])
        except ValueError:
            res7.append("err")
    ths = [threading.Thread(target=w7) for _ in range(3)]
    [t.start() for t in ths]
    [t.join(3) for t in ths]
check(sorted(res7) == ["err", "ok", "ok"] and not any(t.is_alive() for t in ths), f"capture ratée : les autres continuent ({res7})")

print("\nRÉSULTAT :", "tout est bon" if not FAILS else f"{len(FAILS)} échec(s) : {FAILS}")
sys.exit(1 if FAILS else 0)
