"""Mise à jour automatique (eggbot/updater.py), sans réseau ni Windows.   python tests/test_updater.py"""
import json
import os
import sys
import tempfile
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402

from eggbot import updater  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("OK    " if ok else "ECHEC ") + name + (" " + str(detail) if detail else ""))
    if not ok:
        FAILS.append(name)


# ---- comparaison de versions
check("v6.4 > 6.3", updater.is_newer("v6.4", "6.3"))
check("6.10 > 6.9 (comparaison numérique)", updater.is_newer("v6.10", "6.9"))
check("6.4 == 6.4.0 : pas plus récent", not updater.is_newer("v6.4", "6.4.0"))
check("même version : pas plus récent", not updater.is_newer("v6.3", "6.3"))
check("plus ancienne : pas de mise à jour", not updater.is_newer("v6.2", "6.3"))
check("tag illisible : ignoré", not updater.is_newer("latest", "6.3"))


# ---- lecture de la Release GitHub (réponse simulée)
class Resp:
    def __init__(self, payload):
        self.data = json.dumps(payload).encode("utf-8")

    def read(self):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


PAYLOAD = {"tag_name": "v6.4", "body": "Nouveauté : mise à jour automatique", "html_url": "https://github.com/x/y/releases/tag/v6.4",
           "assets": [{"name": "autre.txt", "browser_download_url": "https://x/autre"}, {"name": "EggBot.zip", "browser_download_url": "https://x/EggBot.zip", "size": 123}]}
with mock.patch.object(updater, "_get", lambda url, timeout=8: Resp(PAYLOAD)):
    rel = updater.latest_release("x/y")
check("Release : version et zip trouvés", rel and rel["version"] == "6.4" and rel["url"] == "https://x/EggBot.zip", rel)
def _rel(tag, zip_=True):
    return {"tag_name": tag, "draft": False, "prerelease": False, "html_url": f"https://x/{tag}", "body": "",
            "assets": [{"name": "EggBot.zip", "browser_download_url": f"https://x/{tag}/EggBot.zip", "size": 1}] if zip_ else []}


LISTE = [_rel("v2.04"), _rel("v2.05"), _rel("v2.03"), _rel("v1.47")]           # « Latest » de GitHub n'est pas forcément la plus haute
with mock.patch.object(updater, "_get", lambda url, timeout=8: Resp(LISTE)), mock.patch.object(updater, "__version__", "2.03"):
    rel = updater.latest_release("x/y")
check("2.03 installée : 2.05 trouvée même si 2.04 est sortie entre les deux", rel and rel["version"] == "2.05" and rel["url"], rel)
LISTE2 = [_rel("v2.05", zip_=False), _rel("v2.04"), _rel("v2.03")]
with mock.patch.object(updater, "_get", lambda url, timeout=8: Resp(LISTE2)), mock.patch.object(updater, "__version__", "2.03"):
    rel = updater.latest_release("x/y")
check("2.05 pas encore fabriquée : 2.04 (avec EggBot.zip) proposée tout de suite", rel and rel["tag"] == "v2.04", rel)
with mock.patch.object(updater, "_get", side_effect=OSError("pas d'internet")):
    check("pas de réseau / pas de Release : None sans exception", updater.latest_release("x/y") is None)

# ---- zip : dossier « EggBot » à l'intérieur (comme Compress-Archive) ou à la racine
with tempfile.TemporaryDirectory() as tmp:
    for layout, prefix in (("dossier", "EggBot/"), ("racine", "")):
        z = os.path.join(tmp, f"{layout}.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr(prefix + "EggBot.exe", "exe")
            f.writestr(prefix + "_internal/x.dll", "dll")
        root = updater.unpack(z, os.path.join(tmp, "out_" + layout))
        check(f"zip ({layout}) : dossier contenant EggBot.exe", os.path.exists(os.path.join(root, "EggBot.exe")), root)
    bad = os.path.join(tmp, "vide.zip")
    with zipfile.ZipFile(bad, "w") as f:
        f.writestr("EggBot/readme.txt", "pas d'exe")
    try:
        updater.unpack(bad, os.path.join(tmp, "out_bad"))
        check("zip sans EggBot.exe refusé", False)
    except RuntimeError:
        check("zip sans EggBot.exe refusé", True)
    evil = os.path.join(tmp, "evil.zip")
    with zipfile.ZipFile(evil, "w") as f:
        f.writestr("../evil.txt", "x")
    try:
        updater.unpack(evil, os.path.join(tmp, "out_evil"))
        check("zip avec chemin ../ refusé", False)
    except RuntimeError:
        check("zip avec chemin ../ refusé", True)

# ---- script de copie
txt = updater.script_text(r"C:\Temp\new\EggBot", r"C:\Jeux\EggBot", "EggBot.exe", r"C:\Temp\eggbot_update_ab")
check("script : robocopy avec nouvelles tentatives, sans /MIR (rien n'est supprimé)", "robocopy" in txt and "/R:60" in txt and "/MIR" not in txt and "/E " in txt)
check("script : aucune commande qui dépend d'une console (tasklist / find / timeout)", not any(w in txt.lower() for w in ("tasklist", "find ", "timeout")))
check("script : petit délai par ping", "ping -n" in txt)
check("script : réglages utilisateur exclus", all(f'"{n}"' in txt for n in ("config.json", "targets.json", "live_settings.json", "iv_rules.json")) and '"logs"' in txt)
check("script : relance le bot", r'start "" "C:\Jeux\EggBot\EggBot.exe"' in txt)
check("script : nettoie le dossier temporaire et s'efface", r'rmdir /s /q "C:\Temp\eggbot_update_ab"' in txt and 'del "%~f0"' in txt)

# ---- déroulé : réponse Non / Oui hors exe
new = {"tag": "v99.0", "version": "99.0", "notes": "notes", "page": "https://github.com/x/y/releases", "url": "https://x/EggBot.zip", "size": 1}
with mock.patch.object(updater, "latest_release", lambda *a, **k: new), mock.patch.object(updater, "_ask", return_value=False) as ask, \
        mock.patch.object(updater.webbrowser, "open") as op, mock.patch.object(updater, "apply") as ap:
    updater.check_and_offer()
    check("réponse Non : rien ne se passe", ask.called and not op.called and not ap.called)
with mock.patch.object(updater, "latest_release", lambda *a, **k: new), mock.patch.object(updater, "_ask", return_value=True), \
        mock.patch.object(updater, "can_self_update", return_value=False), mock.patch.object(updater.webbrowser, "open") as op, mock.patch.object(updater, "apply") as ap:
    updater.check_and_offer()
    check("hors exe : ouvre la page de la Release", op.called and not ap.called)
old = dict(new, tag="v0.1", version="0.1")
with mock.patch.object(updater, "latest_release", lambda *a, **k: old), mock.patch.object(updater, "_ask") as ask:
    updater.check_and_offer()
    check("version déjà à jour : aucune question", not ask.called)

if FAILS:
    print("\n%d ECHEC(S) : %s" % (len(FAILS), FAILS))
    sys.exit(1)
print("\nTOUT EST OK")
