@echo off
REM Job 20 - after job 19: regenerate all paper artifacts (incl. E7), commit, then the Step 16 audit
REM (checksums of all datasets, identical regeneration, traceability), tag the release state. ~40 min.
REM Written by Claude 2026-12-01.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\20_step16_audit.log"
set "ST=%PRJ%\jobs\20_step16_audit.status"
echo RUNNING step15 > "%ST%"
echo ==== Job 20 started %DATE% %TIME% ==== > "%LOG%"
"%PY%" -W ignore -u scripts\step15_paper_artifacts.py --boot 1000 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo RUNNING commit > "%ST%"
git add -A paper_artifacts scripts src docs tests jobs/*.cmd results config.yaml versions.txt requirements.txt data/manifest.csv >> "%LOG%" 2>&1
git commit -m "Step 15 artifacts with E7; Step 16 audit script and REPRODUCE.md (D16.1)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
echo RUNNING audit > "%ST%"
"%PY%" -W ignore -u scripts\step16_audit.py >> "%LOG%" 2>&1
set AUD=%ERRORLEVEL%
git add results/step16_audit.json >> "%LOG%" 2>&1
git commit -m "Step 16 audit report" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
if "%AUD%"=="0" git tag -f results-v1 >> "%LOG%" 2>&1
git push backup main --tags >> "%LOG%" 2>&1
robocopy "%PRJ%\paper_artifacts" "E:\VANET_Journal_backup_files\paper_artifacts" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
robocopy "%PRJ%\results" "E:\VANET_Journal_backup_files\results" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
robocopy "%PRJ%\docs" "E:\VANET_Journal_backup_files\docs" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
if not "%AUD%"=="0" goto auditfail
echo ==== Job 20 finished %DATE% %TIME% (audit passed) ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:auditfail
echo ==== Job 20 finished %DATE% %TIME% - AUDIT HAS FAILURES, see results\step16_audit.json ==== >> "%LOG%"
echo DONE_WITH_AUDIT_FAILURES > "%ST%"
exit /b 1
:fail
echo ==== Job 20 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
