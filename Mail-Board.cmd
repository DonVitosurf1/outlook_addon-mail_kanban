@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".mail-board\temp\" mkdir ".mail-board\temp" || exit /b 1
set "TEMP=%CD%\.mail-board\temp"
set "TMP=%TEMP%"
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
if defined MAILBOARD_PYTHON goto :run
if exist ".venv\Scripts\python.exe" set "MAILBOARD_PYTHON=%CD%\.venv\Scripts\python.exe"
if defined MAILBOARD_PYTHON goto :run
if defined USB_PORTABLE_APPS for /d %%D in ("%USB_PORTABLE_APPS%\BlenderPortable\App\Blender64\*") do if exist "%%~fD\python\bin\python.exe" set "MAILBOARD_PYTHON=%%~fD\python\bin\python.exe"
if not defined MAILBOARD_PYTHON set "MAILBOARD_PYTHON=python"
:run
"%MAILBOARD_PYTHON%" -B "python-board\browser_board.py" %*
set "result=%ERRORLEVEL%"
popd
if not "%result%"=="0" echo Mail-Board beendet. Python 3.11+ bei Bedarf mit MAILBOARD_PYTHON angeben.
exit /b %result%
