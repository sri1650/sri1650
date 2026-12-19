# Magnetic Capsule Tracking

Longitudinal tracking under variable magnetic coupling, contact resistance and intermittent position measurements. Across 48 paired held-out conditions, disturbance-compensated gain scheduling reduced mean tracking RMSE from 1.908 to 1.236 mm (35.2%), with a 3.5% increase in command RMS.

**Methods:** reproducible model-based computational experiments with synthetic conditions, paired baselines and explicit validation boundaries.

## Question

Can gain scheduling and a disturbance estimate improve longitudinal position tracking, relative to a tuned fixed conversion PID, when a surrogate capsule experiences changing magnetic coupling, contact resistance and interrupted position measurements? The research decision is not solely tracking error: effort, contact-load proxy, and deterioration under stronger disturbances must also be reported.

## Reproduce

Use Python 3.12 (tested with 3.12.16):
```bash
pip install -r requirements.txt
python run.py
```

All results are written to `results/`; use `python run.py --out <directory>` to reproduce elsewhere. No network, hardware, proprietary data or third-party code required at runtime after dependency installation.

## Model and controllers

The capsule is represented by longitudinal position x [mm] and velocity v [mm/s]. A signed bounded abstract command u represents actuator effort, not coil current. With |u| ≤ 1, the surrogate acceleration is

```text
dx/dt = v
dv/dt = B*g(t)*u - c*v - 8*mu(t)*L(t)*tanh(v/0.9) + d(t)
L(t) = preload(t) + 0.42*g(t)*abs(u)
g(t) = clip(distance_ratio(t)^(-4) * cos(alignment(t)), 0.22, 1.65)
B = 85 mm/s² per unit command; c = 5.5/s
```

The dipole-like distance scaling is a heuristic sensitivity model, not a measured field map. `L` is dimensionless contact-load proxy, not newtons or a tissue injury threshold. Friction is a smooth signed drag approximation (no static stick-slip, actual orientation dynamics, deformable wall mechanics or coupled electromagnetic geometry); disturbance terms and all parameters are illustrative. Integration is semi-implicit Euler at 25 ms. The reference follows a smooth 0→42→16 mm trajectory (22 s) with two holds.

All three controllers use position-only noisy measurements, the same type of three-state linear Kalman observer (position, velocity and unknown lumped acceleration disturbance), the same time-varying noisy synthetic gain proxy in the prediction step, the same reference feedforward, bounded actuator and conditional antiwindup. Shared random streams provide identical exogenous noise, coupling and availability for each paired trial; observed position values differ because simulated trajectories differ. The true hidden coupling and true position are available only in the simulated plant/measurement generation and scoring, not as direct controller inputs.

- **PID:** fixed conversion from desired acceleration to command; positional integral and estimated velocity error; no disturbance cancellation.
- **Gain scheduled PID:** same control structure, but converts desired acceleration using a causal low-pass gain estimate.
- **Disturbance compensated:** gain scheduled PID plus cancellation of the observer's lumped acceleration disturbance estimate and a confidence-dependent operational command cap (depends on observer position variance and measurement age). This cap is not a clinical safety boundary.

Each method selects its own three feedback gains from exactly the same 12-point grid using eight development seeds, minimising mean position RMSE + 0.18 mm × command RMS. The best gains are frozen before any held-out simulation. The confidence cap and observer settings are pre-specified, not tuned on held-out results. This comparison tests the combined alternate policy, not independent ablations of the cap and disturbance correction. All final trials use the same fixed reference.

## Test protocol

- Development: 8 seeds (1100–1107) with mild/moderate variable coupling, contact, noise and a brief pose outage. All 12 gain combinations for each of the three methods evaluated.
- Held-out: 12 distinct seeds (2200–2211) for each of four stress families (coupling, contact, sensing, combined), yielding **48 paired cases / 144 trajectories**. Stress changes include larger source-distance/alignment variation, changing contact and transient external disturbance, larger sensing noise, bias in the gain proxy, and random plus fixed blackouts. Every predeclared trial scored; no case excluded. The plot illustrates first combined trial seed 2200, selected by index, not performance.
- Sensitivity: 4 new seeds (3300–3303), gain proxy multiplicative biases −25%, 0%, +25%, and blackout duration multipliers 0, 1 and 1.5 (random missing data retained); **36 independent paired cases / 108 trajectories**, all gain settings frozen.
- Metrics: per-trial time-series tracking RMSE and MAE [mm], 95th-percentile absolute error [mm], last-two-seconds hold MAE, command RMS and time integral of squared command (normalised effort only, not energy), load proxy p95 and maximum, full command saturation and confidence-limited fraction. Aggregate figures are means of per-trial metrics.
- QA assertions: disjoint development/test seeds; exact deterministic replay of the first combined case; every held-out pair has all three methods and matching common exogenous summary values; all simulation arrays finite; commands bounded. Independent output checks are recorded in `results/qa.json`.

## Results and interpretation

Across all 48 held-out pairs, mean position RMSE was **1.908 mm for PID, 1.426 mm for gain scheduled PID and 1.236 mm for disturbance compensation** (35.2% lower vs PID and 13.3% lower vs scheduled). The alternate policy had lower trial RMSE than PID in 48/48 cases and scheduled PID in 37/48. Combined-stress means were 4.100, 3.330 and 3.117 mm respectively: all methods deteriorated under combined stress. Mean final hold MAE was 0.381, 0.255 and 0.181 mm.

Performance is not a free improvement: mean command RMS increased from 0.4835 to 0.5005 and mean dimensionless p95 load proxy from 1.015 to 1.025 relative to PID. A 25% underestimation of coupling yielded sensitivity RMSE 4.313 mm for the alternate policy versus 4.296 mm for gain scheduling alone. Across independent sensitivity cases, the alternate policy's mean RMSE rose from 4.359 mm at no scheduled blackouts to 4.613 mm at 1.5× blackout duration (other stress factors remain). These limitations are why reporting only average tracking improvement is insufficient.

## Output files

- `results/results.png`: example position/measurement availability, all held-out results, independent gain-bias sensitivity.
- `results/development.csv`: all candidate-grid mean development metrics.
- `results/heldout_trials.csv`, `results/heldout_summary.csv`, `results/paired_comparison.csv`: all 144 held-out trajectories' metrics, aggregate by stress family and paired deltas.
- `results/sensitivity_trials.csv`: all 108 sensitivity-run metrics.
- `results/example_trace.csv`: complete time series for first combined-stress example, all three policies.
- `results/summary.json`: numerical results and software/seed details generated by execution.

## Extension to laboratory work

