"""
Bot d'éclosion d'oeufs - Platinum Together (solo)

Version « exe » (rien à installer) : lance EggBot.exe. Pour fabriquer l'exe : voir LISEZMOI.txt (build_exe.bat).
Version « sources » (Windows) :
    pip install -r requirements.txt

Dossier : egg_bot.py + eggbot/ (modules) + templates/ (tes images) à placer ensemble.
Le bot s'adapte tout seul à la taille de la fenêtre / de l'écran (voir eggbot/framing.py) ; vérification : python egg_bot.py --scale-check

Utilisation :
    python egg_bot.py              -> HUD au-dessus du jeu, 4 onglets : ÉLEVAGE (Éclore seulement, Bonheur, Breed 6IV, Breed express, Breed shiny express),
                                      CHASSE (shiny légendaire, herbes miel), TEST/OUTILS (Check IV, test route du Centre, tous les tests, calibrations), SYSTÈME.
                                      Tous les tests ci-dessous se lancent AUSSI d'un clic dans l'onglet TEST/OUTILS : plus besoin d'ouvrir une console.
                                      (MENU_ENABLED = False dans eggbot/config.py : lance directement Breed total.)
    python egg_bot.py --scale-check -> vérifie que le jeu est vu à la bonne échelle (devant le Centre Pokémon) et la corrige tout seul si besoin
    python egg_bot.py --scale-reset -> efface la correction d'échelle mémorisée (autoscale.json) ; elle sera re-mesurée automatiquement
    python egg_bot.py --selftest   -> vérifie la capture d'écran et la réception des touches en arrière-plan
    python egg_bot.py --shunt-now        -> teste la détection de l'étoile shiny + du menu sur un écran de COMBAT (mode Chasse shiny légendaire)
    python egg_bot.py --oh-now           -> teste la détection de la boîte « Oh ? » d'une éclosion
    python egg_bot.py --iv-now           -> teste la lecture des IV sur la page Stats actuellement affichée
    python egg_bot.py --honey-test       -> joue I, E, E une fois et dit si le combat apparaît (mode Chasse herbes miel ; ne fuit pas)
    python egg_bot.py --hud-shiny-now    -> teste la détection des étoiles shiny dans l'équipe (HUD en haut à gauche, utilisée par Breed shiny express)
    python egg_bot.py --speed-now        -> lit la vitesse du jeu (badge bleu « >> 4x » sous l'équipe ; aucun badge = x1) et enregistre ./debug/vitesse_*.png (zone de recherche + zoom)
    python egg_bot.py --shiny-now        -> teste la détection du shiny (étoile) sur la page Résumé actuellement affichée
    (en fin de lot, le contrôle des IV est automatique : touches o, droite, E, E, droite, puis Bas entre chaque Pokémon, puis Retour x4)
    python egg_bot.py --calibrate-center door|start | --center-go door|start|pc|exit | --center-where   (navigation visuelle vers le Centre)
    python egg_bot.py --where | --capture-man normal|aside | --calibrate ride|ride_aside|egg <direction> | --record | --record-return

Arrêt d'urgence : F12 (ou souris dans un coin de l'écran).  Pause / Reprise : bouton du menu ou F7.  Relance : F10.
Réglages : eggbot/config.py, ou un fichier config.json à côté de ce script (ex. {"GAME_SPEED": 3}).
Journaux : ./logs/   Captures d'erreur : ./debug/

Templates à capturer dans ./templates :
    hatch_text.png    : le texte de la boîte "Oh !", recadré serré.
    iv_parfait.png, iv_page.png : fournies (contrôle des IV).
    iv_shiny.png      : forme de l'étoile shiny (déjà fournie ; utilisée aussi par le mode Reset légendaire).
"""
import os
import sys
import time
import importlib
import traceback

from eggbot.dpi import enable_dpi_awareness
enable_dpi_awareness()                       # TOUT premier : vrais pixels pour les captures et le HUD, quel que soit l'écran (voir eggbot/dpi.py)

if sys.stdout is None:                       # lancé avec pythonw (pas de console) : on évite tout plantage sur print()
    sys.stdout = sys.stderr = open(os.devnull, "w")

for _stream in (sys.stdout, sys.stderr):       # la console Windows (cp1252) ne sait pas écrire ★ ♂ ... : remplacés par « ? » au lieu de planter
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

from eggbot.config import *      # noqa: F401,F403
from eggbot.logger import bump, end_session, log, notify, start_session, summary
from eggbot.routes import record_route
from eggbot.ui import ModeMenu, print, ui_set      # noqa: A004
from eggbot.vision import (calibrate, capture_health, capture_man, check_window_size, egg_waiting,
                           load_targets, locate_man, save_debug)
from eggbot.winio import (begin_run, console_hwnd, end_run, register_pause_hotkey, release_all_keys,
                          set_console_visible)
from eggbot import modes

UTILITY_FLAGS = ("--where", "--capture-man", "--record-return", "--record", "--calibrate", "--selftest",
                 "--iv-now", "--gender-now", "--shiny-now", "--hud-shiny-now", "--speed-now", "--oh-now", "--honey-test", "--shunt-now", "--record-center", "--record-center-back",
                 "--calibrate-center", "--center-go", "--center-where", "--scale-check", "--scale-reset")


def _mod(name: str):
    """Charge un module du bot SEULEMENT quand il sert (démarrage plus rapide, moins de mémoire : une chasse ne charge pas le code des oeufs)."""
    return importlib.import_module("eggbot." + name)


# mode -> fonction qui le lance (chargement paresseux). count = nombre choisi dans le HUD ; first_run = 1er lancement du Breed total
RUNNERS = {
    "hatch": lambda count, first_run: _mod("session").hatch_only(count),
    "iv": lambda count, first_run: _mod("session").check_iv_only(),
    "happy": lambda count, first_run: _mod("session").happiness_mode(count),
    "express": lambda count, first_run: _mod("session").express_mode(),
    "shinyexp": lambda count, first_run: _mod("session").express_mode(shiny_only=True),
    "shinyhunt": lambda count, first_run: _mod("shinyhunt").run(),
    "honey": lambda count, first_run: _mod("honeyhunt").run(),
    "buyhoney": lambda count, first_run: _mod("buyhoney").run(),
    "full": lambda count, first_run: _mod("session").main(first_run=first_run),     # plus dans le HUD : sert seulement si le HUD est désactivé (MENU_ENABLED = False)
}


# ---------------------------------------------------------------- tests et outils (onglet TEST/OUTILS du HUD, et mêmes commandes en console)
def _where() -> None:
    print("Mesure dans 5 secondes : mets-toi au point de départ, jeu visible, ne bouge plus...")
    time.sleep(5)
    import numpy as np
    from eggbot import testreport
    from eggbot.winio import screenshot_game
    _pos, _score = locate_man(with_score=True)
    print(f"Monsieur : x={_pos[0]:.0f}, y={_pos[1]:.0f}, score {_score:.2f} (seuil {MAN_CONF:.2f})")
    for _name, _t in load_targets().items():
        print(f"  écart avec '{_name}' ({_t['x']:.0f}, {_t['y']:.0f}) : dx={_pos[0] - _t['x']:+.0f}, dy={_pos[1] - _t['y']:+.0f}")
    print(f"egg_waiting() = {egg_waiting()}")
    seen = _score >= MAN_CONF
    _frame = np.array(screenshot_game().convert("RGB"))
    _half = 40
    testreport.annotate(_frame, "monsieur", [], [(f"monsieur {_score:.2f}/{MAN_CONF:.2f}", (int(_pos[0]) - _half, int(_pos[1]) - _half, 2 * _half, 2 * _half),
                                                  testreport.GREEN if seen else testreport.ORANGE)] +
                        [(f"cible {n}", (int(t["x"]) - _half, int(t["y"]) - _half, 2 * _half, 2 * _half), testreport.CYAN) for n, t in load_targets().items()],
                        testreport.OK if seen else testreport.FAIL, f"Monsieur {'vu' if seen else 'NON vu'} (score {_score:.2f}, seuil {MAN_CONF:.2f})")
    testreport.verdict(testreport.OK if seen else testreport.FAIL,
                       f"Monsieur vu en x={_pos[0]:.0f}, y={_pos[1]:.0f} (score {_score:.2f}, seuil {MAN_CONF:.2f})" if seen else
                       f"Monsieur NON vu (meilleur score {_score:.2f} < {MAN_CONF:.2f}) : place-toi près de lui, jeu visible, sans menu")


def _record(path_name: str, from_home: bool, lines):
    def run() -> None:
        record_with_text(globals()[path_name], from_home, lines)
        print("Trajet enregistré.")
    return run


# id (voir modes.TOOLS) -> fonction à lancer. Chacune écrit ses résultats avec print() : le HUD les affiche dans le cadre RÉSULTAT.
TOOL_FUNCS = {
    "t_selftest": lambda: _mod("selftest").run(),
    "t_scale": lambda: _mod("scalecheck").run(),
    "t_iv": lambda: _mod("ivcheck").check_now(),
    "t_gender": lambda: _mod("ivcheck").gender_now(),
    "t_shiny": lambda: _mod("shiny").check_now(),
    "t_hudshiny": lambda: _mod("hudshiny").check_now(),
    "t_speed": lambda: _mod("speedread").check_now(),
    "t_star": lambda: _mod("shinyhunt").check_now(),
    "t_oh": lambda: __import__("eggbot.vision", fromlist=["hatch_now"]).hatch_now(),
    "t_honey": lambda: _mod("honeyhunt").test_sequence(),
    "t_where": _where,
    "t_rec": lambda: record_route(),
    "t_rec_return": lambda: record_route(RETURN_ROUTE_FILE, from_home=False),
}


def _tool_runner(tool_id: str):
    """Fait tourner un test comme un mode : l'état du HUD passe à « en cours » puis « terminé »."""
    title = modes.TOOLS[tool_id][0]

    def run(count: int, first_run: bool) -> None:
        ui_set(state="run", title=title, label="", value=0, total=None, action="")
        TOOL_FUNCS[tool_id]()
        ui_set(state="done", title=title + " : terminé", action="")
    return run


RUNNERS.update({tid: _tool_runner(tid) for tid in TOOL_FUNCS})


def check_environment() -> None:
    """Contrôles avant de lancer un mode : capture exploitable, fenêtre à la bonne taille."""
    if STARTUP_SELFTEST and BACKGROUND_MODE:
        ok, msg = capture_health()
        if not ok:
            raise SystemExit("Capture inutilisable : " + msg)
        log(msg)
    check_window_size()


def record_with_text(path: str, from_home: bool, lines) -> None:
    """record_route avec des consignes adaptées : les textes d'origine parlent du monsieur, ce qui prête à confusion.
    Le trajet est écrit dans `path` uniquement (jamais dans route_fetch_egg.json)."""
    from eggbot import routes
    original = routes.print

    def filtered(*args, **kwargs):               # on masque les 4 consignes « monsieur » d'origine
        text = " ".join(str(a) for a in args)
        if text[:3] in ("1. ", "2. ", "3. ", "4. "):
            return
        original(*args, **kwargs)

    print(f"Ce trajet sera enregistré dans : {os.path.basename(path)}  (ton trajet du monsieur n'est pas touché)")
    for line in lines:
        print(line)
    routes.print = filtered
    try:
        record_route(path, from_home=from_home)
    finally:
        routes.print = original


def run_utility() -> None:
    if "--selftest" in sys.argv:
        _mod("selftest").run()
    elif "--scale-check" in sys.argv:
        _mod("scalecheck").run()
    elif "--scale-reset" in sys.argv:
        _mod("autoscale").reset()
        print("Correction automatique de l'échelle remise à zéro (elle sera re-mesurée toute seule).")
    elif "--iv-now" in sys.argv:
        _mod("ivcheck").check_now()
    elif "--gender-now" in sys.argv:
        _mod("ivcheck").gender_now()
    elif "--shiny-now" in sys.argv:
        _mod("shiny").check_now()
    elif "--hud-shiny-now" in sys.argv:
        _mod("hudshiny").check_now()
    elif "--speed-now" in sys.argv:
        _mod("speedread").check_now()
    elif "--oh-now" in sys.argv:
        __import__("eggbot.vision", fromlist=["hatch_now"]).hatch_now()
    elif "--honey-test" in sys.argv:
        _mod("honeyhunt").test_sequence()
    elif "--shunt-now" in sys.argv:
        _mod("shinyhunt").check_now()
    elif "--where" in sys.argv:
        _where()
    elif "--capture-man" in sys.argv:
        args = sys.argv[sys.argv.index("--capture-man") + 1:]
        capture_man(args[0] if args else "")
    elif "--record-return" in sys.argv:
        record_route(RETURN_ROUTE_FILE, from_home=False)
    elif "--record" in sys.argv:
        record_route()
    elif "--calibrate" in sys.argv:
        args = sys.argv[sys.argv.index("--calibrate") + 1:]
        if not args:
            raise SystemExit("Utilisation : --calibrate egg left   ou   --calibrate ride")
        calibrate(args[0], args[1] if len(args) > 1 else None)


def run_mode(mode: str, count: int, first_run: bool) -> None:
    runner = RUNNERS.get(mode)
    if runner is None:
        raise SystemExit(f"Mode inconnu : {mode!r} (egg_bot.py et eggbot/modes.py ne sont pas à la même version ?). Je ne lance rien.")
    start_session(modes.log_name(mode))
    check_environment()
    begin_run()                      # remet Stop et Pause à zéro, autorise le bouton Pause
    try:
        if SPEED_AUTO_READ and not modes.is_tool(mode):          # les tests/outils ne touchent jamais au réglage de vitesse
            ui_set(action="Lecture de la vitesse du jeu...")
            _mod("speedread").sync(lambda m: ui_set(action=m))   # le sélecteur x1..x4 se règle sur le badge du jeu (inchangé si illisible)
        if SPEED_WATCH and not modes.is_tool(mode):              # puis il suit les changements de vitesse faits dans le jeu pendant le mode
            _mod("speedread").start_watch()
        runner(count, first_run)
    finally:
        if SPEED_WATCH:
            try:
                _mod("speedread").stop_watch()
            except Exception:
                pass
        end_run()                    # fin normale, arrêt ou erreur : plus aucune pause ne traîne


def hide_console_later() -> None:
    """Cache la console quelques secondes après le lancement (le menu reste le seul point de contrôle)."""
    if not console_hwnd():
        return                                   # pythonw : déjà pas de console
    if os.environ.get("WT_SESSION"):
        print("Windows Terminal détecté : la console ne peut pas être masquée. Utilise lancer_bot.bat (pythonw) à la place.")
        return
    print("La console va se masquer dans 3 s. Pour la rouvrir : menu > « Afficher la console ».")
    time.sleep(3)
    if set_console_visible(False):
        RUNTIME["console"] = False


def main() -> None:
    utility = any(f in sys.argv for f in UTILITY_FLAGS)
    if not utility:
        register_pause_hotkey()      # touche PAUSE_KEY (F7 par défaut) : pause / reprise
        try:
            from eggbot import __version__
            log(f"EggBot {__version__}")
            _mod("updater").check_async()      # nouvelle version sur GitHub ? (en arrière-plan, silencieux si rien / pas d'internet)
        except Exception as _e:
            log(f"Mise à jour : vérification impossible ({_e!r})")
    first_run = True
    menu = None
    if MENU_ENABLED and not utility:
        try:
            menu = ModeMenu(HATCH_ONLY_COUNT)
        except Exception as _e:
            print(f"(Menu indisponible : {_e} -> je lance Breed total)")
        if menu is not None and HIDE_CONSOLE:
            hide_console_later()
    while True:
        reason = "terminé"
        try:
            if utility:
                run_utility()
            elif menu is not None:
                print("Choisis un mode dans le menu (onglet ÉLEVAGE, CHASSE ou TEST/OUTILS).")
                mode, count = menu.choose()
                run_mode(mode, count, True)
            else:
                run_mode("full", 0, first_run)
        except SystemExit as e:
            reason = f"arrêt : {e}"
            print("\nArrêt :", e)
            ui_set(state="stop", title="Arrêté")
            if "Arrêt demandé" in str(e):
                notify("stop")
        except KeyboardInterrupt:
            print("\nInterrompu.")
            ui_set(state="stop", title="Interrompu")
            end_session("interrompu (Ctrl+C)")
            release_all_keys()
            break
        except Exception as e:
            reason = f"erreur : {e!r}"
            bump("errors")
            print("\nERREUR :")
            ui_set(state="stop", title="Erreur (voir la console)")
            tb = traceback.format_exc()
            traceback.print_exc()
            log(tb)
            if set_console_visible(True):        # on rouvre la console pour que l'erreur soit visible
                RUNTIME["console"] = True
            notify("error")
            if SAVE_DEBUG_ON_ERROR:
                try:
                    save_debug("erreur")
                except Exception:
                    pass
        finally:
            release_all_keys()           # jamais de touche restée enfoncée après un arrêt ou une erreur

        print("Bilan : " + summary())
        end_session(reason)

        if utility:
            if sys.stdin is not None:
                input("\nAppuie sur Entrée pour fermer...")
            break
        if menu is not None:
            continue
        try:
            from eggbot.session import wait_for_key
            wait_for_key(RESTART_KEY, f"\nBot arrêté. {RESTART_KEY.upper()} pour relancer (ou ferme la fenêtre).")
        except KeyboardInterrupt:
            break
        first_run = False


def _fatal(text: str) -> None:
    """Erreur au démarrage : écrite dans les journaux et, sans console (exe fenêtré), affichée dans une boîte de dialogue Windows."""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "crash.txt"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + text + "\n\n")
    except OSError:
        pass
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text[-1500:] + f"\n\n(détails : {LOG_DIR})", "Pokémon Egg Bot - erreur", 0x10)
    except Exception:
        print(text)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        _fatal(traceback.format_exc())
