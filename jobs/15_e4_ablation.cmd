@echo off
REM Job 15 - commit E6b + E4 code, then E4 ablation (D14.10): 7 new test simulations, FIX / no-confidence-weight
REM datasets, FIX windows, 5 retrained detectors, detection on 10 test seeds, routing. ~6 h. Resumable: just rerun.
REM Written by Claude 2026-11-30.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\15_e4_ablation.log"
set "ST=%PRJ%\jobs\15_e4_ablation.status"
echo RUNNING commit > "%ST%"
echo ==== Job 15 started %DATE% %TIME% ==== >> "%LOG%"
git add scripts/step14_e6b_undertime.py scripts/step14_e4_ablation.py docs/decisions.md jobs/13_rerunF_E6.cmd jobs/14_e6b_undertime.cmd jobs/15_e4_ablation.cmd results/step14_E6 results/step14_E6b >> "%LOG%" 2>&1
git commit -m "E6 results, E6b two-sided VDF check (D14.9, F14.7, F14.8), E4 ablation script (D14.10)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
git push backup main >> "%LOG%" 2>&1
echo RUNNING E4 > "%ST%"
"%PY%" -u scripts\step14_e4_ablation.py --all --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo ---- backup ---- >> "%LOG%"
robocopy "%PRJ%\results" "E:\VANET_Journal_backup_files\results" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
robocopy "%PRJ%\models" "E:\VANET_Journal_backup_files\models" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
echo ==== Job 15 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 15 FAILED %DATE% %TIME% (rerun the job to resume) ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
