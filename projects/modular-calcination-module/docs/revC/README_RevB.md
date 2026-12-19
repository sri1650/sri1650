# Modular calcination test-rig concept — Rev B
Independent portfolio study for Sri Charan Kumba | December 2026

A simplified high-temperature tube module, motivated by the public Rivan Mechanical Engineer (Calcination) vacancy. It is **not a Rivan design**, not a pressure vessel, not a functioning calciner, and not approved for manufacture or operation. No reaction chemistry, particulate transport, heating system, physical build or physical validation is claimed. The computational portfolio includes reduced-order finite-element verification and a user-run initial Fusion thermal study with unresolved correlation. See docs/REV_B_closeout.md.

## Reproduce on macOS
Use the extracted project directory in Terminal. From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python models/screen.py
python -m models.local_fea
```

CSV, JSON and PNG files are regenerated in `results/`. CAD is already exported. Optional regeneration requires a compatible CadQuery environment (2.8.0 used here; macOS wheel availability depends on Python/architecture):

```bash
python -m pip install -r requirements-cad.txt
python cad/generate_cad.py
```

## Original Fusion 360 handover (completed import and initial study; optional further work)
1. Upload `cad/calcination_layout.step` to a new project in the Data Panel and open the converted design. Keep this original as Rev A.
2. Inspect the browser and geometry; confirm 850 x 320 mm base envelope and 100 mm OD / 90 mm ID tube. Confirm 10 solids (depending on translation, they may arrive as bodies rather than components). Rename/reorganise bodies as needed.
3. Create a new editable master-layout sketch using dimensions in `design.json`; save separately. STEP import is not a native parametric timeline. The supplied CadQuery source is parametric.
4. Capture an isometric view and a section through the centre plane. Record Fusion import result, date, screenshot and any differences. Do not call the design manufactured or validated.
5. Optional next work: evaluate thermal stress with appropriate material data and boundary conditions, perform a mesh convergence study, document thermal bridges and real sliding-support details. Do not use a simple static stress result as lifetime or safety approval.

## Rev B evidence
- `docs/REV_B_closeout.md`: final scope, evidence and limitations.
- `models/local_fea.py`: local radial thermal and beam FE solvers; results in `results/local_*`.
- `docs/technical_report_revB.pdf`: final combined report, including original Rev A baseline and Rev B supplement.
- `docs/evidence/`: user screenshots; review privacy before publishing.

## Evidence
- `design.json`: single input file; SI internal units, CAD millimetres.
- `models/screen.py`: reproducible analytical models and sensitivity sweep.
- `tests/test_screen.py`: numerical regression and limiting-case tests.
- `results/`: computed CSV, JSON, charts and execution logs.
- `cad/`: STEP assembly, individual parts, SVG preview, generation source and CAD checks.
- `docs/`: BOM, qualitative FMEA, validation matrix, CV project entry and concept drawing.

## References and assumptions
- Rivan, Mechanical Engineer (Calcination), public advert: https://rivan.com/careers/mechanical-engineer-calcination (checked 11 December 2026).
- Kanthal, APM tube datasheet (updated 5 September 2024): https://www.kanthal.com/products/datasheets/material-datasheets/tube/kanthal-apm/ . Mean expansion coefficients and temperature-dependent modulus interpolated from tube tables; density 7100 kg/m³. 5.9 MPa is the stated 900°C creep benchmark for 1% elongation in 1000 h, not a permissible stress or a lifetime prediction. Commercial availability for the specified geometry and application compatibility not verified.
- Standard steady-state Fourier cylindrical conduction, Newton convection, Stefan–Boltzmann radiation, Darcy–Weisbach, Hagen–Poiseuille, ideal gas, Sutherland viscosity and Euler–Bernoulli beam equations. The constant insulation conductivity, shell conductivity, emissivity, convection, minor-loss K, load, boundary temperatures and travel allowance are illustrative design assumptions, not certified material data or Rivan requirements.

## Limitations
Thermal model excludes axial conduction, open-end radiation, contact resistance, penetrations and supports. It prescribes tube temperature instead of solving heater or process energy. Flow model uses dry air at uniform temperature with no solids, reactions, leaks, bends or real inlet geometry; the assumed K is only a sensitivity placeholder. Mechanics uses a two-zone expansion approximation and simplified span loading, not contact/creep analysis. The elastic fully restrained indicator is deliberately not a realistic stress prediction after yielding/creep. CAD represents cold envelope bodies; the actual sliding/fixed mechanisms, heater, seals, fasteners, guarding and compliant insulation interfaces are omitted. All physical development requires competent engineering and safety review.
