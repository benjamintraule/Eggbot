"""Modules Windows factices pour exécuter les tests partout (Linux, intégration continue...)."""
import os
import sys
import tempfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("EGGBOT_DATA_DIR", tempfile.mkdtemp(prefix="eggbot_test_"))     # jamais les vrais fichiers de l'utilisateur
for _n in ("winsound", "keyboard", "pyautogui", "pydirectinput", "pygetwindow", "win32api", "win32con", "win32gui", "win32ui"):
    sys.modules.setdefault(_n, mock.MagicMock())
