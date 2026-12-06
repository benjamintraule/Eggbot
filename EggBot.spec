# -*- mode: python ; coding: utf-8 -*-
# Specification PyInstaller. Utilisation : build_exe.bat   (ou : python -m PyInstaller --noconfirm --clean EggBot.spec)
#
# Resultat par defaut (dossier dist\EggBot\) :
#     EggBot.exe          -> le bot avec son HUD (double-clic, aucune console)
#     EggBot_Console.exe  -> meme programme avec une console : pour les commandes de calibrage (--calibrate, --record, --scale-check...)
# Variante « un seul fichier » : definir EGGBOT_ONEFILE=1 avant de lancer (EggBot.exe seul, demarrage un peu plus lent).
import os

ONEFILE = bool(os.environ.get("EGGBOT_ONEFILE"))

# les modules du bot sont charges dynamiquement (importlib.import_module("eggbot." + nom)) : PyInstaller ne les voit pas tout seul
def _modules(folder, prefix):
    """Liste les modules du paquet en parcourant les fichiers (sans les importer : l'import demanderait Windows, tkinter...)."""
    out = []
    for root, _dirs, files in os.walk(folder):
        if "__pycache__" in root:
            continue
        rel = os.path.relpath(root, folder).replace(os.sep, ".")
        base = prefix if rel == "." else prefix + "." + rel
        for f in files:
            if f.endswith(".py"):
                out.append(base if f == "__init__.py" else base + "." + f[:-3])
    return out


hidden = _modules("eggbot", "eggbot") + ["win32gui", "win32api", "win32con", "win32ui", "win32process", "winsound", "tkinter",
                                                                                                  "unittest", "unittest.mock"]   # toujours inclus dans l'exe

# logo de l'application : assets/eggbot.ico (icone de EggBot.exe + bouton de la barre des taches). Absent = icone par defaut de Python.
ICON = "assets/eggbot.ico" if os.path.exists("assets/eggbot.ico") else None

datas = [
    ("templates", "templates"),                 # images de reference (lecture seule)
    ("eggbot/tracker/data", "eggbot/tracker/data"),   # tracker shiny : rencontres, carte, sprites (lecture seule)
    ("defaults", "defaults"),                   # calibrations / trajets / regles livres : copies a cote de l'exe au 1er lancement
    ("eggbot/config.py", "eggbot"),             # le HUD relit ce source pour recalculer les durees quand on change la vitesse du jeu
] + ([("assets/eggbot.ico", "assets")] if ICON else [])

excludes = ["PySide6", "PyQt5", "PyQt6", "matplotlib", "scipy", "pandas", "IPython", "pytest", "yaml", "Crypto", "pydoc"]   # unittest n'est PAS exclu : il doit toujours etre embarque

a = Analysis(["egg_bot.py"], pathex=["."], binaries=[], datas=datas, hiddenimports=hidden, hookspath=[], runtime_hooks=[],
             excludes=excludes, noarchive=False)
pyz = PYZ(a.pure)

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="EggBot", debug=False, strip=False, upx=False, console=False, icon=ICON)
else:
    exe_gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name="EggBot", debug=False, strip=False, upx=False, console=False, icon=ICON)
    exe_cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="EggBot_Console", debug=False, strip=False, upx=False, console=True, icon=ICON)
    coll = COLLECT(exe_gui, exe_cli, a.binaries, a.datas, strip=False, upx=False, name="EggBot")
