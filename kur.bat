@echo off
rem Dikte kolay kurulum: cift tikla. Tekrar calistirmak guvenlidir.
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"
set "VPY=%~dp0.venv\Scripts\python.exe"

echo ============================================
echo   Dikte kurulumu / Dikte setup
echo ============================================
echo.

echo [1/4] Python araniyor... / Looking for Python...
call :findpy
if defined PYCMD goto havepy

echo Python 3.12 bulunamadi, winget ile kurulacak. / Python not found, installing with winget.
where winget >nul 2>&1
if errorlevel 1 goto nowinget
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto wingetfail
call :findpy
if defined PYCMD goto havepy
echo.
echo Python kuruldu. Bu pencereyi kapatip kur.bat dosyasini yeniden calistirin.
echo Python installed. Please close this window and run kur.bat again.
echo.
pause
exit /b 0

:nowinget
echo.
echo HATA: winget bulunamadi. / ERROR: winget not found.
echo Python 3.12'yi elle kurun: https://www.python.org/downloads/
echo Kurulumda "Add python.exe to PATH" kutusunu isaretleyin, sonra kur.bat'i yeniden calistirin.
echo Install Python 3.12 manually from https://www.python.org/downloads/ and run kur.bat again.
goto fail

:wingetfail
echo.
echo HATA: Python kurulumu basarisiz. / ERROR: Python installation failed.
echo Python 3.12'yi elle kurun: https://www.python.org/downloads/ ve kur.bat'i yeniden calistirin.
goto fail

:havepy
echo Python bulundu: %PYCMD%

echo.
echo [2/4] Sanal ortam (.venv) hazirlaniyor... / Preparing virtual environment...
if exist "%VPY%" goto venvok
%PYCMD% -m venv .venv
if errorlevel 1 goto venvfail
if not exist "%VPY%" goto venvfail
:venvok
echo .venv hazir.
"%VPY%" -m pip install --upgrade pip
if errorlevel 1 echo Uyari: pip guncellenemedi, devam ediliyor. / Warning: pip upgrade failed, continuing.

echo.
echo [3/4] Paketler kuruluyor (birkac dakika surebilir)... / Installing packages...
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 goto pipfail
nvidia-smi >nul 2>&1
if errorlevel 1 goto nogpu
echo NVIDIA ekran karti bulundu: GPU paketleri kuruluyor (~800 MB)...
"%VPY%" -m pip install -r requirements-gpu.txt
if errorlevel 1 goto pipfail
goto setup
:nogpu
echo NVIDIA ekran karti yok: GPU paketleri atlandi. / No NVIDIA GPU: GPU packages skipped.

:setup
echo.
echo [4/4] Modeller ve kisayol... / Models and shortcut...
"%VPY%" -m dikte.kurulum
if errorlevel 1 goto setupfail

echo.
echo ============================================
echo   KURULUM TAMAM / SETUP COMPLETE
echo ============================================
echo Baslatmak icin masaustundeki "Dikte" kisayoluna ya da dikte_baslat.cmd dosyasina cift tiklayin.
echo To start, double-click the "Dikte" desktop shortcut or dikte_baslat.cmd.
echo.
pause
exit /b 0

:venvfail
echo.
echo HATA: .venv olusturulamadi. / ERROR: could not create .venv.
goto fail

:pipfail
echo.
echo HATA: paket kurulumu basarisiz. Internet baglantinizi kontrol edip kur.bat'i yeniden calistirin.
echo ERROR: package installation failed. Check your internet connection and run kur.bat again.
goto fail

:setupfail
echo.
echo HATA: model/kisayol adimi basarisiz. Yukaridaki mesajlara bakin, sonra kur.bat'i yeniden calistirin.
echo ERROR: model/shortcut step failed. See the messages above, then run kur.bat again.
goto fail

:fail
echo.
pause
exit /b 1

:findpy
set "PYCMD="
py -3.12 --version >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3.12"
if defined PYCMD exit /b 0
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3"
exit /b 0
