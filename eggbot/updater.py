"""Mise à jour automatique : au démarrage, compare la version installée à la dernière « Release » GitHub (UPDATE_REPO) et propose de mettre à jour.

  * exe (PyInstaller) : télécharge EggBot.zip, ferme le bot, un petit script copie les nouveaux fichiers PAR-DESSUS l'installation (sans toucher à
    tes réglages, calibrations, trajets, journaux...) puis relance EggBot.exe ;
  * sources / dossier non inscriptible : ouvre simplement la page de la Release dans le navigateur.
Tout est silencieux en cas de problème (pas d'internet, pas de Release...) : le bot démarre normalement. Désactiver : UPDATE_CHECK = False (config.json)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
import webbrowser
import zipfile

from . import __version__
from .config import DATA_DIR, FROZEN, UPDATE_CHECK, UPDATE_REPO
from .logger import log

ASSET_NAME = "EggBot.zip"
# fichiers propres à chaque PC : jamais écrasés par une mise à jour (ils ne sont de toute façon pas dans EggBot.zip)
USER_FILES = ("config.json", "targets.json", "live_settings.json", "iv_rules.json", "route_fetch_egg.json", "route_return.json",
              "autoscale.json", "legend_settings.json", "calibration_meta.json", "learned.json",
              "tracker.json", "profil_chasseur.json", "hub_pos.json")
USER_DIRS = ("logs", "debug")
TIMEOUT = 8


def parse_version(text) -> tuple:
    """'v6.4' / '6.4.1' / 'EggBot 6.10' -> (6, 4) / (6, 4, 1) / (6, 10). () si aucun chiffre."""
    m = re.search(r"\d+(?:\.\d+)*", str(text or ""))
    return tuple(int(x) for x in m.group(0).split(".")) if m else ()


def is_newer(latest, current) -> bool:
    a, b = parse_version(latest), parse_version(current)
    n = max(len(a), len(b))
    a, b = a + (0,) * (n - len(a)), b + (0,) * (n - len(b))      # 6.4 == 6.4.0
    return bool(a) and a > b


def _get(url: str, timeout: float = TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": "EggBot-updater", "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def _rel_info(data: dict, repo: str) -> dict:
    tag = data.get("tag_name") or ""
    asset = next((a for a in data.get("assets", []) if a.get("name") == ASSET_NAME), None)
    return {"tag": tag, "version": re.sub(r"^[^0-9]*", "", tag) or ".".join(map(str, parse_version(tag))), "notes": (data.get("body") or "").strip(),
            "page": data.get("html_url") or f"https://github.com/{repo}/releases", "url": asset.get("browser_download_url") if asset else None,
            "size": asset.get("size") if asset else None}


def latest_release(repo: str = None):
    """La PLUS HAUTE version publiée (pas forcément celle que GitHub marque « Latest ») : dict {tag, version, notes, page, url
    (EggBot.zip), size} ou None. On lit la liste des Releases et on prend le plus grand numéro, en préférant une Release dont
    EggBot.zip est déjà fabriqué (sinon la mise à jour automatique est impossible : la page s'ouvrirait). Avant, seule la Release
    « Latest » était lue : selon l'ordre de création des Releases, une version (ex. 2.05 après 2.03) pouvait passer inaperçue."""
    repo = repo or UPDATE_REPO
    if not repo:
        return None
    try:
        with _get(f"https://api.github.com/repos/{repo}/releases?per_page=30") as r:
            rows = json.loads(r.read().decode("utf-8"))
        if isinstance(rows, dict):                                  # ancienne réponse (une seule Release) : on la garde
            rows = [rows]
    except Exception as e:                                          # pas de réseau, limite de l'API GitHub, dépôt introuvable...
        log(f"Mise à jour : lecture des versions impossible ({e!r})")
        return None
    rels = [_rel_info(d, repo) for d in rows if isinstance(d, dict) and not d.get("draft") and not d.get("prerelease")
            and parse_version(d.get("tag_name"))]
    if not rels:
        return None
    top = max(rels, key=lambda x: parse_version(x["tag"]))
    ready = [x for x in rels if x["url"]]
    best_ready = max(ready, key=lambda x: parse_version(x["tag"])) if ready else None
    pick = top if top["url"] or not best_ready or not is_newer(best_ready["tag"], __version__) else best_ready
    log(f"Mise à jour : installée {__version__}, la plus récente publiée {top['version']}"
        + ("" if top["url"] else " (EggBot.zip pas encore fabriqué)") + (f" -> proposée {pick['version']}" if pick is not top else ""))
    return pick


def install_dir() -> str:
    return os.path.dirname(os.path.abspath(sys.executable))


def can_self_update() -> bool:
    """Seulement l'exe, et seulement si son dossier est inscriptible (sinon : page de téléchargement)."""
    if not FROZEN or os.name != "nt":
        return False
    return os.path.abspath(install_dir()) == os.path.abspath(DATA_DIR)      # DATA_DIR = dossier de l'exe quand il est inscriptible


def _download(url: str, dest: str) -> None:
    with _get(url, timeout=30) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)


def prepare(rel: dict, work: str = None) -> str:
    """Télécharge et décompresse EggBot.zip dans un dossier temporaire ; retourne le dossier qui contient EggBot.exe. Lève une exception si le zip est invalide."""
    work = work or tempfile.mkdtemp(prefix="eggbot_update_")
    zpath = os.path.join(work, ASSET_NAME)
    _download(rel["url"], zpath)
    return unpack(zpath, os.path.join(work, "new"))


def unpack(zpath: str, dest: str) -> str:
    with zipfile.ZipFile(zpath) as z:
        bad = z.testzip()
        if bad:
            raise RuntimeError(f"zip corrompu ({bad})")
        names = z.namelist()
        if any(n.startswith("/") or ".." in n.replace("\\", "/").split("/") for n in names):
            raise RuntimeError("zip suspect (chemins invalides)")
        z.extractall(dest)
    root = dest
    entries = [e for e in os.listdir(dest)]
    if len(entries) == 1 and os.path.isdir(os.path.join(dest, entries[0])):      # Compress-Archive range tout dans un dossier « EggBot »
        root = os.path.join(dest, entries[0])
    if not os.path.exists(os.path.join(root, "EggBot.exe")):
        raise RuntimeError("EggBot.exe introuvable dans le zip")
    return root


def script_text(src: str, dst: str, exe_name: str = "EggBot.exe", cleanup: str = None) -> str:
    """Script .bat : laisse le bot se fermer, copie par-dessus l'installation (robocopy, sans /MIR : rien n'est supprimé), relance le bot.
    Volontairement SANS tasklist/find/timeout : lancé depuis EggBot.exe (programme sans console), ces commandes restaient bloquées à attendre une
    saisie clavier. robocopy réessaie lui-même (60 x 1 s) les fichiers encore verrouillés tant que le bot n'a pas fini de se fermer."""
    xf = " ".join(f'"{n}"' for n in USER_FILES)
    xd = " ".join(f'"{n}"' for n in USER_DIRS)
    msg = "La mise a jour d''EggBot a echoue : voir update.log dans le dossier du bot."
    return "\r\n".join([
        "@echo off",
        "chcp 65001 >nul",
        f'set "LOG={dst}\\update.log"',
        'echo Mise a jour %DATE% %TIME% > "%LOG%"',
        "ping -n 4 127.0.0.1 >nul",
        # un AUTRE EggBot encore ouvert (2e fenêtre, EggBot_Console.exe...) verrouille les fichiers : on le ferme, sinon la copie échoue
        # et l'ancienne version se relance en reproposant la mise à jour à chaque fois
        'taskkill /F /IM "EggBot.exe" >nul 2>&1',
        'taskkill /F /IM "EggBot_Console.exe" >nul 2>&1',
        *([f'taskkill /F /IM "{exe_name}" >nul 2>&1'] if exe_name not in ("EggBot.exe", "EggBot_Console.exe") else []),
        "ping -n 3 127.0.0.1 >nul",
        f'robocopy "{src}" "{dst}" /E /R:60 /W:1 /NFL /NDL /NJH /NJS /XF {xf} /XD {xd} >> "%LOG%" 2>&1',
        "if errorlevel 8 (",
        '    echo ECHEC de la copie >> "%LOG%"',
        f"    powershell -NoProfile -Command \"[void][System.Reflection.Assembly]::LoadWithPartialName('System.Windows.Forms');[System.Windows.Forms.MessageBox]::Show('{msg}','EggBot')\" >nul 2>&1",
        ") else (",
        '    echo Copie terminee >> "%LOG%"',
        ")",
        f'start "" "{dst}\\{exe_name}"',
        *([f'rmdir /s /q "{cleanup}" >nul 2>&1'] if cleanup else []),
        '(goto) 2>nul & del "%~f0"',
        "",
    ])


def apply(root: str) -> None:
    """Lance le script de copie (en arrière-plan, sans fenêtre) puis ferme le bot : le script copie les fichiers et relance la nouvelle version."""
    dst = install_dir()
    bat = os.path.join(tempfile.gettempdir(), "eggbot_apply_update.bat")
    work = root
    while work and os.path.basename(work) and not os.path.basename(work).startswith("eggbot_update_") and os.path.dirname(work) != work:
        work = os.path.dirname(work)
    cleanup = work if os.path.basename(work).startswith("eggbot_update_") else None       # dossier temporaire à effacer après la copie
    with open(bat, "w", encoding="utf-8", newline="") as f:
        f.write(script_text(root, dst, os.path.basename(sys.executable), cleanup))
    # CREATE_NO_WINDOW : console invisible mais VALIDE (avec DETACHED_PROCESS, cmd ouvrait une fenêtre et ses commandes se bloquaient) ;
    # entrées/sorties explicitement fermées : EggBot.exe n'a pas de console, il n'a rien à transmettre.
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(["cmd", "/c", bat], creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("Mise à jour : script lancé, fermeture du bot")
    os._exit(0)


def _ask(title: str, text: str) -> bool:
    """Boîte Windows Oui / Non (indépendante du HUD : utilisable depuis n'importe quel thread). Hors Windows : non."""
    if os.name != "nt":
        return False
    import ctypes
    MB_YESNO, MB_ICONQUESTION, MB_TOPMOST, IDYES = 0x4, 0x20, 0x40000, 6
    return ctypes.windll.user32.MessageBoxW(0, text, title, MB_YESNO | MB_ICONQUESTION | MB_TOPMOST) == IDYES


def _info(title: str, text: str) -> None:
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x40 | 0x40000)


def check_and_offer(rel: dict = None) -> None:
    rel = rel or latest_release()
    if rel is None or not is_newer(rel["tag"], __version__):
        return
    notes = rel["notes"]
    if len(notes) > 700:
        notes = notes[:700].rstrip() + "..."
    auto = can_self_update() and bool(rel["url"])
    text = (f"Une nouvelle version d'EggBot est disponible : {rel['version']}  (installée : {__version__}).\n\n"
            + (notes + "\n\n" if notes else "")
            + ("Mettre à jour maintenant ? Le bot va se fermer puis se relancer tout seul.\nTes réglages et calibrations sont conservés."
               if auto else "Ouvrir la page de téléchargement ?"))
    if not _ask("EggBot : mise à jour", text):
        return
    if not auto:
        webbrowser.open(rel["page"])
        return
    try:
        root = prepare(rel)
    except Exception as e:
        log(f"Mise à jour : échec du téléchargement ({e!r})")
        _info("EggBot : mise à jour", f"Le téléchargement a échoué ({e}).\nJe t'ouvre la page de téléchargement.")
        webbrowser.open(rel["page"])
        return
    apply(root)


_offered = set()


def check_async() -> None:
    """À appeler au démarrage : vérifie en arrière-plan (le bot démarre sans attendre), puis de nouveau toutes les
    UPDATE_RECHECK_MINUTES minutes tant que le bot reste ouvert (une version publiée pendant qu'il tourne est aussi proposée)."""
    if not UPDATE_CHECK or not UPDATE_REPO:
        return

    def run():
        import time
        try:
            from . import config
            every = float(getattr(config, "UPDATE_RECHECK_MINUTES", 30) or 0)
        except Exception:
            every = 30.0
        while True:
            try:
                rel = latest_release()
                if rel is not None and is_newer(rel["tag"], __version__) and rel["tag"] not in _offered:
                    _offered.add(rel["tag"])                 # une même version n'est proposée qu'une fois par lancement
                    check_and_offer(rel)
            except Exception as e:
                log(f"Mise à jour : erreur inattendue ({e!r})")
            if every <= 0:
                return
            time.sleep(every * 60)
    threading.Thread(target=run, name="eggbot-update", daemon=True).start()
