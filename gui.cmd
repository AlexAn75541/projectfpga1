@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist "gui\target\release\voicebridge-gui.exe" (
    start "" "gui\target\release\voicebridge-gui.exe"
) else (
    cargo run --manifest-path "gui\Cargo.toml" --release
)
set "VB_EXIT=%ERRORLEVEL%"
popd
exit /b %VB_EXIT%
