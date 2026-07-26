@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto use_venv

where py >nul 2>nul
if not errorlevel 1 goto use_py

where python >nul 2>nul
if not errorlevel 1 goto use_python

echo.
echo [ERROR] Python 3 was not found.
echo Install Python 3.10 or newer, then try again.
pause
exit /b 1

:use_venv
set "PYTHON_EXE=.venv\Scripts\python.exe"
set "PYTHON_ARGS="
goto check_and_run

:use_py
set "PYTHON_EXE=py"
set "PYTHON_ARGS=-3"
goto check_and_run

:use_python
set "PYTHON_EXE=python"
set "PYTHON_ARGS="
goto check_and_run

:check_and_run
call %PYTHON_EXE% %PYTHON_ARGS% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 goto old_python

call %PYTHON_EXE% %PYTHON_ARGS% -c "import numpy, sympy, matplotlib"
if errorlevel 1 goto missing_dependencies

call %PYTHON_EXE% %PYTHON_ARGS% "app.py"
set "EXIT_CODE=%errorlevel%"
if not "%EXIT_CODE%"=="0" goto app_failed
endlocal
exit /b 0

:old_python
echo.
echo [ERROR] Python 3.10 or newer is required.
pause
exit /b 1

:missing_dependencies
echo.
echo [ERROR] Required Python packages are missing.
echo Run this command in the current folder:
echo.
echo   %PYTHON_EXE% %PYTHON_ARGS% -m pip install -r requirements.txt
echo.
pause
exit /b 1

:app_failed
echo.
echo [ERROR] The Nyquist tool did not start correctly.
echo See README.md for troubleshooting.
pause
endlocal
exit /b %EXIT_CODE%
