@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "LOG=%~dp0start.log"

echo ============================================
echo   Z-Factory Importer  (starting...)
echo   Full log with errors: %LOG%
echo ============================================
echo.

> "%LOG%" echo === run begin %date% %time% ===
call :main >> "%LOG%" 2>&1

echo.
echo ===== start.log =====
type "%LOG%"
echo.
pause
exit /b

:main
setlocal enabledelayedexpansion

REM ---- 1) find python ----
set "PY="
for %%c in (python py) do (
  if not defined PY (
    where %%c >nul 2>&1 && set "PY=%%c"
  )
)
if not defined PY (
  echo [X] Python not found. Install Python 3 and add to PATH.
  exit /b 1
)
echo [1/4] Python: %PY%
%PY% --version

REM ---- 2) check deps ----
%PY% -c "import fastapi,uvicorn,pydantic,websocket" >nul 2>&1
if errorlevel 1 (
  echo [2/4] deps missing, installing requirements.txt ...
  %PY% -m pip install -r requirements.txt
  if errorlevel 1 (
    echo [X] pip install failed.
    exit /b 1
  )
) else (
  echo [2/4] deps ok
)

REM ---- 3) pick free port ----
set "BASE=8722"
set "PORT="
for /f "delims=" %%P in ('%PY% -m app.portpick %BASE%') do set "PORT=%%P"
if not defined PORT set "PORT=%BASE%"
echo [3/4] port: %PORT%

REM ---- 4) start + open browser ----
set "URL=http://127.0.0.1:%PORT%"
echo [4/4] url: %URL%
echo --- cmd: %PY% -m uvicorn app.main:app --host 127.0.0.1 --port %PORT% ---
start "" powershell -NoProfile -Command "Start-Sleep -Seconds 2; Start-Process '%URL%'"
%PY% -m uvicorn app.main:app --host 127.0.0.1 --port %PORT%
echo === uvicorn exited %date% %time% ===
endlocal
