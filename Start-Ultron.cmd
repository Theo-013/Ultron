@echo off
setlocal
cd /d "%~dp0"
if /i "%~1"=="serve" goto serve
curl.exe -fs --max-time 2 http://127.0.0.1:11434/api/version >nul
if errorlevel 1 start "Ollama" /min ollama serve
curl.exe -fs --max-time 2 http://127.0.0.1:8002/health | findstr /c:"Ultron" >nul
if errorlevel 1 start "Ultron Server" /min "%~f0" serve
for /l %%i in (1,1,30) do (
    curl.exe -fs --max-time 2 http://127.0.0.1:8002/health | findstr /c:"Ultron" >nul
    if not errorlevel 1 (
        start "" "http://127.0.0.1:8002"
        exit /b 0
    )
    timeout /t 1 /nobreak >nul
)
echo Ultron did not start. Check the Ultron Server window.
pause
exit /b 1
:serve
set "ULTRON_PORT=8002"
"%~dp0.venv\Scripts\python.exe" "%~dp0server.py"
