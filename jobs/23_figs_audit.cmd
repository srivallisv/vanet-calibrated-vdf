@echo off
REM Job 23 - figures and tables for submission (D16.3); regenerate, commit, Step 16 audit, tag results-v1, backup. ~50 min.
REM Written by Claude 2026-12-01. Replaces job 22.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\23_figs_audit.log"
set "ST=%PRJ%\jobs\23_figs_audit.status"
echo RUNNING step15 > "%ST%"
echo ==== Job 23 started %DATE% %TIME% ==== > "%LOG%"
git checkout -- sim/routes.rou.xml >> "%LOG%" 2>&1
"%PY%" -W ignore -u scripts\step15_paper_artifacts.py --boot 1000 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo RUNNING commit > "%ST%"
git add -A paper_artifacts scripts docs jobs/*.cmd >> "%LOG%" 2>&1
git commit -m "Submission-quality figures and tables; deterministic PDFs (D16.2, D16.3)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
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
echo ==== Job 23 finished %DATE% %TIME% (audit passed) ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:auditfail
echo ==== Job 23 finished %DATE% %TIME% - AUDIT HAS FAILURES ==== >> "%LOG%"
echo DONE_WITH_AUDIT_FAILURES > "%ST%"
exit /b 1
:fail
echo ==== Job 23 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
