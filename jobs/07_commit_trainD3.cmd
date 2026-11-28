@echo off
REM Job 07 - commit today's work, back up, then train the E2 D3 model (CNN-LSTM, 23 inputs). Written by Claude 2026-11-28.
set "PRJ=D:\VANET_Journal"
cd /d "%PRJ%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\07_commit_trainD3.log"
set "ST=%PRJ%\jobs\07_commit_trainD3.status"
echo RUNNING commit > "%ST%"
echo ==== Job 07 started %DATE% %TIME% ==== > "%LOG%"
git add docs results scripts src tests jobs/06_partB_fair.cmd jobs/07_commit_trainD3.cmd data/manifest.csv >> "%LOG%" 2>&1
git commit -m "Step 14 Part B rebuilt (D14.3, F14.4, F14.5), job-04 runner fixes (D14.5), E2/E3 evaluation script (D14.4); superseded Part B results archived" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01CSbG69c7FUy2Ddn22r1z77" >> "%LOG%" 2>&1
git push backup main --tags >> "%LOG%" 2>&1
git push backup step14-efg >> "%LOG%" 2>&1
git log --oneline -1 >> "%LOG%" 2>&1
echo RUNNING train-d3 > "%ST%"
"%PY%" -u scripts\step14_e2_e3.py --train-d3 --threads 4 >> "%LOG%" 2>&1
if errorlevel 1 goto fail
echo ==== Job 07 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0
:fail
echo ==== Job 07 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED > "%ST%"
exit /b 1
