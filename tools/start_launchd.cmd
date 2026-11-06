@echo off
rem tools\start_launchd.cmd - Starts veins_launchd with project venv Python and SUMO binary
set "WORKSPACE=D:\VANET_Journal"
call "%WORKSPACE%\tools\env.cmd"
echo Starting veins_launchd on port 9999...
"%WORKSPACE%\.venv\Scripts\python.exe" "%WORKSPACE%\tools\veins-5.3.1\bin\veins_launchd" -vv -c "%WORKSPACE%\tools\sumo-1.20.0\bin\sumo.exe"

