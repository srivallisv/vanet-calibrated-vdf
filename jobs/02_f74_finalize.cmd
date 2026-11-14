@echo off
REM ==========================================================================
REM Job 02 - Finalize F7.4 (dither 0.50 adopted, D7.7): regenerate the V0
REM baseline, re-run the official evaluation, run all tests, commit, tag,
REM and back up to E:. Written by Claude. Takes about 5-10 minutes.
REM Progress: jobs\02_f74_finalize.log   Status: jobs\02_f74_finalize.status
REM ==========================================================================
setlocal
cd /d "%~dp0.."
set "PRJ=%CD%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\02_f74_finalize.log"
set "ST=%PRJ%\jobs\02_f74_finalize.status"
echo RUNNING > "%ST%"
echo ==== Job 02 started %DATE% %TIME% ==== > "%LOG%"

echo ---- [1/5] Official F7.4c evaluation on standard run ids (dither 0.50) ---- >> "%LOG%"
"%PY%" scripts\evaluate_step07_f74c.py --suffix "" --out step07_f74c_final >> "%LOG%" 2>&1
if errorlevel 1 goto fail

echo ---- [2/5] Step 7 evaluation + V0 baseline regeneration ---- >> "%LOG%"
"%PY%" scripts\run_step07_evaluation.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail

echo ---- [3/5] Full test suite ---- >> "%LOG%"
"%PY%" -m pytest -q >> "%LOG%" 2>&1
if errorlevel 1 (echo TESTS FAILED - see log >> "%LOG%" & echo TESTS_FAILED > "%ST%")

echo ---- [4/5] Commit and tag ---- >> "%LOG%"
git add -A >> "%LOG%" 2>&1
git commit -m "F7.4 resolved: adopt dither_range 0.50 (D7.7), D7.8 not adopted, F7.7 sigma clipping removed, F7.8; standard runs = dither 0.50; V0 baseline regenerated" >> "%LOG%" 2>&1
git tag -f f74-resolved-dither050 >> "%LOG%" 2>&1

echo ---- [5/5] Backup to E: ---- >> "%LOG%"
if exist "E:\VANET_Journal_backup" (
  git push --mirror "E:\VANET_Journal_backup" >> "%LOG%" 2>&1
  robocopy "%PRJ%\docs" "E:\VANET_Journal_backup_files\docs" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
  robocopy "%PRJ%\results" "E:\VANET_Journal_backup_files\results" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
  robocopy "%PRJ%\data" "E:\VANET_Journal_backup_files\data" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
  robocopy "%PRJ%\logs" "E:\VANET_Journal_backup_files\logs" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
) else (
  echo E:\VANET_Journal_backup not found - backup skipped >> "%LOG%"
)
echo ==== Job 02 finished %DATE% %TIME% ==== >> "%LOG%"
findstr /C:"TESTS_FAILED" "%ST%" >nul || echo DONE > "%ST%"
exit /b 0

:fail
echo ==== Job 02 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
