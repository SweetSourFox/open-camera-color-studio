@echo off
setlocal
cd /d "%~dp0"
echo ==================================================================
echo   Open Camera Color Studio (3D LUT + Universal Nikon .NP3)
echo   100%% Offline Local Darkroom Workbench (No External CDN)
echo ==================================================================

where py >nul 2>nul
if %ERRORLEVEL%==0 (
  set "PY=py -3"
) else (
  set "PY=python"
)

%PY% -c "import numpy, scipy, PIL, matplotlib" >nul 2>nul
if errorlevel 1 (
  echo [SETUP] Installing Python dependencies from requirements.txt ...
  %PY% -m pip install -r requirements.txt
)

%PY% gui_server.py --host 127.0.0.1 --port 8765 --open %*
pause
