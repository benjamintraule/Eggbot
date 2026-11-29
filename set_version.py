"""Écrit le numéro de version dans eggbot/__init__.py.   python set_version.py v6.4
Appelé automatiquement par la fabrication GitHub (le tag v6.4 donne la version 6.4 dans l'exe) : tu n'as rien à modifier à la main."""
import pathlib
import re
import sys

if len(sys.argv) != 2 or not re.fullmatch(r"v?\d+(\.\d+)*", sys.argv[1]):
    sys.exit("Utilisation : python set_version.py v6.4")
version = sys.argv[1].lstrip("v")
path = pathlib.Path(__file__).parent / "eggbot" / "__init__.py"
text = path.read_text(encoding="utf-8")
new, n = re.subn(r'__version__ = "[^"]*"', f'__version__ = "{version}"', text)
if n != 1:
    sys.exit("__version__ introuvable dans eggbot/__init__.py")
path.write_text(new, encoding="utf-8")
print("Version :", version)
