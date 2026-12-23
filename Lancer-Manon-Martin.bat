@echo off
setlocal
chcp 65001 >nul
title App Manon
cd /d "%~dp0"

:: Lanceur MARTIN : ne deconnecte JAMAIS la session Windows.

if not exist "%~dp0app.py" (
    echo [ERREUR] app.py introuvable.
    pause
    exit /b 1
)

:: Nouvelle version encore cachee a Manon (Admin, Devoiler la mise a jour) :
:: elle s'ouvre sur 5001, pour ne pas fermer celle que Manon utilise sur 5000.
set "PORT=5000"
if not exist "%~dp0database.json" set "PORT=5001"
if exist "%~dp0devoilement\en-preparation" set "PORT=5001"
:: Journal et profil Chrome a part, pour pouvoir ouvrir les deux versions en meme temps.
set "SUITE="
if "%PORT%"=="5001" set "SUITE=_preparation"

set "PY=C:\Windows\py.exe"
set "PYV=-3"
if not exist "%PY%" for /f "delims=" %%I in ('where py.exe 2^>nul') do set "PY=%%I"
if not exist "%PY%" (
    set "PYV="
    for /f "delims=" %%I in ('where python.exe 2^>nul') do set "PY=%%I"
)
if not exist "%PY%" (
    echo [ERREUR] Python introuvable. Installe Python, puis relance.
    pause
    exit /b 1
)

echo [1/3] Python...
"%PY%" %PYV% --version
if errorlevel 1 (
    echo [ERREUR] Python ne demarre pas.
    pause
    exit /b 1
)

echo [2/3] Serveur...
"%PY%" %PYV% -m pip install Flask Pillow Werkzeug python-dotenv >nul 2>&1
:: A part : si l'un de ces modules manque, l'app marche quand meme (photos d'iPhone, videos et vocaux en attente).
"%PY%" %PYV% -m pip install pillow-heif >nul 2>&1
"%PY%" %PYV% -m pip install imageio-ffmpeg >nul 2>&1

for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":%PORT%" ^| findstr "LISTENING"') do (
    taskkill /PID %%P /F >nul 2>&1
)
timeout /t 1 /nobreak >nul

set "LOG=%TEMP%\manon-serveur%SUITE%.log"
if exist "%LOG%" del /f /q "%LOG%" >nul 2>&1
start "Serveur_Manon" /min /D "%~dp0" cmd /c "set MANON_DEBUG=0& "%PY%" %PYV% "%~dp0app.py" 1>"%LOG%" 2>&1"

set /a N=0
:waitloop
set /a N+=1
"%PY%" %PYV% -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:%PORT%/', timeout=2)" >nul 2>&1
if not errorlevel 1 goto ready
if %N% GEQ 25 goto serverfail
timeout /t 1 /nobreak >nul
goto waitloop

:serverfail
echo.
echo [ERREUR] Le serveur n'a pas demarre.
echo -----
if exist "%LOG%" type "%LOG%"
echo -----
pause
goto cleanup

:ready
echo [3/3] Chrome...
set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" (
    echo Chrome introuvable. Ouverture du navigateur par defaut.
    start "" http://127.0.0.1:%PORT%
    pause
    goto cleanup
)

start "" /wait "%CHROME%" --kiosk --autoplay-policy=no-user-gesture-required --no-first-run --no-default-browser-check --disable-session-crashed-bubble --user-data-dir="%TEMP%\profil_manon_martin%SUITE%" "http://127.0.0.1:%PORT%"

:cleanup
echo Fermeture du serveur. La session Windows reste ouverte.
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":%PORT%" ^| findstr "LISTENING"') do (
    taskkill /PID %%P /F >nul 2>&1
)
endlocal
exit /b 0
