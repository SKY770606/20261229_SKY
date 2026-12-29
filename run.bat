@echo off
setlocal
cd /d "%~dp0" || goto :failed

if exist ".venv\Scripts\python.exe" goto :run

set "UV=uv"
if exist ".uv-bootstrap\bin\uv.exe" set "UV=.uv-bootstrap\bin\uv.exe"
if "%UV%"=="uv" (
    where uv >nul 2>&1
    if errorlevel 1 (
        echo Install uv to set up the project environment.
        goto :failed
    )
)

"%UV%" sync --locked
if errorlevel 1 goto :failed

:run
".venv\Scripts\python.exe" -m streamlit run main.py --server.address 127.0.0.1 --server.port 8502 --server.headless false --server.showEmailPrompt false
if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo QA Pro could not start or exited with an error.
pause
exit /b 1
