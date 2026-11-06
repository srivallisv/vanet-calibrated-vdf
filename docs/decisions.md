# Project Decisions Log

| Decision ID | Description | Justification / Context | Status |
|---|---|---|---|
| D0.1 | From-scratch mode implementation | No conference-paper code was available. V0 is a reimplementation from the paper's description, so absolute numbers may differ from the conference paper. | ADOPTED |
| D0.2 | Offline simulation pipeline | Simulation only logs events. Detection, trust, blacklisting, and routing run offline in Python in chronological order. | ADOPTED |
| D0.3 | OMNeT++ build configuration | `WITH_OSG=no` and `WITH_OSGEARTH=no` in `configure.user` to avoid unnecessary 3D graphics library dependencies on Windows. | ADOPTED |
| D0.4 | Single configuration authority | All parameters strictly managed in `config.yaml` based on Appendix A. No hard-coding. | ADOPTED |
| D0.5 | OMNeT++ version selection | OMNeT++ changed from 6.0.2 (named in the Guide) to 6.0.3 because the Veins 5.3.1 download page lists 6.0.3, not 6.0.2, as working. | ADOPTED |
| D0.6 | Non-interactive MinGW toolchain extraction | The OMNeT++ toolchain was unpacked non-interactively with `7za.exe` and `qtbinpatcher.exe` instead of the interactive first run of `mingwenv.cmd`. Exact commands run in `tools\omnetpp-6.0.3\tools`: <br>1. `7za.exe x -aos -y -owin32.x86_64 opp-tools-win32-x86_64-mingw64-toolchain.7z && del opp-tools-win32-x86_64-mingw64-toolchain.7z`<br>2. `7za.exe x -aos -y -owin32.x86_64\opt\mingw64 opp-tools-win32-x86_64-mingw64-dependencies.7z && del opp-tools-win32-x86_64-mingw64-dependencies.7z`<br>3. `win32.x86_64\opt\mingw64\bin\qtbinpatcher.exe --qt-dir=win32.x86_64\opt\mingw64` | ADOPTED |
