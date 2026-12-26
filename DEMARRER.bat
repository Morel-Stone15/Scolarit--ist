@echo off
setlocal
title IST Diplomes - Demarrage du Systeme
echo.
echo =========================================
echo   IST Systeme de Gestion des Diplomes
echo =========================================
echo.

:: Detection de Python 3.14, 3.13, 3.12 ou python par defaut
set "PYTHON_EXE="
for %%V in (3.14 3.13 3.12 3.11) do (
    if not defined PYTHON_EXE (
        for /f "delims=" %%i in ('py -%%V -c "import sys;print(sys.executable)" 2^>nul') do set "PYTHON_EXE=%%i"
    )
)
if not defined PYTHON_EXE (
    for /f "delims=" %%i in ('where python 2^>nul') do if not defined PYTHON_EXE set "PYTHON_EXE=%%i"
)

:: Detection de pythonw (pour execution sans fenetre console)
set PYTHONW_EXE=%PYTHON_EXE:python.exe=pythonw.exe%
if not exist "%PYTHONW_EXE%" set PYTHONW_EXE=%PYTHON_EXE%

if not defined PYTHON_EXE (
    echo [ERREUR] Python introuvable.
    pause
    exit /b 1
)
echo [INFO] Utilisation de Python : %PYTHON_EXE%

:: Verifier Python
"%PYTHON_EXE%" -c "import sys;exit(0)" >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Python introuvable.
    pause
    exit /b 1
)

:: Dependances backend
echo [1/4] Verification dependances backend...
cd /d "%~dp0backend"
"%PYTHON_EXE%" -m pip install -r requirements.txt -q
if errorlevel 1 (
    echo [ERREUR] Installation des dependances backend impossible.
    pause
    exit /b 1
)
echo [OK] Backend pret

:: Dependances desktop
echo [2/4] Verification dependances desktop...
cd /d "%~dp0desktop"
"%PYTHON_EXE%" -m pip install -r requirements.txt -q
if errorlevel 1 (
    echo [ERREUR] Installation des dependances desktop impossible.
    pause
    exit /b 1
)
echo [OK] Desktop pret

:: Demarrage du serveur API si pas deja en cours
netstat -ano 2>nul | findstr ":8000" | findstr "LISTENING" >nul 2>&1
if errorlevel 1 (
    echo [3/4] Demarrage du serveur API en arriere-plan...
    cd /d "%~dp0backend"
    start "" "%PYTHONW_EXE%" run.py
    echo [OK] Serveur API demarre en arriere-plan (port 8000)
    timeout /t 2 /nobreak >nul 2>&1
) else (
    echo [3/4] Serveur API deja actif (port 8000)
)

:: Lancer l'application desktop (bloque jusqu'a la fermeture de la fenetre)
echo [4/4] Lancement de l'application desktop...
cd /d "%~dp0desktop"
"%PYTHON_EXE%" main.py
if errorlevel 1 (
    echo [ERREUR] L'application desktop s'est arretee avec une erreur.
    pause
    exit /b 1
)

:: Arreter le serveur API a la fermeture de l'application
echo.
echo Fermeture de l'application...
for /f "tokens=5" %%p in ('netstat -aon 2^>nul ^| findstr ":8000" ^| findstr "LISTENING"') do taskkill /f /pid %%p >nul 2>&1
exit /b 0
