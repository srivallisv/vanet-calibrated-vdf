@echo off
REM Job 06 - Step 14 Part B fair baseline comparison (written by Claude, 2026-11-28)
REM Runs offline on campaign A data with 4 threads; safe to run while job 04 simulates.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\06_partB_fair.log"
set "ST=%PRJ%\jobs\06_partB_fair.status"
echo RUNNING > "%ST%"
echo ==== Job 06 started %DATE% %TIME% ==== > "%LOG%"
"%PY%" -u scripts\step14_partB_fair.py --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo ==== Job 06 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 06 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
