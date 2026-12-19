# R7 mechanical development v0.4

**1 November 2026. Seven arm axes; tendon-driven compliant gripper geometry; 670 mm nominal home TCP.**

This revision develops two previously missing mechanical interfaces: the J7 rotor-to-palm fastening and the gripper motor-to-input-shaft connection. The complete assembly has **96 solids**, including **89 Tool solids**. Native installation uses `fusion/R7Mechanical`; the successful v0.3 source is preserved in an independent document.

## Design decisions

The original Ø30 rotor now has an integral **Ø48 × 4 mm output flange**. A **Ø20 × 2 mm pilot** locates a matching **Ø20.2 × 2.2 mm recess** in the palm. Four **M4 × 16 countersunk screws on a Ø36 bolt circle**, with washers and nuts, clamp the two flanges. Pilot clearance permits the flange faces to seat; it is not a press fit or a torsional key. Roll torque relies on the clamped interface and, after any slip, possible bolt/hole contact. Required preload and allowable load have not been qualified.

The rotor flange occupies X557…561 mm and the mating palm flange X561…565 mm. Fastener pockets and tail-clearance channels accommodate the new hardware without moving the finger roots or TCP. The upper cover pockets leave **1.5 mm** local thickness; the lower washer slot leaves approximately **2.67 mm** of deck. These thin sections require material and strength evaluation.

The **ROBOTIS XM540-W270** provides the motor mounting benchmark. The design uses the manufacturer's STEP and drawing, with the output axis coaxial with the existing Ø6 input shaft. Two 3 mm side brackets fasten the motor case to the palm. A Ø30 flange attaches to four horn holes, and an **18 mm long split D-bore engagement** couples to the extended shaft. An M3 screw/nut closes the split. Clamp force, axial retention capacity, alignment tolerances and fatigue remain unqualified.

The reference motor's horn plane is Z84 mm; the lower shaft tip is Z96 mm. The central horn-boss clearance ends at Z92 mm. The motor's lower connector recesses remain exposed below the bracket bottoms; plug and cable bend envelopes are not modeled. The manufacturer STEP combines horn and case in one simplified body, so this CAD assembly does not animate the motor.

## Added and revised parts

| Part | Quantity | Nominal description |
|---|---:|---|
| Integral rotor, output flange and pilot | 1 | Ø30 rotor; Ø48 × 4 flange; Ø20 × 2 pilot; overall 27 × 48 × 48 mm |
| Revised palm | 1 | Overall 82 × 116 × 48 mm; flange recess, fastener access and four bracket holes |
| Revised cover | 1 | 60 × 114 × 3 mm; local upper-nut reliefs |
| Extended input shaft | 1 | Ø6 × 53 mm overall; Ø8 shoulder; lower D-flat |
| Horn-to-shaft clamp coupler | 1 | Ø30 flange × 3 mm; Ø14 hub; 30 mm overall height; 0.8 mm split |
| Motor side brackets | 2 | Each 46 × 15 × 73 mm envelope, 3 mm wall/tab |
| ISO10642 countersunk M4 × 16 | 4 | Maximum head envelope Ø8.96 × 2.48; Ø9/90° counterseat |
| M4 washers and nuts | 4 each | Washer 4.3 ID × 9 OD × 0.8; nut AF7 × 3.2 |
| Horn M2.5 × 5 socket screws | 4 | 3 mm coupler flange, **2 mm insertion**; manufacturer's maximum 2.5 mm |
| Case M2.5 × 6 socket screws | 8 | 3 mm bracket, **3 mm insertion**; manufacturer's maximum 4 mm |
| Bracket M3 × 12 screws and M3 nuts | 4 each | Through 4 mm deck + 3 mm top tab |
| Coupler M3 × 16 screw and M3 nut | 1 each | Split-clamp fastener |
| XM540-W270 dimensional reference | 1 | Catalog mass 165 g; motor/power/control performance not qualified |

This table describes the revision, not the full robot BOM. Existing bearings, carriage, equalizer, fingers and other gripper hardware remain as defined in v0.2. The shaft has the original upper bearing and spool interfaces.

## Prototype assembly order

1. Load the lower washers and nuts into the **bare palm**, then insert/engage the lower wrist screws. Add the upper hardware.
2. Seat the pilot and flange faces. Tighten from the rotor rear **before installing the rotor in the wrist socket**. The socket otherwise blocks straight rear driver access. No final tightening torque is specified yet.
3. Install the existing bearing/retainer arrangement and revised shaft. Complete the carriage/equalizer and finger mounting.
4. Attach the coupler to the motor horn with the four M2.5 × 5 screws. Install it over the lower shaft D-flat, align the motor, attach both brackets and the four deck fasteners, and set the split clamp. Preserve the existing shaft/bearing seats; do not force misalignment through the motor bearing.
5. Install the cover after access work. Coupler removal is needed to reach the original central horn-retention screw.

The washer/nut insertion volumes are geometrically checked with bearings and cover absent. Hand-tool reach, torque access under real tolerances and the full assembly sequence still need a physical fit trial.

## Files

| File or folder | Purpose |
|---|---|
| `R7_Arm_Mechanical_Bent_v04.step` | Complete arm in the established bent reference pose |
| `R7_Arm_Mechanical_Home_v04.step` | Complete arm at zero joint angles |
| `R7_Tool_Mechanical_Named_v04.step` | Tool with individually named parts |
| `R7_Tool_Mechanical_Payload_v04.step` | Flat solid payload used by the native Fusion updater |
| `parts/` | Seven custom-part STEP files and seven prototype STL files, in mm |
| `preview/` | Images rendered from the actual CAD; cover-hidden inspection and assembled arm |
| `mechanical_parameters.json` | Nominal dimensions, manufacturer datums and limitations |
| `geometry_validation.json` | B-rep, pairwise intersection, insertion and STEP roundtrip results |
| `prototype_mesh_validation.json` | Closure, orientation and degenerate-triangle checks for seven STL meshes |
| `interface_analysis.py`, `.json`, `engineering_notes.md` | Reproducible conditional load allocation and motor placement sensitivity |
| `build_mechanical.py`, `render_cad.py` | Reproducible CAD generation and preview source |
| `sources.md` | Manufacturer and API references |

Individual parts retain the assembly coordinate system. Move/reorient them in the slicer as needed. STL output is suitable for fit prototypes; material, process, hole fits, shaft manufacture and structural suitability are not finalized. Using an STL does not make a part production-ready.

## Verification and remaining scope

All 96 B-reps are valid. Four master STEP files preserve the expected solid counts after export/reimport. Both **home and bent** snapshots have no arm-group overlaps above **0.01 mm³**. Internal Tool checks report no unintended intersections; twelve expected nominal screw/thread contacts lie wholly inside the documented engagement envelopes. All eight washer/nut insertion envelopes are clear. All seven STL meshes passed the reported integrity checks.

The original seven joint axes, finger roots and nominal TCP **[670, 0, 140] mm** are unchanged. The bent TCP is approximately **[500.2463, 324.7408, 284.8695] mm**. These are kinematic datums, not a demonstrated workspace or reach envelope. A continuous path or every joint limit has not been collision-checked.

The interface calculation considers a **0.50 kg object with 25 mm lateral eccentricity**, palm-side mass assumptions of **0.55/0.75/1.00 kg**, and an illustrative **2× gravity multiplier**. Its motor sensitivity includes the manufacturer's 165 g inside each total, at an assumed case-center COM. It allocates external forces/moments across four bolt stations; it does not calculate preload, flange failure, bolt strength, bearing life or an allowable payload. See the engineering notes for the assumptions and separate extrema.

The manufacturer's **10.6 N·m at 12 V is stall torque**. The US catalog's **2.12 N·m continuous estimate is explicitly 20% of stall**, not a measured thermal-duty guarantee. The prior gripper's approximately **1.02 N·m** maximum load-only estimate for 500 g excludes elastic finger resistance. No motor, finger material or 500 g performance is therefore qualified by this CAD revision.

The next hardware development needs are the original arm's joint actuators/bearings and rotor retention, material/fit decisions, a single-finger compliance test, and a current-limited gripper bench test after travel and force limits are established. Native v0.4 execution is confirmed by the user's 1 November success dialog: seven arm-joint checks and the final bent pose passed. The saved native file and raw report have not been supplied.

Public repository note: the final 7 mm release is the primary deliverable. Earlier full STEP and STL exports are retained in the original private working package; this folder preserves the mechanical design rationale and numerical verification.
