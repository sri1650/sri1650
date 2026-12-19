# Sri Charan Kumba

**Robotics & Mechatronics Software Engineer**  
United Kingdom · MSc in Mechatronics & Intelligent Machines

I develop and validate software for autonomous robots and industrial automation. My engineering projects span **robot navigation, vision-guided manipulation, visual–inertial state estimation, and multi-robot factory orchestration**. I focus on clear software interfaces, predictable failure handling, and evidence from automated tests and reproducible simulation.

## Mechanical design and field robotics

| Project | Engineering focus and evidence |
|---|---|
| [R7 Seven-Axis Manipulator and 7 mm Compliant Gripper](projects/r7-soft-gripper-manipulator) | Fusion geometry generator, seven independent transform checks, 7 mm finger optimisation, FEA evidence, CAD, BOM and torque sizing. |
| [Modular Calcination Module – Revision C](projects/modular-calcination-module) | Thermal and structural screening, 40 valid CAD solids, 44.4% support-steel mass reduction, DFMA and 180-case virtual diagnostic campaign. |
| [Warehouse Robot Localisation and Reliability](projects/warehouse-localisation) | Robust scan matching and timestamp gating; 70 held-out warehouse runs, 960 recorded-scan registration trials and 29 automated tests. |
| [Warehouse Robot Fault Diagnostics](projects/robot-fault-diagnostics) | Telemetry replay and incident triage across 300 held-out fault/recovery scenarios; 15 automated tests. |

## Research and controls portfolio

| Project | Engineering focus and evidence |
|---|---|
| [Magnetic Helical Locomotion](projects/magnetic-helical-locomotion) | Two-point calibration improved target-speed success from 6/27 to 19/27 rotational-actuation conditions. |
| [Magnetic Capsule Tracking](projects/magnetic-capsule-tracking) | Disturbance compensation lowered tracking RMSE from 1.908 to 1.236 mm across 48 paired conditions. |
| [Robust Multisensor Field Fusion](projects/robust-multisensor-field-fusion) | Age and innovation-aware fusion reduced severe-fault vector RMSE by 30.7%. |
| [Compliant Contact Force Control](projects/compliant-contact-force-control) | Sixty paired trials identified the low-stiffness operating region where scheduled force control performs best. |
| [Distributed Trust and Verification](projects/distributed-trust-verification) | Context-aware verification reduced classification error from 21.91% to 6.10% across 86,400 held-out decisions. |
| [Wireless Capsule Power and Feedback Control](projects/wireless-capsule-power-control) | 1,701 model-based experiments on startup losses, sensing schedules, energy and tracking. |
| [Fault-Aware Servo Actuator Control](projects/fault-aware-servo-actuator) | 480 paired runs; combined-fault RMSE improved 94.6% against nominal PID and 56.0% against redundancy-only PID. |

Each research project contains implementation, reproducible experiments, result tables and carefully stated model assumptions. The studies use numerical test environments; laboratory and physical-device claims are not implied.

## Robotics software and automation

### [Autonomous Microfactory OS](https://github.com/sri1650/autonomous-microfactory-os)
*Multi-robot orchestration · Python · Rust · gRPC · OR-Tools*

A simulated factory software platform combining constrained job scheduling, conflict-aware robot routing, Rust command runtimes, PostgreSQL persistence, distributed tracing, ClickHouse telemetry, and deterministic event replay.

**Verified scope:** 153 Python and 11 Rust tests; three-job end-to-end integration and failure/recovery scenarios using local services and simulation. [Architecture, benchmarks and reproduction steps](https://github.com/sri1650/autonomous-microfactory-os#readme).

### [Visual-Inertial UAV Navigation](https://github.com/sri1650/visual-inertial-uav-navigation)
*State estimation · Modern C++ · OpenCV · PX4 · Gazebo*

A GPS-denied navigation software project with a 15-state error-state EKF, calibrated camera/IMU interfaces, geometric vision, estimator health/recovery logic, and a MAVLink external-vision adapter.

**Verified scope:** 57 Python and 9 C++ tests; PX4/Gazebo SITL completed 5/5 waypoints and demonstrated estimator-loss failsafe behaviour. The SITL mission used **Gazebo ground truth as external-vision input**; camera-derived VIO trajectory accuracy is not yet measured. [Methods and evidence](https://github.com/sri1650/visual-inertial-uav-navigation#readme).

### [ROS 2 Autonomous Warehouse Robot](https://github.com/sri1650/ros2-autonomous-warehouse-robot)
*ROS 2 Jazzy · Nav2 · C++/Python*

Waypoint mission management, navigation interfaces, a LiDAR/IMU-ready robot model, command/sensor supervision, and diagnostics. Application/build tests are in place; full Gazebo/Nav2 end-to-end validation remains a next step.

### [ROS 2 Vision-Guided Manipulator](https://github.com/sri1650/ros2-vision-guided-manipulator)
*ROS 2 Jazzy · MoveIt 2 · RGB-D perception*

3D target projection, manipulation task orchestration, guarded motion planning, and a **plan-only default**. Core software checks are automated; complete simulated pick-and-place execution and physical arm validation remain future integration work.

### [Industrial Servo Motion Control](projects/industrial-servo-motion-control)
*Modern C++20 · C firmware core · Python · model-based control · industrial-software verification*

A manufacturer-informed **virtual STM32/24 V encoder-gearmotor bench**, with a portable control core, rotary motion sequence, simulated PLC register contracts, synthetic parameter identification and deterministic fault handling. Includes an offline simulation dashboard and a freestanding Cortex-M4 **compile-only** firmware artifact.

**Verified software scope:** 100 Python tests, four native C++ test suites, 16/16 local reproducibility stages, and successful GitHub Actions CI. The virtual study exercised 12 defined fault scenarios and 200 synthetic variation cases. **No physical motor, MCU, fieldbus or safety-rated stopping function has been validated.** [Source, simulated results and engineering limits](projects/industrial-servo-motion-control).

## Additional engineering work

Three supporting automation projects maintain their own access-controlled repositories: an intelligent CAD/CAE motor-bracket workflow, a PLC/HMI indexing-cell integration, and an automated conveyor sorting cell. These cover parametric CAD and solver studies, OpenPLC sequence validation, Modbus integration, HMI and virtual commissioning. Their source remains separately managed.

[Full project directory and verification record](projects/README.md).

## Technical focus

**Robotics and autonomy:** ROS 2, Nav2, MoveIt 2, Gazebo, PX4 SITL, robot navigation, geometric vision, sensor integration, state estimation, and motion planning.  
**Software engineering:** C++, Python, Rust, Linux, Protobuf/gRPC, Docker, Git, CI, and automated unit/integration testing.  
**Robotics systems:** Multi-agent path planning, constraint-based scheduling, OpenCV, PostgreSQL, OpenTelemetry, ClickHouse, fault injection, diagnostics, and deterministic replay.

## Engineering approach

I prefer **measured behaviour over unverified claims**: explicit state and interface contracts, reproducible test scenarios, traceable failures, and clear separation between unit-tested software, simulated integration, and physical hardware validation.

**Career interests:** Robotics Software Engineering · Mechatronics/Controls Software · Industrial Automation · Autonomy & Perception — UK.
