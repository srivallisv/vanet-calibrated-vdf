@echo off
REM Job 09 - waits until job 04 (campaign D) has finished, then runs E3 (routing under attack) on campaigns C and D. Written by Claude 2026-11-29.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\09_e3.log"
set "ST=%PRJ%\jobs\09_e3.status"
echo WAITING for job 04 > "%ST%"
echo ==== Job 09 started %DATE% %TIME% (waiting for job 04) ==== > "%LOG%"
:wait
findstr /b /c:"RUNNING" "%PRJ%\jobs\04_campaign_CDEFG.status" >nul
if errorlevel 1 goto go
timeout /t 120 /nobreak >nul
goto wait
:go
echo ==== job 04 finished, starting E3 %DATE% %TIME% ==== >> "%LOG%"
echo RUNNING > "%ST%"
"%PY%" -u scripts\step14_e2_e3.py --writeback --e3 --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo ==== Job 09 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 09 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
