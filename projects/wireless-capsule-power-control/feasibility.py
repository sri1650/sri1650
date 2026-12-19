#!/usr/bin/env python3
"""Analytical awake/scheduled-sleep energy and cadence feasibility study.

No navigation simulation, test cohort, controller tuning or motor model is
imported. All electrical constants are illustrative model settings. See
POWER_BUDGET.md for the distinction between average, phase and freshness checks.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
RATES = (0.0, 0.5, 1.0, 2.0, 2.5, 4.0, 5.0, 10.0, 20.0)
POLICIES = ("continuous_awake", "scheduled_sleep")


@dataclass(frozen=True)
class Budget:
    idle_power_w: float = .025
    sleep_power_w: float = .0005
    packet_energy_j: float = .0012
    wake_energy_j: float = .001
    boot_duration_s: float = .05
    awake_dwell_s: float = 0.0
    local_tx_deadline_s: float = .5
    receiver_age_limit_s: float = 1.5
    delivery_delay_bound_s: float = .05
    capacitance_f: float = .022
    voltage_floor_v: float = 2.4
    voltage_max_v: float = 3.3
    illustrative_start_voltage_v: float = 2.85

    def __post_init__(self):
        values = tuple(asdict(self).values())
        if not all(math.isfinite(v) for v in values):
            raise ValueError("All budget parameters must be finite")
        if min(self.sleep_power_w, self.packet_energy_j, self.wake_energy_j,
               self.boot_duration_s, self.awake_dwell_s, self.delivery_delay_bound_s) < 0:
            raise ValueError("Powers, energies and durations cannot be negative")
        if self.idle_power_w < self.sleep_power_w or self.idle_power_w <= 0:
            raise ValueError("Awake power must be positive and at least sleep power")
        if min(self.local_tx_deadline_s, self.receiver_age_limit_s, self.capacitance_f) <= 0:
            raise ValueError("Deadlines and capacitance must be positive")
        if not (0 <= self.voltage_floor_v <= self.illustrative_start_voltage_v <= self.voltage_max_v):
            raise ValueError("Invalid capacitor voltage interval")

    @property
    def active_duration_s(self):
        return self.boot_duration_s + self.awake_dwell_s


def cycle_budget(rate_hz: float, policy: str, p: Budget = Budget()) -> dict:
    """Ideal periodic energy requirement, including each cost exactly once.

    At zero rate, scheduled_sleep means silent retained sleep, not periodic wake.
    A zero-sleep-duration endpoint is reported but is not an eligible sleep cycle.
    Packet energy is instantaneous; capture/transmission latency is not modelled.
    """
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy {policy}")
    if not math.isfinite(rate_hz) or rate_hz < 0:
        raise ValueError("Rate must be finite and nonnegative")
    period = 1 / rate_hz if rate_hz else None
    result = {"policy": policy, "rate_hz": rate_hz, "period_s": period,
              "timing_valid": True, "positive_sleep_interval": False,
              "cycle_energy_j": None, "sleep_duration_s": None,
              "sleep_energy_j": None, "wake_transition_energy_j": None,
              "boot_idle_energy_j": None, "extra_awake_dwell_energy_j": None,
              "packet_energy_j": None, "awake_idle_energy_j": None}
    if rate_hz == 0:
        result.update(mean_required_power_w=p.idle_power_w if policy == "continuous_awake" else p.sleep_power_w,
                      status="silent_awake" if policy == "continuous_awake" else "silent_retained_sleep")
        return result
    if policy == "continuous_awake":
        energy = p.idle_power_w * period + p.packet_energy_j
        result.update(cycle_energy_j=energy, mean_required_power_w=energy / period,
                      awake_idle_energy_j=p.idle_power_w * period, packet_energy_j=p.packet_energy_j,
                      status="periodic_awake")
        return result
    sleep_time = period - p.active_duration_s
    if sleep_time < -1e-12:
        result.update(timing_valid=False, mean_required_power_w=None,
                      status="boot_and_dwell_exceed_period")
        return result
    sleep_time = max(0., sleep_time)
    sleep_energy = p.sleep_power_w * sleep_time
    boot_energy = p.idle_power_w * p.boot_duration_s
    dwell_energy = p.idle_power_w * p.awake_dwell_s
    total = sleep_energy + p.wake_energy_j + boot_energy + dwell_energy + p.packet_energy_j
    result.update(sleep_duration_s=sleep_time, sleep_energy_j=sleep_energy,
                  wake_transition_energy_j=p.wake_energy_j, boot_idle_energy_j=boot_energy,
                  extra_awake_dwell_energy_j=dwell_energy, packet_energy_j=p.packet_energy_j,
                  cycle_energy_j=total, mean_required_power_w=total / period,
                  positive_sleep_interval=sleep_time > 1e-12,
                  status="periodic_sleep" if sleep_time > 1e-12 else "zero_sleep_boundary")
    return result


def crossover(p: Budget = Budget()) -> dict:
    delta_power = p.idle_power_w - p.sleep_power_w
    overhead = p.wake_energy_j + delta_power * p.active_duration_s
    if delta_power == 0:
        return {"sleep_saves_power_below_hz": None, "minimum_worthwhile_sleep_s": None,
                "interpretation": "No idle-power saving is available"}
    return {"sleep_saves_power_below_hz": delta_power / overhead if overhead else None,
            "minimum_worthwhile_sleep_s": p.wake_energy_j / delta_power,
            "interpretation": "Strict saving when sleep time exceeds wake energy divided by idle-minus-sleep power; packet energy cancels"}


def peak_receiver_age_bound(rate_hz: float, delay_bound_s: float, consecutive_losses: int = 0) -> float | None:
    """Conditional deterministic bound, assuming at most k successive losses.

    None denotes no finite bound at zero cadence. This is not a guarantee for
    random channels that can lose arbitrarily many successive packets.
    """
    if rate_hz < 0 or delay_bound_s < 0 or not math.isfinite(rate_hz) or not math.isfinite(delay_bound_s):
        raise ValueError("Invalid rate/delay")
    if int(consecutive_losses) != consecutive_losses or consecutive_losses < 0:
        raise ValueError("consecutive_losses must be a nonnegative integer")
    return (consecutive_losses + 1) / rate_hz + delay_bound_s if rate_hz > 0 else None


def minimum_rate_for_age(age_limit_s: float, delay_bound_s: float, consecutive_losses: int = 0) -> float | None:
    if age_limit_s <= 0 or not math.isfinite(age_limit_s):
        raise ValueError("Invalid age limit")
    peak_receiver_age_bound(1, delay_bound_s, consecutive_losses)  # shared validation
    return (consecutive_losses + 1) / (age_limit_s - delay_bound_s) if age_limit_s > delay_bound_s else None


def minimum_candidate(policy: str, age_limit_s: float, delay_bound_s: float,
                      p: Budget = Budget(), consecutive_losses: int = 0) -> dict:
    """Least-energy eligible menu rate under local and conditional remote bounds."""
    required = minimum_rate_for_age(age_limit_s, delay_bound_s, consecutive_losses)
    options = []
    if required is not None:
        for rate in RATES[1:]:
            cb = cycle_budget(rate, policy, p)
            if not cb["timing_valid"] or (policy == "scheduled_sleep" and not cb["positive_sleep_interval"]):
                continue
            if rate + 1e-12 < max(required, 1 / p.local_tx_deadline_s):
                continue
            options.append(cb)
    selected = min(options, key=lambda r: r["mean_required_power_w"]) if options else None
    return {"policy": policy, "receiver_age_limit_s": age_limit_s, "delay_bound_s": delay_bound_s,
            "max_consecutive_losses_assumed": consecutive_losses,
            "required_rate_from_receiver_bound_hz": required,
            "local_minimum_rate_hz": 1 / p.local_tx_deadline_s,
            "candidate_exists": selected is not None,
            "selected_rate_hz": selected["rate_hz"] if selected else None,
            "minimum_required_power_w": selected["mean_required_power_w"] if selected else None}


def usable_energy(voltage_v: float, p: Budget = Budget()) -> float:
    if not math.isfinite(voltage_v) or voltage_v < p.voltage_floor_v or voltage_v > p.voltage_max_v:
        raise ValueError("Voltage outside declared usable range")
    return .5 * p.capacitance_f * (voltage_v ** 2 - p.voltage_floor_v ** 2)


def mean_budget_duration(energy_j: float, harvest_w: float, required_w: float) -> dict:
    """Average-energy equivalent duration; not a predicted brownout time."""
    if min(energy_j, harvest_w, required_w) < 0 or not all(math.isfinite(v) for v in (energy_j, harvest_w, required_w)):
        raise ValueError("Energy and powers must be finite and nonnegative")
    deficit = required_w - harvest_w
    return {"mean_deficit_w": deficit, "average_budget_non_depleting": deficit <= 1e-14,
            "mean_energy_equivalent_duration_s": energy_j / deficit if deficit > 1e-14 else None}


def cycle_events(rate_hz: float, policy: str, p: Budget) -> list[tuple[str, float, float, float]]:
    """(label, duration, continuous load, instantaneous debit), post-packet phase."""
    cb = cycle_budget(rate_hz, policy, p)
    if rate_hz <= 0 or not cb["timing_valid"] or (policy == "scheduled_sleep" and not cb["positive_sleep_interval"]):
        raise ValueError("A positive, timing-eligible cadence is required")
    if policy == "continuous_awake":
        return [("awake", cb["period_s"], p.idle_power_w, 0), ("packet", 0, 0, p.packet_energy_j)]
    return [("retained_sleep", cb["sleep_duration_s"], p.sleep_power_w, 0),
            ("wake_transition", 0, 0, p.wake_energy_j),
            ("boot", p.boot_duration_s, p.idle_power_w, 0),
            ("awake_dwell", p.awake_dwell_s, p.idle_power_w, 0),
            ("packet", 0, 0, p.packet_energy_j)]


def neutral_cycle_storage(rate_hz: float, policy: str, p: Budget = Budget()) -> dict:
    """Exact energy excursion at harvest equal to cycle mean, ideal lossless store."""
    cb = cycle_budget(rate_hz, policy, p)
    harvest = cb["mean_required_power_w"]
    cumulative = 0.
    points = [0.]
    for _, duration, load, debit in cycle_events(rate_hz, policy, p):
        cumulative += (load - harvest) * duration
        points.append(cumulative)
        cumulative += debit
        points.append(cumulative)
    return {"policy": policy, "rate_hz": rate_hz, "neutral_harvest_power_w": harvest,
            "cycle_net_energy_j": cumulative,
            "minimum_usable_storage_at_neutral_mean_j": max(points) - min(points),
            "minimum_post_packet_initial_energy_j": max(0., max(points)),
            "interpretation": "Ideal cyclic excursion at exactly balanced mean harvest; equality has zero reserve and is not a robust operating guarantee"}


def phase_audit(rate_hz: float, policy: str, harvest_w: float, initial_usable_j: float,
                capacity_usable_j: float, p: Budget = Budget()) -> dict:
    """Algebraic accounting of one constant-harvest cycle, including clipping.

    This is a handful of piecewise-linear energy steps, not a control/plant
    simulation. Instantaneous actions are unpaid if insufficient energy exists.
    """
    if min(harvest_w, initial_usable_j, capacity_usable_j) < 0 or initial_usable_j > capacity_usable_j:
        raise ValueError("Invalid harvest/storage")
    if not all(math.isfinite(v) for v in (harvest_w, initial_usable_j, capacity_usable_j)):
        raise ValueError("Non-finite harvest/storage")
    energy = initial_usable_j
    spent = received = spill = elapsed = 0.
    rows = []
    failed = None
    for label, duration, load, debit in cycle_events(rate_hz, policy, p):
        actual_duration = duration
        if load > harvest_w and energy + (harvest_w - load) * duration < -1e-14:
            actual_duration = energy / (load - harvest_w)
            failed = label
        received += harvest_w * actual_duration
        spent += load * actual_duration
        energy += (harvest_w - load) * actual_duration
        if energy > capacity_usable_j:
            spill += energy - capacity_usable_j
            energy = capacity_usable_j
        energy = max(0., energy)
        elapsed += actual_duration
        if failed is None and debit > energy + 1e-14:
            failed = label
        elif failed is None:
            energy -= debit
            spent += debit
        rows.append({"phase": label, "time_s": elapsed, "energy_usable_j": energy,
                     "required_instant_debit_j": debit, "cumulative_spent_j": spent,
                     "cumulative_harvest_j": received, "cumulative_spill_j": spill,
                     "phase_completed": failed is None})
        if failed:
            break
    residual = initial_usable_j + received - spent - spill - energy
    return {"policy": policy, "rate_hz": rate_hz, "harvest_power_w": harvest_w,
            "initial_usable_energy_j": initial_usable_j, "usable_capacity_j": capacity_usable_j,
            "cycle_completed": failed is None, "failed_phase": failed, "elapsed_s": elapsed,
            "final_usable_energy_j": energy, "energy_spent_j": spent,
            "harvest_energy_j": received, "spill_energy_j": spill,
            "energy_residual_j": residual, "phases": rows,
            "limitation": "One ideal constant-power cycle; no voltage converter, clock error, packet duration, radio delivery or plant-control guarantee"}


def write_csv(path: Path, rows: list[dict]) -> None:
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader(); writer.writerows(rows)


def generate(out: Path, p: Budget = Budget(), quick: bool = False) -> dict:
    results = out / "results"; figures = out / "figures"
    results.mkdir(parents=True, exist_ok=True); figures.mkdir(parents=True, exist_ok=True)
    rates = []
    for policy in POLICIES:
        for rate in RATES:
            row = cycle_budget(rate, policy, p)
            age = peak_receiver_age_bound(rate, p.delivery_delay_bound_s)
            row.update(local_interval_bound_met=bool(rate and 1 / rate <= p.local_tx_deadline_s + 1e-12),
                       no_loss_receiver_peak_age_bound_s=age,
                       no_loss_receiver_age_bound_met=age is not None and age <= p.receiver_age_limit_s + 1e-12,
                       electrical_constants_status="illustrative model assumptions; not measured hardware")
            rates.append(row)
    write_csv(results / "feasibility_rates.csv", rates)

    awake2 = cycle_budget(2, "continuous_awake", p)
    sleep2 = cycle_budget(2, "scheduled_sleep", p)
    cross = crossover(p)
    energy_initial = usable_energy(p.illustrative_start_voltage_v, p)
    energy_full = usable_energy(p.voltage_max_v, p)
    power_rows = []
    duration_rows = []
    powers = np.linspace(0, .060, 61 if quick else 301)
    for power in powers:
        for policy in POLICIES:
            base = p.idle_power_w if policy == "continuous_awake" else p.sleep_power_w
            per_packet = p.packet_energy_j if policy == "continuous_awake" else p.packet_energy_j + p.wake_energy_j + (p.idle_power_w - p.sleep_power_w) * p.active_duration_s
            bound = max(0., (power - base) / per_packet) if per_packet > 0 else None
            eligible = [row["rate_hz"] for row in rates if row["policy"] == policy and row["mean_required_power_w"] is not None
                        and row["mean_required_power_w"] <= power + 1e-14
                        and (row["rate_hz"] == 0 or policy == "continuous_awake" or row["positive_sleep_interval"])]
            deadline_eligible = [r for r in eligible if r > 0 and 1 / r <= p.local_tx_deadline_s + 1e-12]
            power_rows.append({"harvest_power_w": float(power), "policy": policy,
                               "silent_state_average_sustainable": power >= base - 1e-14,
                               "average_budget_rate_upper_bound_hz": bound,
                               "sleep_timing_rate_supremum_hz": 1 / p.active_duration_s if policy == "scheduled_sleep" and p.active_duration_s > 0 else None,
                               "greatest_average_and_timing_eligible_menu_rate_hz": max(eligible) if eligible else None,
                               "local_deadline_menu_rate_exists": bool(deadline_eligible),
                               "meaning": "Necessary constant-average budget only; not a dynamic guarantee"})
            cb = awake2 if policy == "continuous_awake" else sleep2
            if cb["mean_required_power_w"] is not None and (policy == "continuous_awake" or cb["positive_sleep_interval"]):
                duration_rows.append({"harvest_power_w": float(power), "policy": policy, "rate_hz": 2,
                                      "initial_usable_energy_j": energy_initial,
                                      **mean_budget_duration(energy_initial, float(power), cb["mean_required_power_w"])})
    write_csv(results / "feasibility_power_sweep.csv", power_rows)
    write_csv(results / "feasibility_duration.csv", duration_rows)

    sensitivity_wake = []; sensitivity_boot = []
    for rate in (2., 5., 10.):
        for wake in np.linspace(0, .005, 21 if quick else 101):
            pp = replace(p, wake_energy_j=float(wake))
            row = cycle_budget(rate, "scheduled_sleep", pp)
            row.update(wake_energy_setting_j=float(wake), **crossover(pp))
            sensitivity_wake.append(row)
        for boot in np.linspace(0, .25, 26 if quick else 126):
            pp = replace(p, boot_duration_s=float(boot))
            row = cycle_budget(rate, "scheduled_sleep", pp)
            row.update(boot_duration_setting_s=float(boot), **crossover(pp))
            sensitivity_boot.append(row)
    write_csv(results / "feasibility_wake_sensitivity.csv", sensitivity_wake)
    write_csv(results / "feasibility_boot_sensitivity.csv", sensitivity_boot)

    age_grid = np.linspace(.1, 2, 20 if quick else 39)
    delay_grid = np.linspace(0, 1.5, 16 if quick else 31)
    deadline_rows = [minimum_candidate(policy, float(age), float(delay), p)
                     for policy in POLICIES for delay in delay_grid for age in age_grid]
    # A separate explicit bounded-loss table avoids treating no-loss envelopes
    # as packet-delivery guarantees.
    loss_rows = []
    for rate in RATES[1:]:
        for losses in (0, 1, 2, 3, 5):
            age = peak_receiver_age_bound(rate, p.delivery_delay_bound_s, losses)
            loss_rows.append({"rate_hz": rate, "max_consecutive_losses_assumed": losses,
                              "delay_bound_s": p.delivery_delay_bound_s, "conditional_peak_age_bound_s": age,
                              "receiver_age_limit_s": p.receiver_age_limit_s,
                              "conditional_bound_passes": age <= p.receiver_age_limit_s + 1e-12,
                              "unbounded_random_loss_guarantee": False})
    write_csv(results / "feasibility_deadline_grid.csv", deadline_rows)
    write_csv(results / "feasibility_loss_bounds.csv", loss_rows)

    phase_results = []
    storage = []
    for policy in POLICIES:
        cb = cycle_budget(2, policy, p)
        if not cb["timing_valid"] or (policy == "scheduled_sleep" and not cb["positive_sleep_interval"]):
            continue
        storage.append(neutral_cycle_storage(2, policy, p))
        # Two illustrative capacities at neutral mean input, same cycle phase.
        for cap in (.002, energy_full):
            audit = phase_audit(2, policy, cb["mean_required_power_w"], cap, cap, p)
            phase_results.append(audit)
    phase_rows = []
    for j, result in enumerate(phase_results):
        for row in result["phases"]:
            phase_rows.append({"audit_id": j, "policy": result["policy"], "rate_hz": 2,
                               "harvest_power_w": result["harvest_power_w"], "usable_capacity_j": result["usable_capacity_j"], **row})
    write_csv(results / "feasibility_phase_audits.csv", phase_rows)

    provenance = []
    for name, value in asdict(p).items():
        note = "Illustrative project setting; not identified from either cited paper."
        if name == "idle_power_w":
            note += " Includes awake monitor/scheduler overhead; do not add the existing 0.4 mW again."
        elif name == "sleep_power_w":
            note += " Includes retained timer/state; no separate retention debit."
        elif name == "wake_energy_j":
            note += " Additional transition/restore debit, excludes boot idle draw."
        elif name == "boot_duration_s":
            note += " Draws idle_power_w during this whole interval; no extra energy parameter is added."
        elif name == "illustrative_start_voltage_v":
            note += " Chosen budget illustration using the old target voltage, not a statement of simulation initial state."
        provenance.append({"parameter": name, "value": value, "provenance": "illustrative_project_assumption", "note": note})
    write_csv(results / "feasibility_assumptions.csv", provenance)

    # Figure 1: analytic rate curves and actual candidate menu.
    fig, ax = plt.subplots(figsize=(9, 5.5))
    xx = np.linspace(0, 20, 401)
    for policy, label, color in [("continuous_awake", "Continuous awake", "#275e91"),
                                  ("scheduled_sleep", "Scheduled sleep", "#16836b")]:
        yy = []
        for rate in xx:
            row = cycle_budget(float(rate), policy, p)
            valid = row["timing_valid"] and (rate == 0 or policy == "continuous_awake" or row["positive_sleep_interval"])
            yy.append(1000 * row["mean_required_power_w"] if valid else np.nan)
        ax.plot(xx, yy, color=color, label=label)
        rr = [r for r in rates if r["policy"] == policy and r["mean_required_power_w"] is not None
              and (r["rate_hz"] == 0 or policy == "continuous_awake" or r["positive_sleep_interval"])]
        ax.scatter([r["rate_hz"] for r in rr], [1000 * r["mean_required_power_w"] for r in rr], color=color, s=25)
    ax.axvspan(0, min(20, 1 / p.local_tx_deadline_s), color="#ce7757", alpha=.12,
               label=f"Planned intervals exceed {p.local_tx_deadline_s:g} s local sent deadline")
    if cross["sleep_saves_power_below_hz"] is not None:
        ax.axvline(cross["sleep_saves_power_below_hz"], color="grey", linestyle="--", label="Equal average energy")
    ax.set(xlabel="Requested packet cadence (Hz)", ylabel="Required average electronics power (mW)",
           title="Idle demand, wake overhead and packet cadence — illustrative analytical budget")
    ax.grid(alpha=.2); ax.legend(fontsize=8)
    fig.text(.5, .01, "Mean-power conditions are necessary checks; they do not guarantee a packet can be powered or delivered on time.", ha="center", fontsize=8)
    fig.tight_layout(rect=(0, .04, 1, 1)); fig.savefig(figures / "feasibility_required_power.png", dpi=170); plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    for rate in (2., 5., 10.):
        for ax, rows, xkey, scale, xlabel in [(axes[0], sensitivity_wake, "wake_energy_setting_j", 1000, "Wake transition energy (mJ)"),
                                             (axes[1], sensitivity_boot, "boot_duration_setting_s", 1000, "Boot latency (ms)")]:
            rr = [r for r in rows if r["rate_hz"] == rate]
            ys = [1000 * r["mean_required_power_w"] if r["mean_required_power_w"] is not None and r["positive_sleep_interval"] else np.nan for r in rr]
            ax.plot([scale * r[xkey] for r in rr], ys, label=f"{rate:g} Hz")
            ax.set(xlabel=xlabel, ylabel="Scheduled-sleep demand (mW)"); ax.grid(alpha=.2)
    axes[0].axvline(p.wake_energy_j * 1000, color="grey", ls="--", lw=1)
    axes[1].axvline(p.boot_duration_s * 1000, color="grey", ls="--", lw=1)
    axes[0].legend(); axes[1].legend()
    fig.suptitle("Wake energy and boot latency sensitivity — other parameters held fixed")
    fig.text(.5, .01, "Missing curve portions have no positive sleep interval. Boot idle energy is included once; dashed lines are nominal settings.", ha="center", fontsize=8)
    fig.tight_layout(rect=(0, .04, 1, .95)); fig.savefig(figures / "feasibility_wake_boot_sensitivity.png", dpi=170); plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True)
    for ax, policy in zip(axes, POLICIES):
        rr = [r for r in deadline_rows if r["policy"] == policy]
        values = np.array([1000 * r["minimum_required_power_w"] if r["candidate_exists"] else np.nan for r in rr]).reshape(len(delay_grid), len(age_grid))
        ax.set_facecolor("#dddddd")
        im = ax.imshow(values, origin="lower", aspect="auto", extent=[age_grid.min(), age_grid.max(), delay_grid.min(), delay_grid.max()],
                       vmin=0, vmax=max(50, np.nanmax(values) if np.any(np.isfinite(values)) else 50), cmap="viridis")
        ax.plot(p.receiver_age_limit_s, p.delivery_delay_bound_s, "*", ms=12, color="#ff6347", markeredgecolor="white")
        ax.set(xlabel="Assumed receiver age limit (s)", title=policy.replace("_", " ").title())
        fig.colorbar(im, ax=ax, label="Minimum mean demand from rate menu (mW)")
    axes[0].set_ylabel("Assumed maximum delivery delay (s)")
    fig.suptitle("Conditional no-loss age envelope, also respecting the local transmission deadline")
    fig.text(.5, .015, "Grey: no eligible menu rate. Star: nominal values. Delay bounds and successful delivery are assumptions, not scheduler observations.", ha="center", fontsize=8)
    fig.tight_layout(rect=(0, .05, 1, .94)); fig.savefig(figures / "feasibility_deadline_envelope.png", dpi=170); plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    vv = np.linspace(p.voltage_floor_v, p.voltage_max_v, 201)
    axes[0].plot(vv, [1000 * usable_energy(float(v), p) for v in vv], color="#275e91")
    axes[0].plot(p.illustrative_start_voltage_v, energy_initial * 1000, "o", color="#d46f18")
    axes[0].set(xlabel="Initial capacitor voltage (V)", ylabel="Usable energy above declared floor (mJ)", title="Finite reserve, not an extra power source")
    for policy in POLICIES:
        rr = [r for r in duration_rows if r["policy"] == policy and r["mean_energy_equivalent_duration_s"] is not None]
        axes[1].plot([1000 * r["harvest_power_w"] for r in rr], [r["mean_energy_equivalent_duration_s"] for r in rr], label=policy.replace("_", " "))
    axes[1].set(xlabel="Constant harvested power (mW)", ylabel="Mean-energy equivalent duration (s)", ylim=(0, 20), xlim=(0, 35),
                title=f"2 Hz; illustrative initial voltage {p.illustrative_start_voltage_v:g} V")
    axes[1].legend(fontsize=8)
    for ax in axes: ax.grid(alpha=.2)
    fig.text(.5, .01, "Duration uses reserve / average deficit. It is not predicted brownout time: packet bursts, startup, clipping and outages can fail earlier.", ha="center", fontsize=8)
    fig.tight_layout(rect=(0, .04, 1, 1)); fig.savefig(figures / "feasibility_energy_reserve.png", dpi=170); plt.close(fig)

    default_examples = [minimum_candidate(policy, p.receiver_age_limit_s, p.delivery_delay_bound_s, p, k)
                        for policy in POLICIES for k in (0, 1, 2)]
    strict_examples = [minimum_candidate(policy, .5, p.delivery_delay_bound_s, p) for policy in POLICIES]
    summary = {
        "status": "Analytical illustrative power/cadence sensitivity; no new plant or hardware experiment",
        "schema_version": "1.0", "quick": quick, "assumptions": asdict(p), "candidate_rates_hz": list(RATES),
        "cost_accounting": {"sleep_retention": "Timer/state retention is included in sleep power, not added again",
                            "wake_transition": "Extra instantaneous transition/restore energy, excludes boot idle energy",
                            "boot": "Idle power throughout boot duration; paid once as power times time",
                            "awake_monitor": "Awake scheduler/monitor overhead is included in idle power, not added again",
                            "packet": "One instantaneous capture/telemetry debit; attempted energy-starved actions cannot count as sent"},
        "formulas": {"awake_mean_power": "P_idle + f E_packet",
                     "sleep_mean_power": "P_sleep + f [E_wake + E_packet + (P_idle-P_sleep)(t_boot+t_awake_dwell)]",
                     "sleep_timing": "1/f > t_boot+t_awake_dwell for positive scheduled sleep",
                     "conditional_peak_receiver_age": "(k+1)/f + delta_max, only if at most k consecutive losses and bounded delay",
                     "usable_energy": "0.5 C (V_start^2 - V_floor^2)",
                     "mean_energy_equivalent_duration": "E_usable / (P_required-P_harvest), only for positive average deficit"},
        "worked_2hz": {"continuous_awake": awake2, "scheduled_sleep": sleep2,
                       "local_transmission_interval_s": .5,
                       "conditional_peak_receiver_age_no_loss_s": peak_receiver_age_bound(2, p.delivery_delay_bound_s),
                       "conditional_peak_receiver_age_one_loss_s": peak_receiver_age_bound(2, p.delivery_delay_bound_s, 1),
                       "conditional_peak_receiver_age_two_losses_s": peak_receiver_age_bound(2, p.delivery_delay_bound_s, 2)},
        "crossover": cross, "candidate_rate_table": rates,
        "buffer": {"usable_energy_at_illustrative_start_j": energy_initial, "usable_energy_at_max_voltage_j": energy_full,
                   "neutral_cycle_storage": storage},
        "phase_audits": phase_results, "default_deadline_examples": default_examples,
        "hypothetical_receiver_0p5s_limit_examples": strict_examples,
        "sources": [{"id": "Leong2018", "title": "Transmission scheduling for remote state estimation and control with an energy harvesting sensor",
                     "doi": "10.1016/j.automatica.2018.01.027", "url": "https://mural.maynoothuniversity.ie/id/eprint/13289/",
                     "use": "Background on jointly treating estimation and harvesting constraints; no optimality transfer"},
                    {"id": "Murliky2022", "title": "Tracking and Dynamic Tuning of a Wireless Powered Endoscopic Capsule",
                     "doi": "10.3390/s22186924", "url": "https://www.mdpi.com/1424-8220/22/18/6924",
                     "use": "Background on pose-dependent coupling and electrical tuning; no calibration of this budget"}],
        "limitations": ["Average harvested power at least required mean is necessary for nondepleting long-term operation, not sufficient for any packet deadline.",
                        "Local sent age is not the accepted age at the remote estimator; there is no acknowledgement channel in this model.",
                        "Unbounded runs of packet loss preclude a deterministic finite receiver-age guarantee from cadence alone.",
                        "The phase audit is a one-cycle constant-harvest calculation with instantaneous events and ideal energy storage, not a complete device simulation.",
                        "Wake/boot, idle/sleep, packet and capacitor values are illustrative, not fitted hardware measurements.",
                        "These calculations do not establish estimator accuracy, control stability, tracking performance, clinical performance or algorithmic novelty.",
                        "No motor or external magnetic navigation energy is included in this sensing/telemetry electronics budget."]}
    (results / "feasibility_summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"awake_2hz_mw": 1000 * awake2["mean_required_power_w"],
                      "sleep_2hz_mw": 1000 * sleep2["mean_required_power_w"] if sleep2["mean_required_power_w"] is not None else None,
                      "sleep_crossover_hz": cross["sleep_saves_power_below_hz"],
                      "usable_at_start_mj": 1000 * energy_initial,
                      "output": str(out)}, indent=2))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", "--output", type=Path, default=HERE / "feasibility_reproduction")
    parser.add_argument("--quick", action="store_true", help="Reduce analytical grid/curve density; no parameter tuning")
    parser.add_argument("--wake-energy-mj", type=float, default=1.)
    parser.add_argument("--boot-ms", type=float, default=50.)
    parser.add_argument("--awake-dwell-ms", type=float, default=0.)
    parser.add_argument("--tx-deadline-s", type=float, default=.5)
    parser.add_argument("--receiver-age-limit-s", type=float, default=1.5)
    parser.add_argument("--delay-bound-s", type=float, default=.05)
    args = parser.parse_args()
    p = Budget(wake_energy_j=args.wake_energy_mj / 1000, boot_duration_s=args.boot_ms / 1000,
               awake_dwell_s=args.awake_dwell_ms / 1000, local_tx_deadline_s=args.tx_deadline_s,
               receiver_age_limit_s=args.receiver_age_limit_s, delivery_delay_bound_s=args.delay_bound_s)
    generate(args.out, p, args.quick)


if __name__ == "__main__":
    main()
