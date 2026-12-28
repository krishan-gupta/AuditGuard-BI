@echo off
title Autonomous BI Guardrail Launcher
cd /d "%~dp0"
set "ROOT=%CD%"

echo ===================================================
echo   Autonomous BI Guardrail - One-Click Launcher
echo ===================================================
echo Working Directory: %ROOT%
echo.

if not exist "%ROOT%\.venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment ^(.venv^) not found!
    echo Expected: %ROOT%\.venv\Scripts\python.exe
    pause
    exit /b 1
)

if not exist "%ROOT%\benchmarks\datasets\uci_online_retail_10k.csv" (
    echo [1/3] Generating benchmark ^& demo datasets...
    "%ROOT%\.venv\Scripts\python.exe" "%ROOT%\benchmarks\generate_datasets.py"
    if errorlevel 1 (
        echo [ERROR] Dataset generation failed.
        pause
        exit /b 1
    )
) else (
    echo [1/3] Demo datasets ready.
)

echo [2/3] Starting FastAPI Backend on http://127.0.0.1:8000 ...
start "BI Guardrail Backend (Port 8000)" /D "%ROOT%" cmd /k ".venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000"

echo [3/3] Starting React Frontend on http://localhost:5173 ...
start "BI Guardrail Frontend (Port 5173)" /D "%ROOT%\frontend" cmd /k "npm run dev"

echo.
echo Waiting for Backend and Frontend to become ready...
set /a WAIT_COUNT=0
:wait_loop
set /a WAIT_COUNT+=1
curl.exe -sf http://127.0.0.1:8000/api/health >nul 2>&1
if not errorlevel 1 goto open_browser
if %WAIT_COUNT% geq 25 goto open_browser
timeout /t 1 /nobreak >nul
goto wait_loop

:open_browser
echo Opening http://localhost:5173 in your browser...
start "" "http://localhost:5173"

echo.
echo ===================================================
echo   App is running!
echo   - Frontend: http://localhost:5173
echo   - Backend:  http://127.0.0.1:8000
echo   Close the Backend and Frontend windows to stop.
echo ===================================================
pause
