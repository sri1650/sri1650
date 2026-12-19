# Fault-Aware Servo Actuator Control

Model-based fault detection and bounded control accommodation for a flexible electromechanical servo. The 480-run paired evaluation compares nominal PID, encoder redundancy, and residual-based compensation. Combined-fault tracking RMSE fell from 0.336 to 0.018 rad (94.6% vs fixed PID; 56.0% vs redundancy alone). Load-step RMSE decreased 53.6% and torque-loss RMSE decreased 72.3%. The experiment uses a controlled numerical plant, not physical fault tests or a certified safety controller.

## Run locally

From the extracted project directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python simulate.py --n 20 --test-start 3200
```

Results are saved automatically to `results/`. Optional focused regression checks: `python -m unittest -v test_simulate.py`.

## What is implemented

- Two rotational inertias joined by a torsion spring and damper, with viscous and smooth Coulomb friction; a torque-constant servo with a first-order controlled-current loop.
- No real motor catalogue or measured plant data: all plant values, virtual sensors, disturbances and fault magnitudes are illustrative. Real parameters vary modestly by seed, whereas the monitor uses fixed nominal values.
- A matched nominal PID + feedforward baseline, a redundancy-only PID comparator, and a fault-aware PID with bounded load and torque-effectiveness compensation.
- Each policy uses the same reference, plant parameters, fault onset/severity, sensor noise draws and current limit within a seed. The baseline observes missing primary measurements, suspends position tracking, and applies simulated velocity damping rather than continuing with a stale position. This is not a certified stop.
- Independent virtual backup encoder assumed healthy, plus noisy motor position, motor/load velocity, current and angular acceleration measurements. A primary encoder dropout is directly observable; the encoder discrepancy monitor cannot uniquely identify the faulty sensor without additional assumptions.
- Nominal motor and load torque balance residuals integrated over a causal 120 ms window, encoder disagreement, high-pass acceleration RMS feature, threshold persistence, and accommodation latched for the rest of a run once a sustained alarm is observed; fault recovery is not modelled.
- No injected fault type, onset, true torque effectiveness, true external load or true position is given to the estimator/controller (apart from the observable missing-sensor validity flag). Truth is logged and used only for simulation/scoring. 
- Fixed calibration seeds 1100–1111. Twelve healthy calibration runs set the thresholds (pooled 99.9th percentile x 1.25, with stated fixed floors). The initial development iteration used seeds 2200–2219; final evaluation uses fresh 3200–3219 with three controllers and eight scenarios = 480 runs. Different scenarios share nuisance seeds and are not independent field observations.
- 1 ms versus 2 ms noise-free timestep sensitivity checks for healthy/combined cases, six controller/case comparisons, plus unit/regression checks on additional seeds. 
- Position RMSE is computed from true simulated load position relative to the desired trajectory after fault onset, or after 0.5 seconds in healthy trials. Baseline dropout RMSE measures interrupted tracking after position-command suspension rather than continued control accuracy. Copper-loss proxy is nominal R times integral of measured current squared, not total real energy.

## Outputs

- `results/configuration.json`: parameters, thresholds, seeds, versions.
- `results/per_trial_metrics.csv`: one row per test run (480 data rows at default settings).
- `results/summary.csv`: scenario means, 95% paired percentile bootstrap intervals for PID minus fault-aware RMSE, comparison with redundancy-only. These intervals describe variation over the chosen synthetic seeds only.
- `results/traces/`: 10 ms exported traces for the prespecified first test seed (3200), the combined-fault case in this repository; all 24 policy/scenario traces regenerate with the command above; scoring uses the full 2 ms traces, not downsampled exports. Primary position has NaN only when unavailable.
- `results/timestep_sensitivity.csv`: numerical sensitivity of RMSE, not a formal solver convergence proof.
- `results/*.png`: comparison and diagnostic plots. Orange areas in diagnostic feature plots indicate active threshold alarms.
- `test_simulate.py`: reproducibility, nominal-policy equivalence, dropout response, matched trials and bounded actuation checks.

## Limitations and interpretation

The prototype operates on a synthetic plant assumed to be structurally similar to the monitor; it does not establish real-world reliability, robustness against unknown faults, or originality. Vibration alerts can be triggered by load or control transients, so this is anomaly detection rather than validated unique fault isolation. The vibration-only scenario has no active vibration mitigation. The redundant encoder is assumed healthy; the encoder drift/dropout tracking improvement is attributable to redundant sensing, not the torque residual algorithm. A lab plan must include safe test equipment and independent experiments. Control study is open-loop in terms of maintenance scheduling: it does not predict remaining useful life or quantify service life.

Relevant modelling background: University of Michigan CTMS, DC Motor Position: Simulink Modeling; MathWorks, Flexible Shaft; Sensors (2023), *From Corrective to Predictive Maintenance—A Review of Maintenance Approaches for the Power Industry*, DOI 10.3390/s23135970. Parameter values are original assumptions, not taken from these sources.
