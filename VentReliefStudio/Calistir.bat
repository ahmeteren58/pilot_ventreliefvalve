@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" goto dependencies
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -m venv .venv
) else (
    python -m venv .venv
)
if errorlevel 1 goto failed
:dependencies
".venv\Scripts\python.exe" -c "from PyQt6 import QtWidgets; import numpy, scipy.integrate; from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg" >nul 2>&1
if not errorlevel 1 goto launch
if exist "wheelhouse\" (
    ".venv\Scripts\python.exe" -m pip install --no-index --find-links wheelhouse -r requirements.txt
) else (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
if errorlevel 1 goto failed
:launch
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto failed
popd
exit /b 0
:failed
echo.
echo Baslatilamadi. Yukaridaki hata mesajini ve BASLANGIC.md dosyasini kontrol edin.
pause
popd
exit /b 1
