@echo off
REM Job 17 - Step 15 inputs (D14.11): E1 pipeline FIX vs CAL on campaign B; Part B rerun with the trajectory eps grid
REM extended to 150 m (outputs with suffix _eps150, original results kept); E5 inference timing on an idle CPU.
REM ~1.5 h. Written by Claude 2026-12-01.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\17_step15_inputs.log"
set "ST=%PRJ%\jobs\17_step15_inputs.status"
echo RUNNING commit > "%ST%"
echo ==== Job 17 started %DATE% %TIME% ==== >> "%LOG%"
git add scripts/step14_e1_full.py scripts/step14_e5_overhead.py scripts/step14_e4_ablation.py scripts/step14_partB_fair.py docs/decisions.md jobs/16_e5_overhead.cmd jobs/17_step15_inputs.cmd results/step14_E1 results/step14_E4 results/step14_E5 >> "%LOG%" 2>&1
git commit -m "E4 results (F14.9), E5 overhead (F14.10), E1 re-verification script, trajectory eps grid to 150 m" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
git push backup main >> "%LOG%" 2>&1
echo RUNNING E5 inference > "%ST%"
"%PY%" -u scripts\step14_e5_overhead.py --inference --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo RUNNING E1 pipeline > "%ST%"
"%PY%" -u scripts\step14_e1_full.py --score --pipeline --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo RUNNING PartB eps150 > "%ST%"
copy /y "%PRJ%\models\baseline_vemisnet_fair.keras" "%PRJ%\scratch\baseline_vemisnet_fair_before_eps150.keras" >> "%LOG%" 2>&1
"%PY%" -u scripts\step14_partB_fair.py --threads 4 --out-suffix _eps150 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo ==== Job 17 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 17 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
