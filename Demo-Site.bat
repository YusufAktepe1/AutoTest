@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title AutoTest Demo Site

rem Kontrolleri denemek için örnek siteyi başlatır (önce AutoTest.bat bir kez çalıştırılmış olmalı).
if not exist ".venv\Scripts\python.exe" (
    echo Önce AutoTest.bat dosyasını bir kez çalıştırın; kurulumu o yapar.
    pause
    exit /b 1
)

echo Demo site: http://127.0.0.1:8765
echo AutoTest'te denemek için adres: http://127.0.0.1:8765/ornek-hatali
echo Kapatmak için bu pencerede Ctrl+C'ye basın.
echo.
".venv\Scripts\python.exe" -m uvicorn demo_app.app:app --host 127.0.0.1 --port 8765 --log-level warning
if errorlevel 1 pause
