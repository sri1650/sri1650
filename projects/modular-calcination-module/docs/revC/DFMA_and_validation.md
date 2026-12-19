# Revision C design review — independent digital concept

## C1 / C2 — design definition and manufacture

- Coordinate system: tube along X, centre Z=200 mm from base underside. Base 850 x 320 x 8 mm. Tube 800 mm, OD100/ID90; 400 mm insulation, ID100/OD250; shell OD254. Retain 75 mm insulation as Rev A/B thermal trade-off.
- Reference side X=-300: two split clamp collars straddle a 12 mm cradle plate with nominal 2 mm axial gap on each side. This is a bilateral floating datum concept, not a proven clamped joint. Proposed clamp engagement, preload, slip and temperature-dependent compatibility remain open.
- Sliding side X=+300: open saddle supports gravity; removable upper keeper ID104 nominal prevents gross lift-off, but does not clamp tube. Cradle radius 51 mm with centre offset +1 mm gives cold bottom tangency. No axial bolt enters tube; tube slides through cradle rather than forcing a support to travel. Collar and keeper fastener holes shown, not the fasteners. Assumed 20 mm axial interface allowance is a reserved packaging budget, not an independently verified end seal or stroke. The 900 C conservative full-length growth is 10.2784 mm; subtracting 2 mm tolerance + 2 mm assembly reserves leaves 5.7216 mm. 1000 C sensitivity: 4.24 mm axial budget remains. Radial upper keeper nominal clearance is only 0.715 mm at 900 C before tolerance under a uniform-hot, bottom-tangent model; do not assert hot non-binding. At 1000 C margin 0.53 mm; revise tolerance/clearance with real support temperatures before release.
- **Critical**: existing insulation ID100 matches cold tube OD100. It must be reselected for compliance or redesigned for hot expansion; no qualified radial clearance, compressive load or thermal contact property. Shell/insulation remain thermal idealisations. No hot collision or service extraction sweep is claimed.
- Four saddles use a 12 mm profile plate, 6 mm foot and four 6 mm triangular gussets. Tube supports share one profile and housing supports share another. Foot/base through holes Ø9; proposed M8 fasteners and underside access require fixture design. Keeper fastener holes nominal Ø6.6 with pilot in support, thread and engagement review. Datum clamps/shell bands have split ears, nominal split gap 0.4 mm and fastener holes; bolts, weld beads and torques not specified. Shell support is separate from tube support; split bands allow conceptual access. Service view is exploded, not a verified extraction path.
- Proposed tolerances for quotation/discussion: cut profile ±0.5 mm, hole location ±0.25 mm, collar gap 2 ±0.5 mm; no release until tolerance stack, weld distortion, flatness, hot clearance and grip reviewed. Use common sheet stock and a drill/laser template; deburr, weld in locating fixture, measure saddle axis and hole pattern, inspect welds by qualified procedure. Supplier review of FeCrAl tube and insulation required. No tolerances certified.

### Proposed assembly sequence (planning only)
1. Verify cold base pattern and fixture access, align welded saddle subassemblies with locating jig.
2. Place tube into saddles without forcing; verify cold free travel. Review fixture/handling and lift support before any physical assembly.
3. Fit datum collars, retainers and separate lower housing/insulation. Check datum and nominal free travel. Design qualified clamp/bolt/preload solution before use.
4. Fit upper insulation and housing sections; install split bands; confirm service access. Retainer, hot compliance, guarding and gas/electrical design are release gates.
5. Verify no interference on approved cold and hot stack-up models; then independent safety and physical test review. Reverse sequence for service only after competent safe isolation and cooling procedure is defined.

## C6 / C8 — risk and validation matrix

All checks below are proposed future physical validation, not instructions to operate equipment. No physical work was undertaken. Thresholds are discussion targets, not safety limits or regulatory compliance.

| ID | Failure / impact | Current digital evidence | Future qualified validation gate | Status |
|---|---|---|---|---|
| V01 | Collar slips / axial datum lost | CAD collars and gaps | Supplier/material compatibility, clamp slip/preload tests and measured repeatability | Open |
| V02 | Keeper binds hot tube / overload | Free-growth and nominal allowance; small radial margin | Temperature map, hot tolerance stack, instrumented travel and reaction force; demonstrate unrestricted travel over required duty | Open |
| V03 | Insulation crushes / cracking / excess losses | ID100 contact idealisation and thickness sensitivity | Determine compressibility, expansion gap and effective conductivity with representative materials; inspect after cycling | Open |
| V04 | Weld/foot failure or misalignment | CAD mass, beam gravity screening only | Weldment calculations, qualified weld review, fixture and dimensional inspection, load and cycle tests | Open |
| V05 | Housing overheats / burn | ~79.7 C nominal analytical, wider sensitivity | Guard and surface temperature mapping with calibrated probes; independently assess access safety | Open |
| V06 | Gas restriction/leak / CO2 release | Empty-tube air proxy only | Process specialist design, gas/solids transport, leak/pressure and extraction review; no reliance on proxy | Open |
| V07 | Probe drift/dropout / misleading reading | 180 synthetic trials, including disagreement/data loss | Calibrated sensors, timestamp, uncertainty, reference disturbance and combined-fault tests; safety functions independent | Open |
| V08 | Tube creep and thermal fatigue | Datasheet screening and beam response | Supplier-approved allowable/life analysis and thermal cycling under qualified facility | Open |
| V09 | Heater/electrical/control failure | Not designed | Independent electrical, control, isolation and hazard review by qualified specialists | Open |
| V10 | Service access / pinch, hot parts | Exploded visualization only | Cold mock-up/service trial, qualified isolation plan and handling review | Open |

## C7 — virtual instrumentation architecture

- Suggested process reference: inner hot-zone sensor and ambient sensor; independent exterior probes A/B near representative housing locations, with axial mapping in future. Displacement measurement at sliding support relative to frame. Sensor technology, mounting, accuracy and temperature ratings not selected.
- Signal pipeline: timestamp and units -> finite value check -> redundant sensor comparison -> thermal residual and travel residual -> persistence filter -> logged diagnostic advisory. Never connect this software to a heater or safety control. The synthetic fault study uses known initial references, 1 Hz synthetic samples, fixed 5-sample persistence, and deliberately distinct faults; real noise, bias, drift, common-mode failures and cross-sensitivity are not validated.
- Both insulation degradation and cooling reduction trigger the same wall-residual alarm. Do not claim root-cause classification. A support travel residual flags possible restraint or sensor/temperature error; requires investigation. The alarm thresholds (12 C above reference, 6 C disagreement, 1.5 mm travel residual) are illustrative test values, not operating/safety thresholds.

## Release gates

Digital scope closed after geometry checks and tests. Physical design and manufacture gates not closed: thermal interface, local stress, creep, support material, alignment, welds, contact wear, clamps, sealing, actual reaction/solids handling, heater, guarding, electrical design, hazard review and physical validation. This independent concept is not Rivan IP or Rivan engineering work. No new Fusion cloud solve was used.
