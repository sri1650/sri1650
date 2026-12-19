"""v0.3 causal sampling/sleep study using unchanged v0.2 external control.

World generation and actual plant/electrical accounting are separate from the
local scheduler and external controller. All randomness is physical-time
indexed before any conditional send/sleep decision.
"""
from __future__ import annotations

import heapq
import math

import numpy as np

from control import ControlPolicy
from legacy_core_v02 import default_config as legacy_config, mechanical_step, _fractional_models
from power_schedule import AWAKE, BOOT, SCHEDULED_SLEEP, BROWNOUT, MODE_NAMES, POLICIES, LocalScheduler, PowerSystem
from worlds import SCENARIOS, make_world

CONTROLLERS = ("pid", "mpc")
METHODS = tuple(controller+"__"+policy for controller in CONTROLLERS for policy in POLICIES)
DEADLINE_REASON_NAMES = ("none", "brownout", "boot", "scheduled_sleep", "packet_energy", "policy_silence")


def default_config():
    p = legacy_config()
    p.update({
        "version":"0.3", "duration_s":40., "final_window_start_s":36.,
        "idle_power_scale":1., "sleep_power_scale":1., "packet_energy_scale":1.,
        "wake_energy_scale":1., "wake_duration_scale":1.,
        "local_deadline_s":.5, "periodic_rate_Hz":2.,
        "minimum_scheduled_sleep_s":.05, "sleep_retry_period_s":.5,
        "timer_monitor_in_sleep_W":.0005,
        "sampling_scope":"Local electrical information, retained timer and paid-send history only; no ACK, receiver covariance, position, target or future world.",
        "sleep_cost_note":"The nominal 0.5 mW sleep load INCLUDES retained timer/state and low-power PMIC threshold capability, for every policy. No continuous fresh V/P reading while sleep/boot/brownout.",
        "hardware_uncertainty_note":"Actual load/packet/wake/duration scales and time-varying idle load are hidden from the nominal scheduler and external EnergyBelief.",
        "energy_belief_note":"Unchanged v0.2 telemetry-only awake-load forecast is diagnostic, misses voluntary sleep and uncertain loads, and is not a calibrated interval or control input.",
        "wake_note":"Scheduled wake requires restart reserve and pays a separate wake debit plus actual idle demand during startup. Nominal startup duration alone determines timer planning.",
        "deadline_note":"A 0.5 s local PAID-SEND deadline is not an accepted-feedback guarantee; unpowered attempts and lost receiver feedback remain failures.",
        "mode_codes":{name:index for index,name in enumerate(MODE_NAMES)},
    })
    return p


def _longest_duration(mask, dt):
    lengths=[]
    length=0
    for active in np.asarray(mask[:-1],dtype=bool):
        if active:
            length+=1
        elif length:
            lengths.append(length);length=0
    lengths.append(length)
    return max(lengths)*dt


def simulate(method, scenario, params=None, seed=41, store_trace=True):
    if method not in METHODS:
        raise ValueError(method)
    controller,sampling_policy = method.split("__")
    p=default_config()
    if params is not None:
        p.update(params)
    h,T=p["dt_s"],p["control_period_s"]
    count=int(round(p["duration_s"]/h));ticks=int(round(T/h))
    if ticks < 1 or abs(ticks*h-T)>1.e-10 or abs(count*h-p["duration_s"])>1.e-9:
        raise ValueError("Duration and controller period must be integral multiples of dt")
    if not 0. <= p["evaluation_start_s"] < p["duration_s"] or not 0. <= p["final_window_start_s"] < p["duration_s"]:
        raise ValueError("Scoring windows must lie within the episode")
    if abs(round(p["local_deadline_s"]/T)*T-p["local_deadline_s"])>1.e-10:
        raise ValueError("Local deadline must be an integral multiple of candidate period")
    if p["mass_kg"]<=0 or p["drag_N_s_m"]<=0 or p["voltage_restart_V"]<=p["voltage_brownout_V"]:
        raise ValueError("Positive plant parameters and restart hysteresis required")
    world=make_world(scenario,p,seed)
    t=world["time_s"]
    if len(t) != count+1:
        raise ValueError("World clock disagrees with configured integration clock")
    policy=ControlPolicy("observer_pid_fixed" if controller=="pid" else "mpc_fixed",p)
    scheduler=LocalScheduler(sampling_policy,p)
    electrical=PowerSystem(p)
    nc=int(round(p["duration_s"]/T))
    means=np.zeros((nc+1,3));covariances=np.zeros((nc+1,3,3))
    fields=("position_m","velocity_m_s","observed_position_m","force_N","energy_J","voltage_V",
            "sensor_age_s","online","packet_received","packet_sent","scheduler_rate_Hz",
            "energy_selected_rate_Hz","confidence_mode","guard_active","estimated_energy_J",
            "energy_lower_J","energy_upper_J","solver_time_ms","position_slack_m","velocity_slack_m_s",
            "mode","mode_before_scheduler","local_sent_age_s","deadline_due","deadline_miss_event",
            "deadline_miss_reason","scheduler_attempt","transmit_blocked_reason","local_electrical_observation",
            "local_voltage_observed_V","local_power_observed_W","awake_silent","wake_attempt","boot_event",
            "cumulative_packet_energy_J","cumulative_wake_energy_J","energy_balance_residual_J",
            "actual_idle_demand_W")
    trace={name:np.zeros(count+1) for name in fields}
    trace.update({"time_s":t,"target_m":world["target_m"],"rx_power_W":world["rx_power_W"],
                  "gap_m":world["gap_m"],"angle_deg":world["angle_deg"],
                  "disturbance_N":world["disturbance_N"],"idle_load_multiplier":world["idle_load_multiplier"]})
    x,v=p["initial_position_m"],p["initial_velocity_m_s"]
    attempts=radio_losses=arrived=blocked=0
    queue=[];sent_times=[]
    next_deadline=scheduler.deadline_ticks
    deadline_misses=0
    deadline_reasons={name:0 for name in DEADLINE_REASON_NAMES[1:]}
    first_recovered_packet=None
    latest_sample=-1
    force=0.;tick_result=None
    requested_rate=scheduler.requested_rate
    energy_selected_rate=scheduler.energy_selected_rate
    last_logged_boots=0
    local_deadline=p["local_deadline_s"]

    def unavailable_reason():
        if electrical.mode==BROWNOUT:return 1
        if electrical.mode==BOOT:return 2
        if electrical.mode==SCHEDULED_SLEEP:return 3
        if electrical.energy<electrical.emin+electrical.packet_cost:return 4
        return 5

    for k,now in enumerate(t):
        rx=float(world["rx_power_W"][k])
        received_now=sent_now=attempt_now=miss_event=miss_reason=blocked_reason=0
        observed_electrical=wake_attempt_now=0
        local_voltage=local_power=math.nan
        solver_ms=0.
        before_scheduler=electrical.mode
        if k%ticks==0:
            index=k//ticks
            previous_wake_attempts=electrical.wake_attempts
            electrical.request_scheduled_wake(float(now))
            wake_attempt_now=electrical.wake_attempts-previous_wake_attempts
            before_scheduler=electrical.mode
            ready=electrical.ready
            if ready:
                local_voltage=electrical.voltage+world["local_voltage_noise_V"][index]
                local_power=max(0.,rx+world["local_power_noise_W"][index])
                observed_electrical=1
            decision=scheduler.tick(index,ready,
                    local_voltage if ready else None,local_power if ready else None)
            requested_rate=decision["requested_rate_Hz"]
            energy_selected_rate=decision["energy_selected_rate_Hz"]
            attempt_now=int(decision["attempt"])
            attempts+=attempt_now
            if attempt_now:
                if electrical.transmit():
                    scheduler.notify_sent(index)
                    sent_times.append(float(now));sent_now=1
                    next_deadline=index+scheduler.deadline_ticks
                    packet={"sample_index":index,"sequence":index,"timestamp_s":index*T,
                            "position_m":x+world["position_noise_m"][index],
                            "voltage_V":max(0.,electrical.voltage+world["voltage_noise_V"][index]),
                            "rx_power_W":max(0.,rx+world["power_noise_W"][index]),
                            "requested_rate_Hz":requested_rate,"boot_id":electrical.boot_count,
                            "tx_count":electrical.packets_sent}
                    if world["radio_lost"][index]:
                        radio_losses+=1
                    else:
                        arrival=int(math.ceil((now+world["latency_s"][index])/T-1.e-10))
                        heapq.heappush(queue,(arrival,index,packet))
                else:
                    blocked+=1
                    blocked_reason=unavailable_reason()
            if not sent_now and index>=next_deadline:
                while index>=next_deadline:
                    deadline_misses+=1;miss_event+=1
                    next_deadline+=scheduler.deadline_ticks
                miss_reason=unavailable_reason()
                deadline_reasons[DEADLINE_REASON_NAMES[miss_reason]]+=miss_event
            packets=[]
            while queue and queue[0][0]<=index:
                _,_,packet=heapq.heappop(queue)
                packets.append(packet);arrived+=1;received_now+=1
            tick_result=policy.tick(index,float(world["target_m"][k]),packets)
            latest_sample=policy.observer.last_sample_index
            restore=world["restoration_s"]
            if (restore is not None and first_recovered_packet is None and tick_result["newest_packet"]
                    and policy.observer.latest_packet["timestamp_s"]>=restore):
                first_recovered_packet=float(now)
            means[index]=tick_result["mean"];covariances[index]=tick_result["covariance"]
            force=tick_result["force_N"];solver_ms=tick_result["solver_time_ms"]
            if electrical.ready:
                sleep_plan=scheduler.sleep_plan(index)
                if sleep_plan is not None:
                    wake_tick,due_tick=sleep_plan
                    electrical.enter_sleep(float(now),wake_tick*T,due_tick*T)
        age=math.nan if latest_sample<0 else float(now-latest_sample*T)
        local_age=float(now-(sent_times[-1] if sent_times else 0.))
        e_est,e_low,e_high=policy.energy.estimate(float(now))
        boot_event=electrical.boot_count-last_logged_boots
        last_logged_boots=electrical.boot_count
        electrical.check_balance()
        values=(x,v,tick_result["observed_position_m"],force,electrical.energy,electrical.voltage,
                age,float(electrical.mode in (AWAKE,BOOT)),received_now,sent_now,requested_rate,
                energy_selected_rate,tick_result["confidence_mode"],tick_result["confidence_mode"],
                e_est,e_low,e_high,solver_ms,tick_result["position_slack_m"],tick_result["velocity_slack_m_s"],
                electrical.mode,before_scheduler,local_age,float(local_age>=local_deadline-1.e-10),miss_event,
                miss_reason,attempt_now,blocked_reason,observed_electrical,local_voltage,local_power,
                float(electrical.mode==AWAKE and local_age>local_deadline),wake_attempt_now,boot_event,
                electrical.packet_energy,electrical.wake_energy,electrical.residual,
                electrical.idle*float(world["idle_load_multiplier"][k]))
        for name,value in zip(fields,values):trace[name][k]=value
        if k==count:break
        x,v=mechanical_step(x,v,force,float(world["disturbance_N"][k]),h,p["mass_kg"],p["drag_N_s_m"])
        electrical.advance(float(now),h,rx,float(world["idle_load_multiplier"][k]))

    a_sub,b_sub,q_sub=_fractional_models(h,T,p["observer_mass_kg"],p["observer_drag_N_s_m"],
        p["observer_process_x_std"],p["observer_process_v_std"],p["observer_process_d_std"])
    idx=np.arange(count+1)//ticks;fractional=np.arange(count+1)%ticks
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
    valid=t>=p["evaluation_start_s"];final=t>=p["final_window_start_s"]
    interval=np.diff(t)
    def duration(mask):return float(np.sum(interval*np.asarray(mask[:-1],dtype=float)))
    def rms(values,mask=valid):return float(np.sqrt(np.mean(values[mask]**2)))
    finite_age=trace["sensor_age_s"][np.isfinite(trace["sensor_age_s"])]
    force_changes=np.diff(trace["force_N"][::ticks])/T
    mpc=policy.mpc
    solve_times=np.asarray(mpc.times_ms if mpc else [])
    recovery_mask=(t>=first_recovered_packet) if first_recovered_packet is not None else None
    electrical_error=trace["estimated_energy_J"]-trace["energy_J"]
    energy_valid=np.isfinite(electrical_error)&valid
    completed_gaps=np.diff(sent_times)
    initial_gap=sent_times[0] if sent_times else p["duration_s"]
    final_gap=p["duration_s"]-sent_times[-1] if sent_times else p["duration_s"]
    all_gaps=np.r_[initial_gap,completed_gaps,final_gap]
    awake_silent=(trace["mode"]==AWAKE)&(trace["local_sent_age_s"]>local_deadline)
    metrics={
        "method":method,"controller":controller,"sampling_policy":sampling_policy,"scenario":scenario,"seed":int(seed),
        "world_signature":world["world_signature"],
        "rmse_mm":1000*rms(error),"max_abs_error_mm":float(1000*np.max(np.abs(error[valid]))),
        "final_rmse_mm":1000*rms(error,final),"final_error_mm":float(1000*error[-1]),
        "band_fraction":float(np.mean(np.abs(error[valid])<=p["target_band_m"])),
        "time_outside_band_s":duration((np.abs(error)>p["target_band_m"])&valid),
        "final_band_success":bool(np.all(np.abs(error[final])<=p["target_band_m"])),
        "estimator_rmse_mm":1000*rms(estimation_error),"estimator_velocity_rmse_mm_s":1000*rms(estimation_v_error),
        "position_95_coverage":float(np.mean(np.abs(estimation_error[valid])<=1.96*trace["position_sigma_m"][valid])),
        "velocity_95_coverage":float(np.mean(np.abs(estimation_v_error[valid])<=1.96*trace["velocity_sigma_m_s"][valid])),
        "mean_position_sigma_mm":float(1000*np.mean(trace["position_sigma_m"][valid])),
        "energy_estimator_rmse_mJ":float(1000*np.sqrt(np.mean(electrical_error[energy_valid]**2))) if np.any(energy_valid) else None,
        "energy_bound_coverage":float(np.mean((trace["energy_J"][energy_valid]>=trace["energy_lower_J"][energy_valid])&(trace["energy_J"][energy_valid]<=trace["energy_upper_J"][energy_valid]))) if np.any(energy_valid) else None,
        "max_force_mN":float(1000*np.max(np.abs(trace["force_N"]))),
        "max_force_slew_N_s":float(np.max(np.abs(force_changes))) if len(force_changes) else 0.,
        "force_limit_violations":int(np.sum(np.abs(trace["force_N"])>p["force_limit_N"]+1.e-10)),
        "force_slew_violations":int(np.sum(np.abs(force_changes)>p["force_slew_N_s"]+1.e-10)),
        "confidence_time_s":duration(trace["confidence_mode"]>.5),"guard_time_s":duration(trace["confidence_mode"]>.5),
        "blind_force_exposure_mN_s":float(1000*np.sum(np.abs(trace["force_N"][:-1])*interval*(trace["sensor_age_s"][:-1]>.2))),
        "uncertain_force_exposure_mN_s":float(1000*np.sum(np.abs(trace["force_N"][:-1])*interval*(trace["confidence_mode"][:-1]>.5))),
        "awake_time_s":electrical.durations[AWAKE],"boot_time_s":electrical.durations[BOOT],
        "scheduled_sleep_time_s":electrical.durations[SCHEDULED_SLEEP],"brownout_time_s":electrical.durations[BROWNOUT],
        "brownout_trace_time_s":duration(trace["mode"]==BROWNOUT),
        "awake_silent_time_s":duration(awake_silent),"max_awake_silent_s":_longest_duration(awake_silent,h),
        "requested_rate_zero_awake_time_s":duration((trace["mode"]==AWAKE)&(trace["scheduler_rate_Hz"]==0.)),
        "brownout_events":electrical.brownouts,"undervoltage_events":electrical.undervoltage_events,
        "reboots":electrical.brownout_reboots,"brownout_reboots":electrical.brownout_reboots,
        "scheduled_wakes":electrical.scheduled_wakes,"boot_count":electrical.boot_count,
        "wake_attempts":electrical.wake_attempts,"wake_failures_energy":electrical.wake_failures,"boot_aborts":electrical.boot_aborts,
        "max_sensor_age_s":float(np.max(finite_age)) if len(finite_age) else None,
        "packets_attempted":attempts,"packets_sent":electrical.packets_sent,"packets_received":arrived,
        "packets_radio_lost":radio_losses,"packets_blocked":blocked,"delivered_rate_Hz":arrived/p["duration_s"],
        "requested_rate_mean_Hz":float(np.mean(trace["scheduler_rate_Hz"][valid])),
        "local_sent_gap_max_s":float(np.max(all_gaps)),
        "local_completed_gap_max_s":float(np.max(completed_gaps)) if len(completed_gaps) else None,
        "local_sent_gap_p95_s":float(np.quantile(completed_gaps,.95)) if len(completed_gaps) else None,
        "local_sent_gap_count":len(completed_gaps),"initial_no_send_s":float(initial_gap),"final_no_send_s":float(final_gap),
        "local_deadline_misses":deadline_misses,"local_deadline_exceedance_s":duration(trace["local_sent_age_s"]>local_deadline),
        "reordered_packets":policy.observer.reordered,"packets_rejected_too_old":policy.observer.rejected_old,
        "mean_innovation_nis":float(np.mean(policy.observer.innovation_nis)) if policy.observer.innovation_nis else None,
        "initial_energy_J":electrical.initial,"harvested_energy_J":electrical.harvested,
        "awake_energy_J":electrical.consumption[AWAKE],"boot_idle_energy_J":electrical.consumption[BOOT],
        "scheduled_sleep_energy_J":electrical.consumption[SCHEDULED_SLEEP],"brownout_sleep_energy_J":electrical.consumption[BROWNOUT],
        "sleep_energy_J":electrical.consumption[SCHEDULED_SLEEP]+electrical.consumption[BROWNOUT],
        "idle_sleep_energy_J":electrical.total_idle_sleep,"packet_energy_J":electrical.packet_energy,
        "wake_energy_J":electrical.wake_energy,"boot_energy_J":electrical.wake_energy,"spilled_energy_J":electrical.spilled,
        "electronics_energy_J":electrical.total_idle_sleep+electrical.packet_energy+electrical.wake_energy,
        "final_energy_J":electrical.energy,"unmet_sleep_load_J":electrical.unmet_sleep,
        "energy_balance_residual_J":electrical.residual,"max_energy_balance_residual_J":electrical.max_balance_residual,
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
    metrics.update({"deadline_miss_"+key:count for key,count in deadline_reasons.items()})
    if "legacy_world_signature" in world:
        metrics["legacy_world_signature"]=world["legacy_world_signature"]
    return metrics,trace if store_trace else {}
