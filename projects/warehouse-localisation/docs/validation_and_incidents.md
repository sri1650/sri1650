# Engineering verification and fault investigation

## Requirements and verification

| ID | Requirement | Evidence / decision |
|---|---|---|
| R1 | No ground-truth leakage after initialisation | Tests alter reference and event labels and assert unchanged estimator trajectory; initial reference detached from scoring array. |
| R2 | Reject missing, repeated or stale scan timestamps | 200 ms age threshold, minimum valid returns, monotonic stamp; injected dropout/delay tests pass. Thresholds are illustrative and need site calibration. |
| R3 | Tolerate changing mapped objects | Paired warehouse simulation and recorded-scan corruption study; median benefit under clutter, not universal success. |
| R4 | Expose poorly observable geometry | Normalised Hessian eigenvalue ratio and overlap checks; restricted-view advisory emitted but drift and false accepts remain. |
| R5 | Document degraded operation and recovery | Prediction-only state on rejection, degraded latch, three consecutive accepted frames before return to continue; advisory-only. No commands issued. |
| R6 | Compare fairly | Full baseline and robust matcher share reference map/initialisation/odometry. Timestamp-gated baseline isolates stale-data rejection. Structural-only map ablation uses additional annotation and is rejected. |
| R7 | Reproducible evidence | Seeds, CSV logs, sample NPZs, source hashes, test output, recorded scan manifest, source downloader. |
| R8 | Evaluate real recorded trajectories against external reference | Adapter delivered, but actual archive unavailable and ingestion not executed. Outstanding. |

## Incident playbook: poor localisation after layout change

1. Preserve raw timestamps, scan frames, odometry, configuration and map revision before changing anything. Check dropped/repeated messages and age distribution. Do not reset clocks or silently retimestamp scans.
2. Plot scan endpoints over reference geometry using calibrated base-to-laser transform. Compare residual, overlap and observability; a low residual can be misleading in repeated aisles.
3. Compare timestamp-aware replay with unchanged map and baseline ICP. Test trim/robust loss separately. Record accepted and rejected frames and any available independent pose reference.
4. If discrepancy persists, inspect map changes, extrinsics and wheel slip hypotheses. Reject the hypothesis if the isolated change does not explain the evidence. Escalate when pose remains uncertain, before requesting any operational intervention.
5. Produce an incident ticket with software/configuration identifiers, timestamps, minimal replay trace, attempted mitigations, remaining risk and proposed independent-reference test. Never disable safety sensors or restart a real robot without authorisation and approved procedures.

## Observed negative results

- Structural-only reference map (development ablation): removing stock geometry causes weak overlap and large errors under wheel slip. Rejected; requires carefully maintained semantic map, not simply dropping points.
- Held-out aisle restriction: robust gating rejects measurement updates, allowing motion prediction to drift. A low-residual alias may still appear plausible. 143 accepted frames exceed 0.5 m error overall, so no safety or deployment claim.
- Recorded clean scans: standard point-to-point ICP beats trimmed point-to-line matching. An adaptive algorithm selection policy is a future investigation, not an evaluated improvement.
- Time-synchronisation ablation: timestamp checks account for most delayed-scan gain; mixed faults retain a meaningful robust-matcher gain. Do not attribute all improvement to robust fitting.

## Physical/operational qualification needed

Real site map and calibrated extrinsics; independent reference trajectories; clock drift and out-of-order replay; realistic motion distortion and dynamic obstacles; unfamiliar layout/generalisation; recovery availability and false accept/false alarm trade-off; controlled robot test with safety review; actual ROS2 and CAN integration; operator playbook review. The current code makes only offline estimates and advisories.
