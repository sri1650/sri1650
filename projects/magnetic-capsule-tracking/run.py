#!/usr/bin/env python3
"""Dimensioned but uncalibrated 1D capsule tracking benchmark. Synthetic only."""
from pathlib import Path
import argparse, csv, json, platform
from collections import defaultdict
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

DT = 0.025
T_END = 22.0
B = 85.0 # nominal acceleration / unit command [mm/s^2]
DAMP = 5.5 # [1/s]
COMMAND_MAX = 1.0
OBS_STD = 0.55 # fixed estimator assumption, mm
SEED_DEV = list(range(1100, 1108))
SEED_TEST = list(range(2200, 2212))
METHODS = ('PID', 'Gain scheduled PID', 'Disturbance compensated')
CANDIDATES = [(p,i,d) for p in (4.,9.,16.) for i in (.3,1.2) for d in (3.,7.)]
CASES = ('coupling', 'contact', 'sensing', 'combined')


def segment(t, t0, t1, x0, x1):
    p=np.clip((t-t0)/(t1-t0),0,1)
    r=x0+(x1-x0)*(10*p**3-15*p**4+6*p**5)
    v=(x1-x0)*(30*p**2-60*p**3+30*p**4)/(t1-t0)
    a=(x1-x0)*(60*p-180*p**2+120*p**3)/(t1-t0)**2
    return r,v,a


def reference(t):
    a=segment(t,1,10,0,42)
    b=segment(t,12,18,0,-26)
    return tuple(a[i]+b[i] for i in range(3))


def scenario(seed, label, dt=DT, bias_override=None, outages_scale=1., noiseless=False):
    rng=np.random.default_rng(seed)
    t=np.arange(0,T_END+dt/2,dt)
    n=len(t); phase=rng.uniform(-np.pi,np.pi,7)
    # Exogenous source distance ratio and alignment: dipole-like scaling heuristic.
    # No geometric/field calibration implied; gain truncation avoids singularity.
    mild = label=='development'
    challenging_coupling = label in ('coupling','combined')
    distance=np.clip((1.07 if challenging_coupling else 1.0) + (0.17 if challenging_coupling else 0.075)*np.sin(0.36*t+phase[0]) + (0.075 if challenging_coupling else 0.02)*np.sin(0.93*t+phase[1]), .82,1.4)
    angle=(.30 if challenging_coupling else .17)+(0.38 if challenging_coupling else .15)*np.sin(.43*t+phase[2])
    g=np.clip(distance**(-4)*np.cos(angle),.22,1.65)
    challenging_contact=label in ('contact','combined')
    preload=np.clip((0.75 if challenging_contact else .48)+(.33 if challenging_contact else .12)*np.sin(.65*t+phase[3])+.06*np.sin(1.55*t+phase[4]),.12,1.25)
    mu=(1.55 if challenging_contact else .88)*(1+.20*np.sin(.59*t+phase[4]))*rng.uniform(.90,1.12)
    d=(6.5 if challenging_contact else 2.5)*np.sin(.77*t+phase[5])+2*np.sin(.28*t+phase[6])
    # A short disturbance bump representing varying resistance or external disturbance.
    if challenging_contact:
        d+=-7*np.exp(-.5*((t-(6.5+rng.uniform(-.6,.6)))/.48)**2)
    challenging_sensing=label in ('sensing','combined')
    sig=.95 if challenging_sensing else .40
    pnoise=rng.normal(0,sig,n)
    bias=(rng.uniform(-.18,.18) if challenging_sensing else rng.uniform(-.07,.07)) if bias_override is None else bias_override
    gnoise=rng.normal(0,.095 if challenging_sensing else .04,n)
    # Gain observation is a synthetic proxy, not exact knowledge of true gain.
    gobs=np.clip(g*(1+bias+gnoise),.18,1.85)
    avail=np.ones(n,dtype=bool)
    if challenging_sensing:
        durations=(.65,.9,.55)
        for center,duration in zip((4.8,8.6,14.9),durations):
            start=center+rng.uniform(-.45,.45)
            avail[(t>=start)&(t<start+duration*outages_scale)]=False
        avail[rng.random(n)<.035]=False
    elif mild:
        start=rng.uniform(7,13)
        avail[(t>=start)&(t<start+.18*outages_scale)]=False
    avail[0]=True
    if noiseless:
        pnoise[:]=0; gobs=g.copy(); avail[:]=True
    r,rv,ra=reference(t)
    return dict(seed=seed,label=label,t=t,r=r,rv=rv,ra=ra,g=g,gobs=gobs,preload=preload,mu=mu,d=d,pnoise=pnoise,avail=avail,bias=bias)


def simulate(s, method, gains):
    kp,ki,kd=gains
    t=s['t']; dt=t[1]-t[0]; n=len(t)
    x=0.;v=0.; last_u=0.; integ=0.; age=0.; ghat=float(s['gobs'][0]);
    z=np.array([0.,0.,0.]); P=np.diag([.4**2,2.**2,5.**2])
    A=np.array([[1., dt-.5*DAMP*dt*dt, .5*dt*dt],[0.,1-DAMP*dt,dt],[0.,0.,1.]])
    U=np.array([.5*dt*dt,dt,0.])*B
    Q=np.diag([.003*dt, .85*dt, 70.*dt]); R=OBS_STD**2
    rec=np.zeros((n,10))
    for k in range(n):
        # gobs is only externally supplied gain proxy. Causal low pass; no true-state access.
        ghat+=.18*(s['gobs'][k]-ghat)
        if k>0:
            z=A@z+U*ghat*last_u
            P=A@P@A.T+Q
        if s['avail'][k]:
            # Noisy position measurement, common exogenous noise, no measured velocity.
            y=x+s['pnoise'][k]
            K=P[:,0]/(P[0,0]+R)
            z+=K*(y-z[0]); P-=np.outer(K,P[0,:].copy()); P=(P+P.T)*.5
            age=0.
        else: age+=dt
        z[2]=np.clip(z[2],-40.,40.)
        e=s['r'][k]-z[0]; ev=s['rv'][k]-z[1]
        integ_new=float(np.clip(integ+dt*e,-32,32))
        # All methods receive identical reference feedforward and state estimates.
        ff=s['ra'][k]+DAMP*s['rv'][k]
        desired=ff+kp*e+ki*integ_new+kd*ev
        denom=B if method=='PID' else B*max(ghat,.24)
        cap=COMMAND_MAX
        if method=='Disturbance compensated':
            desired-=z[2]
            # Operational confidence safeguard, no clinical safety threshold implied.
            sigma=np.sqrt(max(P[0,0],0.))
            cap=float(np.clip(1.0-.28*max(sigma-.65,0.)-.14*max(age-.20,0.),.40,1.))
        unsat=desired/denom
        u=float(np.clip(unsat,-cap,cap))
        # Conditional integration under saturation; all methods use antiwindup.
        if abs(unsat)<=cap+1e-12 or e*unsat<0:
            integ=integ_new
        # Contact load proxy is dimensionless, deliberately not a safety/force metric.
        load=s['preload'][k]+.42*s['g'][k]*abs(u)
        friction=8.*s['mu'][k]*load*np.tanh(v/.9)
        accel=B*s['g'][k]*u-DAMP*v-friction+s['d'][k]
        rec[k,:]=[x,v,z[0],z[1],u,load,cap,z[2],ghat,np.sqrt(max(P[0,0],0.))]
        if k<n-1:
            # semi-implicit Euler; fixed dt, for illustration, no mechanical validation
            v+=dt*accel; x+=dt*v
        last_u=u
    assert np.all(np.isfinite(rec)), (s['label'],s['seed'],method)
    assert np.max(np.abs(rec[:,4])) <= COMMAND_MAX+1e-10
    e=rec[:,0]-s['r']; hold=t>=T_END-2
    res=dict(seed=s['seed'],case=s['label'],method=method,kp=kp,ki=ki,kd=kd,
        rmse_mm=float(np.sqrt(np.mean(e**2))),mae_mm=float(np.mean(np.abs(e))),
        p95_abs_error_mm=float(np.quantile(np.abs(e),.95)),hold_mae_mm=float(np.mean(np.abs(e[hold]))),
        command_rms=float(np.sqrt(np.mean(rec[:,4]**2))),command_sq_integral_s=float(np.trapezoid(rec[:,4]**2,t)),
        load_proxy_p95=float(np.quantile(rec[:,5],.95)),load_proxy_max=float(np.max(rec[:,5])),
        full_saturation_pct=float(100*np.mean(np.abs(rec[:,4])>=.9999)),
        cap_active_pct=float(100*np.mean(rec[:,6]<.9999)),
        pose_missing_pct=float(100*np.mean(~s['avail'])),min_true_gain=float(np.min(s['g'])),max_true_gain=float(np.max(s['g'])),gain_proxy_bias=float(s['bias']))
    return res,rec


def write_csv(path, rows):
    assert rows
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def aggregate(rows):
    out=[]
    for case in ['all',*CASES]:
        for m in METHODS:
            group=[r for r in rows if r['method']==m and (case=='all' or r['case']==case)]
            item={'case':case,'method':m,'n':len(group)}
            for field in ('rmse_mm','p95_abs_error_mm','hold_mae_mm','command_rms','load_proxy_p95','full_saturation_pct','cap_active_pct'):
                v=np.array([r[field] for r in group]);item['mean_'+field]=float(np.mean(v));item['median_'+field]=float(np.median(v))
            out.append(item)
    return out


def main(out):
    out.mkdir(parents=True,exist_ok=True)
    assert not set(SEED_DEV)&set(SEED_TEST)
    # Candidate selection is solely on development cases and identical criterion.
    # Freeze winner before simulating any test models.
    dev=[scenario(seed,'development') for seed in SEED_DEV]
    tuning=[]; chosen={}
    for m in METHODS:
        candidates=[]
        for gains in CANDIDATES:
            stats=[simulate(s,m,gains)[0] for s in dev]
            score=float(np.mean([v['rmse_mm']+.18*v['command_rms'] for v in stats]))
            row={'method':m,'kp':gains[0],'ki':gains[1],'kd':gains[2],'dev_objective':score,'mean_rmse_mm':float(np.mean([v['rmse_mm'] for v in stats])),'mean_command_rms':float(np.mean([v['command_rms'] for v in stats]))}
            tuning.append(row); candidates.append((score,gains))
        chosen[m]=min(candidates)[1]
    write_csv(out/'development.csv',tuning)
    rows=[]; traces={}; ex=None
    # Report every predeclared seed/case pair. Combined seed 2200 is selected in advance for illustrative trace.
    for label in CASES:
        for seed in SEED_TEST:
            s=scenario(seed,label)
            for m in METHODS:
                metrics, rec=simulate(s,m,chosen[m]);rows.append(metrics)
                if label=='combined' and seed==SEED_TEST[0]:
                    ex=s; traces[m]=rec
    assert len(rows)==len(CASES)*len(SEED_TEST)*len(METHODS)
    # Sanity checks for identical exogenous trials, complete paired groups and no ID reuse.
    groups=defaultdict(list)
    for item in rows: groups[(item['case'],item['seed'])].append(item)
    assert all(len(g)==3 and len({r['pose_missing_pct'] for r in g})==1 and len({r['gain_proxy_bias'] for r in g})==1 for g in groups.values())
    assert all(r['seed'] not in SEED_DEV for r in rows)
    repeat,rec=simulate(ex,METHODS[-1],chosen[METHODS[-1]])
    assert np.array_equal(rec,traces[METHODS[-1]])
    write_csv(out/'heldout_trials.csv',rows);agg=aggregate(rows);write_csv(out/'heldout_summary.csv',agg)
    # Sensitivity at predeclared, independent seeds: explicit gain-proxy bias and outage duration.
    sensitivity=[]; sens_seeds=[3300,3301,3302,3303]
    for bias in (-.25,0.,.25):
        for scale in (0.,1.,1.5):
            for seed in sens_seeds:
                s=scenario(seed,'combined',bias_override=bias,outages_scale=scale)
                for m in METHODS:
                    r,_=simulate(s,m,chosen[m]); r['bias_override']=bias;r['outage_scale']=scale;sensitivity.append(r)
    write_csv(out/'sensitivity_trials.csv',sensitivity)
    trace_rows=[]
    for k,t in enumerate(ex['t']):
        for m,rec in traces.items():
            trace_rows.append(dict(t_s=float(t),method=m,reference_mm=float(ex['r'][k]),position_mm=float(rec[k,0]),estimated_position_mm=float(rec[k,2]),velocity_mm_s=float(rec[k,1]),command=float(rec[k,4]),load_proxy=float(rec[k,5]),gain_actual=float(ex['g'][k]),gain_observed=float(ex['gobs'][k]),pose_measured=int(ex['avail'][k]),command_cap=float(rec[k,6]),estimated_accel_disturbance_mm_s2=float(rec[k,7]),pose_std_mm=float(rec[k,9])))
    write_csv(out/'example_trace.csv',trace_rows)
    pairs=[]
    for (case,seed),g in groups.items():
        w={r['method']:r for r in g};p=w[METHODS[0]];a=w[METHODS[-1]];b=w[METHODS[1]]
        pairs.append({'case':case,'seed':seed,'pid_rmse_mm':p['rmse_mm'],'gain_scheduled_rmse_mm':b['rmse_mm'],'disturbance_compensated_rmse_mm':a['rmse_mm'],'delta_vs_pid_mm':a['rmse_mm']-p['rmse_mm'],'delta_vs_gain_scheduled_mm':a['rmse_mm']-b['rmse_mm'],'delta_command_rms_vs_pid':a['command_rms']-p['command_rms']})
    write_csv(out/'paired_comparison.csv',pairs)
    a={r['method']:r for r in agg if r['case']=='all'}
    results={'title':'Magnetic capsule tracking under variable coupling and contact','model':'illustrative one-dimensional surrogate; not a calibrated capsule or tissue-force model','seed_development':SEED_DEV,'seed_heldout':SEED_TEST,'seed_sensitivity':sens_seeds,'chosen_gains':chosen,'n_paired_heldout':len(pairs),'n_sensitivity_paired':len(sens_seeds)*3*3,'aggregate':a,'paired_disturbance_vs_pid':{'n_lower_rmse':sum(r['delta_vs_pid_mm']<0 for r in pairs),'mean_delta_mm':float(np.mean([r['delta_vs_pid_mm'] for r in pairs]))},'paired_disturbance_vs_gain_scheduled':{'n_lower_rmse':sum(r['delta_vs_gain_scheduled_mm']<0 for r in pairs),'mean_delta_mm':float(np.mean([r['delta_vs_gain_scheduled_mm'] for r in pairs]))},'runtime':{'python':platform.python_version(),'numpy':np.__version__,'matplotlib':matplotlib.__version__,'dt_s':DT},'qa':'complete paired groups; disjoint seed sets; deterministic exact replay; finite and bounded commands; reference fixed'}
    (out/'summary.json').write_text(json.dumps(results,indent=2))
    # Pedagogical figure, no cherry-picked trace; predeclared first combined seed.
    colors=['#67768b','#c78330','#12685a'];fig,ax=plt.subplots(2,2,figsize=(11,7.2),layout='constrained')
    a0=ax[0,0]; a0.plot(ex['t'],ex['r'],'k--',lw=1.4,label='Reference')
    for m,c in zip(METHODS,colors): a0.plot(ex['t'],traces[m][:,0],label=m,color=c,lw=1.5)
    a0.set(title='Example: combined stress, seed 2200',xlabel='Time (s)',ylabel='Position (mm)');a0.legend(fontsize=7.6)
    a1=ax[0,1]=ax[0,1];a1.plot(ex['t'],ex['g'],color='#24395e',label='True gain (hidden)');a1.plot(ex['t'],ex['gobs'],color='#8fa6d1',lw=.75,alpha=.7,label='Noisy gain proxy');a1.fill_between(ex['t'],0,1.8,where=~ex['avail'],color='#f0a7a5',alpha=.4,label='Pose unavailable');a1.set(title='Uncertain actuation and sensing',xlabel='Time (s)',ylabel='Relative coupling',ylim=(0,1.85));a1.legend(fontsize=7.6)
    a2=ax[1,0];x=np.arange(len(CASES));w=.24
    for j,(m,c) in enumerate(zip(METHODS,colors)):
        means=[next(r['mean_rmse_mm'] for r in agg if r['case']==q and r['method']==m) for q in CASES];a2.bar(x+(j-1)*w,means,width=w,color=c,label=m)
    a2.set_xticks(x,CASES);a2.set(title='All 48 paired held-out scenarios',ylabel='Mean tracking RMSE (mm)');a2.legend(fontsize=7.6)
    a3=ax[1,1];biases=[-.25,0.,.25]
    for m,c in zip(METHODS,colors):
        means=[np.mean([r['rmse_mm'] for r in sensitivity if r['method']==m and r['bias_override']==b]) for b in biases];a3.plot(np.array(biases)*100,means,'o-',color=c,label=m)
    a3.set(title='Gain proxy bias sensitivity',xlabel='Injected gain proxy bias (%)',ylabel='Mean RMSE (mm)');a3.legend(fontsize=7.6)
    for q in ax.ravel():q.grid(alpha=.20,zorder=0)
    fig.suptitle('Magnetic capsule tracking simulation | illustrative surrogate only',fontsize=15,fontweight='bold');fig.savefig(out/'results.png',dpi=180);plt.close(fig)
    print(json.dumps(results,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,default=Path(__file__).parent/'results');args=parser.parse_args();main(args.out)
