# R7 Soft Arm - engineering design basis V0.1

Date: 31 October 2026. Units: mm for geometry, kg for mass, N for force, N m for torque.

## What this design establishes

This is a benchtop, seven-revolute-joint arm concept with a separate, single-actuator, underactuated gripper. It establishes a dimensioned axis layout, an initial mass budget, preliminary gravity loads, a kinematic check, and a path to characterizing the gripper. The design is suitable for CAD learning, portfolio development, and staged prototype work. A 0.5 kg object at the nominal TCP is a design target, not a demonstrated payload rating. Begin gripper experiments around 0.1 kg and increase only after measurements.

The seven arm joint variables control a six-dimensional tool pose in a general configuration. The additional arm joint gives one local redundancy away from singular configurations. The gripper contributes a separate commanded actuator channel. Its compliant fingers have distributed passive deformation; calling the complete mechanism exactly "eight mechanical DOF" would be misleading.

The geometry is an original concept rather than a reproduction of a commercial robot or of the research examples cited below. Motor housings, shaft fits, bearings, reducers, cable routing, fatigue life, and mounting details still require a component-specific engineering pass.

## Axis layout and coordinate convention

Home is a straight horizontal arm: X forward along the links, Y left, Z up. Joint signs follow the right-hand rule. The world-axis labels below apply only in home; downstream axes rotate with upstream links. The ground plane is Z = 0.

| Joint | Function | Home centre (mm) | Home axis | Exploration range (deg) |
|---|---|---|---|---|
| J1 | Base yaw | 0, 0, 55 | +Z | -170 to +170 |
| J2 | Shoulder pitch | 0, 0, 140 | +Y | -85 to +85 |
| J3 | Upper-arm roll | 60, 0, 140 | +X | -170 to +170 |
| J4 | Elbow pitch | 280, 0, 140 | +Y | -135 to +135 |
| J5 | Forearm roll | 330, 0, 140 | +X | -170 to +170 |
| J6 | Wrist pitch | 490, 0, 140 | +Y | -100 to +100 |
| J7 | Tool roll | 540, 0, 140 | +X | -170 to +170 |
| TCP | Nominal grasp reference | 650, 0, 140 | Tool +X forward | Fixed to link 7 |

These ranges are design exploration settings. They are not safe operating limits: solid interference, cable strain, tendon travel, joint stops and clearance to the table have not been checked across their full ranges. Continuous 360-degree rotation is not assumed for the roll joints or base; such rotation would need an appropriate electrical/tendon routing strategy.

The shoulder-pitch to elbow spacing is 280 mm. Elbow to wrist-pitch is 210 mm. Wrist-pitch to TCP is 160 mm, including the tool-roll unit, palm and nominal grasp position. The 650 mm value is the horizontal base-axis-to-TCP distance in the straight reference configuration, not an omnidirectional radius of unobstructed reach. Finger-tip reach can differ from TCP reach.

### Kinematic checks completed

`calculations.py` independently transforms all seven serial axes, the nominal TCP and the mass centres. At all-zero angles it recovers TCP = [650, 0, 140] mm exactly within floating-point precision. An analytic positional Jacobian was checked against central finite differences, and gravity holding torque was checked against the gradient of gravitational potential energy.

The all-zero reference is singular: its 6-by-7 task Jacobian has rank 4. This is expected from the aligned straight links; it does not mean the design has only four movable joints. A bent analytical test pose [20, -35, 25, 55, -20, -30, 10] degrees has rank 6 and TCP approximately [485.49, 312.11, 280.10] mm. This verifies local kinematic capability only. Separate CAD interference checks may be supplied with the geometry package; this analytical check itself does not approve the pose for physical motion or validate a path to it.

## Initial mass budget

Each rigid group includes the motor/reducer stator of the next joint where that hardware is carried by the group. This avoids the common mistake of calculating only the links and payload while omitting downstream motor mass. These values are assumptions to be replaced with actual purchased-part masses and CAD centres of mass.

| Moving group | Included hardware | Assumed mass (kg) | Home COM (mm) |
|---|---|---:|---|
| C1 | Yaw carrier and shoulder drive stator | 0.70 | 0, 0, 100 |
| C2 | Shoulder output and upper-arm-roll drive stator | 0.60 | 35, 0, 140 |
| C3 | Upper arm and elbow drive stator | 1.15 | 170, 0, 140 |
| C4 | Elbow output and forearm-roll drive stator | 0.65 | 305, 0, 140 |
| C5 | Forearm and wrist-pitch drive stator | 0.70 | 415, 0, 140 |
| C6 | Wrist-pitch output and tool-roll drive stator | 0.45 | 515, 0, 140 |
| C7 | Tool-roll output and complete gripper, including assumed 0.20 kg servo | 0.55 | 605, 0, 140 |
| Object | Nominal payload at TCP | 0.50 | 650, 0, 140 |

Moving structure, actuators and gripper total 4.80 kg; with the object the moving load is 5.30 kg. A separate fixed-base mass of 2.50 kg is assumed only for the stability example. These are not weights extracted from the STEP solids or from assigned Fusion materials.

## Gravity loading and drive sizing

For each joint, the load calculation sums the moments of downstream weights about the current axis:

`tau_gravity_i = axis_i dot sum((COM_k - joint_centre_i) cross [0, 0, -m_k*g])`.

Holding torque opposes that gravity torque. For a horizontal pitch axis with all downstream centres on the horizontal arm line, its magnitude reduces to `sum(m_k * g * horizontal_distance_k)`. The reproducible calculation uses g = 9.81 m/s^2.

| Pitch joint | Horizontal static holding magnitude (N m) | Provisional 2x gravity allowance at joint output (N m) |
|---|---:|---:|
| J2 shoulder | 15.64 | 31.29 |
| J4 elbow | 5.69 | 11.38 |
| J6 wrist | 1.52 | 3.03 |

The factor 2 is an initial engineering allowance, not a certified safety factor, dynamic calculation or thermal proof. Peak acceleration, stopping, friction, backlash, shock, cable drag, off-centre payloads and external contact loads remain additional design checks. A practical first procurement specification would therefore begin with approximate output classes above 32 N m at the shoulder, 12 N m at the elbow and 3.1 N m at the wrist, then verify a complete duty cycle and update the mass budget before purchasing. There is no selected motor model in this package.

These torque numbers are at the joint output. With a reduction ratio G and efficiency eta, motor torque is approximately output torque divided by G*eta, while the motor runs G times as fast. More reduction can increase output torque but does not remove gearbox strength, stiffness, backlash, speed or thermal requirements. Do not apply an efficiency factor a second time if a supplier already specifies measured output torque for the complete geared actuator.

ROBOTIS distinguishes continuous torque from momentary stall torque and advises using the actual torque-speed information when sizing its actuators [1]. Consequently, a cheap servo advertised at a high stall torque is not established as suitable merely because its stall number exceeds the table. The often-used unit kgf cm converts as 1 kgf cm = 0.0980665 N m; a 35 kgf cm stall claim is about 3.43 N m at stall, which is substantially below even the shoulder's static holding load here.

### Roll axes and yaw also need engineering

In the symmetric all-zero pose, J1, J3, J5 and J7 have zero gravity torque. Zero in that single pose is not a motor specification. A deterministic sample of 4,096 configurations within the exploration ranges produced about 5.58 N m at J3 and 1.51 N m at J5. Downstream bending moves mass away from their axes. Two deliberately constructed bent analytical configurations give 5.69 N m at J3 and 1.52 N m at J5 respectively: [0, 0, 90, 90, 0, 0, 0] and [0, 0, 0, 0, 90, 90, 0] degrees. These are loading examples, not motion instructions. Neither the sample nor these constructed cases is collision filtered; they do not prove global maxima or describe executable trajectories. Initial 2x gravity allowances for those roll cases are therefore about 11.38 N m for J3 and 3.03 N m for J5, before the additional drive checks.

J1 remains vertical in this model, so ideal gravity causes no yaw-axis torque; inertia, acceleration, friction and external forces determine its drive requirement. J7 carries a perfectly centred load in the basic model, so it also has zero gravity torque for every pose in that special case. A 0.5 kg payload with its COM 25 mm off the tool axis already contributes up to about 0.123 N m of roll gravity torque; payload inertia and contact torsion add further demand. Output bearings must carry bending loads even when motor-axis torque is small.

A brake, a counterbalance, a self-holding transmission, or a supported parking arrangement must be considered for gravity-loaded pitch axes before operating hardware. Which solution is suitable depends on the selected actuator and failure mode; the concept CAD does not implement one.

## Base stability and structure

The horizontal example produces about 15.64 N m of overturning moment about the central vertical base axis projected into the pitch plane. With the assumed total mass 7.80 kg including the fixed base, the combined COM is about 204 mm forward of that axis. A 200 mm square unanchored base supports only to 100 mm forward of the centre. Its COM therefore lies outside the support footprint in this configuration; the concept must be fixed to a suitable bench or fixture.

The calculated residual tipping moment about that front edge is about 7.99 N m before dynamic or contact loads. The hole pattern in a CAD base plate is not a completed anchor design. Fastener preload, pull-out, bench material, bolt-group loads, plate bending and washers/backing structure remain to be selected together.

For an early appearance or motion mock-up, printed links can demonstrate architecture. A load-carrying build needs measured printed material properties and print orientation, or suitably designed metal members, plus output bearings sized for radial load, axial load and overturning moment. A motor shaft should not automatically be used as the sole support for a long cantilevered link. Joint stiffness and backlash often dominate positioning accuracy before nominal motor step size does.

## Soft gripper: selected development direction

Use two opposed compliant fingers with a tendon pulling on the inward side of each finger. A flexible TPU backbone or flexure regions provide elastic return; soft silicone contact pads improve conformity at the object interface. This is a tendon-driven compliant gripper, not a pneumatic chamber actuator. A single geared actuator pulls a differential or floating equalizer, which distributes tension to the two finger tendons. Elastic finger return reopens the gripper when tension is released.

The tendon path must be offset from the finger's neutral bending line. Pulling close to that line would give little bending moment. Use rounded, low-friction guide interfaces and inspect them for abrasion. The moment approximately follows `M = T*h`, where T is tendon tension and h is the moment arm. The Soft Robotics Toolkit describes this mechanism and explains why calibrated nonlinear material data matter for quantitative elastomer predictions [2]. Published research also demonstrates that changing TPU finger stiffness distribution changes contact forces and manipulation behaviour [3]. These sources support the development approach; their performance does not establish this design's performance.

The concept finger runs from X = 600 to 695 mm, with 24 mm width along Z and 18 mm thickness along Y. The opposed finger centres are at Y = +45 and -45 mm. The inward surfaces are at Y = +36 and -36 mm. Relief slots leave a 2 mm outer web, so the neutral line of a local flexure is approximately at Y = +53 or -53 mm. Tendon guides at Y = +39 and -39 mm give an initial local moment arm of approximately 14 mm. These are undeformed geometry estimates; the effective lever varies as the finger bends. Treat web thickness, relief cuts, root attachment, tendon offset and pad thickness as prototype parameters. A CAD material colour and a flexed illustration do not simulate a soft finger. Real force, opening stroke, return, hysteresis, fatigue and object marking must be measured.

### Why the gripper needs a separate load check

For a simple symmetric two-sided friction pinch supporting an object against gravity:

`2 * mu * N >= S * m * g`,

where N is the normal force at each finger, mu is the measured object/pad friction coefficient, and S is a load factor. If m = 0.5 kg, mu = 0.5 and S = 2, each finger needs at least 9.81 N normal force. With a 0.1 kg object, the same assumptions require 1.96 N per finger. Wet, dusty, smooth, fragile or changing surfaces may behave very differently; mu = 0.5 is an assumption.

A deliberately simplified lever screen uses a 50 mm contact-force lever arm and 14 mm tendon offset from the flexure neutral line. Neglecting elastic restoring torque, `T >= N * 50/14`, which gives about 35.04 N tendon tension per finger for the 0.5 kg case. With both tendons driven through an 8 mm effective spool radius and an assumed transmission efficiency of 70%, the minimum load-only actuator torque is about 0.80 N m. Elastic resistance, guide losses and changing contact geometry can increase the requirement. The analogous 0.1 kg example is about 0.16 N m. These numbers screen whether an actuator is obviously too small; they do not predict the actual continuum finger's grasp force.

An ideal equalizer transmits the sum of its two output tensions into the central pull. A rigid spool with two independent fixed tendon lengths is not, by itself, a force equalizer; one finger may stop on an object while the other cannot continue adapting. Include a differential travel limit so a free finger cannot take unlimited displacement, and calibrate the complete mechanism.

The 500 g system target must pass both arm loading and gripper retention tests. A 100-250 g first-stage gripper is a more useful initial demonstrator. Do not assume a high-force setting is desirable for delicate objects. Closed-loop tendon tension or a calibrated grip-force signal is preferable to guessing force from commanded servo angle.

## Staged verification work

1. **CAD and motion:** verify component ownership, all seven axis directions, the grounded base, joint limits and one-at-a-time motion. Perform solid interference checks at selected poses and sweep the intended working paths. Confirm that cables and tendon paths have physical space. This validates geometry, not motor capacity.
2. **Finger coupon:** make one finger and test tendon displacement versus bend, tension versus contact force, elastic return and visible damage. Compare at least three flexure thicknesses with otherwise identical geometry. Record material and printing orientation, or the exact silicone formulation and curing conditions if casting.
3. **Gripper bench test:** use the intended pads and representative objects. Measure pull-out force and slip, including a controlled dwell to reveal creep. Start around 100 g over a catch tray. Record at least ten repeat grasps per configuration before increasing load; this is a development gate, not a reliability certification.
4. **Single loaded joint:** test the shoulder candidate with its intended reducer and bearing arrangement using a known lever arm and dummy mass. Measure output deflection, steady current and temperature over the proposed duty cycle. Check controlled shutdown with the load supported.
5. **Anchored arm:** start with no object and supported links. Commission one joint at a time with current and travel limits, then introduce measured lightweight payloads. Verify stopping and parking behaviour before coordinated motion.
6. **Later dynamic model:** import measured masses, inertias and joint characteristics into a simulation. Verify gravity compensation and inverse kinematics against the same axis convention. Add collision geometry and represent the soft gripper with an appropriate calibrated model or a declared approximation.

No physical tests, motor tests, FEA, nonlinear soft-material simulation, safety certification, or full-path collision validation are represented by the analytical checks in this package.

## Evidence and references

[1] ROBOTIS America, "Torque Ratings." Manufacturer explanation of continuous versus stall torque and torque-speed curves. Retrieved 31 October 2026. https://robotis.us/blogs/robotis-ir-pr-blog/robotis-blog-torque-ratings

[2] Soft Robotics Toolkit, "SDM Fingers - Modeling." Tendon-induced compliant-joint moment and limits of simple elastomer models. Retrieved 31 October 2026. https://softroboticstoolkit.com/book/sdm-modeling

[3] S. Yamamoto et al., "Tailoring stiffness distribution of tendon-driven continuum finger from manipulation force vector," Advanced Robotics, published online 8 October 2024. DOI: 10.1080/01691864.2024.2411691. Research demonstrating TPU tendon-driven continuum fingers and task-dependent stiffness distributions. https://www.tandfonline.com/doi/full/10.1080/01691864.2024.2411691

All R7 dimensions, masses, joint bounds, example forces, actuator allowances and test gates are project assumptions or calculations, not manufacturer specifications or results reported in those sources.
