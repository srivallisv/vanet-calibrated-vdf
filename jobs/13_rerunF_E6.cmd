@echo off
REM Job 13 - continue job 12 after the pytest failure (manifest still listed the 15 superseded runs; rows now removed):
REM rerun campaign F m_cal 2/4/10 via job 05 (complete runs reused), then E6. Written by Claude 2026-11-30.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\13_rerunF_E6.log"
set "ST=%PRJ%\jobs\13_rerunF_E6.status"
echo RUNNING job05 rerun F > "%ST%"
echo ==== Job 13 started %DATE% %TIME% ==== > "%LOG%"
call "%PRJ%\jobs\05_campaign_EFG.cmd"
findstr /b /c:"DONE" "%PRJ%\jobs\05_campaign_EFG.status" >nul
if errorlevel 1 goto fail_campaign
echo ---- E6 (pipeline on copies, analysis) %DATE% %TIME% ---- >> "%LOG%"
echo RUNNING E6 > "%ST%"
"%PY%" -u scripts\step14_e6.py --writeback --analyse --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail_e6
echo ==== Job 13 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail_campaign
echo ==== Job 13 FAILED in job 05 %DATE% %TIME% (see jobs\05_campaign_EFG.log) ==== >> "%LOG%"
echo FAILED campaign > "%ST%"
exit /b 1
:fail_e6
echo ==== Job 13 FAILED in E6 %DATE% %TIME% ==== >> "%LOG%"
echo FAILED E6 > "%ST%"
exit /b 1
