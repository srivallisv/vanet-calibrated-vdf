@echo off
REM Job 26 - after job 25: hardware benchmark on the quiet laptop, Step 17 analyses, paper artifacts, commit, audit, tag results-v2, backup.
REM Written by Claude 2026-12-01. Keep the laptop idle during the first 5 minutes (benchmark).
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\26_after_rebuild.log"
set "ST=%PRJ%\jobs\26_after_rebuild.status"
set PYTHONHASHSEED=42
echo RUNNING hwbench > "%ST%"
echo ==== Job 26 started %DATE% %TIME% ==== > "%LOG%"
"%PY%" -W ignore -u scripts\step17_hw_benchmark.py laptop >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo RUNNING analyses > "%ST%"
"%PY%" -W ignore -u scripts\step17_analyses.py --token --lq --revocation --seedboot --fprbound >> "%LOG%" 2>&1
if errorlevel 1 goto fail
"%PY%" -W ignore -u scripts\step14_e5_overhead.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo RUNNING step15 > "%ST%"
"%PY%" -W ignore -u scripts\step15_paper_artifacts.py --boot 1000 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
"%PY%" -W ignore -u scripts\make_graphical_abstract.py >> "%LOG%" 2>&1
echo RUNNING commit > "%ST%"
git checkout -- sim/routes.rou.xml >> "%LOG%" 2>&1
git add -A src scripts tests config.yaml docs jobs/*.cmd results paper_artifacts models models_superseded_linkable_2026-12-01 data/manifest.csv data/calibration_constants.json data/split_manifest.csv data/class_weights.json >> "%LOG%" 2>&1
git commit -m "D17: unlinkable profile token, VDF specification and benchmark, review analyses; all results rebuilt" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
echo RUNNING audit > "%ST%"
"%PY%" -W ignore -u scripts\step16_audit.py >> "%LOG%" 2>&1
set AUD=%ERRORLEVEL%
git add results/step16_audit.json >> "%LOG%" 2>&1
git commit -m "Step 16 audit report (D17)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
if "%AUD%"=="0" git tag -f results-v2 >> "%LOG%" 2>&1
git push backup main --tags -f >> "%LOG%" 2>&1
robocopy "%PRJ%\paper_artifacts" "E:\VANET_Journal_backup_files\paper_artifacts" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
robocopy "%PRJ%\results" "E:\VANET_Journal_backup_files\results" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
robocopy "%PRJ%\docs" "E:\VANET_Journal_backup_files\docs" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
if not "%AUD%"=="0" goto auditfail
echo ==== Job 26 finished %DATE% %TIME% (audit passed) ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:auditfail
echo ==== Job 26 finished %DATE% %TIME% - AUDIT HAS FAILURES ==== >> "%LOG%"
echo DONE_WITH_AUDIT_FAILURES > "%ST%"
exit /b 1
:fail
echo ==== Job 26 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
pause
exit /b 1
