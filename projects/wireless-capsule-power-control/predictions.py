"""Pre-run algebraic predictions for the unchanged-core wake/startup study.

This module does not call the simulator or generate random worlds. Finite
reference totals are arithmetic sums over a declared ample-power schedule.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def _floor_events(horizon,first,period):
    return max(0,int(math.floor((horizon-first)/period+1.e-9))+1)

def _assert_sources(config,protocol):
    if not math.isclose(config['boot_energy_J'],protocol['nominal_scheduler_wake_mJ']/1000):
        raise ValueError('Protocol wake nominal differs from the unchanged configuration')
    if not math.isclose(config['boot_duration_s'],protocol['nominal_scheduler_startup_ms']/1000):
        raise ValueError('Protocol startup nominal differs from the unchanged configuration')
    if not math.isclose(config['periodic_rate_Hz'],protocol['nominal_periodic_rate_Hz']):
        raise ValueError('Protocol cadence differs from configuration')
    for key in ('idle_power_scale','sleep_power_scale','packet_energy_scale'):
        if not math.isclose(config[key],1.):
            raise ValueError('Healthy reference predictions require nominal nuisance costs')
    reserve=.5*config['capacitance_F']*(config['voltage_restart_V']**2-config['voltage_brownout_V']**2)
    for condition in protocol['conditions']:
        if not 0<=condition['wake_mJ']/1000<reserve:
            raise ValueError('A dynamic condition violates the unchanged strict wake-reserve guard')

def healthy_reference_metrics(config,condition,policy,duration_s=None):
    """Return finite episode cost/cadence predictions under ample harvested power.

    No brownout, refused wake, radio assumption or motion outcome is predicted.
    The initial state is already AWAKE and full. Endpoint sends/wakes are paid.
    """
    duration=float(config['duration_s'] if duration_s is None else duration_s)
    clock=float(config['control_period_s'])
    pa=float(config['power_idle_W']);ps=float(config['power_sleep_W']);ep=float(config['packet_energy_J'])
    ew=float(condition['wake_mJ'])/1000;boot=float(condition['startup_ms'])/1000
    target_ticks=max(1,int(math.ceil(1/(config['periodic_rate_Hz']*clock)-1.e-10)))
    lead_ticks=max(0,int(math.ceil(config['boot_duration_s']/clock-1.e-10)))
    if policy not in ('periodic2','periodic_sleep','fixed20'):
        raise ValueError('Prediction is defined for the two periodic policies and fixed20 only')
    if duration<=0 or boot<0 or ew<0:
        raise ValueError('Invalid analytical condition')
    if policy=='periodic_sleep':
        sleep_interval=(target_ticks-lead_ticks)*clock
        if sleep_interval<config['minimum_scheduled_sleep_s']-1.e-12:
            raise ValueError('No admissible planned sleep interval in this configuration')
        active_interval=max(lead_ticks*clock,clock*math.ceil(boot/clock-1.e-10))
        period=sleep_interval+active_interval
        packets=_floor_events(duration,0.,period)
        wakes=_floor_events(duration,sleep_interval,period)
        sleep_time=sum(min(sleep_interval,max(0.,duration-k*period)) for k in range(packets))
        boot_time=sum(min(boot,max(0.,duration-(k*period+sleep_interval))) for k in range(wakes))
        awake_time=max(0.,duration-sleep_time-boot_time)
        cycle_energy=ps*sleep_interval+pa*active_interval+ew+ep
    else:
        period=(target_ticks*clock if policy=='periodic2' else clock*max(1,int(math.ceil(config['sensor_period_s']/clock-1.e-10))))
        packets=_floor_events(duration,0.,period);wakes=0
        awake_time=duration;boot_time=sleep_time=0.
        sleep_interval=0.;active_interval=period
        cycle_energy=pa*period+ep
    energy_awake=pa*awake_time;energy_boot=pa*boot_time;energy_sleep=ps*sleep_time
    energy_packet=packets*ep;energy_wake=wakes*ew
    return {
        'condition':condition['id'],'policy':policy,'duration_s':duration,
        'actual_wake_mJ':condition['wake_mJ'],'actual_startup_ms':condition['startup_ms'],
        'packets_sent':packets,'scheduled_wakes':wakes,'boot_count':wakes,
        'awake_time_s':awake_time,'boot_time_s':boot_time,'scheduled_sleep_time_s':sleep_time,
        'brownout_time_s':0.,'awake_energy_J':energy_awake,'boot_idle_energy_J':energy_boot,
        'sleep_energy_J':energy_sleep,'packet_energy_J':energy_packet,'wake_energy_J':energy_wake,
        'electronics_energy_J':energy_awake+energy_boot+energy_sleep+energy_packet+energy_wake,
        'expected_complete_sent_gap_s':period,'asymptotic_sent_rate_Hz':1/period,
        'finite_sent_count_per_second_Hz':packets/duration,
        'asymptotic_electronics_power_mW':1000*cycle_energy/period,
        'sleep_interval_per_cycle_s':sleep_interval,'boot_plus_awake_interval_per_cycle_s':active_interval,
        'scope':'Conditional ample-power arithmetic; no predicted RMSE, holding, receipt rate or brownout outcome'
    }

def ideal_cycle(config,wake_mJ,startup_ms):
    """Timing-aware ideal: actual startup is fitted within the fixed target period."""
    pa=config['power_idle_W'];ps=config['power_sleep_W'];ep=config['packet_energy_J']
    f=config['periodic_rate_Hz'];period=1/f;ew=wake_mJ/1000;boot=startup_ms/1000
    required=ps+f*(ep+ew+(pa-ps)*boot)
    awake=pa+f*ep
    return {'wake_mJ':wake_mJ,'startup_ms':startup_ms,'period_s':period,
        'positive_sleep_valid':boot<period,'average_power_mW':1000*required,
        'awake_comparison_mW':1000*awake,'energy_saving_fraction':1-required/awake,
        'crossover_frequency_Hz':(pa-ps)/(ew+(pa-ps)*boot) if ew+(pa-ps)*boot>0 else None,
        'scope':'Timing-aware constant-cadence cycle, not the frozen nominal-lead scheduler when actual startup changes'}

def build_predictions(config,protocol):
    _assert_sources(config,protocol)
    pa=config['power_idle_W'];ps=config['power_sleep_W'];ep=config['packet_energy_J'];f=config['periodic_rate_Hz'];T=1/f
    C=config['capacitance_F'];vfloor=config['voltage_brownout_V'];vrestart=config['voltage_restart_V'];vmax=config['voltage_max_V']
    reserve=.5*C*(vrestart**2-vfloor**2);conditions=protocol['conditions']
    baseline=next(c for c in conditions if c['id']=='baseline')
    healthy=[healthy_reference_metrics(config,c,p,protocol['duration_s']) for c in conditions for p in ('periodic2','periodic_sleep')]
    healthy.append(healthy_reference_metrics(config,baseline,'fixed20',protocol['duration_s']))
    awake=next(r for r in healthy if r['condition']=='baseline' and r['policy']=='periodic2')
    sleep=next(r for r in healthy if r['condition']=='baseline' and r['policy']=='periodic_sleep')
    nominal_wake=config['boot_energy_J'];nominal_boot=config['boot_duration_s']
    required_awake=pa+f*ep
    threshold_equal=(pa-ps)*(T-nominal_boot)
    threshold_ten=((.9*required_awake-ps)/f)-ep-(pa-ps)*nominal_boot
    sleep_intercept=sleep['electronics_energy_J']-sleep['scheduled_wakes']*nominal_wake
    finite_threshold_ten=(.9*awake['electronics_energy_J']-sleep_intercept)/sleep['scheduled_wakes']
    wake=[];startup=[];boundaries=[];phase=[]
    for c in conditions:
        ideal=ideal_cycle(config,c['wake_mJ'],c['startup_ms'])
        ref=next(r for r in healthy if r['condition']==c['id'] and r['policy']=='periodic_sleep')
        row={'condition':c['id'],**ideal,'finite_reference_energy_J':ref['electronics_energy_J'],
            'frozen_lead_asymptotic_power_mW':ref['asymptotic_electronics_power_mW'],
            'frozen_lead_send_gap_s':ref['expected_complete_sent_gap_s'],
            'frozen_lead_asymptotic_sent_rate_Hz':ref['asymptotic_sent_rate_Hz'],
            'engine_wake_domain_admissible':c['wake_mJ']/1000<reserve}
        if c['arm'] in ('wake','shared_baseline'):wake.append(row)
        if c['arm'] in ('startup','shared_baseline'):startup.append(row)
        required=c['wake_mJ']/1000+pa*ref['boot_plus_awake_interval_per_cycle_s']+ep
        phase.append({'condition':c['id'],'restart_reserve_mJ':1000*reserve,
            'required_wake_to_send_mJ_at_zero_harvest':1000*required,
            'remaining_margin_mJ':1000*(reserve-required),
            'complete_wake_to_send_payable_at_exact_restart_zero_harvest':required<=reserve,
            'scope':'Starts exactly at restart voltage; zero harvest until planned candidate send; this is not the initial state of the reference episode'})
    wake.sort(key=lambda r:r['wake_mJ']);startup.sort(key=lambda r:r['startup_ms'])
    for tb_ms in sorted({c['startup_ms'] for c in conditions}):
        tb=tb_ms/1000
        boundaries.append({'startup_ms':tb_ms,'equal_demand_wake_mJ':1000*(pa-ps)*(T-tb),
            'ten_percent_saving_wake_mJ':1000*((.9*required_awake-ps)/f-ep-(pa-ps)*tb),
            'engine_wake_limit_mJ_strict':1000*reserve,
            'scope':'Joint analytical boundary at timing-aware fixed2Hz; not an empirical dynamic threshold'})
    extrapolated=[ideal_cycle(config,threshold_equal*1000,nominal_boot*1000),ideal_cycle(config,12.,nominal_boot*1000)]
    for r in extrapolated:r['engine_wake_domain_admissible']=r['wake_mJ']/1000<reserve
    return {
        'experiment_version':'0.4','design_date':protocol['design_date'],
        'prediction_authorship':protocol['prediction_authorship'],
        'calculation_scope':'Algebraic pre-run predictions only; no dynamics, random worlds or navigation results were executed by this module',
        'source_assertions':{'nominal_wake_matches_protocol':True,'nominal_startup_matches_protocol':True,'nominal_cadence_matches_protocol':True,'all_dynamic_wake_conditions_fit_strict_reserve':True},
        'nominal_inputs':{'awake_power_mW':1000*pa,'sleep_power_mW':1000*ps,'packet_energy_mJ':1000*ep,'nominal_wake_mJ':1000*nominal_wake,'nominal_startup_ms':1000*nominal_boot,'nominal_rate_Hz':f,'candidate_clock_ms':1000*config['control_period_s']},
        'admission_domain':{'wake_mJ_must_be_strictly_less_than':1000*reserve,'reserve_formula':'C/2*(V_restart^2 - V_brownout^2)','initial_engine_voltage_V':vmax,'initial_engine_usable_above_floor_mJ':500*C*(vmax**2-vfloor**2),'domain_is_not_a_hardware_impossibility_claim':True,'guard_does_not_guarantee_boot_plus_packet':True},
        'break_even':{'ideal_equal_demand_wake_mJ':1000*threshold_equal,'ideal_ten_percent_saving_wake_mJ':1000*threshold_ten,'finite_40s_ten_percent_saving_wake_mJ':1000*finite_threshold_ten,'baseline_wakes':sleep['scheduled_wakes'],'baseline_packets':sleep['packets_sent'],'baseline_finite_energy_J':sleep['electronics_energy_J'],'awake_periodic_finite_energy_J':awake['electronics_energy_J'],'awake_fixed20_finite_energy_J':healthy[-1]['electronics_energy_J'],'equal_demand_point_is_outside_engine_domain':threshold_equal>=reserve},
        'derivatives_at_constant_cadence':{'extra_mW_per_extra_wake_mJ':f,'extra_mW_per_extra_startup_ms':f*(pa-ps),'startup_ms_equivalent_to_one_wake_mJ':1/(pa-ps)},
        'wake_sweep':wake,'startup_sweep':startup,'joint_ideal_boundaries':boundaries,
        'analytical_only_extrapolations':extrapolated,'phase_reserve_examples':phase,'healthy_reference':healthy,
        'limitations':[
            'Nominal planner lead stays fixed; timing-aware ideal2Hz predictions and frozen-lead cadence predictions are different references.',
            'Shorter startup can produce awake waiting; longer startup can reduce realised sensing cadence and therefore apparent average consumption.',
            'Finite horizon includes initial and terminal packets/wakes, so energy need not equal duration times asymptotic demand.',
            'Reference starts full and awake; no cold-start cost is invented. Lower-power paired worlds can interrupt predicted schedules.',
            'Wake debit, startup idle demand and packet energy are distinct; admission checks only the declared wake-domain assumption.',
            'A lower total consumption can result from lost function, failed wakes or long unavailability. Tracking, holding and received information must be examined.',
            'The waveform, costs, reserve and all thresholds are uncalibrated model assumptions. No hardware operating limit or admission probability is established.',
            'The user reports v0.3 completion; no raw Mac output was supplied for independent inspection. These predictions are AI-assisted, not attributed to the user.'
        ]
    }

def _write_csv(path,rows):
    columns=list(dict.fromkeys(key for row in rows for key in row))
    with path.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=columns);writer.writeheader();writer.writerows(rows)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,default=ROOT)
    args=parser.parse_args();config=json.loads((ROOT/'config.json').read_text());protocol=json.loads((ROOT/'protocol.json').read_text())
    result=build_predictions(config,protocol)
    result['source_sha256']={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ('config.json','protocol.json','predictions.py','PREDICTIONS.md') if (ROOT/name).exists()}
    folder=args.out.resolve()/'results';folder.mkdir(parents=True,exist_ok=True)
    (folder/'predictions.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    for key in ('wake_sweep','startup_sweep','joint_ideal_boundaries','phase_reserve_examples','healthy_reference'):
        _write_csv(folder/('predictions_'+key+'.csv'),result[key])
    print(json.dumps({'output':str(folder/'predictions.json'),'healthy_reference_rows':len(result['healthy_reference']),'equal_demand_wake_mJ':result['break_even']['ideal_equal_demand_wake_mJ'],'strict_engine_wake_limit_mJ':result['admission_domain']['wake_mJ_must_be_strictly_less_than']},indent=2))

if __name__=='__main__':main()
