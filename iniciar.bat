@echo off
rem Starts DataGuia with a double click: API, UI and browser.
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "UV=%USERPROFILE%\.local\bin\uv.exe"
if not exist "%UV%" set "UV=uv"

curl -s -o nul -m 2 http://127.0.0.1:8501/_stcore/health
if not errorlevel 1 goto open

curl -s -o nul -m 2 http://127.0.0.1:8000/health
if errorlevel 1 start "DataGuia API" /min cmd /k ""%UV%" run uvicorn dataguia.api.main:app --port 8000"
start "DataGuia UI" /min cmd /k ""%UV%" run streamlit run ui/app.py --server.headless true --server.port 8501"

echo DataGuia is starting. The first time can take a few minutes...
for /l %%i in (1,1,90) do (
    curl -s -o nul -m 2 http://127.0.0.1:8501/_stcore/health && goto open
    ping -n 3 127.0.0.1 >nul
)
echo It did not start. Look at the two minimized windows for the error.
pause
exit /b 1

:open
start "" http://localhost:8501
exit /b 0
