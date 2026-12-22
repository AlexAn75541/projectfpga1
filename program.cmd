@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist "server\.venv\Scripts\python.exe" (
    "server\.venv\Scripts\python.exe" -X utf8 -B -m server %*
) else (
    py -3.14 -X utf8 -B -m server %*
)
set "VB_EXIT=%ERRORLEVEL%"
popd
exit /b %VB_EXIT%
