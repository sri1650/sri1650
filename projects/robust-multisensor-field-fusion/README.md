# Robust Multisensor Field Fusion

Causal fusion of asynchronous vector-field observations using innovation and age-aware covariance weighting. In 18 held-out scenarios, severe-fault RMSE decreased from 0.521 to 0.361 m/s (30.7%); nominal performance was comparable. Interval coverage is assessed alongside accuracy.

**Methods:** reproducible model-based computational experiments with synthetic conditions, paired baselines and explicit validation boundaries.

## Reproduce

Python 3.12, NumPy 2.3.5, Matplotlib 3.10.8. No internet or hardware is required after dependencies are installed.

```bash
python -m pip install -r requirements.txt
python run.py --output results
```


## Research question

Can a compact sequential vector-field estimate tolerate asynchronous observations with different measurement models, delayed delivery, intermittent bias, elevated noise and missing samples? More data may not always improve an estimate if some observations are unreliable.

## Simulation

- **Environment:** analytic, smoothly varying 2D velocity field over an illustrative 1 m × 1 m region, sampled for 100 seconds. Moving swirls, sinusoidal background and spatial travelling waves are generated independently of the estimator's basis. This is not computational fluid dynamics, and no physical-flow claim is made.
- **Observations:** two synthetic moving sensor modalities. A measures both field components directly every 0.32 s; B measures a scalar projection onto a varying direction every 0.49 s. Measurements have jitter, known position and orientation, Gaussian nominal noise (0.070 and 0.105 m/s respectively), delivery delays and random packet losses. Fault interval 36–62 s adds bias, raised noise, dropouts, sporadic outliers and delay. Nominal has ordinary noise/loss/delay only; mixed scales faults 1×; severe 2×.
- **Representation:** 25 normalised radial basis functions per component, 50 state coefficients total. For a point p and time t, the field is estimated using linear basis features, with each modality's own observation matrix. The state follows a random walk; covariance is propagated with elapsed time.
- **Baseline:** causal sequential Kalman-type linear update with shared process noise and fixed nominal sensor covariance. Observations available by time t only, in delivery order. Delayed acquisition samples are approximated as current-state observations.
- **Alternative:** same state, data, initial covariance and process noise, but measurement covariance is increased with observation age, and additionally inflated when the normalised innovation exceeds a development-selected threshold. This is a transparent heuristic weighting, not exact out-of-sequence filtering, latent calibration or a Gaussian process implementation.
- **Calibration and fair comparison:** development seeds 11, 29 and 53; held-out seeds 101, 107, 113, 127, 131, 137. Choose common process noise by the baseline mean RMSE on development nominal and mixed scenarios. Choose age/innovation settings using the same development cases, then freeze. Choose marginal variance floors per model on development by closeness to 95% scalar component interval coverage, and freeze. No test data are used to choose settings. Estimators consume identical event streams per seed and scenario; SHA-256 checks verify this. The analytic truth generating family is shared between development and test, but phases, trajectories, noises and packet losses differ by seed.
- **Evaluation:** every second on a 16×16 grid (256 points), after 20 s warm-up. Vector RMSE = sqrt(mean squared Euclidean field error). Report each seed's RMSE, then arithmetic average across seeds; SD describes variation across six seeds, not confidence intervals. Marginal 95% coverage is the fraction of individual scalar u and v components lying inside estimated mean ±1.96 SD. Marginal NLL is a Gaussian scoring rule for each component; no claim of joint or independent spatial calibration. Fault-window and first 10 seconds post-fault RMSE give a view of transient recovery.
- **Sensitivity:** three of the held-out seeds at half/double delays and half/double fault severity (frozen parameters), plus age-only and innovation-only ablations under mixed faults. The ablations use the selected shared dynamics but no separately fitted variance floor; coverage values for ablations are not calibrated for direct comparison. Report these sensitivity runs as descriptive, not independent statistical replication.

## Results (executed)

| Held-out condition | Baseline mean vector RMSE (m/s) | Robust mean (m/s) | Change | Robust wins |
|---|---:|---:|---:|---:|
| Nominal | 0.1861 | 0.1878 | 0.93% worse | 1/6 |
| Mixed fault | 0.3001 | 0.2559 | 14.75% lower | 6/6 |
| Severe fault | 0.5209 | 0.3607 | 30.75% lower | 6/6 |

| Held-out condition | Baseline nominal-95% marginal coverage | Robust coverage |
|---|---:|---:|
| Nominal | 99.81% | 99.22% |
| Mixed fault | 91.08% | 91.28% |
| Severe fault | 76.89% | 84.38% |

Robust weighting reduced vector RMSE in the mixed and severe cases but did not improve nominal performance and failed to achieve 95% interval coverage under severe faults. Mixed-fault RMSE within 36–62 s fell from 0.3783 to 0.3078 m/s; the following 10 s RMSE fell from 0.3541 to 0.3041 m/s. The three-seed sensitivity showed half-delay 0.3111→0.2622; double-delay 0.3251→0.2682; half-fault 0.2252→0.2189; double-fault 0.5673→0.3891 m/s. Under mixed faults in that subset, age-only yielded 0.2960, innovation-only 0.2641, and both 0.2651 m/s (baseline 0.3151). Hence the age term did not add benefit over innovation weighting for that subset.

QA: six held-out seeds × three conditions × two models = 36 test runs, plus 36 sensitivity/ablation runs. All observations were processed in causal delivery order with nonnegative delays, event pair hashes and counts matched, all available observations were consumed, and estimates/covariances remained finite with positive covariance at sampled checkpoints (minimum eigenvalue 0.00865). No held-out tuning.

## Limitations and next steps

The model assumes known sensor location/orientation, clocks and measurement geometry, a compact 2D field, ideal random-walk dynamics and simplified synthetic faults. It does not reconstruct arbitrary 3D flow fields, estimate pose or sensor extrinsics, address unknown dynamics with physics constraints, or implement exact asynchronous out-of-sequence processing. The severe conditions are deliberately more difficult; the estimator's Gaussian marginal uncertainty undercovers rare biased errors, despite development calibration. The development-optimal shared process noise and alternative settings hit the tested grid boundaries, so hyperparameter optimality cannot be claimed. Additional measurement models, realistic flow conditions, physically constrained priors, delay handling, uncertainty tests and out-of-distribution scenarios are future work. The small seed count and shared truth family limit generalisation. Timing values are workstation observations, not real-time deployment guarantees.


## Outputs

- `results/development.csv`: development parameter search.
- `results/development_calibration.csv`: uncertainty floor search.
- `results/heldout_metrics.csv`: per-seed per-condition metrics with event hash.
- `results/sensitivity.csv`: frozen-parameter sensitivity and ablations.
- `results/example_events.csv`, `results/example_timeseries.csv`, `results/example_field.csv`: auditable example with preselected seed 101, mixed fault.
- `results/metrics.json`, `results/qa.json`, `results/overview.png`: summary and graphic.
