@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   StudyBoss 3.1 - Khoi dong nhanh tren Windows (Python)
echo ============================================================

set "PY_CMD="
where python >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set "PY_CMD=python"
) else (
    where py >nul 2>nul
    if %ERRORLEVEL% EQU 0 (
        set "PY_CMD=py -3"
    )
)

if "%PY_CMD%"=="" (
    echo [LOI] Khong tim thay Python 3.10+ trong PATH. Vui long cai Python hoac chay bang Docker.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Dang tao moi truong ao .venv...
    %PY_CMD% -m venv .venv
    if %ERRORLEVEL% NEQ 0 (
        echo [LOI] Khong the tao .venv.
        pause
        exit /b 1
    )
)

echo [2/3] Dang kiem tra va cai dat thu vien tu requirements.txt...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if %ERRORLEVEL% NEQ 0 (
    echo [LOI] Cai dat thu vien that bai.
    pause
    exit /b 1
)

echo [3/3] Dang khoi chay server tai http://127.0.0.1:8000 ...
echo       Nhan Ctrl+C de dung server.
".venv\Scripts\python.exe" main.py
