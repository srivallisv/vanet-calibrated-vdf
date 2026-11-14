@echo off
REM ==========================================================================
REM Job 01 - F7.4c: rebuild simulation library, dithering sweep, evaluation.
REM Written by Claude. Double-click to run. Takes about 30-40 minutes.
REM Progress: jobs\01_f74c_dither.log   Status: jobs\01_f74c_dither.status
REM Does NOT change data\calibration_constants.json (decision comes later).
REM ==========================================================================
setlocal
cd /d "%~dp0.."
set "PRJ=%CD%"
set "PY=%PRJ%\.venv\Scripts\python.exe"
set "LOG=%PRJ%\jobs\01_f74c_dither.log"
set "ST=%PRJ%\jobs\01_f74c_dither.status"
echo RUNNING build > "%ST%"
echo ==== Job 01 started %DATE% %TIME% ==== > "%LOG%"
if exist "%PRJ%\.git\stale-index-lock-from-claude" del "%PRJ%\.git\stale-index-lock-from-claude"

echo ---- [1/4] Rebuild sim library ---- >> "%LOG%"
call "%PRJ%\tools\omnet_bash.cmd" "cd /d/VANET_Journal/sim && make MODE=release -j4" >> "%LOG%" 2>&1
if errorlevel 1 goto fail

call :sweep 0.20 ""
if errorlevel 1 goto fail
call :sweep 0.35 _d35
if errorlevel 1 goto fail
call :sweep 0.50 _d50
if errorlevel 1 goto fail

echo ---- [4/4] Commit ---- >> "%LOG%"
git add -A >> "%LOG%" 2>&1
git commit -m "F7.4c: rebuild sim, dither sweep (0.20/0.35/0.50) runs and evaluation; no decision yet" >> "%LOG%" 2>&1
echo ==== Job 01 finished %DATE% %TIME% ==== >> "%LOG%"
echo DONE > "%ST%"
exit /b 0

:sweep
set "VANET_DITHER_RANGE=%~1"
set "SUF=%~2"
echo RUNNING dither %~1 > "%ST%"
echo ---- dither_range %~1 (suffix %SUF%) ---- >> "%LOG%"
"%PY%" scripts\run_simulation.py --seed 1 --N 150 --rho 0 --scenario S0 --mix Mix-0 --p 0 --run-id s01_n150_r00_m0_aS0_p000%SUF% >> "%LOG%" 2>&1 || exit /b 1
"%PY%" scripts\run_simulation.py --seed 1 --N 150 --rho 0.20 --scenario mixed --mix Mix-0 --run-id s01_n150_r20_m0_aMIX_pMIX%SUF% >> "%LOG%" 2>&1 || exit /b 1
"%PY%" scripts\run_simulation.py --seed 1 --N 150 --rho 0.20 --scenario mixed --mix Mix-1 --run-id s01_n150_r20_m1_aMIX_pMIX%SUF% >> "%LOG%" 2>&1 || exit /b 1
"%PY%" scripts\run_simulation.py --seed 1 --N 150 --rho 0.20 --scenario mixed --mix Mix-2 --run-id s01_n150_r20_m2_aMIX_pMIX%SUF% >> "%LOG%" 2>&1 || exit /b 1
"%PY%" scripts\recompute_calibration_constants.py s01_n150_r00_m0_aS0_p000%SUF% results\step07_f74c_constants%SUF%.json >> "%LOG%" 2>&1 || exit /b 1
"%PY%" scripts\evaluate_step07_f74c.py --suffix "%SUF%" --constants results\step07_f74c_constants%SUF%.json --out step07_f74c_recheck%SUF% >> "%LOG%" 2>&1 || exit /b 1
exit /b 0

:fail
echo ==== Job 01 FAILED %DATE% %TIME% ==== >> "%LOG%"
echo FAILED >> "%ST%"
exit /b 1
