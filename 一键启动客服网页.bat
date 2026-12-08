@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ================================================
echo   AOC Smart Glasses Customer Agent Launcher
echo ================================================
echo.

netstat -ano | findstr ":8000 " | findstr "LISTENING" >nul
if %errorlevel%==0 (
    echo [OK] Server is already running on http://127.0.0.1:8000
) else (
    echo [1/2] Starting FastAPI server on http://127.0.0.1:8000 ...
    start "AOC Customer Agent Server" cmd /k "cd /d ""%~dp0"" && D:\conda\envs\kefu\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000"
    timeout /t 3 /nobreak >nul
)

echo [2/2] Opening browser pages...
start "" "http://127.0.0.1:8000/customer"
start "" "http://127.0.0.1:8000/admin"
echo.
echo Customer page: http://127.0.0.1:8000/customer
echo Admin console: http://127.0.0.1:8000/admin
echo.
pause
