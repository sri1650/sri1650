# Compliant Contact Force Control

Force control for a robotic catheter surrogate under changing compliance and target motion. The 60 paired held-out trials reveal a useful operating envelope: gain scheduling reduced force RMSE by 32.9% and 24.3% for 45 and 75 N/m stiffness, respectively, while aggregate RMSE was 7.8% higher than fixed PI.

**Methods:** reproducible model-based computational experiments with synthetic conditions, paired baselines and explicit validation boundaries.

## Run

Python 3 with NumPy and Matplotlib is required. The shipped outputs were generated using the versions in `requirements.txt`.

```bash
pip install -r requirements.txt
python run.py
```

To keep existing results separate:

```bash
python run.py --output rerun
```

The script contains numerical assertions and writes CSV, JSON and PNG output. Run time depends on machine speed. Random seeds are fixed.

## Model and controller

A virtual catheter tip position x follows a bounded actuator velocity with a first-order lag. The target position y is a deterministic two-component sinusoid with scenario-dependent amplitude, phases and frequency. For compression d = x - y > 0, simulated force is max(0, k*d + c*(v - y_dot)); for separation it is zero. A smooth transition in k occurs at 5.6 s. The 12-second model uses a 10 ms time step, and the first two seconds are excluded from the primary metric to distinguish the approach phase from contact regulation.

The controller receives noisy tip and target displacement observations and a noisy, intermittently unavailable force measurement, not the true stiffness, velocity or exact force. Two matched controllers use the same filtered force signal, position/velocity observer, feedforward target velocity, actuator speed saturation, integral conditioning and conservative missing-measurement/over-force logic. The scheduled variant updates an approximate stiffness estimate from compression and force while a simple identifiability/confidence rule enables adaptation. Its proportional and integral velocity-feedback gains scale with nominal versus estimated stiffness. The fixed controller does not use this estimate. Both use the same nominal values. This is gain scheduling, not a certified impedance or safety controller.

A 12-case development set is used to tune each controller independently over the same small 12-candidate proportional/integral grid. The development score combines force RMSE with contact-loss fraction, guard exceedance and small command effort penalties. Both selected Kp = 0.1 m/(s N) and Ki = 0, so the deployed variants are proportional feedback even though PI candidates were evaluated. Both selected the largest tested Kp; this is a finite-grid preliminary comparison, not evidence of globally optimal tuning.

The frozen gains are used on a separate 60-case held-out set with wider stiffness, damping, actuator lag, target frequency, noise and dropout distributions. Each method receives identical disturbances and sensor corruption for each case. The primary metric is per-case force RMSE, averaged across 60 pairs. A paired nonparametric bootstrap with 5,000 fixed-seed replicates quantifies scenario-sampling uncertainty, not real-world uncertainty. Secondary metrics include force MAE, contact loss (simulated force at or below 0.01 N), peak force, fraction of time within 20% of the reference, force above the illustrative guard, speed-command RMS and guard activity. The same eight independent sensitivity scenarios are reused across six constant stiffness values, five noise levels and five dropout durations. The figure uses the first held-out case rather than a selected favourable example; grey shading denotes approach/warmup, purple bands denote unavailable force observations, and the vertical dashed line marks the synthetic stiffness change.

## Executed results

| Metric | Fixed gain | Scheduled gain |
| --- | ---: | ---: |
| Mean force RMSE | 0.13537 N | 0.14593 N |
| Median force RMSE | 0.08655 N | 0.09280 N |
| Mean time within 20% of reference | 67.68% | 65.67% |
| Mean contact loss fraction | 1.33% | 1.77% |
| Mean time above illustrative bench guard | 1.82% | 1.94% |
| Mean command RMS | 0.01663 m/s | 0.01672 m/s |

The scheduled controller gave lower force RMSE in 22/60 paired held-out cases and a **7.80% higher** average RMSE overall. The mean paired difference (fixed minus scheduled) was -0.01056 N; the paired scenario-bootstrap 95% interval was [-0.01758, -0.00363] N.

The constant-stiffness sensitivity sweep illustrates the tradeoff: scheduled gain reduced average RMSE by 32.94% at 45 N/m and 24.25% at 75 N/m, but increased it by 35.04% at 250 N/m and 56.51% at 340 N/m (eight matched simulated scenarios per setting). No broad superiority is established. One possible next research question is how impedance or gain scheduling should respond to varying material stiffness and motion without losing high-stiffness disturbance rejection, especially when measurements are delayed or noisy. That explanation remains a hypothesis, not a demonstrated causal finding.

## Outputs

- `run.py`: executable study, calibration/tuning, testing, sensitivity, plotting and QA.
- `requirements.txt`: versions used for the execution.
- `results.json`: metrics, development settings, sensitivity summaries, assumptions, software and QA.
- `development_scenarios.csv` and `development_grid.csv`: tuning cases and per-controller candidate means.
- `heldout_trials.csv`: 120 controller-case rows (60 matched pairs).
- `sensitivity_trials.csv`: 256 rows (16 different parameter settings x 8 pairs x 2 controllers).
- `sensitivity_summary.csv`: mean RMSE and paired wins per setting.
- `example_scenario.csv`, `trace_fixed.csv`, `trace_scheduled.csv`: diagnostic time series, including true simulated stiffness and its online estimate.
- `contact_control.png`: six-panel figure containing held-out trace, stiffness-estimator diagnostic, paired test results and all sensitivity sweeps.

## QA and limitations

Assertions passed for contact law, actuator bounds, nonnegative finite results, confidence limits, separate development/test seeds, deterministic replay, matched target and corrupted observations, exact recomputation of the primary metric, complete row counts and finite sensitivity results. The PNG was visually inspected.

The scalar viscoelastic plant omits actual flexible catheter geometry, force transmission/friction model detail, nonlinear tissue material, blood flow, magnetic actuation, sensor calibration drift, and multi-axis interaction. No clinical or laboratory data were used. Position measurement and reference force sensing are idealised assumptions and require experimental feasibility assessment. The confidence value is a heuristic adaptation weight, not calibrated predictive uncertainty. The high and low stiffness regimes are hypothetical engineering test conditions. The paired bootstrap interval is conditional on this synthetic distribution. This project neither validates a hardware system nor establishes a clinically protective force constraint. The guard is deliberately limited by sensing delay, dropout and plant response.

## Proposed next stage

