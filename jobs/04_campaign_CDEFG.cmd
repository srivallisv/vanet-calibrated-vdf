@echo off
REM ==========================================================================
REM Job 04 - Simulation Campaigns C, D, E, F, G + Step 10 Dataset Generation
REM Double-click to run. Fully resumable if interrupted.
REM Progress: jobs\04_campaign_CDEFG.log   Status: jobs\04_campaign_CDEFG.status
REM ==========================================================================
setlocal
cd /d "%~dp0.."
set "PRJ=%CD%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\04_campaign_CDEFG.log"
set "ST=%PRJ%\jobs\04_campaign_CDEFG.status"

echo RUNNING pytest > "%ST%"
echo ========================================================================== >> "%LOG%"
echo ==== Job 04 started %DATE% %TIME% ==== >> "%LOG%"
echo ========================================================================== >> "%LOG%"

echo ---- [1/3] Pre-campaign pytest suite ---- >> "%LOG%"
"%PY%" -m pytest -q >> "%LOG%" 2>&1
if errorlevel 1 goto fail_tests

echo ---- [2/3] Campaigns C-G Simulation + Step 10 Dataset Pipeline ---- >> "%LOG%"
"%PY%" -u scripts\run_campaign_CDEFG.py >> "%LOG%" 2>&1
if errorlevel 1 goto fail_sim

echo ---- [3/3] Backup mirror to E: ---- >> "%LOG%"
if exist "E:\VANET_Journal_backup_files" (
  echo Backing up docs, results, data, and logs to E:\VANET_Journal_backup_files... >> "%LOG%"
  robocopy "%PRJ%\docs" "E:\VANET_Journal_backup_files\docs" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
  robocopy "%PRJ%\results" "E:\VANET_Journal_backup_files\results" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
  robocopy "%PRJ%\data" "E:\VANET_Journal_backup_files\data" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
  robocopy "%PRJ%\logs" "E:\VANET_Journal_backup_files\logs" /E /NFL /NDL /NJH /NJS >> "%LOG%" 2>&1
  echo Backup completed. >> "%LOG%"
) else (
  echo E:\VANET_Journal_backup_files not found - backup skipped >> "%LOG%"
)

echo ========================================================================== >> "%LOG%"
echo ==== Job 04 finished %DATE% %TIME% ==== >> "%LOG%"
echo ========================================================================== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0

:fail_tests
echo ==== Job 04 FAILED at pytest %DATE% %TIME% ==== >> "%LOG%"
echo FAILED tests > "%ST%"
exit /b 1

:fail_sim
echo ==== Job 04 FAILED at simulation %DATE% %TIME% ==== >> "%LOG%"
echo FAILED simulation > "%ST%"
exit /b 1

