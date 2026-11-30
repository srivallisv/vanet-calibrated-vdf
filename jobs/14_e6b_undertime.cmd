@echo off
REM Job 14 - E6b: two-sided VDF check (under-time rule) against calibration sandbagging (D14.9). Pandas only, ~5-10 min.
REM Written by Claude 2026-11-30.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\14_e6b_undertime.log"
set "ST=%PRJ%\jobs\14_e6b_undertime.status"
echo RUNNING > "%ST%"
echo ==== Job 14 started %DATE% %TIME% ==== > "%LOG%"
"%PY%" -u scripts\step14_e6b_undertime.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo ==== Job 14 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 14 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
