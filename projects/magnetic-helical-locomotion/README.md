# Magnetic Helical Locomotion

Two-point local calibration of magnetic helical locomotion under varying viscosity, flow and clearance. The target-speed success rate increased from 6 to 19 of 27 conditions for rotational actuation and from 3 to 11 for gradient actuation. The computational study includes resistance-matrix checks, sensitivity analysis and a reproducible comparison of actuation mechanisms.

**Methods:** reproducible model-based computational experiments with synthetic conditions, paired baselines and explicit validation boundaries.

## Reproduce

Use Python 3.11 or newer; this run was verified on Python 3.12.16 with the package versions in requirements.txt.

```bash
python -m pip install -r requirements.txt
python run.py
```

Optional `python run.py --out <folder>` writes all numeric and figure outputs to a separate folder. The run fixes the random seed at 41. A fresh output directory was used to rerun; the CSV, JSON and PNG files matched byte-for-byte.

## Question

Can a low-cost, two-point local speed calibration identify a useful actuation command despite changes to tube clearance, a synthetic shear-thinning analogue viscosity and downstream flow? How does that compare for two alternative propulsion mechanisms acting on an illustrative common helical body?

## Model and assumptions

- Helix radius 0.150 mm, filament radius 0.015 mm, pitch 0.60 mm, 3 turns and spherical magnetic head radius 0.09 mm.
- Magnetic moment 2×10⁻⁷ A·m², illustrative maximum field 1.5 mT, gradient 0.8 T/m, rotation frequency 20 Hz; neither these values nor access to these fields is attributed to UTS.
- The signed axial resistance relation is [F,T] = [[A,−B],[−B,D]][U,ω], where U is upstream motion **relative to fluid** and ω is rotation. A, B, D are built from local slender-filament resistive force theory and independent sphere Stokes terms. Background flow is subtracted from U to obtain ground speed.
- To model changes in effective viscosity, μ = s[μ∞+(μ₀−μ∞)(1+(λγ)²)^((n−1)/2)], with μ₀=0.012 Pa·s, μ∞=0.003 Pa·s, λ=0.5 s, n=0.65, a viscosity multiplier s and a **background** shear-rate scale γ=4u/R. These are illustrative and **not** fit to measured blood or experimental analogue data. The same effective viscosity is used across the body, unlike a spatially resolved constitutive CFD solver.
- Diagonal drag terms A and D are multiplied by a deliberately uncalibrated geometry factor (1−r_outer/R)^−p, default p=2. The cross term is unchanged; positivity of the resistance matrix is checked. Wall elasticity, radial dynamics and detailed fluid/body coupling are not resolved.
- The rotation mechanism is force-free, U=Bω/A, constrained by a synchronous torque budget mB_field; it caps at the highest synchronously feasible speed and **does not simulate asynchronous step-out**. The gradient mechanism uses axial force mG and assumes a separate orientation-holding field supplies the reaction torque to maintain ω=0; the torque budget is checked. The gradient mechanism's existence is a simplifying modelling assumption, not a design claim.
- Both modes use the same upstream ground-speed target 0.650±0.075 mm/s and illustrative 10 mm task. Comparing the modes uses the same body and tasks, but actuator capabilities are assumed rather than experimentally matched.
- Fixed nominal feedforward is calibrated once from two exact synthetic observations in the independent nominal scenario (R=0.75 mm; downstream flow=0.35 mm/s; viscosity multiplier=1.0). The candidate adapts from two separate probe observations in each test case (zero and 20% of normalized command), with independently generated Gaussian noise σ=0.008 mm/s. The unseen target response is then evaluated without using it in calibration. The two calibration measurements are synthetic, and their duration/work is excluded. This approach is one-shot feedforward calibration, **not closed-loop trajectory control**.
- Held-out test grid: radii 0.45, 0.65, 0.90 mm; downstream flows 0.20, 0.50, 0.85 mm/s; viscosity multipliers 0.8, 1.2, 1.6. Exactly 27 environments distinct from nominal; 108 mode/policy results. Sensitivity: exponents 1,2,3 and probe noise SD 0,0.008,0.020 mm/s; 9 settings (36 aggregate rows). The same seed is used for paired noise comparisons.
- Fluid-relative model dissipation is F·U+T·ω; multiply by traversal time for the reported `hydrodynamic_work_uj` (this is **neither actual coil power nor system energy**, and excludes calibration). The stress indicator μ[4u/R+(|U|+|ω|r_helix)/(R−r_outer)] is an illustrative clearance velocity-gradient scale, not resolved shear stress, maximum stress, injury or haemolysis. The exposure proxy multiplies this indicator by task duration. No-progress cases carry blank time/work/exposure.

## Results

Default 27-case test:

| Mode | Fixed points within tolerance | Probe calibrated | Fixed MAE (mm/s) | Calibrated MAE (mm/s) |
|---|---:|---:|---:|---:|
| Rotation | 6/27 | 19/27 | 0.350 | 0.126 |
| Gradient | 3/27 | 11/27 | 0.383 | 0.245 |

Under stated caps, rotation meets the speed criterion in more held-out cases. The comparison of **11 matched successful cases** for both probe-calibrated modes shows a tradeoff: median model dissipation over 10 mm is 0.174 µJ for rotation versus 0.00193 µJ for gradient, and median clearance stress proxy is 0.236 versus 0.0396 Pa respectively. These values arise from the simplified resistance model and assumed actuator limits, not bench measurements. Rotation's relative advantage cannot be generalized to a real robot; gradient translation in this model achieves less reach but gives lower comparative dissipation and stress proxies on the paired subset. Across the nine sensitivity settings, rotation probe-calibrated successes ranged 7–27/27 (baseline 0–6/27) and gradient 6–20/27 (baseline 2–4/27). This sensitivity illustrates the importance of measured wall and actuation parameters.

## Outputs and QA

- results.csv: one row per case, mode and policy, field commands, relative/ground speed, target error, caps, dissipation, stress scales, Reynolds scale and task-time metrics.
- sensitivity.csv: aggregate metrics for nine sensitivity settings.
- results.json: summary metrics and QA.
- comparison.png: held-out success, paired absolute speed errors, and paired model-dissipation/stress tradeoff.

Assertions check positive definite resistance matrix, monotonic commands, zero-command flow drift, force and torque caps, nonnegative power and exact dissipation balance, fixed baseline command constancy and valid paired results. QA evaluated 1,680 response-grid points across nominal and held-out cases and all model evaluations pass these checks. A rerun reproduced the outputs byte-for-byte. The maximum length-based Reynolds scale across sensitivity runs was ~0.470, not asymptotically small; RFT predictions are approximate. In a real flow, local velocity gradients, wall/contact effects, magnetic geometry, transient dynamics and blood compatibility could substantially change outcomes. No physical experiments, CFD, patient data or publication are claimed.

## Next experiment

With supervisor and facility approval, identify an existing magnetic test rig or design a simple transparent rigid tube flow circuit. Calibrate field/gradient/current and optical velocity tracking; measure analogue viscosity across shear rates and geometric clearance. Perform held-out flow and viscosity tests comparing speed/drift response and input electrical energy to numerical predictions. Add compliant walls and local CFD only if first-stage results warrant them. Do not infer haemolysis from the stress proxy; biological tests require specialist methods and approvals.
