# Review record

Computational study and results assembled in collaboration with ChatGPT for Sri Charan Kumba, December 2026. Generated and tested here; the candidate should reproduce the code, inspect logs and explain assumptions before presenting the evidence. Do not claim to have captured the recordings, operated a warehouse robot, implemented Dexory software, or achieved physical deployment metrics.

## Code revision note

The original complete development and evaluation runs were executed with SHA-256 `f430f82302aa9717c26bfa536e26c03f77cbae7fe946685404fc50ddc30c165a`. A subsequent unit test exposed that the in-memory initial pose was a view of the reference array; the current source detaches it with `.copy()` to prevent later reference mutations from changing initialisation. It does not alter normal generated data. The original source snapshot is retained in `docs/benchmark_source_v1.py` for provenance, and the final regression tests passed. The completed run manifests refer to the original source. A later full rerun attempt exceeded the environment execution window; complete original result tables are retained. Representative outputs may have been refreshed by the rerun; standard data generation and numeric parameters are unchanged. The timestamp ablation was executed with the corrected source.

## Candidate review questions

- Explain pose composition in SE(2), the difference between point-to-point and point-to-line ICP, correspondence rejection, Huber weighting, and when an aisle is unobservable.
- Explain why delayed scan data can drag the estimate away from the current position, and why timestamp gating is the primary improvement in that case.
- Distinguish synthetic warehouse frames from measured indoor scan geometry and injected rigid transforms.
- Describe the 143 false-accept frames and why low residual cannot be treated as proof of safety. Explain how an independent reference replay and real robot tests would assess that risk.
- Describe the failed structural-only map ablation and the clean-scan trade-off. Give an incident handover without overclaiming.
