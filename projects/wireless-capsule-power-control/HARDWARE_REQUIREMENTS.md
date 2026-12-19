# Measurements that would turn assumptions into evidence

This note translates the software result into questions for a future supervised laboratory study. It is a measurement plan, not a claim that equipment has been built or tested. No hardware purchase or physical experiment is required for the current package.

## Research question

How should a sensing plan change when actual startup latency and pose-dependent harvested power differ from the nominal assumptions, while the external controller still needs sufficiently fresh information?

The controlled study separates two mechanisms: extra wake energy changes electrical demand, while startup time can also change the information schedule. A future experiment should measure both rather than absorbing them into an unexplained single efficiency factor.

## First quantities to identify

| Quantity | Evidence needed | Model consequence |
|---|---|---|
| Awake electronics power | Steady and time-varying current/voltage with the intended sensing, processing and radio state | Sets the cost of awake waiting and determines the potential gain from sleep |
| Retained-sleep power | Current with the actual timer, memory/state retention and wake monitor enabled | Checks whether the assumed cheap sleep mode exists |
| Wake-to-ready energy and timing | Time-aligned current/voltage and wake/ready markers over repeated transitions | Separates transition demand, startup duration and variability |
| Packet/capture energy | Incremental energy for sensing plus successful and unsuccessful transmissions | Relates paid work to received information |
| Capacitor behaviour and thresholds | Effective capacitance, upper clipping, operating floor, restart threshold and hysteresis | Determines cycle affordability and recovery behaviour |
| Received power against pose | A controlled grid of position/orientation/load conditions, with repeatability information | Replaces the current prescribed coupling surrogate |
| Delay, losses and ordering | Timestamped send/receive records and any required time synchronisation | Identifies how local paid sends differ from controller freshness |

## Avoid double counting the wake cost

Measure the total energy from wake trigger to ready state first. Then choose a model that matches the data:

- A single measured wake-to-ready cost, with no additional duplicate startup-energy charge; or
- A separated transition debit plus measured startup power integrated over measured startup time.

The current software uses the second structure: an additional wake debit plus startup power equal to the same realised awake load, including its nuisance scaling. Real hardware may have a different startup power waveform. That assumption must be checked before fitting a transition debit. Do not add a measured total wake energy to a second copy of startup energy.

## Phase affordability as well as average power

The mean budget compares average harvest and demand. A separate event-level check asks whether the store can pay each transition and packet when it occurs, accounting for clipping and the operating floor.

The study's approximately 11 mJ restart reserve is a model quantity. It is not a universal capsule limit. A different measured capacitance or voltage threshold would require a new identified model and a separately documented evaluation.

## A focused next study

1. Identify wake/startup and steady-state costs from repeated bench measurements.
2. Fit a declared uncertainty model using an identification subset.
3. Freeze the model and sensing alternatives before evaluating a separate measurement/test subset.
4. Compare delivered information, tracking, holding and total electrical demand together.
5. Investigate coupled motion and power geometry, making explicit which pose information the planner can actually observe.

These steps would connect the existing controls background with the practical capsule-powering problem. They do not establish clinical use or a novel optimal controller by themselves.
