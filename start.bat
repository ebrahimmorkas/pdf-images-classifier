@echo off
REM Starts the PDF Row Classifier website at http://localhost:8000
REM Keep this window open while you use the website. Close it to stop the server.
cd /d "%~dp0"
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
set HF_HUB_DISABLE_PROGRESS_BARS=1

REM the Python environment: inside this folder (original PC) or where install.bat puts it
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%LOCALAPPDATA%\PDFClassifier\venv\Scripts\python.exe"
if not exist "%PY%" (
    echo The app is not installed yet. Please double-click install.bat first.
    pause
    exit /b 1
)

echo Starting the classifier... the browser will open when it is ready.
REM open the browser only once the server answers (loading the libraries takes a few seconds)
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 120;$i++){try{Invoke-WebRequest http://127.0.0.1:8000/ -UseBasicParsing -TimeoutSec 2 | Out-Null; Start-Process http://localhost:8000; break}catch{Start-Sleep 1}}"

"%PY%" -m uvicorn app.server:app --host 127.0.0.1 --port 8000
echo.
echo The server stopped. If you see an error above, send a screenshot.
pause
