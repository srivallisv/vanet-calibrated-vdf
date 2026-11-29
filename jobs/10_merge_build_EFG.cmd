@echo off
REM Job 10 - conclude the step14-efg merge, rebuild the simulator, test, smoke-test E/F/G features,
REM and only if every check passes run campaigns E, F, G (job 05). Written by Claude 2026-11-29.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\10_merge_build_EFG.log"
set "ST=%PRJ%\jobs\10_merge_build_EFG.status"
echo RUNNING commit > "%ST%"
echo ==== Job 10 started %DATE% %TIME% ==== > "%LOG%"
git add config.yaml jobs/05_campaign_EFG.cmd scripts/run_campaign_EFG.py scripts/run_simulation.py sim/FogNode.cc sim/FogNode.h sim/FogNode.ned sim/VehicleBeaconApp.cc sim/VehicleBeaconApp.h src/attackers.py tests/test_step14_efg.py scripts/smoke_efg_check.py jobs/08_e2.cmd jobs/09_e3_after_D.cmd jobs/10_merge_build_EFG.cmd docs/decisions.md >> "%LOG%" 2>&1
git commit -m "Merge step14-efg (campaigns E/F/G features) with review fixes D14.6: m_cal=6 validity rule as in campaigns A-D, simulator path, EFG runner Step 10 calls; smoke test" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
git log --oneline -2 >> "%LOG%" 2>&1
git push backup main >> "%LOG%" 2>&1
echo RUNNING build > "%ST%"
echo ---- rebuild simulator ---- >> "%LOG%"
call "%PRJ%\tools\omnet_bash.cmd" "cd /d/VANET_Journal/sim && make MODE=release -j4" >> "%LOG%" 2>&1
if errorlevel 1 goto fail_build
echo RUNNING smoke > "%ST%"
echo ---- smoke test E/F/G features ---- >> "%LOG%"
"%PY%" -u scripts\smoke_efg_check.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail_smoke
echo ==== smoke test passed, starting campaigns E/F/G (job 05) %DATE% %TIME% ==== >> "%LOG%"
echo RUNNING job05 > "%ST%"
call "%PRJ%\jobs\05_campaign_EFG.cmd"
echo ==== Job 10 finished %DATE% %TIME% (see jobs\05_campaign_EFG.log) ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail_build
echo ==== Job 10 FAILED at simulator build %DATE% %TIME% ==== >> "%LOG%"
echo FAILED build > "%ST%"
exit /b 1
:fail_smoke
echo ==== Job 10 FAILED at smoke test %DATE% %TIME% (campaign not started) ==== >> "%LOG%"
echo FAILED smoke > "%ST%"
exit /b 1
