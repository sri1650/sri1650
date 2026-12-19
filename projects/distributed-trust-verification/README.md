# Distributed Trust and Verification

Context-aware source trust and value-of-information decision policies under correlated sensing faults. Across 86,400 held-out target decisions, adaptive trust reduced error from 21.91% (equal voting) to 6.10%, with independent verification requested for 72.14% of decisions.

**Methods:** reproducible model-based computational experiments with synthetic conditions, paired baselines and explicit validation boundaries.

### Run

Requires Python 3.12 (tested with 3.12.16), NumPy 2.3.5 and Matplotlib 3.10.8.

```bash
python -m pip install -r requirements.txt
python run.py
```

The default output directory is `results/`; optionally use `python run.py --out other_results` to preserve the existing output. Numeric results are deterministic for the declared seeds. The figure is `results/results.png`.

### Model

Eight notional sensing agents classify a target as occupying one of two candidate regions. At each step its true class S is generated with equal prior probability. A latent common disturbance B can reverse the observation shared by all sources, creating C = S xor B. Each sensor has its own reliability p(i), and measurements can be unavailable. The policy sees a context flag (normal/disturbed), available binary reports, and a simulated independent verification observation only if it requests a check. The context prior assigns q = P(B=1) = 0.04 or 0.24. The assumed independent verifier accuracy is 0.96; the actual sensor is intentionally weaker in one stress condition.

The probability of C is estimated from the weighted observed reports:
- log-odds(C=1) = sum of (2*y(i)-1)*logit(p(i)) over available reports;
- P(S=1 | reports) = q + (1-2q)*P(C=1 | reports).

The contextual method uses Beta pseudo-counts to estimate individual reliability (initial alpha = 3, beta = 1). After a paid independent check, the expected agreement with the latent C updates those counts using a leave-one-source-out posterior; this avoids using an agent's own report to score itself. A forgetting factor of 0.985 gradually discounts old evidence. This fractional update is an approximate Bayesian reliability tracker, not an exact joint posterior. Without a check, no new source evidence is added. For the independent-trust baseline, q is set to zero with otherwise identical machinery.

A value-of-information (VOI) rule verifies only if its expected immediate reduction in symmetric binary classification loss exceeds the check cost. If the prior target probability is s and the assumed verifier accuracy is r, expected Bayes error after checking is min(sr,(1-s)(1-r)) + min(s(1-r),(1-s)r). The query value is min(s,1-s) minus that expected error. After payment, the target probability is updated with the observed verifier result. The actual ground truth is never supplied to the policy.

### Comparative protocol

Seven methods are compared: equal vote without verification; equal vote with one periodic check every five steps; independent reliability with periodic checks; independent reliability with adaptive VOI; contextual reliability with periodic checks; contextual reliability with adaptive VOI; contextual reliability with a check at every step. Both periodic trust methods have exactly the same 20% query rate and check phase, allowing a budget-matched comparison. Adaptive methods use an identical cost and verifier setting but choose their own check rates.

The development split uses separate seed 202601. Settings were specified before running the test scenarios and are not selected retrospectively from test truth. The five held-out conditions use distinct seeds 202701–202705 and 48 independent episodes of 360 decision steps each (240 episodes, 86,400 target decisions; 8 potential reports per decision). They comprise new nominal instances, a shift in shared error probability, abrupt source reliability drift, weaker reference and increased dropout, and extra correlated subgroup errors not represented by the inference model. All paired methods receive exactly the same synthetic streams and reference observations. Learning during testing uses only the allowed observations as an online adaptation mechanism. No hidden target, noise, or source-level ground truth is passed into the policy.

Primary cost = 0.06 (dimensionless equivalent units of classification error). Also sweep 0.01, 0.03, 0.06, 0.10, 0.15, 0.25, 0.40. This is an abstract sensitivity study; it does not measure elapsed time, energy or bytes.

### Executed results

Pooled held-out metrics at the primary cost:

| Policy | Error | Check rate | Loss: error + 0.06 × check rate | Pre-check Brier | Pre-check ECE |
|---|---:|---:|---:|---:|---:|
| Equal / no check | 21.91% | 0% | 0.2191 | 0.1750 | 0.1189 |
| Equal / periodic | 19.84% | 20% | 0.2104 | 0.1750 | 0.1189 |
| Independent trust / periodic | 18.07% | 20% | 0.1927 | 0.1635 | 0.1010 |
| Independent trust / VOI | 9.00% | 59.16% | 0.1255 | 0.1521 | 0.0484 |
| Context trust / periodic | 17.10% | 20% | 0.1830 | 0.1428 | 0.0185 |
| Context trust / VOI | 6.10% | 72.14% | 0.1043 | 0.1404 | 0.0293 |
| Context trust / always | 5.79% | 100% | 0.1179 | 0.1382 | 0.0176 |

The contextual VOI approach trades more independent checks than independent-trust VOI for lower error and cost-adjusted loss in the chosen simulation. It also has lower loss than the always-check policy, despite its slightly higher error. The fixed periodic comparison isolates the effect of contextual modelling at the same check rate. Calibration improves versus the independent-trust VOI baseline but is not uniformly best: contextual periodic and always-check policies have lower pooled pre-check ECE. The weak-anchor/dropout stress condition has an 11.97% contextual VOI error; results should not be presented as robust when the reference is unreliable. At check cost 0.01→0.40, contextual VOI's rate falls from 87.89% to 9.57% while error rises from 5.96% to 17.43%. Its advantage in total decision loss relative to independent VOI nearly disappears at the highest tested costs.

Brier is the mean squared probabilistic error for the true target class. ECE is a ten-bin expected calibration error computed over predicted winning-class confidence. Pooled ECE is not an average of scenario ECEs; cancellation is possible, so per-scenario values are also reported. Error bars in Figure D are ± one standard error across independent episodes (48 in each displayed condition). These are not confidence intervals for real deployments.

### Files and checks

- `run.py`: full stream generator, policies, scoring, figure, and analytic QA.
- `requirements.txt`: tested package versions.
- `results/results.json`: scenario and aggregate results, seeds, QA and software versions.
- `results/aggregate.csv`: pooled held-out metrics.
- `results/results.csv`: scenario by policy (development separated from hold-out).
- `results/episodes.csv`: per-episode rates and losses for paired comparisons.
- `results/calibration.csv`: reliability curve bin counts, confidence and accuracy.
- `results/paired_differences.csv`: contextual VOI minus each comparator, scenario-level matched loss and episode-level standard error.
- `results/cost_sensitivity.csv`: cost sweep on held-out synthetic streams.
- `results/results.png`: summary figure.

QA asserts analytic posterior and no-report prior, reference isolation when not queried, high-cost verification disablement, seeded reproducibility, metric bounds, finite values, the exact cost identity and all expected rows. Run output states QA PASS. A second independent execution to a separate directory reproduced all six CSVs and results.json byte for byte. The independent verifier is noisy, not an oracle. Model parameters were fixed, not selected to maximise held-out metrics.

### Limitations and next research step

This is a synchronous, centrally evaluated binary sensing abstraction, not full multi-agent SLAM or a simulation of vehicle physics. It assumes an observed context flag, a prior for the shared disturbance probability, and an independent check of known nominal reliability; in practice these quantities require calibration. The generator intentionally introduces some model-compatible conditions and some misspecification. Fractional Beta updates ignore dependencies among contributing reports and do not explicitly propagate posterior uncertainty in the estimated reliability parameters. Sources are evaluated from received reports, not second-hand recommendations; collusion and intentional deception are not tested. The immediate query rule neglects delayed learning benefits, communication scheduling, resource limits and alternative actions such as delay or rejection. A check cost is dimensionless, not a measured bandwidth, energy or latency. The result cannot establish attack robustness, scalability to hundreds of agents, deployed performance, or a new scientific contribution.

