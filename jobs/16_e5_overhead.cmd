@echo off
REM Job 16 - E5 overhead: calibration cost, channel share, fog memory (pandas) and CNN-LSTM CPU inference timing.
REM Run only when no other job is running (timing needs an idle CPU). ~5 min. Written by Claude 2026-12-01.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\16_e5_overhead.log"
set "ST=%PRJ%\jobs\16_e5_overhead.status"
echo RUNNING > "%ST%"
echo ==== Job 16 started %DATE% %TIME% ==== > "%LOG%"
"%PY%" -u scripts\step14_e5_overhead.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail
"%PY%" -u scripts\step14_e5_overhead.py --inference --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo ==== Job 16 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 16 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
