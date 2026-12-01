@echo off
REM Job 19 - E7: tune R4's risk weight on validation, then test once (D14.12). ~7 h, resumable (rerun to continue).
REM Keep the laptop awake and plugged in. Written by Claude 2026-12-01.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\19_e7_router_tuning.log"
set "ST=%PRJ%\jobs\19_e7_router_tuning.status"
echo RUNNING > "%ST%"
echo ==== Job 19 started %DATE% %TIME% ==== >> "%LOG%"
"%PY%" -W ignore -u scripts\step14_e7_router_tuning.py --tune --test --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
git add scripts/step14_e7_router_tuning.py docs/decisions.md jobs/19_e7_router_tuning.cmd results/step14_E7 >> "%LOG%" 2>&1
git commit -m "E7 router risk-weight tuning (D14.12)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
git push backup main >> "%LOG%" 2>&1
echo ==== Job 19 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 19 FAILED %DATE% %TIME% (rerun to resume) ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
