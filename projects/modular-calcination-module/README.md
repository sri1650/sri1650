# Modular calcination module — Revision C

**Mechanical design · CAD · DFMA · thermal and structural analysis**

A completed computational mechanical design and DFMA study for a modular high-temperature tube module. The scope covers design iteration, model-based thermal and mechanical screening, process balances, should-cost and virtual diagnostics. It is an independent portfolio study, not construction or operating documentation.

**Contribution record.** Sri Charan Kumba performed the original Fusion CAD inspection, dimensional and interference checks, thermal simulation and reproduction of the initial Python screening results. ChatGPT produced the subsequent CAD, solver code, numerical results and technical documentation. All results are computational; physical qualification is a separate stage.

## Results

- Rev A/B: 25 to 75 mm insulation predicts 537.7 to 270.0 W radial loss (49.8%); local shell-free radial FE matches analytical reference at 80.50 C. User Fusion minimum 125.12 C; radiation-only prediction 125.56 C suggests one potential explanation, not established cause. Local beam FE screens gravity loading only.
- Rev C: 40 valid STEP solids, no positive-volume cold intersections. Replace four thick cradles with plate/foot/gusset supports; support-only net steel mass 23.29 to 12.95 kg (44.4%). Two datum collars and sliding keeper, independent split shell bands; fasteners, clamp strength, welds and hot compliance unqualified.
- Illustrative four-support should-cost: £544 vs £524 at one set; £325 vs £180 at 100; £323 vs £177 at 1000. Not quotes or whole rig cost. Rates, times and stock yields assumed; sensitivity in CSV.
- Illustrative CaCO3 balance at 1 kg/h, 98% purity, 90% conversion: 0.388 kg/h CO2 and 0.950 kW modelled energy demand (reaction + feed sensible + radial loss). 22.0% reduction in that limited total vs 25 mm insulation; not plant efficiency or heater sizing.
- Synthetic virtual diagnostic campaign: 180/180 defined cases passed (30 seeds x 6 cases); no measured data, no safety control. 32 automated numerical checks passed locally.

## Reproduce locally (macOS)

From the extracted project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python models/screen.py
python -m models.local_fea
python -m models.revC
```

CSV/JSON/plots in `results/` and `results/revC/`. No Fusion cloud solves or CAD regeneration required. CAD source is parametric, STEP geometry is not a native Fusion feature timeline. Optional CAD regeneration in a compatible CadQuery environment: install `requirements-cad.txt`, run `python cad/generate_revC.py`. Concept drawing generation: `python docs/revC/make_drawings.py` (optional CairoSVG and matplotlib). Reproducibility checks use the exported CAD summary; full geometry recomputation requires CadQuery.

## Open the evidence
- `cad/revC/calcination_revC.step` — final cold assembly; `cad/revC/cad_check.json` — geometry log.
- `docs/revC/RC-001_layout.pdf`, `RC-002_support.pdf` — dimensioned concept drawings.
- `docs/revC/BOM_RevC.csv`, `DFMA_and_validation.md` — proposed manufacture, assembly, risk and validation gates.
- `models/revC.py`, `tests/test_revC.py` — process, travel, cost, diagnostic models and tests.
- `results/revC/` — executed results, plots, log and campaign.
- `docs/technical_report_revB.pdf` — original baseline/verification evidence; `docs/revC/Revision_C_report.pdf` — final addendum; `docs/revC/Case_Study.pdf` — two-page engineering case study.

## Model basis and references
- Kanthal APM tube datasheet: https://www.kanthal.com/products/datasheets/material-datasheets/tube/kanthal-apm/ . See Rev A/B report for interpolation assumptions; creep benchmark is not allowable stress.
- Calcination reference: *A low-carbon approach for lime production using self-propagating high temperature synthesis-driven limestone calcination*, Renewable and Sustainable Energy Reviews (2024), https://www.sciencedirect.com/science/article/pii/S1364032124009183 . Standard reaction heat ~178 kJ/mol. The Rev C approximate heat balance does not adjust enthalpy for temperature; cp 1 kJ/kg K, purity, conversion and recovery are scenarios, not measured or inferred operating conditions. No equilibrium/kinetics, real heat recovery, solids transport or actual gas flow.
- All commercial rates, time assumptions, tolerances, material yield and monitoring thresholds are explicit illustrations. No physical safety or production readiness. All high-temperature equipment would require competent multidisciplinary design, hazard review, physical tests and supplier-approved materials.
