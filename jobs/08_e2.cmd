@echo off
REM Job 08 - E2 black-hole detection on campaign C (Step 12 pipeline on evaluation copies, detectors D1-D4). Written by Claude 2026-11-29.
REM Start only after campaign C has finished (job 04 status shows run 161 or later). Safe to run while campaign D continues.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\08_e2.log"
set "ST=%PRJ%\jobs\08_e2.status"
echo RUNNING > "%ST%"
echo ==== Job 08 started %DATE% %TIME% ==== > "%LOG%"
"%PY%" -u scripts\step14_e2_e3.py --writeback --e2 --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo ==== Job 08 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 08 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
