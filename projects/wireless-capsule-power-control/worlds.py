"""Declared exogenous worlds for v0.3; never supplied to a local scheduler.

v0.2 worlds are historical development/regression cases. Fresh 40 s families
have independently seeded event timing and shared physical-time-indexed noise.
"""
from __future__ import annotations
import hashlib
import numpy as np

DEVELOPMENT_SCENARIOS=('nominal','moderate','dropout','gradual')
TEST_SCENARIOS=('marginal_long','power_radio','slow_restart','demand_steps','recovery_blackout','persistent_floor')
SCENARIOS=DEVELOPMENT_SCENARIOS+TEST_SCENARIOS

def references(t,p):
    target=np.zeros(len(t))
    target[t>=p.get('target_first_time_s',1.)]=p.get('target_first_m',.03)
    target[t>=p.get('target_second_time_s',11.)]=p.get('target_second_m',.01)
    if p['duration_s']>30.:
        target[t>=23.]=.025
        target[t>=31.]=.01
    return target

def digest(world):
    h=hashlib.sha256()
    keys=('gap_m','angle_deg','rx_power_W','disturbance_N','latency_s','position_noise_m',
          'voltage_noise_V','power_noise_W','local_voltage_noise_V','local_power_noise_W','radio_lost',
          'target_m','idle_load_multiplier')
    for key in keys:
        h.update(key.encode());h.update(np.asarray(world[key]).tobytes())
    return h.hexdigest()

def make_world(scenario,p,seed):
    if scenario in DEVELOPMENT_SCENARIOS:
        from legacy_core_v02 import make_world as previous_world
        world=previous_world(scenario,p,seed)
        world['target_m']=references(world['time_s'],p)
        world['idle_load_multiplier']=np.ones(len(world['time_s']))
        world['legacy_world_signature']=world['world_signature']
        world['world_signature']=digest(world)
        return world
    if scenario not in TEST_SCENARIOS:raise ValueError('Unknown scenario '+scenario)
    dt,period=p['dt_s'],p['control_period_s']
    t=np.arange(int(round(p['duration_s']/dt))+1)*dt
    tc=np.arange(int(round(p['duration_s']/period))+1)*period
    streams=np.random.SeedSequence(int(seed)).spawn(10)
    rng=np.random.default_rng(streams[0])
    gap=np.full(len(t),p['reference_gap_m']);angle=np.zeros(len(t))
    bias=np.full(len(t),p['disturbance_bias_N']);idle=np.ones(len(t))
    loss=np.full(len(tc),p.get('packet_loss_probability',0.))
    latency=np.full(len(tc),p['latency_s']);restoration=None
    if scenario=='marginal_long':
        start=rng.uniform(3.,5.);end=rng.uniform(33.,35.)
        shape=np.minimum(np.clip((t-start)/2.,0.,1.),np.clip((end+2.-t)/2.,0.,1.))
        phase=rng.uniform(0.,2*np.pi);cycle=rng.uniform(9.,14.)
        gap+=.01*shape
        angle=shape*(rng.uniform(49.,55.)+rng.uniform(6.,10.)*np.sin(2*np.pi*t/cycle+phase))
        restoration=end+2.
    elif scenario in ('power_radio','slow_restart'):
        for centre in (5.,14.,24.,32.):
            start=centre+rng.uniform(-.7,.7);length=rng.uniform(1.4,3.4)
            mask=(t>=start)&(t<start+length)
            gap[mask]=.07;angle[mask]=rng.uniform(80.,89.)
            restoration=float(start+length)
        if scenario=='power_radio':
            loss[:]=.04
            for centre in (9.,20.,29.):
                start=centre+rng.uniform(-.8,.8);length=rng.uniform(.8,2.2)
                loss[(tc>=start)&(tc<start+length)]=1.
            latency=np.clip(p['latency_s']+rng.normal(.02,.045,len(tc)),0.,.30)
        # Slow restart is obtained by the protocol's actual startup-cost and
        # duration ranges; the scheduler still plans using nominal settings.
    elif scenario=='demand_steps':
        active=t>=3.;gap[active]=.060;angle[active]=rng.uniform(36.,43.)
        first=rng.uniform(7.,10.);second=rng.uniform(22.,25.);third=rng.uniform(31.,34.)
        idle[t>=first]=rng.uniform(1.4,2.0)
        idle[t>=second]=rng.uniform(.7,1.0)
        idle[t>=third]=rng.uniform(1.0,1.4)
        bias[t>=rng.uniform(12.,15.)]=rng.uniform(-.0035,-.0015)
        bias[t>=rng.uniform(26.,29.)]=rng.uniform(.002,.004)
    elif scenario=='recovery_blackout':
        for begin,end in ((8.,15.),(25.,29.)):
            shift=rng.uniform(-.4,.4);begin+=shift;end+=shift
            mask=(t>=begin)&(t<end);gap[mask]=.07;angle[mask]=87.
            loss[(tc>=end-.8)&(tc<end+rng.uniform(1.5,3.))]=1.
            restoration=float(end)
        latency=np.clip(p['latency_s']+rng.normal(.02,.03,len(tc)),0.,.25)
    elif scenario=='persistent_floor':
        start=rng.uniform(5.,7.);active=t>=start
        gap[active]=.075;angle[active]=rng.uniform(81.,88.)
        # Remains unrecovered through 40 s; retained as an infeasibility stress.
    gap=np.maximum(.001,gap+p['gap_offset_m']);angle+=p['angle_offset_deg']
    a2=p['transmitter_radius_m']**2
    power=p['power_aligned_W']*p['wpt_gain']*((a2+p['reference_gap_m']**2)/(a2+gap**2))**3*np.cos(np.deg2rad(angle))**2
    power=np.clip(power,0.,p['power_max_W'])
    disturbance=bias+p['disturbance_sine_N']*np.sin(2*np.pi*t/p['disturbance_period_s'])
    world={'time_s':t,'candidate_time_s':tc,'gap_m':gap,'angle_deg':angle,'rx_power_W':power,
        'disturbance_N':disturbance,'latency_s':latency,'restoration_s':restoration,
        'idle_load_multiplier':idle,'target_m':references(t,p),
        'position_noise_m':np.random.default_rng(streams[1]).normal(0.,p['sensor_noise_std_m'],len(tc)),
        'voltage_noise_V':np.random.default_rng(streams[2]).normal(0.,p['telemetry_voltage_std_V'],len(tc)),
        'power_noise_W':np.random.default_rng(streams[3]).normal(0.,p['telemetry_power_std_W'],len(tc)),
        'local_voltage_noise_V':np.random.default_rng(streams[4]).normal(0.,p['local_voltage_std_V'],len(tc)),
        'local_power_noise_W':np.random.default_rng(streams[5]).normal(0.,p['local_power_std_W'],len(tc)),
        'radio_lost':np.random.default_rng(streams[6]).random(len(tc))<loss}
    world['world_signature']=digest(world)
    return world
