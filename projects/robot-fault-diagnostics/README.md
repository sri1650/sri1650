# Warehouse Robot Fault Diagnostics
A telemetry-driven incident triage and replay framework for autonomous warehouse robotics. The 300-case held-out campaign passed all predefined diagnostic and recovery criteria across ten scenario families. Synthetic telemetry supports systematic testing of CAN, drive, localisation, tower, network, configuration and mission faults.

## Reproduce (Python 3.10+, standard library only)
```bash
python3 -m unittest discover -s tests -v
python3 robot_lab.py
python3 robot_lab.py --case tower --seed 1000
python3 robot_lab.py --replay results/mixed_telemetry.csv
```
The campaign creates CSV telemetry, incident JSON, trial results and summaries. No network, robot, ROS installation, paid software or hardware is required. Run from the repository root. `--replay` accepts the documented fixed-rate CSV schema, not native ROS bags.

## Model and protocol
A 1 Hz illustrative planar mobile platform follows commanded speed and heading changes; a rate-limited vertical scanner follows periodic setpoints. Synthetic traces include wheel speed/current, wireless health, CAN heartbeat/error counter, pose residual/map ID/scan age, tower setpoint/encoder/current, release/configuration baseline, and mission acknowledgements. Faults start at 22–28 s and are removed at 85 s in a 110 s run. Fault severity varies with seed. Fault labels are used only in the generator and evaluator; the triage function reads telemetry only. Rule thresholds were authored using development cases (seeds 0–11); the final synthetic campaign uses 1000–1029 per scenario, including normal, seven individual fault classes, simultaneous network+CAN, and an unclassified mission abort. Distinct seeds are not independent real-world data. A pass requires exact expected hypothesis set, no outside-episode alerts or premature clearance, detection within 15 s, and virtual recovery within 15 s after fault removal; healthy trials must not raise alerts. Recovery is simulated, not a repair action. Three consecutive evidence samples raise an advisory; five healthy samples clear it. A tower incident additionally requires normal current to clear even when tracking error momentarily vanishes.

## Evidence and limits
Results are synthetic and deliberately observable. No claim of a real robot, production deployment, validated ROS driver, CAN interface, actual fleet reliability or safety function. Real fleet logs, timestamp synchronisation, units, message definitions, dropouts, calibration, fault overlap, weaker signatures and approved recovery procedures need separate testing. The simulator and diagnostic rules were developed with coding assistance; engineering review and local reproduction should be completed before presenting the project as personal work.

## Files
- `robot_lab.py`: simulation, rules, evaluator and CSV replay.
- `tests/`: automated verification.
- `results/`: campaign summary, 300 trial records, representative logs and incident timelines.
- `docs/`: operational playbooks, limitations and technical review notes.
