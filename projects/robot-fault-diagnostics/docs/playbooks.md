# Read-only investigation playbook
Use only on authorised equipment with approved site procedures. These are proposed checks; no live commands were executed in the project. Never bypass interlocks, disable a safety sensor or send CAN commands to a running machine. Secure the area and escalate any unsafe movement, overheating or elevated mast hazard. Restart/rollback only via approved operator or V&V workflow, after preserving evidence.

## L2 triage
1. Identify robot/mission, timestamp, software and configuration version, expected behaviour and operational impact. Record the first abnormal event and clock source. Ask whether other robots are affected.
2. Preserve logs before changing anything. In an authorised ROS 2 environment, read-only checks: `ros2 node list`, `ros2 topic list -t`, `ros2 topic info <topic>`, `ros2 topic hz <topic>`, `ros2 topic echo <topic> --once`, `ros2 service list -t`. Discover actual names; never assume these mock schema fields are native topic names. For recorded data use `ros2 bag info <bag>` and an isolated replay environment. Do not replay commands into production. In Linux inspect `journalctl -u <approved-service> --since ...`, `ip -s link`, `ip -details -statistics link show can0` if configured. Access depends on permissions.
3. Compare evidence with an approved known-good baseline, discriminate upstream/downstream effects, record competing hypotheses. Escalate unknown or multiple faults instead of treating the first symptom as root cause.
4. Capture pre/post evidence; verify normal mission, link health, device heartbeats, and that no new alerts appear. Reopen if recurrence. Record owner, action, version, unresolved risks and next test.

## Evidence-to-action matrix
| Pattern | Evidence / alternatives | Proposed check and handover |
|---|---|---|
| Network | stale link, high RTT, low RSSI; CAN may be normal | compare fleet/area, access-point logs and packet statistics; route to connectivity owner |
| CAN | stale heartbeat + increasing counter; distinguish network | inspect interface and driver statistics, device power/termination via approved technician; preserve error evidence |
| Localisation | pose residual, map version or stale scan | compare scan rate, transforms, map/annotation version and calibration; route to autonomy |
| Tower | sustained tracking error + high current | stop if unsafe; compare command/encoder/current and inspect for obstruction with trained staff; do not force motion |
| Configuration | unexpected release and speed limit | compare approved manifest, parameter changes and release timing; request V&V-controlled rollback if warranted |
| Mission | missing acknowledgement while upstream checks healthy | correlate mission ID and service logs, verify queue/status and dependency timeouts |
| Drive | speed tracking error + elevated motor current | distinguish mechanical load from bus/config problems; escalate hardware checks |
| Mixed | multiple independent signatures | preserve both hypotheses, avoid unsupported single-cause conclusions |
| Unknown | mission abort without decisive evidence | L3 escalation, attach timeline and ruled-out signatures, request missing data |

## Validation plan
Real-world next steps: authorised historical log replay; clock-gap and schema validation; deliberately weak/intermittent faults; wider combinations; supervised recovery procedure; independent safety review. No physical trials have been performed.
