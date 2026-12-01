@echo off
REM Job 18 - Step 15: generate every paper table and figure (1,000 bootstrap resamples), then commit and back up.
REM ~20-30 min. Written by Claude 2026-12-01.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\18_step15_artifacts.log"
set "ST=%PRJ%\jobs\18_step15_artifacts.status"
echo RUNNING > "%ST%"
echo ==== Job 18 started %DATE% %TIME% ==== > "%LOG%"
"%PY%" -W ignore -u scripts\step15_paper_artifacts.py --boot 1000 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo RUNNING commit > "%ST%"
git add paper_artifacts scripts/step15_paper_artifacts.py scripts/step14_e1_full.py docs/decisions.md jobs/17_step15_inputs.cmd jobs/17b_partB_eps150.cmd jobs/18_step15_artifacts.cmd results/step14_E1 results/step14_E5 >> "%LOG%" 2>&1
git add -f results/step14B_sybil_eps150.csv results/step14B_blackhole_eps150.csv results/step14B_full_eps150.csv results/step14B_summary_eps150.json results/step14B_sybil_wilcoxon_eps150.csv results/step14B_blackhole_wilcoxon_eps150.csv results/step14B_full_wilcoxon_eps150.csv >> "%LOG%" 2>&1
git commit -m "Step 15 paper artifacts (D15.1); E1 completed (F14.11), idle inference (F14.10b), Part B eps grid to 150 m (F14.12)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
git push backup main >> "%LOG%" 2>&1
robocopy "%PRJ%\paper_artifacts" "E:\VANET_Journal_backup_files\paper_artifacts" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
robocopy "%PRJ%\results" "E:\VANET_Journal_backup_files\results" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
echo ==== Job 18 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 18 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
