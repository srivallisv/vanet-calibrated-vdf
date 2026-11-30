@echo off
REM Job 12 - fix vehicle-side m_cal (D14.8): commit, rebuild, smoke test (now also checks regular VDF answers),
REM rerun the 15 superseded campaign F runs (m_cal 2/4/10) via job 05 (complete runs are reused), then E6.
REM Written by Claude 2026-11-30.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\12_fix_mcal_rerunF_E6.log"
set "ST=%PRJ%\jobs\12_fix_mcal_rerunF_E6.status"
echo RUNNING commit > "%ST%"
echo ==== Job 12 started %DATE% %TIME% ==== > "%LOG%"
if exist "%PRJ%\jobs\05_campaign_EFG.log" copy /y "%PRJ%\jobs\05_campaign_EFG.log" "%PRJ%\jobs\05_campaign_EFG_first_pass.log" >> "%LOG%" 2>&1
git add sim/VehicleBeaconApp.cc sim/VehicleBeaconApp.h sim/VehicleBeaconApp.ned scripts/run_simulation.py scripts/smoke_efg_check.py scripts/step14_e6.py docs/decisions.md jobs/12_fix_mcal_rerunF_E6.cmd jobs/05_campaign_EFG_first_pass.log >> "%LOG%" 2>&1
git commit -m "Fix vehicle-side calibration length (mCal parameter, D14.8); smoke test checks regular VDF answers; E6 script" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
git push backup main >> "%LOG%" 2>&1
echo RUNNING build > "%ST%"
echo ---- rebuild simulator ---- >> "%LOG%"
call "%PRJ%\tools\omnet_bash.cmd" "cd /d/VANET_Journal/sim && make MODE=release -j4" >> "%LOG%" 2>&1
if errorlevel 1 goto fail_build
echo RUNNING smoke > "%ST%"
echo ---- smoke test ---- >> "%LOG%"
"%PY%" -u scripts\smoke_efg_check.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail_smoke
echo ==== smoke test passed, rerunning campaign F m_cal 2/4/10 via job 05 %DATE% %TIME% ==== >> "%LOG%"
echo RUNNING job05 rerun F > "%ST%"
call "%PRJ%\jobs\05_campaign_EFG.cmd"
findstr /b /c:"DONE" "%PRJ%\jobs\05_campaign_EFG.status" >nul
if errorlevel 1 goto fail_campaign
echo ---- E6 (pipeline on copies, analysis) %DATE% %TIME% ---- >> "%LOG%"
echo RUNNING E6 > "%ST%"
"%PY%" -u scripts\step14_e6.py --writeback --analyse --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail_e6
echo ==== Job 12 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail_build
echo ==== Job 12 FAILED at simulator build %DATE% %TIME% ==== >> "%LOG%"
echo FAILED build > "%ST%"
exit /b 1
:fail_smoke
echo ==== Job 12 FAILED at smoke test %DATE% %TIME% (nothing rerun) ==== >> "%LOG%"
echo FAILED smoke > "%ST%"
exit /b 1
:fail_campaign
echo ==== Job 12 FAILED in job 05 %DATE% %TIME% (see jobs\05_campaign_EFG.log) ==== >> "%LOG%"
echo FAILED campaign > "%ST%"
exit /b 1
:fail_e6
echo ==== Job 12 FAILED in E6 %DATE% %TIME% ==== >> "%LOG%"
echo FAILED E6 > "%ST%"
exit /b 1
