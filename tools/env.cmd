@echo off
rem tools\env.cmd - Environment setup for CMD session
set "WORKSPACE=D:\VANET_Journal"
set "OMNETPP_ROOT="
set "SUMO_HOME=%WORKSPACE%\tools\sumo-1.20.0"
set "VEINS_ROOT=%WORKSPACE%\tools\veins-5.3.1"
set "PATH=%WORKSPACE%\tools\sumo-1.20.0\bin;%WORKSPACE%\tools\omnetpp-6.0.3\bin;%WORKSPACE%\.venv\Scripts;%PATH%"

echo === VANET Environment Loaded (CMD) ===
echo WORKSPACE:    %WORKSPACE%
echo SUMO_HOME:    %SUMO_HOME%
echo OMNETPP_ROOT: %OMNETPP_ROOT% (cleared)
echo VEINS_ROOT:   %VEINS_ROOT%

