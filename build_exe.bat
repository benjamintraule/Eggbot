@echo off
rem ============================================================
rem  Fabrique l'application (EggBot.exe) : a lancer UNE FOIS, sur un PC Windows
rem  qui a Python installe (python.org, avec "tcl/tk" coche - c'est le cas par defaut).
rem  Les personnes qui recevront le programme n'auront RIEN a installer.
rem ============================================================
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo Python est introuvable. Installe-le depuis https://www.python.org/downloads/ puis relance ce fichier.
    pause
    exit /b 1
)

echo [1/5] Environnement de fabrication...
if not exist .venv_build (
    py -3 -m venv .venv_build
    if errorlevel 1 goto :fail
)
call .venv_build\Scripts\activate.bat
python -m pip install --upgrade pip >nul
echo [2/5] Installation des dependances...
pip install -r requirements-build.txt
if errorlevel 1 goto :fail

echo [3/5] Verification (tests sans jeu)...
python tests\test_framing.py >nul
if errorlevel 1 (
    echo Les tests de mise a l'echelle ont echoue : relance "python tests\test_framing.py" pour voir le detail.
    goto :fail
)

echo [4/5] Fabrication de l'application...
python -m PyInstaller --noconfirm --clean EggBot.spec
if errorlevel 1 goto :fail

echo [5/5] Finalisation...
copy /y LISEZMOI.txt dist\EggBot\ >nul
if exist dist\EggBot.zip del dist\EggBot.zip
powershell -NoProfile -Command "Compress-Archive -Path 'dist\EggBot' -DestinationPath 'dist\EggBot.zip' -Force"

echo.
echo ============================================================
echo  TERMINE.
echo    Application : dist\EggBot\EggBot.exe
echo    A partager  : dist\EggBot.zip   (a decompresser n'importe ou, puis double-clic sur EggBot.exe)
echo ============================================================
pause
exit /b 0

:fail
echo.
echo ECHEC de la fabrication. Lis les messages ci-dessus.
pause
exit /b 1
