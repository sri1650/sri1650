# Wireless Capsule Power and Feedback Control

A controlled sensitivity extension using the **unchanged v0.3 numerical engine**. This experiment asks how actual wake energy and actual startup duration affect periodic sleep, while nominal scheduling and the motion controllers remain fixed.

The supplied full results contain **1,701 simulations**: 21 exact-nominal healthy references and 1,680 sensitivity/context cases over 60 shared random worlds. This is an exploratory study of known scenario generators with new draws. It is not hardware calibration or a new controller validation.

## Start here

- **RESULTS_SUMMARY.md** — complete numerical findings and limitations.
- **PREDICTIONS.md** — hypotheses and arithmetic recorded before the runs, with AI assistance disclosed.

Everything needed to run this extension is included in this folder. It does not depend on locating the previous project folder.

## Run on the Mac

From this project directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run_study.py
```

The command performs the targeted checks, regenerates the predictions, reproduces the experiment, builds the report and opens the viewer. Outputs save automatically to **reproductions/full**. Progress is printed during execution, and completed cases can be reused when the same frozen inputs are resumed.

Requirements use the same five pins as v0.3, including **ReportLab 4.4.9** for the earlier Python 3.9 compatibility issue. The intended Python range is **3.9–3.12**; SciPy's Apple-silicon wheel requires macOS 12 or later. This release was executed on Linux/Python 3.12 here. The user's v0.3 Mac completion is user-reported; v0.4 Mac reproduction remains the next local action.

An optional shorter reproduction is `python run_study.py --quick`. It contains 273 simulations and writes `reproductions/quick`. Its three draws per family are an installation/reproduction check, not a substitute for the supplied twenty-draw analysis.

## What changes, and what is held fixed

| Arm | Actual hardware levels | Other factor |
|---|---|---|
| Wake transition energy | 0.5, 1, 2, 4, 8, 10 mJ | Actual startup stays 50 ms |
| Startup time | 25, 50, 100, 200, 400 ms | Actual wake stays 1 mJ |

The 1 mJ / 50 ms baseline is shared and is executed once. The local planner still assumes 1 mJ / 50 ms throughout. Both compared policies use the same actual hardware, and every condition within a draw shares the same nuisance parameters and world arrays.

Observer PID covers all ten unique conditions. MPC covers baseline, 10 mJ wake and 400 ms startup only. Fixed20 is context at baseline hardware only. These are deliberately different scopes and should not be described as full sensitivity grids for every controller/policy.

## Read energy with useful work

The main comparison is periodic sleep versus continuously awake periodic sensing at matched actual hardware costs. Both use a nominal 2 Hz schedule. With slow startup, actual paid sends can be farther apart.

Report total electronics energy, tracking RMSE, complete send gaps, received sample age and final holding together. The descriptive energy screen requires at least 10% median paired saving, at most 0.5 mm median paired RMSE penalty, and no more than a five-percentage-point decrease in final holding. It does not guarantee absolute task success.

The finite episode includes an initial packet and endpoint events. A healthy 40 s baseline has 81 packets and 80 scheduled wakes. Therefore packet count divided by duration is 2.025/s, while the complete steady send gap remains 0.5 s. Use the appropriate quantity for the question.

## Model domain

The unchanged engine admits actual wake energy below the restart-to-floor energy reserve, approximately 11 mJ. The nominal ideal equal-power crossing at 11.025 mJ and the 12 mJ point appear only in algebraic calculations. No guard was removed to simulate them.

Admission is also not proof of completing startup and a packet. The initial healthy reference starts full and awake at 3.3 V. An example beginning exactly at restart voltage with no harvest has a different and smaller reserve.

## File map

| File | Purpose |
|---|---|
| `run_study.py` | One-command reproduction |
| `run_experiments.py` | Frozen jobs, checkpoints, pairing and statistics |
| `predictions.py`, `PREDICTIONS.md` | Algebraic predictions and assumptions |
| `tests_experiment.py`, `run_checks.py` | Targeted scientific checks |
| `build_outputs.py`, `viewer_template.html` | Figures, PDF, summary and offline viewer |
| `protocol.json` | Factors, random draws, endpoints and analysis declared before outcomes |
| `CORE_PROVENANCE.json` | Byte identity of v0.3 core/configuration/dependency inputs |
| `MODEL_SPEC_v03.md` | The unchanged numerical model specification |
| `results/reference`, `results/sensitivity` | Raw JSONL/CSV, summaries, pairings, freezes and traces |
| `results/predictions*` | Algebraic output; not counted as simulation runs |
| `HARDWARE_REQUIREMENTS.md` | Measurements needed to replace assumptions in a later research stage |
| `CONTRIBUTIONS.md` | Accurate record of user-reported and AI-assisted work |
| `V03_REFERENCE_RESULTS.md` | Previous study's historical result summary |

## Research scope

This is an illustrative one-axis model with prescribed coupling and external actuation independent of onboard energy. The energy values and model thresholds are not measured capsule specifications. The study supplies a reproducible sensitivity question and a list of influential measurements, not a hardware, clinical or admissions guarantee.

Published result tables and source reproduce the full release; large per-run traces and derived report/viewer are regenerated with the run command.
