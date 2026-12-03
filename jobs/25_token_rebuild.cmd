@echo off
REM Job 25 - D17.1 unlinkable profile token: rebuild all datasets and rerun every CAL-dependent step (about 1.5-2 days).
REM Resumes automatically if stopped: just double-click again. Written by Claude 2026-12-01.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "LOG=%PRJ%\jobs\25_token_rebuild.log"
set "ST=%PRJ%\jobs\25_token_rebuild.status"
set PYTHONHASHSEED=42
echo RUNNING > "%ST%"
echo ==== Job 25 started %DATE% %TIME% ==== >> "%LOG%"
"%PRJ%\.venv\Scripts\python.exe" -W ignore -u scripts\step17_token_rebuild.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail
:ok
echo ==== Job 25 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
echo ==== starting job 26 automatically ==== >> "%LOG%"
call "%PRJ%\jobs\26_after_rebuild.cmd"
exit /b 0
:fail
set /a TRY+=1
echo ==== Job 25 STOPPED %DATE% %TIME% (attempt %TRY%; automatic retry in 20 min, see log) ==== >> "%LOG%"
echo FAILED_RETRYING > "%ST%"
if %TRY% GTR 8 goto giveup
timeout /t 1200 /nobreak >nul
echo ==== Job 25 retry %TRY% %DATE% %TIME% ==== >> "%LOG%"
echo RUNNING > "%ST%"
"%PRJ%\.venv\Scripts\python.exe" -W ignore -u scripts\step17_token_rebuild.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail
goto ok
:giveup
echo FAILED > "%ST%"
pause
exit /b 1
