@echo off
REM Job 17b - only the Part B rerun with the trajectory eps grid to 150 m (job 17 stopped there when the laptop slept).
REM ~45 min. Keep the laptop awake. Written by Claude 2026-12-01.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\17b_partB_eps150.log"
set "ST=%PRJ%\jobs\17b_partB_eps150.status"
echo RUNNING > "%ST%"
echo ==== Job 17b started %DATE% %TIME% ==== > "%LOG%"
"%PY%" -u scripts\step14_partB_fair.py --threads 4 --out-suffix _eps150 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo ==== Job 17b finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 17b FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
