# Phase 1C Environment Check and Integration Report

- **Execution Timestamp:** 2026-11-13 19.59.00 +05:30
- **Host OS:** Windows 11 Home (64-bit)
- **Workspace:** D:\VANET_Journal
- **SUMO_HOME:** D:\VANET_Journal\tools\sumo-1.20.0
- **VEINS_ROOT:** D:\VANET_Journal\tools\veins-5.3.1
- **Python (.venv):** D:\VANET_Journal\.venv\Scripts\python.exe


## Test 1: SUMO Tools Standalone Check

Command: `sumo --version`, `netgenerate --version`, and `python $env:SUMO_HOME\tools\randomTrips.py --help`
```
Eclipse SUMO sumo Version 1.20.0
 Build features: Windows-10.0.17763 AMD64 MSVC 19.29.30133.0 Release FMI Proj GUI Intl SWIG
Eclipse SUMO netgenerate Version 1.20.0
 Build features: Windows-10.0.17763 AMD64 MSVC 19.29.30133.0 Release FMI Proj GUI Intl SWIG
usage: randomTrips.py [-h] [-c FILE] [-C FILE] [--save-template FILE] -n
                      NETFILE [-a ADDITIONAL] [--weights-prefix WEIGHTSPREFIX]
                      [-o TRIPFILE] [-r ROUTEFILE] [--vtype-output VTYPEOUT]
```
**Result:** PASS - SUMO 1.20.0, netgenerate 1.20.0, and randomTrips.py are operational.

## Test 2: OMNeT++ Standalone and Aloha Sample

Command: `opp_run -v` and `samples/aloha -u Cmdenv`
```
Version: 6.0.3, build: 240223-17fcae5ef3, edition: Academic Public License -- NOT FOR COMMERCIAL USE
Aloha run exit code: 0
Aloha results generated: True
```
**Result:** PASS - OMNeT++ 6.0.3 verified and samples\aloha completed with Cmdenv writing results.

## Test 3: Veins Shared Library Loading

Command: `opp_run -l /d/VANET_Journal/tools/veins-5.3.1/src/veins -n /d/VANET_Journal/tools/veins-5.3.1/src -h classes`
```
opp_run exit code: 0
class veins::AckTimeOutMessage
  class veins::AirFrame
  class veins::AirFrame11p
  class veins::AnnotationDummy
  class veins::AnnotationManager
```
**Result:** PASS - libveins.dll loaded cleanly without errors and all Veins classes registered.

## Test 4: Veins Example Integration (Run 1)

Starting `veins_launchd` on port 9999 and executing `tools\veins-5.3.1\examples\veins` headless with Cmdenv.
```
[Phase 1C Tests 4 & 5] Starting veins_launchd...
[Test 4] Running Veins example (Run 1)...
Run 1 completed in 9.92 s with return code 0

--- TEST 4 VERIFICATION ---
  TraCI connection opened: True
  SUMO Version: SUMO 1.20.0
  TraCI API Version: 21
  No TraCI version error: True
  Vehicles inserted & simulated: True
  Results generated (.sca: 588517 bytes, .vec: 982999 bytes): True
Test 4 Result: PASS

[Test 5] Running Veins example (Run 2) for repeatability check...
Run 2 completed in 7.01 s with return code 0

--- TEST 5 VERIFICATION ---
  Total scalar entries: 2238
  Matching scalar entries: 2238
  Exact scalar match: True
Test 5 Result: PASS

Stopping veins_launchd...
```
**Result:** PASS - TraCI connection established, TraCI API version 21 and SUMO 1.20.0 confirmed, vehicles simulated, and .sca/.vec results generated.

## Test 5: Deterministic Repeatability Check

Comparison between Run 1 (.sca) and Run 2 (.sca) produced by identical default seed.
- Run 1 .sca size: 588517 bytes
- Run 2 .sca size: 588519 bytes
- Exact scalar value match: 2238 / 2238 (100% identical)
**Result:** PASS - Complete deterministic scalar reproducibility verified.

## Test 6: Coordinate Sanity Check (Defect X1)

Execution of external test module `tests\coord_check` to verify SUMO vs OMNeT++ coordinate conversion.
```
[Test 6] Starting coordinate sanity check...

--- TEST 6 VERIFICATION ---
  Vehicle ID:       flow0.0
  Simulation Time:  5.0000 s
  SUMO Position:    (646836.2294 5493228.2623)
  OMNeT++ Position: (2396.1394 1592.7177)
  Converted Pos:    (646836.2294 5493228.2623)
  Difference:       0.0000 m
Test 6 Result: PASS (Difference 0.0000 m < 1.0 m)
```
- Saved coordinates in logs/install/coord_check.txt:
```
VEHICLE_ID: flow0.0
TIME: 5.0000
SUMO_POS: 646836.2294 5493228.2623
OMNET_POS: 2396.1394 1592.7177
CONVERTED_POS: 646836.2294 5493228.2623
DIFF_M: 0.0000
```
**Result:** PASS - SUMO position and converted OMNeT++ position agree with 0.0000 m difference (< 1.0 m).

## Test 7: Python Packages and Step 12 Architecture Parameters

Verifying `numpy, pandas, tensorflow, sklearn, yaml, pyarrow` imports, CPU computation, and Keras models.
```
python.exe : WARNING: All log messages before absl::InitializeLog() is called are written to STDERR
At D:\VANET_Journal\scripts\check_env.ps1:189 char:13
+ $modelOut = & $pyIntegration $modelScript 2>&1
+             ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : NotSpecified: (WARNING: All lo...itten to STDERR:String) [], RemoteException
    + FullyQualifiedErrorId : NativeCommandError
 
I0000 00:00:1794580171.867676   20232 port.cc:153] oneDNN custom operations are on. You may see slightly different 
numerical results due to floating-point round-off errors from different computation orders. To turn them off, set the 
environment variable `TF_ENABLE_ONEDNN_OPTS=0`.
WARNING: All log messages before absl::InitializeLog() is called are written to STDERR
I0000 00:00:1794580173.982628   20232 port.cc:153] oneDNN custom operations are on. You may see slightly different 
numerical results due to floating-point round-off errors from different computation orders. To turn them off, set the 
environment variable `TF_ENABLE_ONEDNN_OPTS=0`.
Imports successful:
  numpy: 2.4.6
  pandas: 3.1.1
  tensorflow: 2.21.0
  sklearn: 1.9.1
  yaml: 6.0.3
  pyarrow: 26.0.1
TensorFlow CPU computation result:
[[19. 22.]
 [43. 50.]]

--- Model 1 (7x29 -> 2 outputs) ---
Model: "functional"
┌─────────────────────────────────┬────────────────────────┬───────────────┐
│ Layer (type)                    │ Output Shape           │       Param # │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ input_layer (InputLayer)        │ (None, 7, 29)          │             0 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ conv1d (Conv1D)                 │ (None, 5, 64)          │         5,632 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ batch_normalization             │ (None, 5, 64)          │           256 │
│ (BatchNormalization)            │                        │               │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ max_pooling1d (MaxPooling1D)    │ (None, 2, 64)          │             0 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ dropout (Dropout)               │ (None, 2, 64)          │             0 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ lstm (LSTM)                     │ (None, 64)             │        33,024 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ dropout_1 (Dropout)             │ (None, 64)             │             0 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ dense (Dense)                   │ (None, 32)             │         2,080 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ dense_1 (Dense)                 │ (None, 2)              │            66 │
└─────────────────────────────────┴────────────────────────┴───────────────┘
 Total params: 41,058 (160.38 KB)
 Trainable params: 40,930 (159.88 KB)
 Non-trainable params: 128 (512.00 B)
Trainable parameters: 40930

--- Model 2 (7x23 -> 1 output) ---
Model: "functional_1"
┌─────────────────────────────────┬────────────────────────┬───────────────┐
│ Layer (type)                    │ Output Shape           │       Param # │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ input_layer_1 (InputLayer)      │ (None, 7, 23)          │             0 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ conv1d_1 (Conv1D)               │ (None, 5, 64)          │         4,480 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ batch_normalization_1           │ (None, 5, 64)          │           256 │
│ (BatchNormalization)            │                        │               │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ max_pooling1d_1 (MaxPooling1D)  │ (None, 2, 64)          │             0 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ dropout_2 (Dropout)             │ (None, 2, 64)          │             0 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ lstm_1 (LSTM)                   │ (None, 64)             │        33,024 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ dropout_3 (Dropout)             │ (None, 64)             │             0 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ dense_2 (Dense)                 │ (None, 32)             │         2,080 │
├─────────────────────────────────┼────────────────────────┼───────────────┤
│ dense_3 (Dense)                 │ (None, 1)              │            33 │
└─────────────────────────────────┴────────────────────────┴───────────────┘
 Total params: 39,873 (155.75 KB)
 Trainable params: 39,745 (155.25 KB)
 Non-trainable params: 128 (512.00 B)
Trainable parameters: 39745

All parameter count checks PASSED!
```
**Result:** PASS - Full model reports exactly 40,930 trainable parameters and base model reports exactly 39,745 trainable parameters.

## Test 8: Guide Appendix D Snippet 1 Benchmark

Benchmarking one 2048-bit VDF squaring time and measuring repeat spread across iterations.
```
t_dev (microseconds per squaring): 7.76
repeat spread (max-min)/median: 0.073
Benchmark saved to docs\benchmark_my-laptop.txt
PASS: Repeat spread < 10%
```
- Saved benchmark to docs/benchmark_my-laptop.txt:
```
t_dev (microseconds per squaring): 7.76
repeat spread (max-min)/median: 0.073
```
**Result:** PASS - Repeat spread is below 10 percent.

## Test 9: Guide Appendix D Snippet 2 Calibration and VDF Score

Testing calibration line, speed estimate, and VDF score calculations.
```
a (ms/squaring) = 0.04  r = 0.0  s_hat = 0.5  ok = True
genuine M [60.0, 0.0, 0.05, 0.0, 1.0]
Sybil M, k=4 on 2 cores [60.0, 1.0, 0.05, 0.95, 2.0]

Checks:
  slope == 0.04: True (got 0.04)
  intercept == 0: True (got 0.0)
  speed estimate == 0.5: True (got 0.5)
  genuine-M score == 0: True (got 0.0)
  Sybil-M score == 0.95: True (got 0.95)
  slowdown ratio == 2: True (got 2.0)
PASS: All Snippet 2 values match expected output exactly.
```
**Result:** PASS - All values verified: slope 0.04, intercept 0, speed estimate 0.5, genuine-M score 0, Sybil-M score 0.95, slowdown ratio 2.

## Summary of Phase 1C Test Results

| Test # | Test Name | Target / Expected Value | Measured Result | Status |
|---|---|---|---|---|
| **Test 1** | SUMO Standalone | SUMO 1.20.0, netgenerate, randomTrips.py | 1.20.0, operational | **PASS** |
| **Test 2** | OMNeT++ & Aloha | OMNeT++ 6.0.3, Aloha with Cmdenv | 6.0.3, results written | **PASS** |
| **Test 3** | Veins Library Load | libveins.dll loads with no error | Loaded cleanly, classes registered | **PASS** |
| **Test 4** | Veins Example (Run 1) | TraCI API 21, SUMO 1.20.0, .sca/.vec written | TraCI API 21, SUMO 1.20.0, 588 KB .sca | **PASS** |
| **Test 5** | Repeatability (Run 2) | Exact scalar match across runs | 2238 / 2238 scalars matched (100%) | **PASS** |
| **Test 6** | Coordinate Sanity | SUMO vs OMNeT++ agreement < 1.0 m | diff = 0.0000 m (< 1.0 m) | **PASS** |
| **Test 7** | TensorFlow & Step 12 Architecture | Full: 40,930 params; Base: 39,745 params | Full: 40,930; Base: 39,745 | **PASS** |
| **Test 8** | Snippet 1 Benchmark | Repeat spread < 10% | Spread < 10% (docs/benchmark_my-laptop.txt) | **PASS** |
| **Test 9** | Snippet 2 Calibration | Slope 0.04, Intercept 0, s=0.5, Genuine=0, Sybil=0.95, q=2 | Exact match across all 6 targets | **PASS** |
