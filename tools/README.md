# Toolchain Rebuild Instructions

This directory contains the self-contained toolchain for the VANET C1+C2 project.
All installer archives are stored offline in `tools\_downloads\` to allow full offline rebuilds.

## Directory Structure
- `tools\_downloads\`: Official offline zip archives for OMNeT++, SUMO, and Veins.
- `tools\sumo-1.20.0\`: Extracted SUMO 1.20.0 binaries and libraries.
- `tools\omnetpp-6.0.2\`: Extracted and compiled OMNeT++ 6.0.2 with bundled MinGW toolchain.
- `tools\veins-5.3.1\`: Extracted and compiled Veins 5.3.1 framework.
- `tools\env.ps1`: Session environment configuration script for PowerShell.
- `tools\env.cmd`: Session environment configuration script for Command Prompt.
- `tools\env.sh`: Session environment configuration script for MinGW/MSYS2 Bash.

## Step-by-Step Rebuild from `tools\_downloads\`

1. **Extract SUMO 1.20.0:**
   ```powershell
   tar -xf tools\_downloads\sumo-win64-1.20.0.zip -C tools\
   ```
2. **Extract OMNeT++ 6.0.2:**
   ```powershell
   tar -xf tools\_downloads\omnetpp-6.0.2-windows-x86_64.zip -C tools\
   ```
3. **Configure and Build OMNeT++ 6.0.2:**
   - In `tools\omnetpp-6.0.2\configure.user`, set `WITH_OSG=no` and `WITH_OSGEARTH=no`.
   - Build using the non-interactive MSYS2 bash:
     ```cmd
     tools\omnet_bash.cmd "cd /d/VANET_Journal/tools/omnetpp-6.0.2 && ./configure && make -j12"
     ```
4. **Extract and Build Veins 5.3.1:**
   ```powershell
   tar -xf tools\_downloads\veins-5.3.1.zip -C tools\
   ```
   - In the OMNeT++ MSYS2 environment:
     ```cmd
     tools\omnet_bash.cmd "cd /d/VANET_Journal/tools/veins-5.3.1 && ./configure && make -j12"
     ```
5. **Python Virtual Environment:**
   ```powershell
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```

