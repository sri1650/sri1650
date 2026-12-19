# Capsule v0.3: energy and fresh feedback

Prepared 9 December 2026. 3,024 navigation runs: 144 development and 2,880 fresh tests across 240 paired worlds.

## Main result

Periodic + sleep versus Periodic 2 Hz met the energy screen in 5/5 planned-restoration or nonpersistent families.
Periodic + sleep versus Fixed 20 Hz met the energy screen in 4/5 planned-restoration or nonpersistent families.
Deadline + sleep versus Periodic + sleep met the energy screen in 0/5 planned-restoration or nonpersistent families.
Deadline + sleep versus Fixed 20 Hz met the energy screen in 0/5 planned-restoration or nonpersistent families.

The simple periodic-sleep baseline is therefore essential to the interpretation. The extra adaptive scheduling is not assumed to improve the tradeoff. All statements below describe this illustrative model. They are not clinical acceptance limits or a PhD admission prediction.

## Observer PID: primary fresh cohort

| Family | Fixed 20 Hz RMSE | Energy-only RMSE | Deadline RMSE | Periodic 2 Hz RMSE | Periodic + sleep RMSE | Deadline + sleep RMSE |
|---|---:|---:|---:|---:|---:|---:|
| Prolonged marginal power | 4.21 mm | 9.63 mm | 4.17 mm | 4.17 mm | 4.10 mm | 4.08 mm |
| Power and radio loss | 4.25 mm | 4.41 mm | 4.25 mm | 5.15 mm | 5.29 mm | 4.21 mm |
| Costly, slow startup | 4.01 mm | 4.06 mm | 4.00 mm | 4.03 mm | 4.02 mm | 4.01 mm |
| Changing electrical demand | 4.18 mm | 4.16 mm | 4.16 mm | 4.25 mm | 4.22 mm | 4.14 mm |
| Lost recovery feedback | 12.77 mm | 13.38 mm | 8.86 mm | 8.49 mm | 5.36 mm | 4.88 mm |
| Persistent low power | 37.46 mm | 41.92 mm | 39.79 mm | 39.36 mm | 21.92 mm | 36.38 mm |

## Periodic + sleep versus fixed 20 Hz: paired outcomes

| Family | Median energy saving | Median RMSE change | 95% bootstrap interval, change | Final holds, candidate / comparator | Energy screen |
|---|---:|---:|---|---|---|
| Prolonged marginal power | 70.4% | -0.053 mm | -0.105 to -0.032 mm | 40/40 / 40/40 | Met |
| Power and radio loss | 77.5% | +1.112 mm | +0.922 to +1.411 mm | 38/40 / 40/40 | Not met |
| Costly, slow startup | 71.3% | +0.004 mm | -0.038 to +0.081 mm | 40/40 / 40/40 | Met |
| Changing electrical demand | 74.1% | +0.038 mm | -0.005 to +0.094 mm | 40/40 / 36/40 | Met |
| Lost recovery feedback | 76.3% | -7.358 mm | -7.615 to -7.104 mm | 39/40 / 40/40 | Met |
| Persistent low power | 66.4% | -15.470 mm | -18.108 to -13.158 mm | 0/40 / 0/40 | Met |

## Isolate sleep at the same 2 Hz cadence

| Family | Paired energy saving vs awake 2 Hz | Paired RMSE change | Final holds, sleeping / awake | Energy screen |
|---|---:|---:|---|---|
| Prolonged marginal power | 62.7% | -0.031 mm | 40/40 / 40/40 | Met |
| Power and radio loss | 63.1% | +0.012 mm | 38/40 / 39/40 | Met |
| Costly, slow startup | 53.8% | -0.002 mm | 40/40 / 40/40 | Met |
| Changing electrical demand | 66.7% | +0.000 mm | 40/40 / 39/40 | Met |
| Lost recovery feedback | 59.8% | -2.816 mm | 39/40 / 40/40 | Met |
| Persistent low power | 48.4% | -17.873 mm | 0/40 / 0/40 | Met |

Persistent stress: 0/480 runs passed final holding across all twelve methods. A relative energy screen can pass when both compared methods fail the task; it must not be described as successful control.

The deadline itself helped the marginal-power case: compared with energy-only adaptation, observer PID had a median paired RMSE change of -5.502 mm and final holds increased from 23/40 to 40/40. This is a tracking result, separate from the sleep-energy comparison.

The screen was fixed before fresh outcomes: median paired electronics saving at least 10%, median paired RMSE penalty no more than 0.5 mm, and final-holding-rate decrease no more than 5 percentage points. All three must hold. It is descriptive, not a formal non-inferiority test. Intervals describe the selected synthetic parameter distribution.

## What the model actually adds

- Four costed operating modes: awake, startup, scheduled sleep, brownout/unavailable.
- Sleep retains a timer and state at 0.5 mW nominal. No fresh electrical measurement is available during sleep or startup.
- Every successful wake pays a separate transition debit and startup idle load. Actual startup and costs are uncertain; the scheduler only knows nominal values. The periodic policies share a nominal 2 Hz schedule, but startup can delay realised sends.
- A deadline follows paid local transmissions. Failed attempts do not refresh it. Radio loss can still leave the external observer uninformed.
- The PID/MPC controller, observer and confidence rules are unchanged from v0.2. Hidden pose, future harvest and remote covariance are excluded from the scheduler.
- Common random worlds are indexed by physical time; all twelve methods share each draw and actual parameter set.

## Power-budget result

At nominal 2 Hz, continuously awake sensing requires 27.4 mW. Ideal periodic sleep requires 7.35 mW: 0.225 mJ sleep retention + 1 mJ wake transition + 1.25 mJ startup idle + 1.2 mJ packet per 0.5 s cycle. This is a conditional cycle calculation, not a measured capsule requirement. It includes no extra awake dwell. The nominal energy crossover is 11.01 Hz; above it, repeated wake costs remove the saving.

A 0.5 s sent interval with 0.05 s latency gives 0.55 s peak receiver age when no packet is lost; two consecutive lost packets raise that bound to 1.55 s. The study does not assume receiver acknowledgements. Average-power balance alone cannot ensure sufficient stored energy at a wake or transmission.

## Verification and limits

- 35 automated checks; see results/verification.json for exact outcome.
- Maximum absolute event energy-balance residual: 2.260e-12 J.
- Command force violations: 0; command increment violations: 0.
- 951,892 optimizer calls, 0 numerical failures, 0 inaccurate statuses and 3 observed 50 ms timing misses. Largest per-run 99th percentile: 5.340 ms. Host timing is not a real-time hardware guarantee.
- Brownout/unavailable mode also includes a refused scheduled wake below the restart threshold; it does not always mean the voltage crossed the lower brownout threshold.
- External actuation is not debited from onboard energy. Gap and orientation are prescribed; no tissue/contact/thermal or measured coil model is included.
- The unchanged telemetry-only energy forecast assumes awake operation. Its intervals are diagnostic and uncalibrated under new sleep modes; it does not drive control.
- The adaptive power filter retains its v0.2 coefficient per awake observation. Sleep spaces those observations farther apart, increasing its effective wall-clock lag. Periodic sleep does not depend on that adaptive filter.
- Persistent low power is a finite-horizon stress test. It is not guaranteed in advance to fail every policy, and final holding does not establish sustained operation.
- AI-assisted implementation and analysis are disclosed. Local reproduction and a personally explained sensitivity experiment remain the next user tasks.

## Files and next step

Open Capsule_Explorer_v03.html or Capsule_v03_Technical_Report.pdf. Reproduce with `python run_study.py`; outputs go to reproductions/full. See README.md and USER_GUIDE.md for Mac commands and a controlled contribution experiment.

## Primary references

1. University of Sheffield. Insigneo vacancies, C3.5-ELE-Damian: wireless control and power delivery for surgical capsules. Accessed 9 December 2026. https://sheffield.ac.uk/insigneo/vacancies
2. Leong AS, Dey S, Quevedo DE (2018). Transmission scheduling for remote state estimation and control with an energy harvesting sensor. Automatica 91:54-60. DOI 10.1016/j.automatica.2018.01.027. https://mural.maynoothuniversity.ie/id/eprint/13289/
3. Murliky L et al. (2022). Tracking and Dynamic Tuning of a Wireless Powered Endoscopic Capsule. Sensors 22:6924. DOI 10.3390/s22186924. https://www.mdpi.com/1424-8220/22/18/6924
4. Boyd et al. (2026). A Wirelessly Powered Robotic Capsule Chain for Large Volume GI Liquid Sampling. ICRA. DOI 10.1109/ICRA57385.2026.11696917. https://eprints.whiterose.ac.uk/id/eprint/248529/
5. Sinopoli B et al. (2004). Kalman Filtering With Intermittent Observations. IEEE Transactions on Automatic Control 49(9):1453-1464. DOI 10.1109/TAC.2004.834121. https://web.eng.ucsd.edu/~massimo/Papers_files/Kalman.pdf
6. OSQP documentation. Model Predictive Control example. Used as numerical implementation background; the study uses its own declared model and constraints. https://osqp.org/docs/examples/mpc.html
