# Predictions before the v0.4 wake/startup experiment

Prepared 9 December 2026. **These are AI-assisted analytical predictions recorded before this experiment's simulation outcomes. They are not predictions supplied by Sri Charan.** The user reports completing v0.3 on the Mac; its raw local outputs have not been inspected here.

The question is how the **actual** wake transition energy and **actual** startup duration separately affect periodic sleep. The unchanged scheduler still plans using a 1 mJ nominal wake cost and a 50 ms startup lead. The external controller, observer, target and model remain unchanged. This is an exploratory sensitivity study using new draws of previously seen scenario generators, not new hardware validation.

`predictions.py` calculates the quantities below from `config.json` and `protocol.json`. It does not call the simulator, generate random worlds or predict tracking success. Its finite reference calculations are arithmetic sums over an assumed ample-power periodic schedule.

## 1. Keep the three costs separate

| Quantity | Nominal value | Interpretation |
|---|---:|---|
| Awake and startup demand, Pa | 25 mW | Paid throughout startup and any awake waiting |
| Sleep demand, Ps | 0.5 mW | Includes retained timer/state |
| Measurement/transmission energy, Ep | 1.2 mJ | Instantaneous event debit |
| Wake transition energy, Ew | 1 mJ | Additional debit, separate from startup idle demand |
| Nominal startup lead | 50 ms | Remains fixed in the scheduler |
| Candidate clock | 50 ms | A paid measurement is possible only at a candidate tick |
| Nominal periodic interval, T | 0.5 s | Next intended send is measured from the last paid send |

There is no extra sensing/transmission dwell in this model. The reference starts **already awake with a full 3.3 V capacitor**, without an invented cold-start cost. Awake monitor demand is already inside Pa and retained-state demand is already inside Ps.

## 2. Prediction A: change wake energy alone

For an ideal positive-sleep cycle at frequency f, with startup duration tb fitted inside each period:

`P_required = Ps + f × [Ep + Ew + (Pa - Ps) × tb]`

The continuously awake comparison is:

`P_awake = Pa + f × Ep`

With f = 2 Hz and tb = 50 ms, the first expression becomes:

**`P_required [mW] = 5.35 + 2 × Ew [mJ]`**

| Actual wake energy | Ideal sleeping demand | Ideal saving versus awake 2 Hz | Use in this study |
|---:|---:|---:|---|
| 0.5 mJ | 6.35 mW | 76.82% | Dynamic sensitivity condition |
| 1 mJ | 7.35 mW | 73.18% | Shared baseline |
| 2 mJ | 9.35 mW | 65.88% | Dynamic sensitivity condition |
| 4 mJ | 13.35 mW | 51.28% | Dynamic sensitivity condition |
| 8 mJ | 21.35 mW | 22.08% | Dynamic sensitivity condition |
| 10 mJ | 25.35 mW | 7.48% | Dynamic sensitivity condition |
| 12 mJ | 29.35 mW | -7.12% | Analytical extrapolation only; outside engine domain |

The awake 2 Hz demand is 27.4 mW. Thus **doubling wake energy from 1 to 2 mJ adds 2 mW**, provided the healthy 2 Hz schedule is maintained. It also lowers the ideal frequency crossover from 11.011 Hz to 7.597 Hz. This is an energy prediction, not a claim about position error.

### Two different boundaries

The ideal equal-demand wake cost is **11.025 mJ**. The ideal threshold for **at least 10% energy saving** is lower, at **9.655 mJ**. The 10 mJ condition should therefore lose the 10% energy margin in the nominal healthy reference even though it can still save some energy.

The full combined study screen additionally requires the tracking and holding criteria. Passing the energy component alone is insufficient.

### Finite 40 s reference arithmetic

The engine processes events at both episode endpoints. A healthy 2 Hz run pays for **81 packets** at times 0 through 40 s and **80 scheduled wakes**. Nominal periodic sleep spends 36 s asleep and 4 s in startup. Its cost is:

`E_sleep [J] = 0.2152 + 0.08 × Ew [mJ]`

At 1 mJ this is **0.2952 J**; at 2 mJ, **0.3752 J**. Their difference is exactly **0.08 J** across 80 wakes. Awake periodic sensing consumes **1.0972 J**; the healthy fixed 20 Hz baseline consumes **1.9612 J**. The finite-episode 10% saving boundary is **9.6535 mJ**. Small differences from average-power calculations come from counting the initial and terminal packet events, not an uncharged operation.

## 3. The unchanged engine has an explicit domain boundary

With capacitance C = 22 mF, restart voltage 2.6 V and brownout floor 2.4 V:

`Restart reserve = C/2 × (V_restart² - V_brownout²) = 11.000 mJ`

The preserved `PowerSystem` constructor requires **actual wake energy strictly below that reserve**. The experiment treats 11 mJ as the strict mathematical boundary rather than relying on floating-point equality at that boundary; 12 mJ is rejected. Therefore the 11.025 mJ ideal equal-demand point cannot be simulated with this unchanged core. The experiment preserves the guard and marks 12 mJ as an algebraic extrapolation.

This is a limitation of the declared model domain, not proof that every conceivable physical capsule must reject a 12 mJ wake. Changing capacitance, restart thresholds or the restart model would be a different experiment.

The full initial capacitor contains **56.43 mJ usable above the floor**. The 25.9875 mJ reserve at 2.85 V in the earlier analytical example was not the engine's initial state.

## 4. Prediction B: change startup duration alone

There are two different analytical references. They must not be mixed.

### A. Timing-aware, constant 2 Hz cycle

The ideal-cycle equation imagines that the actual startup time is known and fitted inside each 0.5 s cycle. With wake energy fixed at 1 mJ, startup of 25, 50, 100, 200 and 400 ms would require **6.125, 7.35, 9.80, 14.70 and 24.50 mW**, respectively.

This is a budget reference. The experimental scheduler has no such knowledge of actual startup duration.

### B. Frozen 50 ms lead and candidate clock

With ample power, the preserved periodic-sleep policy plans 450 ms of sleep after each paid send. The next paid send can occur only after startup finishes and a candidate tick is reached. Define:

`active_window = max(50 ms, 50 ms × ceil(actual_startup / 50 ms))`

`realised_send_gap = 450 ms + active_window`

`P_frozen_lead = [Ps × 450 ms + Pa × active_window + Ew + Ep] / realised_send_gap`

The active window includes startup plus any awake waiting. It is not just startup time.

| Actual startup | Timing-aware ideal at 2 Hz | Frozen-lead send gap | Frozen-lead long-run rate | Frozen-lead average demand |
|---:|---:|---:|---:|---:|
| 25 ms | 6.125 mW | 0.50 s | 2.000 Hz | 7.350 mW |
| 50 ms | 7.350 mW | 0.50 s | 2.000 Hz | 7.350 mW |
| 100 ms | 9.800 mW | 0.55 s | 1.818 Hz | 8.955 mW |
| 200 ms | 14.700 mW | 0.65 s | 1.538 Hz | 11.423 mW |
| 400 ms | 24.500 mW | 0.85 s | 1.176 Hz | 14.618 mW |

**A shorter 25 ms startup should save no total idle energy in the healthy reference:** the electronics finish early and wait awake for the scheduled send. Their startup/awake split changes, but their total active time does not.

**A longer startup should stretch the actual measurement interval.** A lower average demand than the timing-aware 2 Hz reference can therefore result partly from sending fewer measurements. It is not evidence of more efficient hardware or equal feedback quality. The finite reference JSON separately records packet counts, wakes, mode durations and energy, including the truncated final cycle.

The awake periodic policy does not deliberately wake for each measurement. Under ample power its 2 Hz sends and energy should remain unchanged across these startup settings. Under weaker power it can reboot, so its dynamic sensitivity need not be zero.

## 5. Joint analytical boundaries

For a timing-aware fixed 2 Hz cycle, sleep saves any average energy when:

`Ew < (Pa - Ps) × (0.5 s - tb)`

At least 10% ideal saving requires:

`Ew ≤ 10.88 mJ - 24.5 mW × tb`

| Actual startup | Equal-demand wake boundary | 10% saving wake boundary |
|---:|---:|---:|
| 25 ms | 11.6375 mJ | 10.2675 mJ |
| 50 ms | 11.0250 mJ | 9.6550 mJ |
| 100 ms | 9.8000 mJ | 8.4300 mJ |
| 200 ms | 7.3500 mJ | 5.9800 mJ |
| 400 ms | 2.4500 mJ | 1.0800 mJ |

These are algebraic two-factor boundaries, not results of a complete two-factor navigation sweep. They assume positive sleep and a fixed 2 Hz cadence. They do not override the engine's strict 11 mJ wake-domain limit or predict a universal dynamic threshold.

At fixed 2 Hz, an additional 1 mJ wake cost adds 2 mW average demand. An additional 100 ms startup adds 4.9 mW. Reducing wake energy by 1 mJ is equivalent in this ideal average budget to reducing startup by about **40.816 ms**, but startup also has timing consequences.

## 6. Admission does not guarantee a complete wake-and-send

If a wake begins exactly at restart voltage and harvest stays zero until transmission, sufficient reserve must pay:

`Ew + Pa × active_window + Ep ≤ 11 mJ`

At 50 ms startup this requires Ew ≤ **8.55 mJ**. A 10 mJ wake fits the constructor's domain but can still abort or fail to pay for the packet near the threshold.

At 1 mJ wake and 400 ms startup, the complete sequence requires **12.2 mJ**, exceeding the minimum restart reserve. Initial full storage or positive harvest may permit it; the bare restart threshold does not guarantee it. The continuous-time startup bound at zero harvest is 352 ms, but the candidate clock limits the corresponding allowable active window to 350 ms.

Average harvested power, event reserve and receiver information are separate requirements. Upper-voltage clipping can discard energy. Failed wakes, startup aborts, brownouts and reduced transmission cadence can also reduce measured consumption by removing useful function. The study must read energy alongside the original-target tracking error, final holding and accepted feedback age.

## 7. What is predicted—and what is left open

The nominal ample-power reference should match the finite cost and cadence arithmetic. The paired uncertain worlds may interrupt those cycles. No monotonic tracking result or all-family success is predicted. Every declared condition and failure must remain in the analysis; the result should identify tested conditions rather than interpolate an empirical universal threshold.

The measurements needed to turn these model boundaries into hardware evidence are:

- Awake and retained-sleep power versus supply voltage and operating state.
- Separate wake transition energy and startup duration distributions.
- Sensing/transmission energy and any nonzero operation dwell.
- Capacitor capacity, effective voltage range, restart/brownout thresholds and retention behaviour.
- Received power versus actual pose, load and transmitter tuning.
- Timestamp, delivery delay, packet-loss bursts and clock behaviour after restart.

All present costs and thresholds are illustrative assumptions. This work does not calibrate a Sheffield device, demonstrate clinical reliability or estimate admission probability.
