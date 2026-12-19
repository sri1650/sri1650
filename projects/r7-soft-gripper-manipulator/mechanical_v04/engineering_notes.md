# J7 rotor–palm interface: engineering review v0.4

This revision defines a mechanical connection within the existing envelope:
the rotor gains an integral flange, a pilot locates the palm, and four screws
clamp the mating faces. These notes and `interface_analysis.json` describe
nominal geometry and conditional external loads. They do not establish a
manufacturing release, tightening specification or demonstrated payload.

## Geometry and load path

The original arm coordinates remain unchanged. The rotor flange occupies
X = 557–561 mm, the palm flange occupies X = 561–565 mm, and the mating faces
seat at X = 561 mm. The nominal TCP remains [670, 0, 140] mm.

The proposed pilot is Ø20 × 2 mm, entering a Ø20.2 × 2.2 mm recess. Nominal
radial clearance is 0.10 mm and bottom clearance is 0.20 mm. The flange faces
must contact before the pilot bottoms. These dimensions are a clearance
proposal; they are not a qualified fit or a guaranteed concentricity.

The one-piece rotor/flange carries loads from the palm into the rotor. The
screws, nuts and washers provide axial clamping. The circular pilot provides
radial location, but its circular shape does not index torque. A properly
preloaded interface can transfer torque through face friction; if it slips,
bolt/hole bearing provides a further load path with clearance. Neither the
available friction torque nor a permissible tightening torque has been
established. No friction or pilot load-sharing credit is taken in the load
screen below.

The four clearance holes are Ø4.5 mm on PCD36 at 45°, 135°, 225° and 315°.
The rear counterseats are Ø9 mm and 90°. A counterseat reaches the Ø4.5 hole
after 2.25 mm, leaving 1.75 mm of nominal rotor-flange land. Its outer radial
ligament is only 1.50 mm. The pilot recess leaves 1.80 mm of central palm
flange thickness. These sections require a material/process-specific check.

## Fastener envelope and access

The modeled reference is an M4 × 16 countersunk screw with an 8.96 mm head
diameter, 2.48 mm head height and 2.5 mm hex drive. Manufacturer dimensional
data support this ISO 10642 envelope; a legacy DIN 7991 M4 head can be smaller,
so the two envelopes should not be interchanged without checking the actual
fastener drawing.[1][2] Nuts use a 7 mm across-flats, 3.2 mm-high nominal
envelope; the unchamfered ideal hex is used for clearance checks.[3]

| Item | Nominal X extent |
|---|---:|
| Screw head top | 557.02 mm |
| Two mating flanges | 557–565 mm |
| Washer, Ø4.3 ID / Ø9 OD / 0.8 thick | 565–565.8 mm |
| Nut, 3.2 mm high | 565.8–569 mm |
| Screw tip | 573.02 mm |
| Screw-tail clearance-bore end | 574 mm |

The screw projects 4.02 mm beyond the nut, about 5.74 nominal 0.7 mm thread
pitches. That is an envelope calculation, not verified usable thread
engagement: threads, chamfers and runout are schematic in the CAD.

Several access conflicts were identified during review and passed to the CAD
builder for explicit relief:

- The lower nut centres are at Z = 127.272 mm. Their ideal lower hex tips
  reach Z = 123.231 mm, below the original deck top at Z = 124 mm. Nut and
  washer reliefs are therefore required; their nominal remaining deck floors
  are 3.122 mm and 2.672 mm respectively.
- The lower nuts and the 16 mm screw tails enter the bearing-carrier region.
  The axial Ø4.5 clearances must continue through that material to X = 574 mm.
  The resulting local carrier wall is not strength-qualified.
- The upper washers/nuts enter the original cover envelope. The proposed
  underside pockets extend to Z = 157.5 mm, leaving 1.5 mm of cover roof.
- Flush rear heads preserve the nominal socket gap, but rear driver access is
  blocked once the rotor is inside the existing wrist socket. Tighten this
  rotor–gripper subassembly before installing the rotor in the wrist. The CAD
  builder's insertion sequence puts the lower washers/nuts in before bearing
  installation and closes the cover afterwards.

Nominal solid-clearance and insertion-envelope results belong to the CAD
validation record. They do not prove access for an unspecified real tool,
manufacturing tolerance or later disassembly method.

## Conditional four-fastener load screen

The applied mass cases are 0.55, 0.75 and 1.00 kg at assumed COM
[625, 0, 140] mm, plus a 0.50 kg object at [670, 25, 140] mm. The 25 mm
payload offset introduces roll torque about J7. For this interface-only
screen, each named Tool budget is applied in full as an assumed palm-side
mass. This is not a measured mass or an exact partition of the earlier
whole-Tool budgets, which also included the upstream rotor.

For a later exact partition, with whole-Tool mass `m7`, whole-Tool COM `x7`,
upstream rotor/flange mass `mu`, upstream COM `xu`, and interface `xi = 561`,
use downstream mass `m7 - mu` and its first moment
`m7*(x7-xi) - mu*(xu-xi)`. Then add the payload separately. The current
unpartitioned cases must not be described as a proven bending-load bound.

The table uses a provisional 2× gravity multiplier. Static 1× cases are also
in the JSON; the multiplier is not a validated dynamic factor or safety
factor. Loads are allocated to four equally stiff stations in a rigid flange
with no friction credit. Normal results are external separating increments,
not total preloaded screw tensions.

| Assumed palm-side Tool mass | Home total force | Home bending moment | Maximum separating allocation at one station, any gravity direction | Maximum shear allocation at one station, any gravity direction |
|---:|---:|---:|---:|---:|
| 0.55 kg | 20.601 N | 1.75991 N·m | 49.892 N | 8.171 N |
| 0.75 kg | 24.525 N | 2.01105 N·m | 56.925 N | 9.137 N |
| 1.00 kg | 29.430 N | 2.32497 N·m | 65.720 N | 10.349 N |

The 2× eccentric-payload roll torque is 0.24525 N·m in every mass case.
The direction-envelope maxima are closed-form results within this linear
model; maximum separating and shear allocations need not occur at the same
orientation or simultaneously. Force/moment reconstruction checks passed
with residuals below 1.5e-14 N and 2.3e-16 N·m. These checks establish arithmetic
equilibrium only. NASA's fastener manual discusses the additional material,
preload, combined-load and connection-design considerations needed for an
actual bolted-joint design.[4]

No bolt strength utilization or pass/fail capacity is claimed. Fastener
grade, compatible nuts, preload, locking, countersink pull-through, washer
bearing, thread stripping, prying, flange flexibility, creep and fatigue
remain unresolved. The wrist's bearing arrangement, motor coupling and the
rotor's own axial retention inside the housing are separate open interfaces.

## Separate motor-placement sensitivity

The original reference load cases above are retained. A second calculation
uses the project-supplied 0.165 kg catalog motor mass within each existing
0.55/0.75/1.00 kg palm-side total; it does not add another 0.165 kg to those
totals. The vendor CAD is rotated +90° about global Z and translated by
[575, 0, 59.5] mm. Motor COM is assumed at its case centre,
[590.5, 0, 59.5] mm. The remainder of each mass budget stays at the assumed
[625, 0, 140] mm point. Neither COM is measured or extracted from materials.
The dimensional motor reference and its source links are recorded in
`mechanical_parameters.json`; its presence does not establish actuator duty
or thermal suitability.

| Palm-side total, including motor | Remaining assumed mass | Weighted group COM [X, Y, Z], mm |
|---:|---:|---:|
| 0.55 kg | 0.385 kg | [614.6500, 0, 115.8500] |
| 0.75 kg | 0.585 kg | [617.4100, 0, 122.2900] |
| 1.00 kg | 0.835 kg | [619.3075, 0, 126.7175] |

With the same 0.50 kg object, 25 mm Y eccentricity and provisional 2× gravity
multiplier, the updated interface results are:

| Palm-side total | Home bending moment | Maximum separating allocation per station, any gravity direction | Maximum shear allocation per station, any gravity direction |
|---:|---:|---:|---:|
| 0.55 kg | 1.64823 N·m | 48.206 N | 10.120 N |
| 0.75 kg | 1.89936 N·m | 55.152 N | 11.101 N |
| 1.00 kg | 2.21328 N·m | 63.866 N | 12.327 N |

Home bending decreases because the 165 g mass moves rearward. Its location
below the roll axis adds a gravity-dependent roll moment: the maximum
combined roll moment over gravity direction becomes 0.35786 N·m at 2×,
compared with 0.24525 N·m in the earlier eccentric-payload reference. Home
roll moment itself remains 0.24525 N·m. These maxima are still conditional
external loads, not capacities or simultaneous worst-case bolt demands.

An optional calculation reuses the original arm's kinematic definitions to
evaluate only the incremental torque caused by moving 0.165 kg from
[625, 0, 140] to [590.5, 0, 59.5] mm. At 1× gravity the home signed holding
torques for J2/J4/J6 each change by +0.0558434 N·m, reducing their negative
holding magnitudes. At the existing bent pose, the signed changes for
J1…J7 are [0, +0.0310782, +0.0124401, +0.0244851, +0.0243611,
+0.0236485, +0.0244053] N·m. This incremental result is independent of the
three total-mass cases and avoids inventing an upstream rotor mass. Absolute
arm ratings and the older whole-C7 mass budget have not been recalculated or
reconciled with a measured assembly.

## Sources

1. ETTINGER, M4 × 16 ISO 10642 dimensional datasheet:
   https://www.ettinger.de/en/product-datasheet/bfd8036d2fb43ff1eda299c5ded0c745/create
2. Würth Industry, DIN/ISO head-dimension comparison:
   https://www.wurthindustry.uk/web/media/downloads/brochures/en_wis/connect-volume-I.pdf
3. pgb-Europe, ISO 4032 M4 dimensional reference:
   https://www.pgb-europe.com/en-gb/246313/hexagon-nut-cl8-en-iso-4032-m4-zp
4. NASA RP-1228, *Fastener Design Manual*:
   https://ntrs.nasa.gov/citations/19900009424

These sources support dimensional/background checks. The added motor case
is a placement sensitivity; this analysis makes no purchase recommendation,
material-grade choice or actuator performance qualification.
