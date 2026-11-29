@echo off
REM Job 11 - after job 10's smoke test failed: commit the m_cal fallback fix (D14.7), rebuild, rerun the smoke test,
REM and only if every check passes run campaigns E, F, G (job 05). Written by Claude 2026-11-29.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\11_fix_smoke_EFG.log"
set "ST=%PRJ%\jobs\11_fix_smoke_EFG.status"
echo RUNNING commit > "%ST%"
echo ==== Job 11 started %DATE% %TIME% ==== > "%LOG%"
git add sim/FogNode.cc scripts/smoke_efg_check.py docs/decisions.md jobs/10_merge_build_EFG.cmd jobs/11_fix_smoke_EFG.cmd >> "%LOG%" 2>&1
git commit -m "Fix m_cal=2 fallback (sigma_fleet is relative) and m_cal=4 validity; corrected sandbag smoke check (D14.7)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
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
echo ==== Job 11 finished %DATE% %TIME% (see jobs\05_campaign_EFG.log) ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail_build
echo ==== Job 11 FAILED at simulator build %DATE% %TIME% ==== >> "%LOG%"
echo FAILED build > "%ST%"
exit /b 1
:fail_smoke
echo ==== Job 11 FAILED at smoke test %DATE% %TIME% (campaign not started) ==== >> "%LOG%"
echo FAILED smoke > "%ST%"
exit /b 1
