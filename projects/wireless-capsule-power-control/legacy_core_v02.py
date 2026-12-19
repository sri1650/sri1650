"""Reproducible 1D capsule study: delayed estimation, MPC and sensing budgets.

Numerical parameters are illustrative; no hardware/clinical validation is
claimed. External magnetic force does NOT debit the onboard electrical bus.
The adaptive policy assumes a simple local electrical scheduler whose running
cost is included in the declared awake idle demand. It cannot inspect position.
"""
from __future__ import annotations

import hashlib
import heapq
import math
from functools import lru_cache

import numpy as np

from control import ControlPolicy, discrete_model

METHODS = ("held_pid", "observer_pid_fixed", "observer_pid_adaptive", "mpc_fixed", "mpc_adaptive")
SCENARIOS = ("nominal", "moderate", "dropout", "gradual", "repeated", "radio_bursts",
             "disturbance_change", "latency_jitter", "mixed", "persistent")


def default_config():
    return {
        "version":"0.2", "duration_s":24., "dt_s":.002, "control_period_s":.05,
        "mass_kg":.005, "drag_N_s_m":.8, "initial_position_m":0., "initial_velocity_m_s":0.,
        "force_limit_N":.025, "force_slew_N_s":.25,
        "disturbance_bias_N":.0015, "disturbance_sine_N":.0005, "disturbance_period_s":5.,
        "kp_N_m":1.6, "ki_N_m_s":.6, "kd_N_s_m":.02, "antiwindup_time_s":.2,
        "derivative_filter_time_s":.12,
        "observer_mass_kg":.005, "observer_drag_N_s_m":.8, "observer_position_std_m":.0002,
        "observer_process_x_std":.00003, "observer_process_v_std":.02,
        "observer_process_d_std":.0005, "observer_lag_s":1.5,
        "observer_voltage_std_V":.01,"observer_power_std_W":.001,
        "confidence_enter_sigma_m":.004, "confidence_exit_sigma_m":.003,
        "confidence_max_age_s":1.5, "confidence_recovery_age_s":.5, "confidence_decay_s":.15,
        "sensor_period_s":.05, "latency_s":.05, "sensor_noise_std_m":.00015,
        "telemetry_voltage_std_V":.01, "telemetry_power_std_W":.001,
        "local_voltage_std_V":.005, "local_power_std_W":.0005,
        "power_aligned_W":.09, "power_max_W":.18, "power_idle_W":.025,
        "power_sleep_W":.0005, "packet_energy_J":.0012,
        "capacitance_F":.022, "voltage_max_V":3.3, "voltage_brownout_V":2.4,
        "voltage_restart_V":2.6, "boot_energy_J":.001, "boot_duration_s":.05,
        "scheduler_target_voltage_V":2.85, "scheduler_budget_horizon_s":2.,
        "scheduler_margin":.9, "scheduler_power_filter_s":.3,
        "scheduler_rates_Hz":[0.,.5,1.,2.,2.5,4.,5.,10.,20.],
        "scheduler_power_in_idle_W":.0004,
        "transmitter_radius_m":.08, "reference_gap_m":.05,
        "gap_offset_m":0., "angle_offset_deg":0., "wpt_gain":1.,
        "packet_loss_probability":0.,
        "target_first_m":.03, "target_second_m":.01,
        "target_first_time_s":1., "target_second_time_s":11., "target_band_m":.002,
        "evaluation_start_s":1., "final_window_start_s":20.,
        "mpc_horizon":25, "mpc_position_weight":1.e6, "mpc_velocity_weight":1.e3,
        "mpc_force_weight":20., "mpc_slew_weight":1000., "mpc_terminal_multiplier":4.,
        "mpc_position_slack_weight":1.e7, "mpc_velocity_slack_weight":1.e5,
        "mpc_position_lower_m":-.05, "mpc_position_upper_m":.08,
        "mpc_velocity_envelope_m_s":.035,
        "mpc_eps_abs":1.e-6, "mpc_eps_rel":1.e-5, "mpc_max_iterations":3000,
        "assumption_status":"Illustrative, uncalibrated software study; not Sheffield hardware or clinical evidence.",
        "architecture":"External force; single-axis WPT powers onboard sensing/telemetry. Local scheduler explicitly assumed.",
        "scheduler_cost_note":"0.4 mW scheduler/electrical-monitor overhead is INCLUDED within the 25 mW awake idle load, not added again. All methods have the same idle hardware budget.",
        "energy_belief_note":"Telemetry-only forecast with widening heuristic bounds; not a calibrated probabilistic confidence interval.",
        "deadline_note":"Offline solver deadline misses are measured, not used as wall-clock-dependent control actions. Numerical solver failures use the PID shadow law.",
        "held_pid_note":"New matched v0.2 reference: same control clock, force/slew limits and observer confidence supervisor; its force law uses held delivered position, not predicted position.",
    }


def mechanical_step(x,v,force,disturbance,dt,mass,drag):
    if mass<=0 or drag<0 or dt<=0:
        raise ValueError("Invalid mechanical parameters")
    total=force+disturbance
    if drag==0:
        acc=total/mass
        return x+v*dt+.5*acc*dt*dt,v+acc*dt
    vi=total/drag
    decay=math.exp(-drag*dt/mass)
    return x+vi*dt+(v-vi)*mass/drag*(1-decay),vi+(v-vi)*decay


def energy_step(energy,online,rx,dt,p):
    """Event-split exact balance under held power, including overflow/shedding."""
    emin=.5*p["capacitance_F"]*p["voltage_brownout_V"]**2
    restart=.5*p["capacitance_F"]*p["voltage_restart_V"]**2
    emax=.5*p["capacitance_F"]*p["voltage_max_V"]**2
    remaining=dt
    used=spilled=unmet=0.
    for _ in range(12):
        if remaining<=1.e-14:
            break
        if online and energy<=emin+1.e-14:
            online=False
        elif not online and energy>=restart-1.e-14:
            online=True
        demand=p["power_idle_W"] if online else p["power_sleep_W"]
        net=rx-demand
        if not online and energy<=1.e-14 and net<0:
            used+=rx*remaining
            unmet+=(demand-rx)*remaining
            energy=0.
            remaining=0.
            break
        if online and energy>=emax-1.e-14 and net>0:
            used+=demand*remaining
            spilled+=net*remaining
            energy=emax
            remaining=0.
            break
        bound=(emax if online else restart) if net>0 else (emin if online else 0.)
        until=(bound-energy)/net if abs(net)>1.e-18 else math.inf
        segment=min(remaining,max(0.,until))
        if segment<=1.e-14:
            if abs(net)<=1.e-18:
                segment=remaining
            else:
                energy=bound
                if online and net<0: online=False
                elif not online and net>0: online=True
                continue
        energy+=net*segment
        used+=demand*segment
        remaining-=segment
    if remaining>1.e-10 or energy< -1.e-10 or energy>emax+1.e-10:
        raise RuntimeError("Electrical event integration failed")
    return max(0.,min(emax,energy)),online,used,spilled,unmet


def make_world(scenario,p,seed):
    """Hidden exogenous world, shared across methods and indexed by clock time.

    No random stream is advanced conditionally on sampling, transmission or
    control. Controller constructors never receive this object or scenario ID.
    """
    if scenario not in SCENARIOS:
        raise ValueError(scenario)
    n=int(round(p["duration_s"]/p["dt_s"]))
    nc=int(round(p["duration_s"]/p["control_period_s"]))
    t=np.arange(n+1)*p["dt_s"]
    tc=np.arange(nc+1)*p["control_period_s"]
    streams=np.random.SeedSequence(int(seed)).spawn(9)
    envelope=np.random.default_rng(streams[0])
    gap=np.full(n+1,p["reference_gap_m"])
    angle=np.zeros(n+1)
    bias=np.full(n+1,p["disturbance_bias_N"])
    loss=np.full(nc+1,p["packet_loss_probability"])
    delay=np.full(nc+1,p["latency_s"])
    restoration=None
    if scenario=="moderate":
        active=t>=4.
        gap[active]=.060; angle[active]=48.
    elif scenario=="dropout":
        active=(t>=8.)&(t<14.)
        gap[active]=.070; angle[active]=85.; restoration=14.
    elif scenario=="persistent":
        active=t>=8.
        gap[active]=.070; angle[active]=80.
    elif scenario=="gradual":
        start=envelope.uniform(3.,5.); ramp=envelope.uniform(4.,7.)
        depth=envelope.uniform(55.,72.)
        rise=np.clip((t-start)/ramp,0.,1.)
        decline=np.clip((t-17.)/5.,0.,1.)
        shape=np.maximum(0.,rise-decline)
        gap+=.016*shape; angle=depth*shape; restoration=22.
    elif scenario=="repeated":
        for centre in (4.,9.,15.,20.):
            start=centre+envelope.uniform(-.5,.5)
            duration=envelope.uniform(.5,2.2)
            active=(t>=start)&(t<start+duration)
            gap[active]=.070; angle[active]=envelope.uniform(78.,89.)
        restoration=float(start+duration)
    elif scenario=="radio_bursts":
        loss[:]=max(.03,p["packet_loss_probability"])
        for centre in (5.,13.,19.):
            start=centre+envelope.uniform(-.4,.4)
            length=envelope.uniform(.7,2.4)
            loss[(tc>=start)&(tc<start+length)]=1.
        restoration=float(start+length)
    elif scenario=="disturbance_change":
        active=t>=3.
        gap[active]=.060; angle[active]=42.
        switch1=envelope.uniform(6.5,9.); switch2=envelope.uniform(15.,18.)
        bias[t>=switch1]=envelope.uniform(-.004,-.002)
        bias[t>=switch2]=envelope.uniform(.0025,.0045)
    elif scenario=="latency_jitter":
        delay=np.clip(p["latency_s"]+envelope.normal(.025,.055,nc+1),.0,.25)
        long=envelope.random(nc+1)<.08
        delay[long]+=envelope.uniform(.25,.65,np.sum(long))
    elif scenario=="mixed":
        wave=.5+.5*np.sin(2*np.pi*(t-4.)/envelope.uniform(8.,12.))
        wave[t<3.]=0.
        gap+=.020*wave; angle=75.*wave
        loss[(tc>=8.)&(tc<9.4)]=1.
        loss[(tc>=17.)&(tc<18.2)]=1.
        loss=np.maximum(loss,.02)
        delay=np.clip(p["latency_s"]+envelope.normal(.01,.03,nc+1),0.,.25)
        bias[t>=10.]=-.0025
        bias[t>=18.]=.003
    gap=np.maximum(.001,gap+p["gap_offset_m"])
    angle=angle+p["angle_offset_deg"]
    a2=p["transmitter_radius_m"]**2
    rx=p["power_aligned_W"]*p["wpt_gain"]*((a2+p["reference_gap_m"]**2)/(a2+gap**2))**3*np.cos(np.deg2rad(angle))**2
    rx=np.clip(rx,0.,p["power_max_W"])
    disturbance=bias+p["disturbance_sine_N"]*np.sin(2*np.pi*t/p["disturbance_period_s"])
    channels={
        "position_noise_m":np.random.default_rng(streams[1]).normal(0.,p["sensor_noise_std_m"],nc+1),
        "voltage_noise_V":np.random.default_rng(streams[2]).normal(0.,p["telemetry_voltage_std_V"],nc+1),
        "power_noise_W":np.random.default_rng(streams[3]).normal(0.,p["telemetry_power_std_W"],nc+1),
        "local_voltage_noise_V":np.random.default_rng(streams[4]).normal(0.,p["local_voltage_std_V"],nc+1),
        "local_power_noise_W":np.random.default_rng(streams[5]).normal(0.,p["local_power_std_W"],nc+1),
        "radio_lost":np.random.default_rng(streams[6]).random(nc+1)<loss,
    }
    signature=hashlib.sha256()
    for values in (gap,angle,rx,disturbance,delay,*channels.values()):
        signature.update(np.asarray(values).tobytes())
    return {"time_s":t,"candidate_time_s":tc,"gap_m":gap,"angle_deg":angle,
            "rx_power_W":rx,"disturbance_N":disturbance,"latency_s":delay,
            "restoration_s":restoration,"world_signature":signature.hexdigest(),**channels}


class LocalScheduler:
    """Simple onboard electrical scheduler. No position or target input exists."""
    def __init__(self,adaptive,p):
        self.adaptive=adaptive
        self.period=p["control_period_s"]
        self.idle=p["power_idle_W"]; self.packet_cost=p["packet_energy_J"]
        self.capacitance=p["capacitance_F"]
        self.target=.5*self.capacitance*p["scheduler_target_voltage_V"]**2
        self.horizon=p["scheduler_budget_horizon_s"]
        self.margin=p["scheduler_margin"]
        self.alpha=1.-math.exp(-self.period/p["scheduler_power_filter_s"])
        self.rates=tuple(p["scheduler_rates_Hz"])
        self.fixed_rate=1./p["sensor_period_s"]
        self.filtered_power=None
        self.last_attempt=-1000000
        self.requested_rate=self.fixed_rate

    def tick(self,index,online,measured_voltage,measured_power):
        if not self.adaptive:
            self.requested_rate=self.fixed_rate
        elif not online:
            self.requested_rate=0.
            return False,0.
        else:
            if self.filtered_power is None:
                self.filtered_power=measured_power
            else:
                self.filtered_power+=self.alpha*(measured_power-self.filtered_power)
            observed_energy=.5*self.capacitance*max(0.,measured_voltage)**2
            reserve_budget=max(0.,observed_energy-self.target)/self.horizon
            budget=self.filtered_power-self.idle+reserve_budget
            ceiling=self.margin*max(0.,budget)/self.packet_cost
            feasible=[rate for rate in self.rates if rate<=ceiling+1.e-12]
            self.requested_rate=max(feasible) if feasible else 0.
        if self.requested_rate<=0.:
            return False,self.requested_rate
        ticks=max(1,int(math.ceil(1./(self.requested_rate*self.period)-1.e-10)))
        attempt=index-self.last_attempt>=ticks
        if attempt:
            self.last_attempt=index
        return attempt,self.requested_rate


@lru_cache(maxsize=32)
def _fractional_models(dt,period,mass,drag,sx,sv,sd):
    count=int(round(period/dt))
    models=[discrete_model(j*dt,mass,drag,(sx,sv,sd)) for j in range(count)]
    return tuple(np.array([m[k] for m in models]) for k in range(3))


def simulate(method,scenario,params=None,seed=41,store_trace=True):
    if method not in METHODS: raise ValueError(method)
    p=default_config()
    if params is not None: p.update(params)
    h,T=p["dt_s"],p["control_period_s"]
    count=int(round(p["duration_s"]/h)); ticks=int(round(T/h))
    if abs(count*h-p["duration_s"])>1.e-9 or ticks<1 or abs(ticks*h-T)>1.e-10:
        raise ValueError("Duration and control period must be integral multiples of dt")
    if p["mass_kg"]<=0 or p["drag_N_s_m"]<=0:
        raise ValueError("Positive actual mass and drag required")
    if p["voltage_restart_V"]<=p["voltage_brownout_V"]:
        raise ValueError("Restart threshold must exceed brownout threshold")
    world=make_world(scenario,p,seed)
    t=world["time_s"]
    nc=int(round(p["duration_s"]/T))
    policy=ControlPolicy(method,p)
    scheduler=LocalScheduler(method.endswith("_adaptive"),p)
    fields=("target_m","position_m","velocity_m_s","observed_position_m","force_N",
            "energy_J","voltage_V","sensor_age_s","online","packet_received","packet_sent",
            "scheduler_rate_Hz","confidence_mode","guard_active","estimated_energy_J",
            "energy_lower_J","energy_upper_J","solver_time_ms","position_slack_m","velocity_slack_m_s")
    trace={name:np.zeros(count+1) for name in fields}
    trace["time_s"]=t
    trace["rx_power_W"]=world["rx_power_W"]
    trace["gap_m"],trace["angle_deg"],trace["disturbance_N"]=world["gap_m"],world["angle_deg"],world["disturbance_N"]
    means=np.zeros((nc+1,3)); covariances=np.zeros((nc+1,3,3))
    x,v=p["initial_position_m"],p["initial_velocity_m_s"]
    energy=initial=.5*p["capacitance_F"]*p["voltage_max_V"]**2
    emin=.5*p["capacitance_F"]*p["voltage_brownout_V"]**2
    online=True; boot_until=-1.
    harvested=used=packet_energy=boot_energy=spilled=unmet=0.
    attempts=sent=radio_losses=arrived=brownouts=reboots=0
    queue=[]
    maximum_balance=0.
    latest_sample=-1
    force=0.; requested_rate=1./p["sensor_period_s"]
    tick_result=None
    first_recovered_packet=None
    for k,time_now in enumerate(t):
        rx=float(world["rx_power_W"][k])
        received_now=sent_now=0
        solver_ms=0.
        if k%ticks==0:
            index=k//ticks
            ready=online and time_now>=boot_until-1.e-12
            voltage=math.sqrt(max(0.,2.*energy/p["capacitance_F"]))
            attempt,requested_rate=scheduler.tick(index,ready,
                    voltage+world["local_voltage_noise_V"][index],
                    max(0.,rx+world["local_power_noise_W"][index]))
            attempts+=int(attempt)
            if attempt and ready and energy>=emin+p["packet_energy_J"]:
                energy-=p["packet_energy_J"]
                packet_energy+=p["packet_energy_J"]
                sent+=1; sent_now=1
                packet={"sample_index":index,"sequence":index,"timestamp_s":index*T,
                        "position_m":x+world["position_noise_m"][index],
                        "voltage_V":max(0.,math.sqrt(2.*energy/p["capacitance_F"])+world["voltage_noise_V"][index]),
                        "rx_power_W":max(0.,rx+world["power_noise_W"][index]),
                        "requested_rate_Hz":requested_rate,"boot_id":reboots,"tx_count":sent}
                if world["radio_lost"][index]:
                    radio_losses+=1
                else:
                    arrival=int(math.ceil((time_now+world["latency_s"][index])/T-1.e-10))
                    heapq.heappush(queue,(arrival,index,packet))
            packets=[]
            while queue and queue[0][0]<=index:
                _,_,packet=heapq.heappop(queue)
                packets.append(packet)
                arrived+=1; received_now+=1
            target=0. if time_now<p["target_first_time_s"] else (
                p["target_first_m"] if time_now<p["target_second_time_s"] else p["target_second_m"])
            tick_result=policy.tick(index,target,packets)
            latest_sample=policy.observer.last_sample_index
            restore=world["restoration_s"]
            if (restore is not None and first_recovered_packet is None and
                    tick_result["newest_packet"] and policy.observer.latest_packet["timestamp_s"]>=restore):
                first_recovered_packet=float(time_now)
            means[index]=tick_result["mean"]; covariances[index]=tick_result["covariance"]
            force=tick_result["force_N"]; solver_ms=tick_result["solver_time_ms"]
        target=0. if time_now<p["target_first_time_s"] else (
            p["target_first_m"] if time_now<p["target_second_time_s"] else p["target_second_m"])
        age=math.nan if latest_sample<0 else float(time_now-latest_sample*T)
        est_e,e_low,e_high=policy.energy.estimate(float(time_now))
        values=(target,x,v,tick_result["observed_position_m"],force,energy,
                math.sqrt(max(0.,2.*energy/p["capacitance_F"])),age,float(online),float(received_now),
                float(sent_now),requested_rate,tick_result["confidence_mode"],tick_result["confidence_mode"],
                est_e,e_low,e_high,solver_ms,tick_result["position_slack_m"],tick_result["velocity_slack_m_s"])
        for key,val in zip(fields,values): trace[key][k]=val
        residual=initial+harvested-used-packet_energy-boot_energy-spilled-energy
        maximum_balance=max(maximum_balance,abs(residual))
        if k==count: break
        x,v=mechanical_step(x,v,force,float(world["disturbance_N"][k]),h,p["mass_kg"],p["drag_N_s_m"])
        before=online
        energy,online,consumption,overflow,missing=energy_step(energy,online,rx,h,p)
        harvested+=rx*h; used+=consumption; spilled+=overflow; unmet+=missing
        if before and not online: brownouts+=1
        if not before and online:
            reboots+=1
            if energy-p["boot_energy_J"]<emin:
                raise RuntimeError("Boot energy exceeds restart reserve")
            energy-=p["boot_energy_J"]; boot_energy+=p["boot_energy_J"]
            boot_until=float(time_now+h+p["boot_duration_s"])
    # Dense estimates between control events use only the last posterior and
    # known held command, not true states. This preserves metrics at plant dt.
    a_sub,b_sub,q_sub=_fractional_models(h,T,p["observer_mass_kg"],p["observer_drag_N_s_m"],
        p["observer_process_x_std"],p["observer_process_v_std"],p["observer_process_d_std"])
    idx=np.arange(count+1)//ticks; fractional=np.arange(count+1)%ticks
    local_a=a_sub[fractional]
    predictions=np.einsum("tij,tj->ti",local_a,means[idx])+b_sub[fractional]*trace["force_N"][:,None]
    trace["estimate_position_m"]=predictions[:,0]
    trace["estimate_velocity_m_s"]=predictions[:,1]
    trace["estimate_disturbance_N"]=predictions[:,2]
    variance_x=np.einsum("ti,tij,tj->t",local_a[:,0,:],covariances[idx],local_a[:,0,:])+q_sub[fractional,0,0]
    variance_v=np.einsum("ti,tij,tj->t",local_a[:,1,:],covariances[idx],local_a[:,1,:])+q_sub[fractional,1,1]
    trace["position_sigma_m"]=np.sqrt(np.maximum(0.,variance_x))
    trace["velocity_sigma_m_s"]=np.sqrt(np.maximum(0.,variance_v))
    error=trace["position_m"]-trace["target_m"]
    estimation_error=trace["estimate_position_m"]-trace["position_m"]
    estimation_v_error=trace["estimate_velocity_m_s"]-trace["velocity_m_s"]
    valid=t>=p["evaluation_start_s"]; final=t>=p["final_window_start_s"]
    interval=np.diff(t)
    def duration(mask): return float(np.sum(interval*np.asarray(mask[:-1],dtype=float)))
    def rms(a,mask=valid): return float(np.sqrt(np.mean(a[mask]**2)))
    finite_age=trace["sensor_age_s"][np.isfinite(trace["sensor_age_s"])]
    force_changes=np.diff(trace["force_N"][::ticks])/T
    mpc=policy.mpc
    solve_times=np.array(mpc.times_ms if mpc else [])
    recovery_mask=(t>=first_recovered_packet) if first_recovered_packet is not None else None
    electrical_error=trace["estimated_energy_J"]-trace["energy_J"]
    energy_valid=np.isfinite(electrical_error)&valid
    metrics={
        "method":method,"controller":method,"scenario":scenario,"seed":int(seed),
        "world_signature":world["world_signature"],
        "rmse_mm":1000*rms(error),"max_abs_error_mm":float(1000*np.max(np.abs(error[valid]))),
        "final_rmse_mm":1000*rms(error,final),"final_error_mm":float(1000*error[-1]),
        "band_fraction":float(np.mean(np.abs(error[valid])<=p["target_band_m"])),
        "time_outside_band_s":duration((np.abs(error)>p["target_band_m"])&valid),
        "final_band_success":bool(np.all(np.abs(error[final])<=p["target_band_m"])),
        "estimator_rmse_mm":1000*rms(estimation_error),
        "estimator_velocity_rmse_mm_s":1000*rms(estimation_v_error),
        "position_95_coverage":float(np.mean(np.abs(estimation_error[valid])<=1.96*trace["position_sigma_m"][valid])),
        "velocity_95_coverage":float(np.mean(np.abs(estimation_v_error[valid])<=1.96*trace["velocity_sigma_m_s"][valid])),
        "mean_position_sigma_mm":float(1000*np.mean(trace["position_sigma_m"][valid])),
        "energy_estimator_rmse_mJ":float(1000*np.sqrt(np.mean(electrical_error[energy_valid]**2))) if np.any(energy_valid) else None,
        "energy_bound_coverage":float(np.mean((trace["energy_J"][energy_valid]>=trace["energy_lower_J"][energy_valid])&(trace["energy_J"][energy_valid]<=trace["energy_upper_J"][energy_valid]))) if np.any(energy_valid) else None,
        "max_force_mN":float(1000*np.max(np.abs(trace["force_N"]))),
        "max_force_slew_N_s":float(np.max(np.abs(force_changes))) if len(force_changes) else 0.,
        "force_limit_violations":int(np.sum(np.abs(trace["force_N"])>p["force_limit_N"]+1.e-10)),
        "force_slew_violations":int(np.sum(np.abs(force_changes)>p["force_slew_N_s"]+1.e-10)),
        "confidence_time_s":duration(trace["confidence_mode"]>.5),
        "guard_time_s":duration(trace["confidence_mode"]>.5),
        "blind_force_exposure_mN_s":float(1000*np.sum(np.abs(trace["force_N"][:-1])*interval*(trace["sensor_age_s"][:-1]>.2))),
        "uncertain_force_exposure_mN_s":float(1000*np.sum(np.abs(trace["force_N"][:-1])*interval*(trace["confidence_mode"][:-1]>.5))),
        "brownout_time_s":duration(trace["online"]<.5),"brownout_events":brownouts,"reboots":reboots,
        "max_sensor_age_s":float(np.max(finite_age)) if len(finite_age) else None,
        "packets_attempted":attempts,"packets_sent":sent,"packets_received":arrived,"packets_radio_lost":radio_losses,
        "delivered_rate_Hz":arrived/p["duration_s"],
        "requested_rate_mean_Hz":float(np.mean(trace["scheduler_rate_Hz"][valid])),
        "reordered_packets":policy.observer.reordered,"packets_rejected_too_old":policy.observer.rejected_old,
        "mean_innovation_nis":float(np.mean(policy.observer.innovation_nis)) if policy.observer.innovation_nis else None,
        "initial_energy_J":initial,"harvested_energy_J":harvested,"idle_sleep_energy_J":used,
        "packet_energy_J":packet_energy,"boot_energy_J":boot_energy,"spilled_energy_J":spilled,
        "electronics_energy_J":used+packet_energy+boot_energy,"final_energy_J":energy,"unmet_sleep_load_J":unmet,
        "energy_balance_residual_J":initial+harvested-used-packet_energy-boot_energy-spilled-energy,
        "max_energy_balance_residual_J":maximum_balance,
        "solver_calls":len(solve_times),"solver_failures":mpc.failures if mpc else 0,
        "solver_inaccurate":mpc.inaccurate if mpc else 0,"solver_fallbacks":policy.solver_fallbacks,
        "solver_deadline_misses":mpc.deadline_misses if mpc else 0,
        "solver_median_ms":float(np.median(solve_times)) if len(solve_times) else 0.,
        "solver_p95_ms":float(np.quantile(solve_times,.95)) if len(solve_times) else 0.,
        "solver_p99_ms":float(np.quantile(solve_times,.99)) if len(solve_times) else 0.,
        "solver_max_ms":float(np.max(solve_times)) if len(solve_times) else 0.,
        "max_planned_position_slack_mm":1000*mpc.max_position_slack if mpc else 0.,
        "max_planned_velocity_slack_mm_s":1000*mpc.max_velocity_slack if mpc else 0.,
        "observed_position_envelope_violation_s":duration((trace["position_m"]<p["mpc_position_lower_m"])|(trace["position_m"]>p["mpc_position_upper_m"])),
        "observed_velocity_envelope_violation_s":duration(np.abs(trace["velocity_m_s"])>p["mpc_velocity_envelope_m_s"]),
        "prescribed_restoration_s":world["restoration_s"],"first_recovered_packet_s":first_recovered_packet,
        "post_recovery_peak_error_mm":float(1000*np.max(np.abs(error[recovery_mask]))) if recovery_mask is not None else None,
        "post_recovery_time_outside_band_s":duration((np.abs(error)>p["target_band_m"])&recovery_mask) if recovery_mask is not None else None,
    }
    return metrics,trace if store_trace else {}
