# Capsule v0.4: wake cost, startup and useful feedback

9 December 2026. 1,701 completed simulations: 21 healthy reference runs and 1,680 sensitivity/context runs over 60 matched worlds. The numerical v0.3 engine and default configuration remain byte-identical.

## Findings with direct reference checks

- Doubling wake energy from 1 to 2 mJ increased healthy 40 s sleeping consumption from 0.2952 J to 0.3752 J: 0.0800 J, as predicted for 80 wakes.
- At 10 mJ wake energy, the healthy finite episode saved 7.47% versus awake periodic sensing. This loses the 10% energy margin while still potentially using less energy than awake operation.
- The nominal ideal 10% energy-saving boundary is 9.655 mJ (9.6535 mJ for the finite 40 s reference). Equal demand occurs at 11.025 mJ, outside the unchanged strict 11 mJ wake domain. That equal-demand point and 12 mJ are analytical-only.
- Actual startup 25 ms and 50 ms have equal healthy total consumption and send cadence: the earlier completion waits awake for the 50 ms clock. Slower startup changes actual measurement frequency.

## Healthy startup comparison

| Actual startup | Finite electronics energy | Paid packets | 95th complete send gap | Asymptotic predicted rate |
|---:|---:|---:|---:|---:|
| 25 ms | 0.2952 J | 81 | 0.50 s | 2.000 Hz |
| 50 ms | 0.2952 J | 81 | 0.50 s | 2.000 Hz |
| 100 ms | 0.3560 J | 73 | 0.55 s | 1.818 Hz |
| 200 ms | 0.4543 J | 62 | 0.65 s | 1.538 Hz |
| 400 ms | 0.5852 J | 48 | 0.85 s | 1.176 Hz |

## Two limits exposed by the uncertain-condition study

At 10 mJ wake energy, the power/radio group had a 10.41% median paired saving, with a 95% bootstrap interval of 6.19–14.87%. The screen uses a point estimate; an interval spanning 10% does not establish saving confidently above that margin.
At 400 ms startup in the same generator, periodic sleep saved 44.57% energy but changed median paired RMSE by +0.834 mm. Final holding was 15/20 sleeping versus 16/20 awake. Resource saving and feedback quality must remain separate conclusions.

Finite counts include the initial and terminal events; divide by 40 s only for an episode count rate. Reciprocal complete gaps describe the steady cadence. The analytical timing-aware fixed 2 Hz formula is a different reference from the experiment's frozen 50 ms wake lead.

## Observer PID: all tested conditions

| Family | Actual condition | Median paired energy saving | Median paired RMSE change | Final holds sleep / awake | Combined screen |
|---|---|---:|---:|---|---|
| Aligned reference conditions | 0.5 mJ wake | 76.7% | +0.000 mm | 20/20 ; 20/20 | Met |
| Aligned reference conditions | 1 mJ / 50 ms baseline | 72.9% | +0.000 mm | 20/20 ; 20/20 | Met |
| Aligned reference conditions | 2 mJ wake | 65.9% | +0.000 mm | 20/20 ; 20/20 | Met |
| Aligned reference conditions | 4 mJ wake | 51.5% | +0.000 mm | 20/20 ; 20/20 | Met |
| Aligned reference conditions | 8 mJ wake | 23.1% | +0.000 mm | 20/20 ; 20/20 | Met |
| Aligned reference conditions | 10 mJ wake | 8.7% | +0.000 mm | 20/20 ; 20/20 | Not met |
| Aligned reference conditions | 25 ms startup | 72.9% | +0.000 mm | 20/20 ; 20/20 | Met |
| Aligned reference conditions | 100 ms startup | 67.4% | +0.007 mm | 20/20 ; 20/20 | Met |
| Aligned reference conditions | 200 ms startup | 58.6% | -0.008 mm | 20/20 ; 20/20 | Met |
| Aligned reference conditions | 400 ms startup | 46.7% | -0.013 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 0.5 mJ wake | 75.2% | +0.000 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 1 mJ / 50 ms baseline | 71.2% | +0.000 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 2 mJ wake | 62.7% | -0.002 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 4 mJ wake | 46.6% | +0.000 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 8 mJ wake | 15.4% | +0.000 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 10 mJ wake | 3.7% | -0.033 mm | 17/20 ; 15/20 | Not met |
| Prolonged marginal power | 25 ms startup | 71.2% | +0.000 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 100 ms startup | 65.8% | +0.003 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 200 ms startup | 56.8% | -0.022 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 400 ms startup | 44.8% | -0.125 mm | 20/20 ; 20/20 | Met |
| Power and radio loss | 0.5 mJ wake | 76.0% | -0.056 mm | 20/20 ; 18/20 | Met |
| Power and radio loss | 1 mJ / 50 ms baseline | 72.3% | -0.056 mm | 20/20 ; 18/20 | Met |
| Power and radio loss | 2 mJ wake | 65.0% | -0.056 mm | 20/20 ; 18/20 | Met |
| Power and radio loss | 4 mJ wake | 50.5% | -0.056 mm | 20/20 ; 18/20 | Met |
| Power and radio loss | 8 mJ wake | 23.4% | -0.022 mm | 20/20 ; 18/20 | Met |
| Power and radio loss | 10 mJ wake | 10.4% | -0.003 mm | 18/20 ; 18/20 | Met |
| Power and radio loss | 25 ms startup | 72.3% | -0.056 mm | 20/20 ; 18/20 | Met |
| Power and radio loss | 100 ms startup | 66.6% | +0.318 mm | 19/20 ; 17/20 | Met |
| Power and radio loss | 200 ms startup | 56.8% | +0.375 mm | 20/20 ; 17/20 | Met |
| Power and radio loss | 400 ms startup | 44.6% | +0.834 mm | 15/20 ; 16/20 | Not met |

The combined screen requires median paired saving ≥10%, median paired RMSE penalty ≤0.5 mm, and a final-holding-rate drop ≤5 percentage points. It is a descriptive engineering choice. The passing grid points do not define a universal or interpolated threshold. A relative screen can pass when both methods fail the task; holding counts remain essential.

## Selected MPC replication

| Family | Condition | Energy saving | RMSE change | Sleep / awake holds | Screen |
|---|---|---:|---:|---|---|
| Aligned reference conditions | 1 mJ / 50 ms baseline | 72.9% | +0.000 mm | 20/20 ; 20/20 | Met |
| Aligned reference conditions | 10 mJ wake | 8.7% | +0.000 mm | 20/20 ; 20/20 | Not met |
| Aligned reference conditions | 400 ms startup | 46.7% | +0.095 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 1 mJ / 50 ms baseline | 71.2% | +0.000 mm | 20/20 ; 20/20 | Met |
| Prolonged marginal power | 10 mJ wake | 3.7% | -0.025 mm | 18/20 ; 17/20 | Not met |
| Prolonged marginal power | 400 ms startup | 44.8% | +0.058 mm | 19/20 ; 20/20 | Met |
| Power and radio loss | 1 mJ / 50 ms baseline | 72.3% | -0.069 mm | 20/20 ; 16/20 | Met |
| Power and radio loss | 10 mJ wake | 10.4% | -0.006 mm | 18/20 ; 16/20 | Met |
| Power and radio loss | 400 ms startup | 44.6% | +0.937 mm | 15/20 ; 15/20 | Not met |

MPC was evaluated at the shared baseline, 10 mJ wake and 400 ms startup only. Fixed20 appears as baseline context only. Neither is a full sensitivity sweep.

## Scientific interpretation

The wake-energy arm changes the additional transition debit while keeping 50 ms actual startup. The startup arm changes actual startup at 1 mJ wake while nominal planner lead remains 50 ms. Nuisance parameters and world arrays are fixed within a draw across every condition. The comparator has the same actual hardware costs, including any cost of automatic brownout recovery.

The experiment explores previously seen scenario generators with new draws. It does not establish a new controller, a general hardware operating limit or clinical validity. Nominal awake/sleep/packet costs, force model, storage and coupling remain illustrative. There is no receiver acknowledgement link.

At exactly restart voltage with zero harvest, a 10 mJ wake plus nominal boot and packet needs 12.45 mJ while the restart-to-floor reserve is 11 mJ. Admission alone therefore does not guarantee useful work. The healthy reference starts full at 3.3 V, a different state.

## Verification

- 9 targeted checks passed; core/configuration provenance checked.
- Maximum healthy component-energy prediction error: 1.126e-13 J.
- Maximum event energy-balance residual: 3.039e-12 J.
- Force/command-increment violations: 0/0.
- Optimizer calls: 314,140; numerical failures: 0; recorded 50 ms deadline overruns: 2. Offline host timings are not an embedded real-time guarantee.

## Next step

Run `python run_study.py` to reproduce in `reproductions/full`. Predictions and code were AI-assisted. The user reports completing v0.3; those Mac outputs have not been independently inspected here. The next personal evidence is a local v0.4 reproduction and an explanation of why lower energy can accompany slower feedback or failed holding. See USER_GUIDE.md and HARDWARE_REQUIREMENTS.md.
