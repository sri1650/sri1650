# Verification and validation matrix

**Status: numerical and CAD geometry checks; initial Fusion thermal study. No fabrication or physical testing. See REV_B_closeout.md.**

| Requirement | Verification method | Current status |
|---|---|---|
| Steady-state radial energy balance residual < 1e-7 W | Automated check | Pass |
| Pressure loss agrees with Hagen–Poiseuille in laminar straight-tube limit | Automated check | Pass |
| Expansion recovers zero and uniform-temperature limits | Automated check | Pass |
| Selected insulation radial loss lower than baseline | Automated check | Pass (model only) |
| Ten valid non-overlapping STEP solids | Re-import, B-rep validity and Boolean checks | Pass |
| Editable, named Fusion components and imported geometry | Open STEP in Fusion, inspect assembly and record screenshot | Pass (user import evidence) |
| Reduced-order thermal and gravity beam FE | Mesh refinement, exact solution, balance checks | Pass (20 checks overall) |
| Fusion thermal correlation | Compare with matching shell-free radial model | Open; 44.61 K discrepancy |
| Actual thermal field and support stresses | Qualified CAE with material data, contacts, end losses, convergence and sensitivity | Pending |
| Sliding support travel and interference in hot state | Detailed joint design and displacement-envelope check | Pending |
| Test rig physical build, safe operation, performance and durability | Independent qualified design review and approved validation facility | Not undertaken |

## Proposed experimental evidence (professional facility only)
Record asset ID, drawing revision, calibration status, environmental conditions, test operator, timestamp, sensor location, raw readings and deviations. Compare steady-state measured surface-temperature profiles and heat-loss estimates to the model using uncertainty bands. Compare displacement against predicted free growth, and pressure difference against an appropriate validated flow model. Evaluate residuals and revise assumptions; do not substitute simulation for experimental evidence. Specific operating procedures and acceptance safety limits are intentionally not supplied: the design is not approved for construction or operation.
