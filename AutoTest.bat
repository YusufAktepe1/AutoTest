@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title AutoTest

rem ---------------------------------------------------------------
rem  AutoTest'i başlatır. İlk çalıştırmada gerekli kurulumu yapar.
rem ---------------------------------------------------------------

if not exist ".venv\Scripts\python.exe" (
    echo [Kurulum] Python sanal ortamı oluşturuluyor...
    where python >nul 2>nul || goto :python_yok
    python -m venv .venv || goto :hata
    echo [Kurulum] Python paketleri yükleniyor...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :hata
    echo [Kurulum] Chromium tarayıcısı indiriliyor...
    ".venv\Scripts\python.exe" -m playwright install chromium || goto :hata
)

if not exist "web\dist\index.html" (
    echo [Kurulum] Arayüz derleniyor...
    where npm >nul 2>nul || goto :node_yok
    pushd web
    call npm install --no-fund --no-audit || goto :hata_web
    call npm run build || goto :hata_web
    popd
)

".venv\Scripts\python.exe" -m autotest.server --open
if errorlevel 1 goto :hata
goto :eof

:python_yok
echo.
echo Python bulunamadı. https://www.python.org adresinden Python 3.11 veya üstünü kurun
echo ve kurulumda "Add python.exe to PATH" seçeneğini işaretleyin.
pause
exit /b 1

:node_yok
echo.
echo Node.js bulunamadı. https://nodejs.org adresinden LTS sürümünü kurun, sonra tekrar deneyin.
pause
exit /b 1

:hata_web
popd
:hata
echo.
echo Bir hata oluştu. Yukarıdaki mesajlara bakın.
pause
exit /b 1
