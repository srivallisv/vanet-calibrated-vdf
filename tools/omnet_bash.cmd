@echo off
setlocal
set "OMNETPP_ROOT="
set "MSYSTEM=MINGW64"
set "CHERE_INVOKING=1"
set "TOOL_DIR=%~dp0"
set "BASH=%TOOL_DIR%omnetpp-6.0.3\tools\win32.x86_64\usr\bin\bash.exe"

if "%~1"=="" (
    "%BASH%" -l
) else (
    "%BASH%" -lc "cd /d/VANET_Journal/tools/omnetpp-6.0.3 && . ./setenv -q && cd - >/dev/null 2>&1 && %~1"
)

