@echo off
chcp 65001 >nul
title App Manon - Soeur
cd /d "%~dp0"

:: Lanceur SOEUR (PC Manon) :
:: - libere le port 5000
:: - a la fermeture de Chrome : stoppe Flask PUIS deconnecte la session Windows

if not exist "%~dp0app.py" (
    echo [ERREUR] app.py introuvable. Place ce .bat a cote de app.py.
    pause
    exit /b 1
)

if exist "%~dp0devoilement\en-preparation" (
    echo Cette version n'est pas encore devoilee a Manon. Utilise Lancer-Manon-Martin.bat.
    timeout /t 8 >nul
    exit /b 1
)

echo [1/4] Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Python introuvable.
    pause
    exit /b 1
)

echo [2/4] Modules...
python -m pip install Flask Pillow Werkzeug python-dotenv >nul 2>&1
:: A part : si l'un de ces modules manque, l'app marche quand meme (photos d'iPhone, videos et vocaux en attente).
python -m pip install pillow-heif >nul 2>&1
python -m pip install imageio-ffmpeg >nul 2>&1

echo [3/4] Liberation port 5000 + serveur...
call :liberer
timeout /t 1 /nobreak >nul
:: Une version qui ne se charge pas se voit ici, sans attendre le serveur pour rien.
python -c "import app" >nul 2>&1
if errorlevel 1 goto echec
start "Serveur_Manon" /min python app.py

:: Chrome ne s'ouvre que quand l'app repond : le premier lancement apres une mise a jour est plus long.
set /a N=0
:attendre
set /a N+=1
python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/', timeout=2)" >nul 2>&1
if not errorlevel 1 goto pret
if %N% GEQ 25 goto echec
timeout /t 1 /nobreak >nul
goto attendre

:echec
echo [ERREUR] Le serveur n'a pas demarre.
taskkill /FI "WINDOWTITLE eq Serveur_Manon*" /F >nul 2>&1
call :liberer
timeout /t 5 /nobreak >nul
:: Code 1 : si ce lanceur a ete appele par celui de l'ancienne version, elle s'ouvre a la place.
exit /b 1

:pret

set "CHROME="
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set "CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe"
if exist "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" set "CHROME=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
if "%CHROME%"=="" (
    echo [ERREUR] Chrome introuvable. Ouvre http://127.0.0.1:5000
    start http://127.0.0.1:5000
    pause
    goto :cleanup
)

echo [4/4] Chrome kiosk...
start "" /wait "%CHROME%" --kiosk --autoplay-policy=no-user-gesture-required --user-data-dir="%TEMP%\profil_manon" http://127.0.0.1:5000

:cleanup
echo Fermeture serveur...
taskkill /FI "WINDOWTITLE eq Serveur_Manon*" /F >nul 2>&1

echo Deconnexion de la session Windows...
shutdown /l /f
exit /b 0

:: 5000 : l'app de Manon. 5001 : la version en preparation, si elle est restee ouverte.
:liberer
for %%N in (5000 5001) do (
    for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":%%N " ^| findstr "LISTENING"') do (
        taskkill /PID %%P /F >nul 2>&1
    )
)
exit /b 0
