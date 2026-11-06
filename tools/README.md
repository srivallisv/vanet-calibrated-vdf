# Toolchain Rebuild Instructions

This directory contains the self-contained toolchain for the VANET C1+C2 project.
All installer archives are stored offline in `tools\_downloads\` to allow full offline rebuilds.

## Directory Structure
- `tools\_downloads\`: Official offline zip archives for OMNeT++ 6.0.3, SUMO 1.20.0, and Veins 5.3.1.
- `tools\sumo-1.20.0\`: Extracted SUMO 1.20.0 binaries and libraries.
- `tools\omnetpp-6.0.3\`: Extracted and compiled OMNeT++ 6.0.3 with bundled MinGW toolchain.
- `tools\veins-5.3.1\`: Extracted and compiled Veins 5.3.1 framework.
- `tools\env.ps1`: Session environment configuration script for PowerShell.
- `tools\env.cmd`: Session environment configuration script for Command Prompt.
- `tools\env.sh`: Session environment configuration script for MinGW/MSYS2 Bash.
- `tools\omnet_bash.cmd`: Wrapper executing non-interactive commands in OMNeT++ MSYS2/MinGW environment.
- `tools\start_launchd.cmd`: Script to start `veins_launchd` with SUMO 1.20.0.

## Step-by-Step Rebuild from `tools\_downloads\`

1. **Extract SUMO 1.20.0:**
   ```powershell
   tar -xf tools\_downloads\sumo-win64-1.20.0.zip -C tools\
   ```

2. **Extract OMNeT++ 6.0.3:**
   ```powershell
   tar -xf tools\_downloads\omnetpp-6.0.3-windows-x86_64.zip -C tools\
   ```
   - Unpack bundled MinGW toolchain non-interactively:
     ```cmd
     cd tools\omnetpp-6.0.3\tools
     7za x -aos -y -owin32.x86_64 opp-tools-win32-x86_64-mingw64-toolchain.7z && del opp-tools-win32-x86_64-mingw64-toolchain.7z
     7za x -aos -y -owin32.x86_64\opt\mingw64 opp-tools-win32-x86_64-mingw64-dependencies.7z && del opp-tools-win32-x86_64-mingw64-dependencies.7z && win32.x86_64\opt\mingw64\bin\qtbinpatcher.exe --qt-dir=win32.x86_64\opt\mingw64
     ```

3. **Configure and Build OMNeT++ 6.0.3:**
   - In `tools\omnetpp-6.0.3\configure.user`, set `WITH_OSG=no` and `WITH_OSGEARTH=no`.
   - Build using the non-interactive MSYS2 bash wrapper:
     ```cmd
     tools\omnet_bash.cmd "cd /d/VANET_Journal/tools/omnetpp-6.0.3 && ./configure && make -j4"
     ```

4. **Extract and Build Veins 5.3.1:**
   ```powershell
   tar -xf tools\_downloads\veins-5.3.1.zip -C tools\
   Rename-Item tools\veins-veins-5.3.1 veins-5.3.1
   ```
   - Build in the OMNeT++ MSYS2 environment:
     ```cmd
     tools\omnet_bash.cmd "cd /d/VANET_Journal/tools/veins-5.3.1 && ./configure && make -j4"
     ```

5. **Python Virtual Environment:**
   ```powershell
   & "C:\Users\SRIVALLI\AppData\Local\Programs\Python\Python311\python.exe" -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```
