"""Local sensing policies and a paid four-mode electrical subsystem.

The scheduler sees noisy electrical observations only while AWAKE. It knows
local paid transmissions, not receiver acknowledgements or external estimates.
Only PowerSystem knows realised hardware costs and stored physical energy.
"""
from __future__ import annotations

import math

AWAKE, BOOT, SCHEDULED_SLEEP, BROWNOUT = range(4)
MODE_NAMES = ("AWAKE", "BOOT", "SCHEDULED_SLEEP", "BROWNOUT")
POLICIES = ("fixed20", "energy_only", "deadline", "periodic2", "periodic_sleep", "deadline_sleep")


class LocalScheduler:
    """Nominal electrical budget plus optional local-send deadline and sleep.

    tick() receives only local candidate time, readiness and noisy local V/P.
    notify_sent() is called only AFTER the physical packet debit succeeds.
    No ACK, target, position, covariance, realised load or future-world input
    exists. Timers/last-send/filter state are retained across mode transitions.
    """
    def __init__(self, policy, p):
        if policy not in POLICIES:
            raise ValueError(policy)
        self.policy = policy
        self.period = p["control_period_s"]
        self.idle = p["power_idle_W"]
        self.packet_cost = p["packet_energy_J"]
        self.capacitance = p["capacitance_F"]
        self.target = .5*self.capacitance*p["scheduler_target_voltage_V"]**2
        self.horizon = p["scheduler_budget_horizon_s"]
        self.margin = p["scheduler_margin"]
        self.alpha = 1.-math.exp(-self.period/p["scheduler_power_filter_s"])
        self.rates = tuple(p["scheduler_rates_Hz"])
        self.fixed_rate = 1./p["sensor_period_s"]
        self.periodic_rate = p["periodic_rate_Hz"]
        self.deadline_ticks = max(1,int(round(p["local_deadline_s"]/self.period)))
        self.periodic_ticks = self._ticks(self.periodic_rate)
        self.boot_lead_ticks = max(0,int(math.ceil(p["boot_duration_s"]/self.period-1.e-10)))
        self.minimum_sleep_ticks = max(1,int(math.ceil(p["minimum_scheduled_sleep_s"]/self.period-1.e-10)))
        self.retry_ticks = max(1,int(math.ceil(p["sleep_retry_period_s"]/self.period-1.e-10)))
        self.has_deadline = policy in ("deadline", "deadline_sleep")
        self.has_sleep = policy in ("periodic_sleep", "deadline_sleep")
        self.adaptive = policy in ("energy_only", "deadline", "deadline_sleep")
        self.filtered_power = None
        self.last_attempt = -1000000
        self.last_sent = None
        self.requested_rate = self.fixed_rate if policy == "fixed20" else self.periodic_rate
        self.energy_selected_rate = self.requested_rate
        self.electrical_observations = 0
        self.last_tick = -1

    def _ticks(self, rate):
        return max(1,int(math.ceil(1./(rate*self.period)-1.e-10)))

    def sent_age(self, index):
        return (index-(self.last_sent if self.last_sent is not None else 0))*self.period

    def tick(self, index, awake, measured_voltage=None, measured_power=None):
        if index < self.last_tick:
            raise ValueError("Local scheduler clock cannot run backwards")
        self.last_tick = index
        if not awake and (measured_voltage is not None or measured_power is not None):
            raise ValueError("Unavailable electronics cannot receive refreshed electrical readings")
        if awake and (measured_voltage is None or measured_power is None):
            raise ValueError("AWAKE sampling decision requires declared local electrical observations")
        self.electrical_observations += int(awake)
        deadline_due = self.sent_age(index) >= self.deadline_ticks*self.period-1.e-10
        if self.policy == "fixed20":
            # Preserve v0.2's attempt clock, including attempts while unavailable.
            self.requested_rate = self.energy_selected_rate = self.fixed_rate
            attempt = index-self.last_attempt >= self._ticks(self.fixed_rate)
        elif self.policy in ("periodic2", "periodic_sleep"):
            self.requested_rate = self.energy_selected_rate = self.periodic_rate
            due = self.last_sent is None or index-self.last_sent >= self.periodic_ticks
            attempt = bool(awake and due)
        elif not awake:
            self.requested_rate = 0.
            attempt = False
        else:
            if self.filtered_power is None:
                self.filtered_power = measured_power
            else:
                self.filtered_power += self.alpha*(measured_power-self.filtered_power)
            observed_energy = .5*self.capacitance*max(0.,measured_voltage)**2
            reserve_budget = max(0.,observed_energy-self.target)/self.horizon
            ceiling = self.margin*max(0.,self.filtered_power-self.idle+reserve_budget)/self.packet_cost
            feasible = [rate for rate in self.rates if rate <= ceiling+1.e-12]
            self.energy_selected_rate = max(feasible) if feasible else 0.
            rate = self.energy_selected_rate
            attempt = rate > 0. and index-self.last_attempt >= self._ticks(rate)
            if self.has_deadline:
                attempt = bool(attempt or deadline_due)
                self.requested_rate = max(rate,1./(self.deadline_ticks*self.period))
            else:
                self.requested_rate = rate
        if attempt:
            self.last_attempt = index
        return {"attempt":bool(attempt), "requested_rate_Hz":self.requested_rate,
                "energy_selected_rate_Hz":self.energy_selected_rate,
                "deadline_due":bool(deadline_due)}

    def notify_sent(self, index):
        if index != self.last_tick:
            raise ValueError("Paid local send must correspond to this candidate tick")
        if self.last_sent is not None and index <= self.last_sent:
            raise ValueError("At most one paid transmission per candidate tick")
        self.last_sent = int(index)

    def sleep_plan(self, index):
        """Return (wake tick, intended send tick), without realised hardware data.

        When an already-due send cannot be paid, a sleeping policy retries after
        a declared half-second interval. This does not reset deadline history.
        """
        if not self.has_sleep:
            return None
        if self.policy == "periodic_sleep":
            due = 0 if self.last_sent is None else self.last_sent+self.periodic_ticks
        else:
            due = (self.last_sent if self.last_sent is not None else 0)+self.deadline_ticks
            if self.energy_selected_rate > 0.:
                due = min(due,self.last_attempt+self._ticks(self.energy_selected_rate))
        if due <= index:
            due = index+self.retry_ticks
        wake = due-self.boot_lead_ticks
        if wake-index < self.minimum_sleep_ticks:
            return None
        return int(wake),int(due)


class PowerSystem:
    """Four modes with one physical energy ledger and costed wake transitions.

    Awake and boot loads share the same realised (possibly time-varying) idle
    draw. Timer/PMIC/retention demand is included in the sleep draw. Sleeping
    through a restart-threshold crossing does not wake the capsule; its stored
    timer does. Undervoltage still enters BROWNOUT. Brownout recovery preserves
    v0.2's plant-step bookkeeping convention for regression parity.
    """
    def __init__(self, p):
        self.capacitance = p["capacitance_F"]
        self.emin = .5*self.capacitance*p["voltage_brownout_V"]**2
        self.restart = .5*self.capacitance*p["voltage_restart_V"]**2
        self.emax = .5*self.capacitance*p["voltage_max_V"]**2
        self.initial = self.energy = self.emax
        self.idle = p["power_idle_W"]*p["idle_power_scale"]
        self.sleep = p["power_sleep_W"]*p["sleep_power_scale"]
        self.packet_cost = p["packet_energy_J"]*p["packet_energy_scale"]
        self.wake_cost = p["boot_energy_J"]*p["wake_energy_scale"]
        self.boot_duration = p["boot_duration_s"]*p["wake_duration_scale"]
        if not (0. <= self.wake_cost < self.restart-self.emin):
            raise ValueError("Wake transition cost must fit within restart hysteresis reserve")
        if min(self.idle,self.sleep,self.packet_cost,self.boot_duration) < 0.:
            raise ValueError("Physical loads and startup time must be nonnegative")
        self.mode = AWAKE
        self.boot_until = -math.inf
        self.wake_at = math.inf
        self.planned_send_at = math.inf
        self.harvested = self.packet_energy = self.wake_energy = 0.
        self.spilled = self.unmet_sleep = 0.
        self.consumption = [0.,0.,0.,0.]
        self.durations = [0.,0.,0.,0.]
        self.brownouts = self.undervoltage_events = self.boot_aborts = 0
        self.scheduled_wakes = self.brownout_reboots = self.wake_failures = 0
        self.wake_attempts = self.boot_count = self.packets_sent = 0
        self.max_balance_residual = 0.

    @property
    def voltage(self):
        return math.sqrt(max(0.,2.*self.energy/self.capacitance))

    @property
    def ready(self):
        return self.mode == AWAKE

    @property
    def total_idle_sleep(self):
        return sum(self.consumption)

    @property
    def residual(self):
        return self.initial+self.harvested-self.total_idle_sleep-self.packet_energy-self.wake_energy-self.spilled-self.energy

    def check_balance(self):
        self.max_balance_residual = max(self.max_balance_residual,abs(self.residual))

    def enter_sleep(self, now, wake_at, intended_send_at):
        if self.mode != AWAKE or wake_at <= now:
            raise ValueError("Only awake hardware can enter a future scheduled sleep")
        self.mode = SCHEDULED_SLEEP
        self.wake_at = float(wake_at)
        self.planned_send_at = float(intended_send_at)

    def _enter_brownout(self, undervoltage=True):
        if self.mode != BROWNOUT:
            self.brownouts += 1
            self.undervoltage_events += int(undervoltage)
            self.boot_aborts += int(self.mode == BOOT)
        self.mode = BROWNOUT
        self.boot_until = -math.inf
        self.wake_at = math.inf

    def request_scheduled_wake(self, now):
        if self.mode != SCHEDULED_SLEEP or now < self.wake_at-1.e-10:
            return False
        self.wake_attempts += 1
        self.wake_at = math.inf
        if self.energy < self.restart-1.e-14:
            self.wake_failures += 1
            self._enter_brownout(undervoltage=False)
            return False
        self.energy -= self.wake_cost
        self.wake_energy += self.wake_cost
        self.boot_count += 1
        self.scheduled_wakes += 1
        self.mode = BOOT
        self.boot_until = now+self.boot_duration
        if self.boot_duration <= 1.e-14:
            self.mode = AWAKE
        self.check_balance()
        return True

    def transmit(self):
        if not self.ready or self.energy < self.emin+self.packet_cost:
            return False
        self.energy -= self.packet_cost
        self.packet_energy += self.packet_cost
        self.packets_sent += 1
        self.check_balance()
        return True

    def advance(self, now, dt, rx, idle_multiplier=1.):
        """Exact held-power balance, split at electrical/boot boundaries.

        Brownout restart debit/startup bookkeeping is committed at the end of
        the containing plant step, as in the preserved v0.2 implementation.
        Scheduled timer wakes occur at candidate ticks and are charged there.
        """
        if dt <= 0. or rx < 0. or idle_multiplier <= 0.:
            raise ValueError("Invalid physical integration inputs")
        remaining = dt
        elapsed = 0.
        automatic_restart = False
        for _ in range(32):
            if remaining <= 1.e-14:
                break
            cursor = now+elapsed
            if self.mode == BOOT and cursor >= self.boot_until-1.e-12:
                self.mode = AWAKE
            if self.mode in (AWAKE,BOOT,SCHEDULED_SLEEP) and self.energy <= self.emin+1.e-14:
                self._enter_brownout()
            elif self.mode == BROWNOUT and self.energy >= self.restart-1.e-14:
                self.mode = BOOT
                self.boot_until = now+dt+self.boot_duration
                automatic_restart = True
            active = self.mode in (AWAKE,BOOT)
            demand = self.idle*idle_multiplier if active else self.sleep
            net = rx-demand
            if self.mode == BROWNOUT and self.energy <= 1.e-14 and net < 0.:
                self.consumption[BROWNOUT] += rx*remaining
                self.durations[BROWNOUT] += remaining
                self.unmet_sleep += (demand-rx)*remaining
                self.energy = 0.
                elapsed += remaining
                remaining = 0.
                break
            if self.energy >= self.emax-1.e-14 and net > 0.:
                segment = remaining
                if self.mode == BOOT:
                    segment = min(segment,max(0.,self.boot_until-cursor))
                self.consumption[self.mode] += demand*segment
                self.durations[self.mode] += segment
                self.spilled += net*segment
                self.energy = self.emax
                remaining -= segment
                elapsed += segment
                continue
            if net > 0.:
                bound = self.restart if self.mode == BROWNOUT else self.emax
            else:
                bound = 0. if self.mode == BROWNOUT else self.emin
            until = (bound-self.energy)/net if abs(net)>1.e-18 else math.inf
            segment = min(remaining,max(0.,until))
            if self.mode == BOOT:
                segment = min(segment,max(0.,self.boot_until-cursor))
            if segment <= 1.e-14:
                if abs(net) <= 1.e-18:
                    segment = remaining
                else:
                    self.energy = bound
                    if net < 0. and self.mode != BROWNOUT:
                        self._enter_brownout()
                    elif net > 0. and self.mode == BROWNOUT:
                        self.mode = BOOT
                        self.boot_until = now+dt+self.boot_duration
                        automatic_restart = True
                    continue
            self.energy += net*segment
            self.consumption[self.mode] += demand*segment
            self.durations[self.mode] += segment
            remaining -= segment
            elapsed += segment
        if remaining > 1.e-10 or self.energy < -1.e-10 or self.energy > self.emax+1.e-10:
            raise RuntimeError("Electrical integration failed")
        self.energy = max(0.,min(self.emax,self.energy))
        self.harvested += rx*dt
        if automatic_restart:
            if self.mode != BOOT or self.energy-self.wake_cost < self.emin:
                raise RuntimeError("A plant step crossed more wake events than supported by its restart reserve")
            self.energy -= self.wake_cost
            self.wake_energy += self.wake_cost
            self.brownout_reboots += 1
            self.boot_count += 1
        if self.mode == BOOT and now+dt >= self.boot_until-1.e-12:
            self.mode = AWAKE
        self.check_balance()
