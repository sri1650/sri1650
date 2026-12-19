# v0.3 implemented model: local transmission deadlines and paid sleep

Prepared 9 December 2026. This specification describes `scheduling_core.py`, `power_schedule.py`, the unchanged v0.2 `control.py`, and the scenario interface in `worlds.py`. The configuration and evaluation protocol are separate frozen artifacts. Numerical outcomes belong in the generated results and report.

**Status:** an illustrative, uncalibrated software experiment. This version adds a declared local sleep/timer capability to a simplified capsule sensing model. It does not reproduce Sheffield hardware or establish anatomical, hardware, embedded, clinical, or safety performance. The independent motor branch is outside this version.

## 1. Question and controlled comparison

The question is whether local transmission deadlines and deliberate sleep can improve the tradeoff between tracking and total electronics energy. The documented v0.2 failure was that an electrical-only scheduler could remain awake at a very low or zero sensing rate while feedback became too old for the external controller. The v0.2 results are historical development evidence for this study, not fresh v0.3 validation.

The external PID, MPC, state observer, confidence supervisor, command limits, and observer configuration are unchanged. Both controllers are evaluated with all six local policies:

| Policy | Sampling rule | Deliberate sleep |
| --- | --- | --- |
| `fixed20` | Preserved v0.2 20 Hz request/attempt clock | No |
| `energy_only` | Exact v0.2 electrical-budget rate selection and attempt clock | No |
| `deadline` | Electrical-budget rule plus retrying 0.5 s local paid-send deadline | No |
| `periodic2` | Next paid local transmission targeted 0.5 s after the previous one | No |
| `periodic_sleep` | Same periodic paid-send target, with timer-planned sleep/wake | Yes |
| `deadline_sleep` | Same electrical-budget/deadline logic, with timer-planned sleep/wake | Yes |

The public method names are `pid__POLICY` and `mpc__POLICY`. The PID selects the preserved `observer_pid_fixed` force law; the MPC selects `mpc_fixed`. The suffix refers to the unchanged external control implementation, not to the new local scheduling policy. No v0.2 held-position PID is included here.

## 2. Architecture and information boundary

An external magnetic actuator supplies a one-dimensional force. Received electrical power supports onboard sensing, telemetry, and a storage capacitor. External force is **not debited from the onboard electrical energy ledger**. Loss of onboard power therefore removes measurements without automatically removing external force.

The local scheduler can use:

- Its candidate clock and retained state.
- Noisy local voltage and received-power readings while the electronics are AWAKE.
- Nominal hardware parameters and nominal startup duration.
- Notification that the local hardware actually paid for and transmitted a packet.

It receives no acknowledgements, receiver covariance, receiver packet age, target, true position or velocity, actual load multipliers, actual uncertain wake duration/cost, or future outage information. It has no knowledge of whether a sent radio packet arrived. Local deadline history changes only after a successful physical packet debit, including a transmission subsequently lost in the radio channel.

The external controller receives delivered timestamped noisy observations, the current target, and its own command history. It receives neither local physical state nor the scenario schedule. The PMIC's physical energy-admission gate is separate from the noisy information available to the scheduling algorithm.

Gap and orientation are prescribed exogenous signals; navigation position does not change received power. Thus this study does not optimise alignment or couple controlled motion to WPT geometry. The position observation abstracts localisation and telemetry, without implementing an imaging or localisation algorithm.

## 3. Clocks, task, and event order

| Setting | Default |
| --- | ---: |
| Fresh-test duration | 40 s |
| Development duration | 24 s, explicitly overridden by the runner |
| Mechanical/electrical plant step | 2 ms |
| External controller and local candidate clock | 50 ms / 20 Hz |
| Local paid-send deadline | 0.5 s |
| Periodic policy target | 2 Hz |
| Nominal startup | 50 ms |
| Minimum planned scheduled-sleep interval | 50 ms |
| Sleep retry period after an already-due unpaid send | 0.5 s |
| Tracking evaluation starts | 1 s |
| Final holding window | 36-40 s fresh test; 20-24 s development |
| Holding band | +/-2 mm |

For a 40 s episode the target is 0 mm until 1 s, 30 mm until 11 s, 10 mm until 23 s, 25 mm until 31 s, and then 10 mm. The 24 s development task uses the preserved 0/30/10 mm sequence. Only the current value from the world target array reaches the controller. MPC repeats this value over its horizon and cannot anticipate the next step.

At each candidate/controller tick:

1. A stored scheduled-wake timer can request wake. The physical subsystem applies its restart-reserve gate and, if admitted, charges the wake transition.
2. If AWAKE, the scheduler receives this tick's noisy local voltage/power readings. No refreshed readings are supplied in BOOT, SCHEDULED_SLEEP, or BROWNOUT.
3. The scheduler requests a sensing attempt, if due. The physical subsystem permits a transmission only when AWAKE and able to pay the actual packet cost above the brownout floor.
4. A paid send updates local transmission history. Position is sampled at that tick, and voltage telemetry describes energy after the packet debit. The pre-generated radio-loss outcome determines whether the packet is queued.
5. Local deadline misses are recorded after any paid send at that tick. A send exactly on its deadline is on time.
6. Arrived packets are passed to the unchanged external observer and controller.
7. A sleep-capable policy may enter scheduled sleep using its preplanned timer.
8. The post-decision state and command are logged, then mechanics and electrical energy advance over the next plant interval.

Arrival time is rounded upward to the next controller tick, adding less than one controller interval of processing quantisation. The final timestamp also processes events, including a possible packet debit or wake, although no subsequent interval is integrated. Counts and finite-episode energy therefore include terminal events.

Packets are instantaneous model events. There is no explicit sensing/transmission dwell. Their declared packet energy represents the operation cost. Consequently ideal periodic sleep can have zero finite-duration AWAKE dwell outside BOOT while still paying for every measurement. This assumption is material to the analytical cycle calculation.

## 4. Mechanical plant and unchanged external limits

The actual plant is

\[
\dot x=v,\qquad m\dot v=u-bv+d(t).
\]

Nominal mass is 5 g and viscous drag is 0.8 N s/m. The baseline effective disturbance is a 1.5 mN bias plus a 0.5 mN sinusoid with period 5 s. Some scenarios change the bias. Actual mass and drag vary between paired draws; observer parameters remain nominal.

For held force/disturbance over one plant step `h`, define `v_inf = (u+d)/b` and `a = exp(-b h/m)`. The exact linear update is

\[
v^+=v_{inf}+(v-v_{inf})a,\qquad
x^+=x+v_{inf}h+(v-v_{inf})\frac{m}{b}(1-a).
\]

The plant has no walls, tissue/contact forces, stiction, orientation dynamics, field-to-force calibration, or anatomical constraints. External command magnitude is limited to 25 mN. Its increment is limited to 12.5 mN per 50 ms controller step, corresponding to the configuration value 0.25 N/s multiplied by the controller period. This is a **discrete command-increment limit**, not a continuous actuator slew or bandwidth model.

## 5. WPT surrogate and uncertain demand

The received-power surrogate is

\[
P_{rx}=\operatorname{clip}\left[
P_0 g\left(\frac{a_c^2+z_{ref}^2}{a_c^2+z^2}\right)^3\cos^2\theta,
0,P_{max}\right].
\]

Defaults are `P0 = 90 mW`, `Pmax = 180 mW`, transmitter radius `a_c = 80 mm`, reference gap `z_ref = 50 mm`, and gain `g = 1`. This is an ideal single-axis coupling surrogate with prescribed geometry. Its angular null is an adverse architecture assumption, not a generic property of all receiver designs. The model does not solve resonant circuits, rectification, tissue exposure/heating, or regulatory limits.

Actual physical costs are separated from nominal scheduling forecasts:

| Physical quantity | Actual value used by `PowerSystem` |
| --- | --- |
| AWAKE/BOOT demand | Nominal idle power x `idle_power_scale` x current world `idle_load_multiplier` |
| SCHEDULED_SLEEP/BROWNOUT demand | Nominal sleep power x `sleep_power_scale` |
| Packet debit | Nominal packet energy x `packet_energy_scale` |
| Wake transition debit | Nominal boot energy x `wake_energy_scale` |
| Startup duration | Nominal boot duration x `wake_duration_scale` |

All scales default to one. The scheduler and external energy forecast retain nominal values. Changing the hidden actual startup duration does not move a planned wake earlier. The actual demand arrays and hardware scales are available only to physical accounting and offline scoring.

## 6. Four electrical modes and one energy ledger

The capacitor follows `E = C V^2 / 2` with the following nominal settings:

| Parameter | Value |
| --- | ---: |
| Capacitance | 22 mF |
| Full voltage / energy | 3.3 V / 119.79 mJ |
| Brownout floor | 2.4 V / 63.36 mJ |
| Restart threshold | 2.6 V / 74.36 mJ |
| AWAKE and BOOT idle demand | 25 mW |
| SCHEDULED_SLEEP and BROWNOUT demand | 0.5 mW |
| Measurement plus transmission energy | 1.2 mJ |
| Additional wake transition energy | 1 mJ |

The initial state is AWAKE with a full capacitor. All policies have the same hardware capability and nominal cost assumptions. The 0.4 mW scheduler/electrical-monitor overhead remains included in the 25 mW awake load. The 0.5 mW sleep load includes a retained timer/state and low-power PMIC threshold capability. These are modelling assumptions, not measured hardware specifications.

| Code / mode | Demand and observations | Exit mechanism |
| --- | --- | --- |
| `0 / AWAKE` | Actual awake idle load; local noisy electrical readings at candidate ticks; paid sensing allowed | Planned sleep, or low-energy transition |
| `1 / BOOT` | Same actual idle load; no local refreshed reading or sensing | Actual startup completion, or low-energy transition |
| `2 / SCHEDULED_SLEEP` | Actual sleep load; no refreshed readings | Stored timer requests wake; undervoltage can instead enter BROWNOUT |
| `3 / BROWNOUT` | Actual sleep load; no refreshed readings | Automatic recovery when stored energy reaches restart threshold |

**BROWNOUT is a low-energy/unavailable mode, not simply the predicate `V < 2.4 V`.** A scheduled wake refused below the 2.6 V restart threshold enters this mode even when voltage remains above 2.4 V. `undervoltage_events` counts actual floor-related transitions, while `wake_failures_energy` counts refused scheduled wakes. Brownout-mode duration can include waiting within the hysteresis band.

Scheduled sleep ignores upward crossings of the restart threshold: it stays asleep until its timer. Conversely, falling to the brownout floor during scheduled sleep changes to BROWNOUT, where automatic restart hysteresis applies. These are different transitions.

An admitted scheduled wake requires at least restart energy, debits the actual wake cost, then pays actual awake demand throughout startup. A rejected wake receives no free measurement. The configured wake debit must fit within the restart-to-brownout energy reserve. Startup itself can still deplete energy and abort, which is recorded.

The event integrator splits held-power evolution at electrical and boot-completion boundaries. Brownout restart retains the v0.2 convention: startup bookkeeping and its wake debit are committed at the end of the containing plant step. This introduces at most 2 ms default quantisation; the high-load segment after threshold crossing is charged. Scheduled timer wakes occur at candidate ticks and are charged there. The distinction is retained for exact historical regression of the two baseline policies.

The closing balance is

\[
E_0+E_{harvested}-E_{awake}-E_{boot\,idle}-E_{scheduled\,sleep}
-E_{brownout\,sleep}-E_{packets}-E_{wake}-E_{spilled}-E_{final}=0.
\]

When the capacitor is full, surplus harvest is recorded as spilled energy. If an empty capacitor cannot supply sleep demand, only actual supplied demand is debited and the remaining request is recorded as unmet sleep load. Unmet demand is not fictional consumption and is not subtracted again in the balance. External force energy is outside this ledger.

Logical timer, transmission history, filter state, and timestamp identities are retained across modes. The simulation assumes a persistent synchronized clock and retained state across brownout; it does not implement clock drift, reset/resynchronisation, nonvolatile-write energy, or measured retention circuitry. A depleted device cannot transmit merely because logical time continues.

## 7. Local policies and sleep planning

### Preserved electrical-only calculation

On each AWAKE candidate tick the scheduler filters noisy received power using the v0.2 coefficient `1 - exp(-0.05/0.3)`. It computes local energy from noisy voltage, then

\[
P_{budget}=\bar P_{rx}-P_{idle}
+\frac{\max(0,E_{local}-E_{target})}{2\;\mathrm{s}},
\qquad E_{target}=\tfrac12 C(2.85\;\mathrm{V})^2.
\]

It selects the largest rate no greater than

\[
f_{ceiling}=0.9\frac{\max(0,P_{budget})}{E_{packet}}
\]

from `0, 0.5, 1, 2, 2.5, 4, 5, 10, 20 Hz`. The original attempt clock uses the time of the last attempt, even when that attempt lacked energy. The fixed policy similarly preserves its 20 Hz attempt clock, including requests while unavailable. Neither unpowered request obtains a measurement or changes local paid-send history.

The power filter receives no samples while unavailable and its state is retained. For a sleep-capable adaptive policy, the same coefficient applies at each new awake observation; it is not secretly advanced using unobserved power while asleep. Its effective wall-clock adaptation can therefore be slower.

### Local transmission deadline

`deadline` and `deadline_sleep` request an additional transmission whenever 0.5 s has elapsed since the last paid send. If no send has occurred, the initial deadline origin is episode time zero. Failed attempts do not reset this origin. An overdue awake policy retries at successive candidate ticks when necessary.

The effective requested-rate telemetry for these two policies is the larger of the selected electrical rate and 2 Hz while awake. `energy_selected_rate_Hz` separately exposes the raw electrical selection, including zero. This telemetry is a stated intention, not proof of energy feasibility or successful delivery.

The rule cannot create power, guarantee receiver freshness in a lossy channel, or guarantee sufficient observer confidence. It is a local deadline goal with explicitly retained misses.

### Periodic paid-send rule

The periodic policies request an initial transmission at time zero and then target 0.5 s after the most recent paid send. If the target time is blocked by startup or insufficient energy, they retry on the first subsequent awake candidate tick. They record the missed deadline; they do not silently use actual startup duration to avoid the miss. The next interval is measured from the actual paid send.

### Timer-planned scheduled sleep

After an awake decision, a sleeping policy determines its next intended send from its retained attempt and paid-send clocks. For `deadline_sleep`, this is the earlier of the next electrical-rate attempt and the local deadline. For `periodic_sleep`, it is the next periodic paid-send target.

The wake tick is the intended send tick minus the **nominal** startup lead, rounded upward to candidate-clock ticks. Sleep is entered only when the remaining sleep interval is at least 50 ms. At 20 Hz there is no such interval, so the device stays awake. At 10 Hz the nominal plan permits a 50 ms sleep followed by 50 ms startup.

If a send is already due but cannot be paid, a sleeping policy can schedule a new retry 0.5 s later. This does not change the last paid-send timestamp or erase misses. Wake admission still requires restart reserve. The policy is a simple declared heuristic, not an optimal schedule or a proof that every energetically possible transmission is achieved.

## 8. Necessary average-power calculation

For a periodic sleep cycle of duration `T = 1/f`, with sufficient energy and nominal startup fitting within the interval, the ideal cycle demand is

\[
E_{cycle}=E_{wake}+E_{packet}+P_{idle}t_{boot}
+P_{sleep}(T-t_{boot}).
\]

Thus

\[
P_{required}=P_{sleep}+f\left[E_{wake}+E_{packet}
+(P_{idle}-P_{sleep})t_{boot}\right].
\]

At 2 Hz with the nominal values, one ideal cycle costs 3.675 mJ and requires an average 7.35 mW. Remaining continuously awake at 2 Hz instead requires 27.4 mW. These calculations count wake energy separately from startup idle energy. Finite episodes also contain initial/terminal packet conventions, so their exact totals need not be `duration x asymptotic average`.

The saving from a sleep interval must exceed its wake transition cost: nominally its duration must exceed `1 mJ / (25 - 0.5 mW)`, approximately 40.82 ms. The declared 50 ms minimum sleep satisfies this nominal comparison, but uncertain wake costs, startup times, changing loads, insufficient reserve, and extra retries can remove the benefit. The separate analytical module explores these assumptions.

An average energy balance is a necessary budget check. It does not guarantee capacitor reserve at a particular time, delivery through the radio channel, acceptable estimation error, or tracking success.

## 9. Unchanged observer, PID, MPC, and confidence mode

The external augmented state is `[x, v, d]^T` with nominal continuous dynamics

\[
F=\begin{bmatrix}0&1&0\\0&-b_0/m_0&1/m_0\\0&0&0\end{bmatrix},
\quad G=\begin{bmatrix}0\\1/m_0\\0\end{bmatrix},
\quad H=\begin{bmatrix}1&0&0\end{bmatrix}.
\]

Nominal mass/drag are fixed at 5 g and 0.8 N s/m. Nominal observation standard deviation is 0.2 mm. Continuous process-noise standard-deviation intensities for position, velocity, and effective disturbance are `0.00003`, `0.02`, and `0.0005` in their state units per square-root second. Initial mean is zero and initial covariance is `diag(0.001^2, 0.01^2, 0.003^2)`.

Exact transition/input matrices and Van Loan process covariance are used. A 1.5 s fixed-lag buffer inserts delayed observations at their sample tick and replays estimates using commands actually applied. Duplicate and too-old packets are rejected; reordered in-window packets can improve the present estimate. Older information cannot refresh the age of the newest accepted observation. Stored trace estimates remain causal rather than being retrospectively replaced by future information. Effective disturbance compensation can absorb model mismatch; it is not physiological force identification.

The observer-assisted PID command before limits is

\[
u_{raw}=1.6(r-\hat x)+I_F-0.02\hat v-\hat d,
\]

with force-valued integral updated every 50 ms using integral gain 0.6 N/(m s) and a 0.2 s anti-windup back-calculation time. The same nominal model, state estimate, information, force limit, and command-increment limit are used by MPC.

MPC has 25 steps at 50 ms. Its cost is

\[
J=\sum_{i=1}^{25}\left[q_{x,i}(x_i-r)^2+q_{v,i}v_i^2\right]
+\sum_{i=0}^{24}\left[20u_i^2+1000(u_i-u_{i-1})^2\right]
+\sum_{i=1}^{25}\left[10^7s_{x,i}^2+10^5s_{v,i}^2\right].
\]

Stage weights are `q_x = 1e6`, `q_v = 1e3`, with the final state weights multiplied by four. Disturbance is propagated as constant over the mean prediction. Nonnegative slacks soften the nominal envelopes `-50 <= x <= 80 mm` and `|v| <= 35 mm/s`. Force and command increment remain hard limits. These are soft nominal constraints, not chance constraints, anatomical limits, robust tubes, or safety guarantees. Force penalties are not onboard electrical consumption.

OSQP warm starts a constant-structure QP with 75 variables and 200 constraints; absolute/relative tolerances are `1e-6`/`1e-5`, with at most 3,000 iterations. Finite solved/solved-inaccurate solutions are accepted; other solver results use the tracked observer-PID shadow law. A final common limiter enforces force/increment bounds. Solver timing covers OSQP vector upload and solve, excluding vector construction and most observer/simulator work. Deadline misses over 50 ms are counted without creating wall-clock-dependent offline control actions.

The shared confidence supervisor enters fallback when position sigma exceeds 4 mm or the newest accepted observation is older than 1.5 s. It starts in fallback before valid observations. Exit requires two newer accepted packets with sigma below 3 mm and age at most 0.5 s. During fallback, the integral resets and external force decays with a 0.15 s time constant. The MPC does not solve in that mode. Reducing force can permit disturbance-driven drift; this is not a safety guarantee.

The inherited external energy belief is also unchanged. It extrapolates the last delivered voltage/power with an assumed awake idle load and requested packet rate, with a heuristic transition to brownout sleep. **It does not model voluntary sleep, planned wake costs, or uncertain demand accurately.** Its widening bounds are not calibrated probability intervals. This belief is diagnostic only and cannot influence force, the local scheduler, or confidence mode. Its mismatch is reported separately.

## 10. Worlds, pairing, and evaluation freeze

`worlds.py` constructs all exogenous arrays before simulation. Position noise, electrical noise, radio-loss draws, and latency are indexed by physical candidate time, not by the number of transmissions or received packets. All twelve methods in a draw share one actual parameter setting and these time-indexed world processes.

Within a sampling policy, PID and MPC therefore share electrical histories and transmission schedules, although their true trajectories and measured position values can differ. Across policies, different transmission times, electrical histories, and delivered observations are the intended effect being tested. No comparison gives two controllers different realisations merely because one transmits fewer packets.

The world signature hashes exogenous arrays, including target and idle-load multiplier. It does not replace recording the actual plant/hardware parameter draw; both are retained by the experiment runner.

### Historical development families

The copied v0.2 generator supplies `nominal`, `moderate`, `dropout`, and `gradual`. They use 24 s episodes with unchanged target timing. `moderate` changes to 60 mm gap/48 degrees at 4 s; `dropout` uses 70 mm/85 degrees from 8 to 14 s; `gradual` uses seeded onset/ramp/depth and recovery ending at 22 s. These families and their mechanisms are known development cases.

### Fresh 40 s families

| Family | Declared combination |
| --- | --- |
| `marginal_long` | Weak coupling for most of the episode, with slowly oscillating depth and ramps into/out of the interval |
| `power_radio` | Repeated weak-power windows, separate radio-blackout windows, background loss, and latency jitter |
| `slow_restart` | Repeated weak-power windows with larger actual wake cost and longer actual startup than the scheduler assumes |
| `demand_steps` | Moderate coupling, hidden time-varying awake/boot load, and disturbance-bias changes |
| `recovery_blackout` | Deep power outages followed by radio failures overlapping power recovery |
| `persistent_floor` | Sustained insufficient-power stress with no prescribed restoration |

Exact generator distributions are frozen in `worlds.py`; these are designed synthetic families, not experimentally measured failure populations. The persistent family remains an explicitly retained infeasibility stress rather than an expected success case.

The protocol uses four development families x three seeds x twelve methods = 144 development runs. Its fresh cohort is six families x forty paired draws x twelve methods = 2,880 runs. All v0.3 numerical sources/settings and criteria are frozen before executing a fresh-test family. No final-test outcome is used for tuning.

Actual parameter ranges are independent uniform draws unless the protocol states a family override: mass 80-120% of nominal, drag 70-130%, WPT gain 0.8-1.2, gap offset +/-5 mm, angle offset +/-4 degrees, baseline latency 25-100 ms, and actual position-noise standard deviation 0.05-0.30 mm. Electrical scales are idle 0.8-1.2, sleep 0.7-1.3, packet 0.8-1.2, wake energy 0.5-2.0, and startup duration 0.5-2.5. `slow_restart` replaces the last two ranges with 1.5-3.0. Nominal scheduler/observer parameters are not changed to match these draws.

Any defect corrected after fresh evaluation requires a documented new cohort, preserving prior outputs. The declared engineering screens are descriptive comparison criteria, not clinical limits or formal statistical non-inferiority tests.

## 11. Metrics and trace conventions

### Tracking, estimation, and control

Tracking RMSE, maximum absolute error, estimator RMSE, nominal +/-1.96-sigma coverage, mean uncertainty, requested-rate mean, and band fraction use the evaluation window beginning at 1 s. Final RMSE and final-band success use the final four seconds. Final-band success requires every recorded sample to be within +/-2 mm of the original target. Durations use the stated full episode unless explicitly restricted.

Coverage is empirical coverage under the synthetic draws; it does not certify nominal 95% calibration. Energy-estimation RMSE/heuristic-bound coverage use evaluation times with a delivered-telemetry forecast. The inappropriate awake-only forecast for scheduled sleep is retained as a diagnostic, not presented as a newly validated estimator.

`guard_active` is an exact trace alias of `confidence_mode`; `guard_time_s` aliases confidence-mode duration. `blind_force_exposure_mN_s` retains the legacy integral of absolute force when accepted-feedback age exceeds 0.2 s. `uncertain_force_exposure_mN_s` uses confidence-mode activity instead. The 0.2 s legacy diagnostic is distinct from the supervisor's 1.5 s entry threshold.

Force/increment violations, solver failures/inaccurate solves/fallbacks, solver-time summaries, planned MPC slack, and actual trajectory envelope violations are retained. A planned nominal slack is not the same as an observed violation.

### Mode time and energy

`awake_time_s`, `boot_time_s`, `scheduled_sleep_time_s`, and `brownout_time_s` come from event-split physical durations and sum to episode duration. `brownout_trace_time_s` additionally preserves the old sampled left-endpoint duration convention for regression comparison; it may differ by plant-step quantisation.

`awake_silent_time_s` and `max_awake_silent_s` count AWAKE time with local paid-send age greater than 0.5 s. `requested_rate_zero_awake_time_s` directly measures the old zero-request-while-awake mechanism. These are sampled duration diagnostics, excluding boot and deliberate sleep.

The electrical ledger separately exposes awake load, boot idle load, scheduled-sleep load, brownout-sleep load, packets, wake transitions, spill, actual terminal energy, and unmet sleep demand. `idle_sleep_energy_J` sums all four mode loads; `electronics_energy_J` adds packets and wake transitions. `boot_energy_J` is an alias of `wake_energy_J`, not an extra debit.

`boot_count` counts all admitted starts. It equals `scheduled_wakes + brownout_reboots`. `reboots` retains the brownout-only meaning. `wake_attempts` counts scheduled timer wake requests, including failures. `wake_failures_energy`, `undervoltage_events`, and `boot_aborts` identify different mechanisms and must not be combined without explanation.

### Local send gaps and deadline misses

`local_sent_gap_max_s` includes the initial gap before any send and the final censored gap after the last send. A run with no sends reports the full episode as silence. `local_completed_gap_max_s`, `local_sent_gap_p95_s`, and `local_sent_gap_count` use only completed consecutive-send gaps; the first two are missing if no such gap exists. Initial and final silence are also exported separately.

Every elapsed 0.5 s interval without a paid send creates one `local_deadline_misses` event. A send at that same tick prevents the miss. Paid sends reset the next deadline; rejected attempts do not. A long silent interval can therefore contain several missed deadlines. The accompanying reason counts are:

| Reason key suffix | Meaning at the missed-deadline tick |
| --- | --- |
| `brownout` | Low-energy/unavailable state, including refused restart admission |
| `boot` | Startup not complete |
| `scheduled_sleep` | Still deliberately sleeping |
| `packet_energy` | AWAKE but lacking actual packet reserve |
| `policy_silence` | AWAKE with packet reserve, but no paid send selected |

`local_deadline_exceedance_s` measures sampled time beyond the local gap target. None of these local quantities guarantees the receiver has a recent accepted packet. Radio-lost packets reset local history and remain fully charged.

### Packet, recovery, and event traces

Packet metrics distinguish requests/attempts, blocked requests, paid transmissions, radio losses, arrivals, reordering, and too-old observer rejections. Delivered rate is arrivals divided by full episode duration; arrivals later rejected by the observer are counted and rejection counts remain separate. Accepted-feedback age uses the newest accepted sample timestamp.

When a family has a restoration marker, recovery statistics begin at the first newly accepted packet sampled at or after that marker, not at restoration alone. No single-restoration metric is invented for families without such a marker.

`mode` records the post-decision state used over the following interval. A packet can be sent while AWAKE and the same logged tick can show SCHEDULED_SLEEP after immediate sleep entry. `mode_before_scheduler` and the `local_electrical_observation` pulse identify the state in which the local reading was actually acquired. Local observed voltage/power fields are missing at every tick without a legitimate reading. Separate attempt, paid-send, wake, boot, and deadline-miss pulses make this ordering inspectable.

## 12. Verification and limits on interpretation

The engine tests use only historical development families and targeted artificial unit conditions. They verify:

- Both preserved sampling policies against the v0.2 engine for both controllers and all four development families.
- Local deadline history after unpaid attempts and radio-lost paid transmissions.
- Absence of refreshed measurements while electronics are unavailable.
- Timer wake versus brownout restart, and refusal below restart reserve.
- Analytical cycle energy including wake and boot idle demand.
- Nominal wake planning under hidden actual startup delay, retaining deadline misses.
- Separation of actual hardware/plant parameters from nominal policy parameters.
- Same-policy PID/MPC world, electrical, and transmission parity.
- One closing ledger across all modes, including empty-capacitor unmet demand.
- Initial/final censored silence and runs with no paid packets.
- Force/increment limits and development timestep refinement.

Independent review provides additional checks in its own test module. Tests validate these implementation properties, not the assumed hardware parameters or real-world performance.

The main interpretation limits are prescribed geometry, one-dimensional viscous mechanics, synthetic localisation, instantaneous packet events, assumed low-power timer/retention capability, ideal timestamp persistence, nominal uncalibrated confidence, simple local scheduling, and soft nominal MPC envelopes. Sleep capability, startup duration, and transition costs materially change the question relative to v0.2; any improvement must be credited to the measured policy comparison under those assumptions.

No success criterion is relaxed when power is insufficient. Poor tracking, silent-but-awake states, radio-blind operation, failed restart admission, long boot, failed holding, and persistent infeasibility remain part of the result. A simple periodic policy can outperform a more elaborate adaptive one. Paired statistics describe the specified synthetic population, without establishing hardware reliability, patient safety, novelty, or an admissions outcome.

## 13. Implementation map

- `scheduling_core.py`: public API, causal event order, integration orchestration, dense trace, and metrics.
- `power_schedule.py`: nominal local scheduler, explicit electrical modes, physical costs, and conservation ledger.
- `control.py`: unchanged v0.2 observer, diagnostic energy belief, PID/MPC, and confidence supervisor.
- `legacy_core_v02.py`: preserved v0.2 configuration, exact mechanical helper, fractional nominal models, and regression reference.
- `worlds.py`: predeclared development/fresh exogenous generators and world signatures.
- `protocol.json`: paired draws, uncertainty ranges, comparisons, freeze policy, and engineering screens.
- `tests_scheduling.py`, independent tests/review, and the analytical feasibility module: verification and interpretation support.

The implementation and documentation are AI-assisted. Reproduction and critical interpretation remain distinct from physical validation.
