# Warehouse robot localisation and reliability

A localisation and diagnostic benchmark for autonomous warehouse robots operating under map changes, wheel slip, delayed scans and measurement degradation. Evaluated with controlled virtual scenarios and publicly available recorded LiDAR geometry.

## Engineering problem

A mobile robot must maintain a useful pose estimate when mapped stock changes, wheel motion disagrees with reality, scans arrive late or useful geometry disappears. Compare unfiltered point-to-point ICP, odometry-only prediction, and an odometry-seeded robust point-to-line matcher with measurement rejection and conservative advisory states. The system is an offline diagnostic research tool, not a live controller or safety system.

## Evidence delivered

- 21 development and 70 held-out synthetic warehouse scenario runs (9,240 held-out frames), across 7 scenario families; evaluation seeds 100–109 were separate from development seeds 10–12. The rack template is shared; changed pallet geometry, route and noise vary by seed.
- 24 recorded indoor LiDAR scan geometries from Intel Research Lab and MIT CSAIL; 960 registration perturbation trials with known injected transforms, sensor corruption and occlusion. Not 960 independent robot experiments or measured robot pose truth.
- 29/29 automated software tests executed locally, including map/frame conversion helpers, timestamp rejection, recovery hysteresis and reference-pose independence. Real ROS bag ingestion has not been executed.
- Timestamp ablation and a rejected structural-only map alternative. The delayed-scan benefit mostly comes from rejecting old data, not the robust loss alone.
- Interactive offline dashboard, CSV evidence, test plans and diagnostic evidence.

## Reproduce (macOS, Python 3.10+)

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python localisation.py --split evaluation
python real_scan_benchmark.py
```

`real_scan_benchmark.py` fetches two public Git blobs on your machine and verifies their content and every selected scan checksum. Original dataset bytes are not bundled. Read `docs/data_sources.md` before using or redistributing any external data. Results are automatically saved under `results/`. `python gate_ablation.py` and `python anchor_benchmark.py --split development` reproduce the two method comparisons. The larger generated synthetic input arrays regenerate via the experiment commands. Open `dashboard.html` directly in a browser to inspect the supplied results (static snapshot with interactive filters; no server needed).

### Independent recorded-trajectory benchmark (optional remaining evidence)

The original TorWIC recordings were not accessible in the build environment, and the dataset has non-commercial terms. The public LILocBench benchmark has independently referenced pose files and a map from a separate mapping sequence. The optional adapter uses its dynamics_0 recording. Confirm terms for intended use; no raw external archives should be published in this repository.

```bash
python -m pip install -r requirements-recorded-replay.txt
python prepare_bonn.py --download
python localisation.py --input private_data/bonn_replay.npz --output results/recorded_replay
```

The adapter has tested numerical helpers but is **not end-to-end validated against the actual downloaded ROS bag**. If topic choice or calibration is ambiguous, it stops with an explicit message rather than inventing a transform. Use `python prepare_bonn.py --list-topics` and pass `--scan-topic`, `--odom-topic` or a verified `--laser-in-base X Y YAW` only as necessary. The recorded reference is used for initial pose and scoring only, not subsequent pose updates. See `docs/data_sources.md` and `docs/validation_and_incidents.md`.

## Results and limitations

Synthetic median trajectory RMSE: changed geometry 7.26 → 1.00 cm; delayed scans 360.04 → 8.86 cm; mixed faults 382.35 → 6.18 cm. The timestamp-gated conventional matcher obtains 8.98 cm for delayed scans and 21.69 cm for mixed faults. Restricted views and dropout can make the gated estimate worse, and 143 accepted held-out frames exceeded 0.5 m of position error. A confidence gate is not a guarantee of pose validity.

Recorded-scan registration: at 30% injected outliers, median translation error 7.04 → 2.19 cm; under mixed corruption 8.52 → 3.06 cm. The conventional matcher performs better in clean or solely occluded scans. In the 30% case, 119/192 baseline versus 168/192 robust trials meet the joint 0.10 m/3° criterion. The data are real scan geometry; the transforms and faults are deliberately injected. No independent physical robot trajectory accuracy or fleet performance claim is made.

## Contribution and provenance

The simulator, benchmark code, automated checks, and technical documentation were developed and executed computationally in ChatGPT in collaboration with Sri Charan Kumba. The user's local reproduction and explanation of the findings are the remaining personal checks. No claims of prior employment work or personally executed physical tests are made. See `docs/review_and_provenance.md`.
