"""Enregistrement et relecture de trajets clavier."""
import json
import os
import time

import keyboard
import winsound

from .config import *      # noqa: F401,F403
from .ui import print      # noqa: A004
from .winio import check_stop, go_home, key_down, key_up

def record_route(path: str = None, from_home: bool = True) -> None:
    """Enregistre un trajet au clavier."""
    path = path or ROUTE_FILE
    if from_home:
        print("1. Mets-toi n'importe où sur ta ligne, la fenêtre du jeu au premier plan.")
        print("2. Appuie sur F10 : le script te colle contre le mur (HOME_DIRECTION), puis bip.")
        print("3. Après le bip : va voir le monsieur, prends l'oeuf.")
        print("4. Appuie sur F10 pour ARRÊTER.")
    else:
        print("1. Mets-toi devant le monsieur EXACTEMENT comme le bot le fait après avoir pris l'oeuf.")
        print("2. Appuie sur F10 : bip, l'enregistrement démarre.")
        print("3. Rends-toi à ton point de départ des allers-retours.")
        print("4. Appuie sur F10 pour ARRÊTER.")
    while not keyboard.is_pressed("f10"):
        time.sleep(0.05)
    while keyboard.is_pressed("f10"):
        time.sleep(0.05)

    if from_home:
        go_home()

    events, pressed, t0 = [], set(), time.time()

    def on_event(e):
        name = SCAN_TO_NAME.get(e.scan_code)
        if name is None:
            return
        if e.event_type == "down":
            if name in pressed:
                return
            pressed.add(name)
        else:
            pressed.discard(name)
        events.append([round(time.time() - t0, 3), name, e.event_type])

    hook = keyboard.hook(on_event)
    winsound.Beep(1200, 250)
    print("Enregistrement en cours...")
    time.sleep(0.5)
    while not keyboard.is_pressed("f10"):
        time.sleep(0.02)
    keyboard.unhook(hook)
    for name in list(pressed):
        events.append([round(time.time() - t0, 3), name, "up"])
    winsound.Beep(800, 250)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(events, f)
    print(f"Trajet enregistré ({len(events)} actions) : {path}")


def replay_route(path: str = None) -> None:
    """Rejoue le trajet enregistré."""
    with open(path or ROUTE_FILE, encoding="utf-8") as f:
        events = json.load(f)

    touches = sorted({name for _, name, _ in events})
    print(f"Trajet : {len(events)} actions, touches : {touches}")
    if not any(t in ("up", "down", "left", "right") for t in touches):
        print("ATTENTION : aucune flèche dans le trajet enregistré.")
        return

    time.sleep(1.0)
    start = time.time()
    for t, name, kind in events:
        check_stop()
        wait = start + t - time.time()
        if wait > 0:
            time.sleep(wait)
        if kind == "down":
            key_down(name)
        else:
            key_up(name)
    for name in SCAN_TO_NAME.values():
        key_up(name)
    time.sleep(0.5)

