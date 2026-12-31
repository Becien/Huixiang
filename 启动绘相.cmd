@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
where py >nul 2>nul
if errorlevel 1 goto usepython
py -3.14 -c "import sys" >nul 2>nul
if errorlevel 1 goto usepython
py -3.14 -B -s -X utf8 start.py ui
goto done
:usepython
where python >nul 2>nul
if errorlevel 1 goto nopython
python -B -s -X utf8 start.py ui
goto done
:nopython
echo Python was not found. Install Python 3.14 with NumPy and Pillow, then double-click this file again.
popd
pause
exit /b 1
:done
set "result=%errorlevel%"
popd
if not "%result%"=="0" pause
exit /b %result%
