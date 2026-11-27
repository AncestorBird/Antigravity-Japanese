@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1
if not errorlevel 1 (
    py -3 localize.py %*
    goto finished
)
python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1
if errorlevel 1 (
    echo Python 3.9 or later is required. https://www.python.org/downloads/
    popd
    pause
    exit /b 1
)
python localize.py %*
:finished
set "result=%errorlevel%"
popd
if "%~1"=="" pause
exit /b %result%
