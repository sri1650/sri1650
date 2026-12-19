"""External estimation/control. This module never receives true plant states.

All estimator parameters are nominal. Packets use a common 20 Hz candidate
clock, allowing timestamp-exact fixed-lag replay of delayed/reordered data.
"""
from __future__ import annotations

import math
import time
from functools import lru_cache

import numpy as np
from scipy import sparse
from scipy.linalg import expm

try:
    import osqp
except ImportError:
    osqp = None


@lru_cache(maxsize=256)
def discrete_model(period, mass, drag, process_std):
    """Exact continuous-to-discrete nominal augmented (x,v,disturbance) model."""
    f = np.array([[0., 1., 0.], [0., -drag / mass, 1. / mass], [0., 0., 0.]])
    q = np.diag(np.square(process_std))
    van_loan = np.block([[f, q], [np.zeros((3, 3)), -f.T]])
    transition = expm(van_loan * period)
    a = transition[:3, :3]
    qd = transition[:3, 3:] @ a.T
    qd = 0.5 * (qd + qd.T)
    decay = math.exp(-drag * period / mass)
    cv = mass / drag * (1. - decay)
    b = np.array([(period - cv) / drag, (1. - decay) / drag, 0.])
    return a, b, qd


class TimestampObserver:
    """A fixed-lag Kalman filter with effective disturbance augmentation.

    advance() takes the force actually commanded over the previous interval.
    update() inserts a packet at its sample index and replays ONLY estimates,
    never historical control decisions. The prior at the retained-window edge
    contains information received before that edge. Older packets are rejected.
    """
    def __init__(self, period, nominal_mass, nominal_drag, measurement_std,
                 process_std=(0.00003, 0.02, 0.0005), lag_seconds=1.5):
        self.period = period
        self.A, self.B, self.Q = discrete_model(period, nominal_mass, nominal_drag, process_std)
        self.nominal_mass, self.nominal_drag = nominal_mass, nominal_drag
        self.process_std = tuple(process_std)
        self.R = measurement_std ** 2
        self.max_lag = max(1, int(round(lag_seconds / period)))
        self.index = self.base = 0
        self.base_prior_mean = np.zeros(3)
        self.base_prior_cov = np.diag([0.001 ** 2, 0.01 ** 2, 0.003 ** 2])
        self.states = {0: self.base_prior_mean.copy()}
        self.covariances = {0: self.base_prior_cov.copy()}
        self.priors = {0: (self.base_prior_mean.copy(), self.base_prior_cov.copy())}
        self.controls = {}
        self.measurements = {}
        self.seen = set()
        self.last_sample_index = -1
        self.latest_packet = None
        self.accepted = self.rejected_old = self.duplicates = self.reordered = 0
        self.innovation_nis = []

    @property
    def mean(self):
        return self.states[self.index]

    @property
    def covariance(self):
        return self.covariances[self.index]

    def advance(self, index, applied_previous):
        if index != self.index + 1:
            raise ValueError("Observer must advance by one candidate/control interval")
        self.controls[self.index] = float(applied_previous)
        m = self.A @ self.mean + self.B * applied_previous
        p = self.A @ self.covariance @ self.A.T + self.Q
        self.index = index
        self.priors[index] = (m.copy(), p.copy())
        self.states[index], self.covariances[index] = m, p
        new_base = max(0, index - self.max_lag)
        if new_base > self.base:
            self.base_prior_mean, self.base_prior_cov = [v.copy() for v in self.priors[new_base]]
            for collection in (self.states, self.covariances, self.priors, self.controls, self.measurements):
                for old in list(collection):
                    if old < new_base:
                        del collection[old]
            self.base = new_base

    def update(self, packet):
        j = int(packet["sample_index"])
        sequence = int(packet["sequence"])
        if sequence in self.seen:
            self.duplicates += 1
            return False
        self.seen.add(sequence)
        if j < self.base:
            self.rejected_old += 1
            return False
        if j > self.index:
            raise ValueError("Packet sample time lies in the future")
        if j < self.last_sample_index:
            self.reordered += 1
        self.measurements[j] = float(packet["position_m"])
        new_packet_nis = None
        for k in range(j, self.index + 1):
            if k == self.base:
                m, p = self.base_prior_mean.copy(), self.base_prior_cov.copy()
            else:
                m = self.A @ self.states[k - 1] + self.B * self.controls[k - 1]
                p = self.A @ self.covariances[k - 1] @ self.A.T + self.Q
            self.priors[k] = (m.copy(), p.copy())
            if k in self.measurements:
                innovation = self.measurements[k] - m[0]
                innovation_var = float(p[0, 0] + self.R)
                gain = p[:, 0] / innovation_var
                m = m + gain * innovation
                ikh = np.eye(3)
                ikh[:, 0] -= gain
                p = ikh @ p @ ikh.T + self.R * np.outer(gain, gain)
                p = 0.5 * (p + p.T)
                if k == j:
                    new_packet_nis = innovation ** 2 / innovation_var
            self.states[k], self.covariances[k] = m, p
        self.accepted += 1
        if new_packet_nis is not None:
            self.innovation_nis.append(float(new_packet_nis))
        if j > self.last_sample_index:
            self.last_sample_index = j
            self.latest_packet = dict(packet)
        return True


class EnergyBelief:
    """Telemetry-only bounded forecast, not access to the live capacitor.

    Last-packet power is persisted as a mean hypothesis. Bounds widen with age
    to expose unobserved changes and unknown packet losses/mode transitions.
    The forecast is diagnostic and does not arbitrarily delete external force.
    """
    def __init__(self, capacitance, voltage_max, voltage_brownout, power_idle,
                 power_sleep, packet_energy, voltage_std, power_std):
        self.capacitance = capacitance
        self.emax = .5 * capacitance * voltage_max ** 2
        self.emin = .5 * capacitance * voltage_brownout ** 2
        self.idle, self.sleep, self.packet_energy = power_idle, power_sleep, packet_energy
        self.voltage_std, self.power_std = voltage_std, power_std
        self.packet = None

    def update(self, packet):
        if self.packet is None or packet["timestamp_s"] > self.packet["timestamp_s"]:
            self.packet = dict(packet)

    def estimate(self, now):
        if self.packet is None:
            return math.nan, 0., self.emax
        p = self.packet
        age = max(0., now - p["timestamp_s"])
        start = .5 * self.capacitance * p["voltage_V"] ** 2
        draw = self.idle + self.packet_energy * p["requested_rate_Hz"]
        net = p["rx_power_W"] - draw
        e = start + net * age
        if net < 0. and e < self.emin:
            awake_time = max(0., (start - self.emin) / -net)
            e = self.emin + (p["rx_power_W"] - self.sleep) * max(0., age - awake_time)
        e = float(np.clip(e, 0., self.emax))
        # Bounds express stale power/mode/schedule uncertainty, not a calibrated CI.
        uncertainty = 3. * self.capacitance * abs(p["voltage_V"]) * self.voltage_std
        uncertainty += age * (3. * self.power_std + .005 + .01 * age)
        return e, max(0., e - uncertainty), min(self.emax, e + uncertainty)


class ConstrainedMPC:
    """Condensed linear QP: force/slew limits plus softened x/v envelopes."""
    def __init__(self, observer, p):
        if osqp is None:
            raise ImportError("OSQP is required for MPC; install the pinned requirements")
        self.n = n = int(p["mpc_horizon"])
        a, b = observer.A, observer.B
        state_map = np.zeros((2 * n, 3))
        force_map = np.zeros((2 * n, n))
        powers = [np.eye(3)]
        for i in range(1, n + 1):
            powers.append(powers[-1] @ a)
            state_map[2*(i-1):2*i] = powers[i][:2]
            for j in range(i):
                force_map[2*(i-1):2*i, j] = (powers[i-1-j] @ b)[:2]
        self.M, self.L = state_map, force_map
        self.Lx, self.Lv = force_map[0::2], force_map[1::2]
        weights = np.tile([p["mpc_position_weight"], p["mpc_velocity_weight"]], n)
        weights[-2:] *= p["mpc_terminal_multiplier"]
        self.weights = weights
        diff = np.eye(n) - np.eye(n, k=-1)
        self.D = diff
        self.rate_weight = p["mpc_slew_weight"]
        hessian = 2. * (force_map.T @ (weights[:, None] * force_map)
                        + p["mpc_force_weight"] * np.eye(n)
                        + self.rate_weight * diff.T @ diff)
        hessian = 0.5 * (hessian + hessian.T)
        self.P = sparse.block_diag((sparse.csc_matrix(hessian),
                    2.*p["mpc_position_slack_weight"]*sparse.eye(n),
                    2.*p["mpc_velocity_slack_weight"]*sparse.eye(n)), format="csc")
        z, eye = sparse.csc_matrix((n,n)), sparse.eye(n, format="csc")
        self.constraints = sparse.vstack([
            sparse.hstack([eye,z,z]), sparse.hstack([sparse.csc_matrix(diff),z,z]),
            sparse.hstack([sparse.csc_matrix(self.Lx),-eye,z]),
            sparse.hstack([-sparse.csc_matrix(self.Lx),-eye,z]),
            sparse.hstack([sparse.csc_matrix(self.Lv),z,-eye]),
            sparse.hstack([-sparse.csc_matrix(self.Lv),z,-eye]),
            sparse.hstack([z,eye,z]), sparse.hstack([z,z,eye]),
        ], format="csc")
        self.force_limit, self.delta = p["force_limit_N"], p["force_slew_N_s"] * p["control_period_s"]
        self.xmin, self.xmax = p["mpc_position_lower_m"], p["mpc_position_upper_m"]
        self.vmax = p["mpc_velocity_envelope_m_s"]
        self.lower = np.r_[np.full(n,-self.force_limit),np.full(n,-self.delta),
                           np.full(4*n,-np.inf), np.zeros(2*n)]
        self.upper = np.r_[np.full(n,self.force_limit),np.full(n,self.delta),
                           np.ones(4*n),np.full(2*n,np.inf)]
        self.solver = osqp.OSQP()
        self.solver.setup(P=self.P, q=np.zeros(3*n), A=self.constraints,
                          l=self.lower, u=self.upper, verbose=False,
                          warm_starting=True, polishing=False,
                          eps_abs=p["mpc_eps_abs"], eps_rel=p["mpc_eps_rel"],
                          max_iter=int(p["mpc_max_iterations"]))
        self.times_ms = []
        self.failures = self.inaccurate = self.deadline_misses = 0
        self.max_position_slack = self.max_velocity_slack = 0.
        self.period = p["control_period_s"]

    def solve(self, state, target, previous_force):
        n = self.n
        free = self.M @ state
        reference = np.tile([target,0.], n)  # Only CURRENT target is available.
        q_u = 2. * self.L.T @ (self.weights * (free - reference))
        q_u[0] -= 2. * self.rate_weight * previous_force
        q = np.r_[q_u,np.zeros(2*n)]
        lower, upper = self.lower.copy(), self.upper.copy()
        lower[n], upper[n] = -self.delta + previous_force, self.delta + previous_force
        upper[2*n:3*n] = self.xmax - free[0::2]
        upper[3*n:4*n] = -self.xmin + free[0::2]
        upper[4*n:5*n] = self.vmax - free[1::2]
        upper[5*n:6*n] = self.vmax + free[1::2]
        start = time.perf_counter()
        self.solver.update(q=q,l=lower,u=upper)
        result = self.solver.solve()
        elapsed = (time.perf_counter() - start) * 1000.
        self.times_ms.append(elapsed)
        self.deadline_misses += elapsed > self.period * 1000.
        if result.info.status_val not in (1,2) or result.x is None or not np.all(np.isfinite(result.x)):
            self.failures += 1
            return None, elapsed, 0., 0.
        self.inaccurate += result.info.status_val == 2
        sx = max(0.,float(np.max(result.x[n:2*n])))
        sv = max(0.,float(np.max(result.x[2*n:])))
        self.max_position_slack = max(self.max_position_slack,sx)
        self.max_velocity_slack = max(self.max_velocity_slack,sv)
        return float(result.x[0]), elapsed, sx, sv


class ControlPolicy:
    """Matched force limits, observer and confidence rules for all methods.

    held_pid uses last-delivered position in its force law. Its shadow observer
    supplies the same confidence supervision and diagnostics as other methods.
    Runtime deadline misses are logged, not allowed to change offline results.
    Numerical solver failures use the estimator-PID shadow law.
    """
    def __init__(self, method, p):
        self.method = method
        # A deliberate allowlist prevents access to actual plant/world parameters.
        allowed = ["control_period_s","observer_mass_kg","observer_drag_N_s_m",
                   "observer_position_std_m","observer_process_x_std","observer_process_v_std",
                   "observer_process_d_std","observer_lag_s","force_limit_N","force_slew_N_s",
                   "kp_N_m","ki_N_m_s","kd_N_s_m","antiwindup_time_s",
                   "derivative_filter_time_s","confidence_enter_sigma_m","confidence_exit_sigma_m",
                   "confidence_max_age_s","confidence_recovery_age_s","confidence_decay_s",
                   "capacitance_F","voltage_max_V","voltage_brownout_V","power_idle_W",
                   "power_sleep_W","packet_energy_J","observer_voltage_std_V","observer_power_std_W"]
        allowed += [k for k in p if k.startswith("mpc_")]
        self.p = {k:p[k] for k in allowed}
        self.observer = TimestampObserver(p["control_period_s"],p["observer_mass_kg"],p["observer_drag_N_s_m"],
            p["observer_position_std_m"],(p["observer_process_x_std"],p["observer_process_v_std"],p["observer_process_d_std"]),p["observer_lag_s"])
        self.energy = EnergyBelief(p["capacitance_F"],p["voltage_max_V"],p["voltage_brownout_V"],
            p["power_idle_W"],p["power_sleep_W"],p["packet_energy_J"],p["observer_voltage_std_V"],p["observer_power_std_W"])
        self.mpc = ConstrainedMPC(self.observer,self.p) if method.startswith("mpc_") else None
        self.force = self.integral = self.held_velocity = 0.
        self.held_packet = None
        self.guarded = True
        self.recovery_packets = 0
        self.last_received_index = -1
        self.solver_fallbacks = 0

    def tick(self, index, target, packets):
        p, observer = self.p,self.observer
        period = p["control_period_s"]
        now = index*period
        if index:
            observer.advance(index,self.force)
        new_latest = 0
        for packet in packets:
            accepted = observer.update(packet)
            if accepted:
                self.energy.update(packet)
                if self.held_packet is None or packet["timestamp_s"]>self.held_packet["timestamp_s"]:
                    if self.held_packet is not None:
                        elapsed = packet["timestamp_s"]-self.held_packet["timestamp_s"]
                        slope = (packet["position_m"]-self.held_packet["position_m"])/elapsed
                        alpha = 1.-math.exp(-elapsed/p["derivative_filter_time_s"])
                        self.held_velocity += alpha*(slope-self.held_velocity)
                    self.held_packet=dict(packet)
                    new_latest += 1
        age = math.inf if observer.last_sample_index < 0 else (index-observer.last_sample_index)*period
        sigma = math.sqrt(max(0.,observer.covariance[0,0]))
        was_guarded = self.guarded
        if sigma>p["confidence_enter_sigma_m"] or age>p["confidence_max_age_s"]:
            self.guarded=True
            self.recovery_packets=0
        elif self.guarded:
            if new_latest and sigma<p["confidence_exit_sigma_m"] and age<=p["confidence_recovery_age_s"]:
                self.recovery_packets += new_latest
            if self.recovery_packets>=2:
                self.guarded=False
        estimate=observer.mean
        held_x=math.nan if self.held_packet is None else self.held_packet["position_m"]
        if self.method=="held_pid":
            error=0. if self.held_packet is None else target-held_x
            raw=p["kp_N_m"]*error+self.integral-p["kd_N_s_m"]*self.held_velocity
        else:
            error=target-estimate[0]
            raw=p["kp_N_m"]*error+self.integral-p["kd_N_s_m"]*estimate[1]-estimate[2]
        solve_ms=sx=sv=0.
        if self.guarded:
            proposed=self.force*math.exp(-period/p["confidence_decay_s"])
            self.integral=0.
        elif self.mpc is not None:
            proposed,solve_ms,sx,sv=self.mpc.solve(estimate,target,self.force)
            if proposed is None:
                proposed=raw
                self.solver_fallbacks+=1
        else:
            proposed=raw
        limited=max(-p["force_limit_N"],min(p["force_limit_N"],proposed))
        delta=p["force_slew_N_s"]*period
        limited=max(self.force-delta,min(self.force+delta,limited))
        self.force=float(limited)
        if not self.guarded:
            self.integral+=period*(p["ki_N_m_s"]*error+(self.force-raw)/p["antiwindup_time_s"])
        energy,low,high=self.energy.estimate(now)
        return {"force_N":self.force,"mean":estimate.copy(),"covariance":observer.covariance.copy(),
                "sensor_age_s":age,"observed_position_m":held_x,"confidence_mode":int(self.guarded),
                "estimated_energy_J":energy,"energy_lower_J":low,"energy_upper_J":high,
                "solver_time_ms":solve_ms,"position_slack_m":sx,"velocity_slack_m_s":sv,
                "packets_processed":len(packets),"newest_packet":bool(new_latest),
                "entered_confidence_mode":self.guarded and not was_guarded}
