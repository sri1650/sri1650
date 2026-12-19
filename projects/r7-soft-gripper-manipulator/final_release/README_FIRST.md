# R7 FINAL WORKING 7-DOF / 7 mm Gripper Package

This is the clean reproducible path that avoids every failed updater and native-joint script.

## What is in this package

- `01_R7BuildGeometry` — creates a NEW eight-component R7 arm from scratch with two 7.0 mm-web compliant fingers.
- `02_R7KinematicProof` — the controller that already passed seven independent physical occurrence-transform checks in Fusion (`7/7`).
- `models` — a reference STEP assembly, final finger STEP, and preview image.
- `docs` — final validation summary and quantitative FEA measurements.

## Run from scratch in Fusion 360

### A. Generate the model

1. Extract this ZIP.
2. Fusion: `Utilities -> Scripts and Add-Ins -> + -> Add from device`.
3. Select the **inner folder** `01_R7BuildGeometry`.
4. Select `R7BuildGeometry` and click **Run**.
5. Expected success dialog:
   - Native component groups: 8
   - Final 7 mm finger bodies: 2
   - Native Fusion joint creation: intentionally skipped
6. Save the new document as `R7_Soft_Arm_Clean_7DOF_7mm_FINAL`.

### B. Validate motion

1. Add the **inner folder** `02_R7KinematicProof` through Scripts and Add-Ins.
2. Keep the newly generated model active and run `R7KinematicProof`.
3. Required first-run result:
   - Seven independent 0.5-degree transform checks: **7/7**
   - Verified pose now applied: **BENT**
   - Final finger web: **7.0 mm**
4. Run the same script again.
5. Required second-run result:
   - Seven independent 0.5-degree transform checks: **7/7**
   - Verified pose now applied: **HOME**
6. Save, then export `.f3d` and `.step`.

## Important engineering wording

The model uses deterministic seven-axis forward kinematics and verified occurrence transforms. The native Fusion joint solver is not claimed as validated for this generated assembly.

The 7 mm finger FEA uses a provisional E25 Mooney-Rivlin sensitivity material, not measured printed-TPU data.
