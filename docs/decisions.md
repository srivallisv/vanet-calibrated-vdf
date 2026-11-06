# Project Decisions Log

| Decision ID | Description | Justification / Context | Status |
|---|---|---|---|
| D0.1 | From-scratch mode implementation | No conference-paper code was available. V0 is a reimplementation from the paper's description, so absolute numbers may differ from the conference paper. | ADOPTED |
| D0.2 | Offline simulation pipeline | Simulation only logs events. Detection, trust, blacklisting, and routing run offline in Python in chronological order. | ADOPTED |
| D0.3 | OMNeT++ build configuration | `WITH_OSG=no` and `WITH_OSGEARTH=no` in `configure.user` to avoid unnecessary 3D graphics library dependencies on Windows. | ADOPTED |
| D0.4 | Single configuration authority | All parameters strictly managed in `config.yaml` based on Appendix A. No hard-coding. | ADOPTED |
| D0.5 | OMNeT++ version selection | OMNeT++ changed from 6.0.2 (named in the Guide) to 6.0.3 because the Veins 5.3.1 download page lists 6.0.3, not 6.0.2, as working. | ADOPTED |
