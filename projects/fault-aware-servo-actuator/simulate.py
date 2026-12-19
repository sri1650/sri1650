#!/usr/bin/env python3
"""Synthetic pilot study: physics-model residuals and bounded servo fault accommodation.
No physical data, hardware claims or oracle signals in the controller. Reproducible seed split.
"""
import argparse, csv, json, math, sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
PARAM = dict(Jm=0.035, Jl=0.070, Bm=0.040, Bl=0.070, Fc=0.060,
             k=60.0, c=0.65, Kt=0.48, tau_i=0.012, imax=12.0,
             R=0.70, Kp=18.0, Ki=10.0, Kd=1.35)
FLOORS = np.array([0.015, 0.13, 0.23, 1.80])  # rad, Nm, Nm, rad/s²
NAMES = ("encoder", "motor", "load", "vibration")
SCENARIOS = {
    "healthy": (),
    "load_step": ("load",),
    "friction": ("load",),
    "vibration": ("vibration",),
    "encoder_drift": ("encoder",),
    "encoder_dropout": ("encoder",),
    "torque_loss": ("motor",),
    "combined": ("encoder", "motor", "load")
}
PRETTY = dict(healthy="Healthy", load_step="Load step", friction="Friction rise",
              vibration="Oscillatory load", encoder_drift="Encoder drift",
              encoder_dropout="Encoder dropout", torque_loss="Torque loss",
              combined="Combined faults")
COLS = ["t","reference","load_pos","motor_pos","primary_pos","backup_pos","load_vel",
        "measured_current","command_current","r_motor","r_load","vibration_rms",
        "encoder_disagreement","flag_encoder","flag_motor","flag_load","flag_vibration",
        "eta_est","load_comp_Nm","fault_active","backup_used","truth_external_Nm","truth_eta",
        "torque_saturated","position_command_suspended"]
# Plant parameters purposely differ from observer: independent parameter variations and sensor noise.
def setup(seed, dt):
    rng = np.random.default_rng(seed)
    p = PARAM.copy()
    for name, span in (("Jm",.04),("Jl",.06),("Bm",.04),("Bl",.08),("Fc",.12),
                       ("k",.015),("c",.05),("Kt",.025),("tau_i",.10)):
        p[name] *= rng.uniform(1-span,1+span)
    # Same excitation, plant variability, fault onset and measurement noise for both controllers.
    onset = float(rng.uniform(3.8,4.8))
    phase = float(rng.uniform(-.25,.25))
    severity = float(rng.uniform(.85,1.15))
    sign = 1.0 if rng.random()>.5 else -1.0
    t=np.arange(0,10+dt/2,dt); n=len(t)
    noise = rng.normal(size=(n,7))
    return p,onset,phase,severity,sign,t,noise

def simulate(seed, scenario, controller, thresholds=None, dt=.002, noise_scale=1.):
    assert controller in ("PID","redundant","aware")
    aware = controller=="aware"; redundant = controller!="PID"
    p,onset,phase,severity,sign,t,noise = setup(seed,dt)
    Jm,Jl,Bm,Bl,Fc,k,c,Kt,ti,imax,R,Kp,Ki,Kd = (p[x] for x in
        ("Jm","Jl","Bm","Bl","Fc","k","c","Kt","tau_i","imax","R","Kp","Ki","Kd"))
    nom=PARAM; Jmn,Jln,Bmn,Bln,Fcn,kn,cn,Ktn = (nom[x] for x in ("Jm","Jl","Bm","Bl","Fc","k","c","Kt"))
    # Smooth reference and feedforward derivatives; no fault information in reference.
    w1,w2=2*math.pi*.40,2*math.pi*.88
    ref=.60*np.sin(w1*t+phase)+.20*np.sin(w2*t)
    rd=.60*w1*np.cos(w1*t+phase)+.20*w2*np.cos(w2*t)
    ra=-.60*w1*w1*np.sin(w1*t+phase)-.20*w2*w2*np.sin(w2*t)
    a = np.zeros((len(t),len(COLS)), dtype=float)
    qm=ql=float(ref[0]); wm=wl=float(rd[0]); current=0.
    integ=0.; last_primary=ql; lp_acc=0.; vib2=0.
    eta_est=1.; xy=0.; xx=0.; load_lp=0.
    # Physics parity residual over 120 ms using a causal rectangular momentum balance.
    win=max(1,round(.12/dt))
    bm_hist=[0.]*(win+1); bl_hist=[0.]*(win+1)
    wm_hist=[wm]*(win+1); wl_hist=[wl]*(win+1); torque_hist=[0.]*(win+1)
    cum_m=cum_l=cum_torque=0.
    persist=np.array([.024,.06,.06,.07])/dt
    counts=[0,0,0,0]; flags=[False]*4
    # Latch encoder suspicion until run ends; healthy independent backup is a stated assumption.
    backup_latched=False; load_latched=False; motor_latched=False; loss_comp=1.
    # Maintenance alarm is non-specific; no fault labels passed to estimator or controller.
    alpha_acc=1-math.exp(-dt*2*math.pi*3.0)
    alpha_vib=1-math.exp(-dt/.12)
    alpha_load=1-math.exp(-dt/.15)
    alpha_eta=1-math.exp(-dt/.55)
    th=list(thresholds) if thresholds is not None else [math.inf]*4
    def clamp(v,lo,hi): return max(lo,min(v,hi))
    for j,tt in enumerate(t):
        elapsed=max(0.,tt-onset); active=tt>=onset and scenario!="healthy"
        ext=0.; extra_b=0.; extra_fc=0.; eta=1.; bias=0.; dropout=False
        if active:
            if scenario in ("load_step","combined"): ext += sign*.80*severity
            if scenario=="friction": extra_b=.38*severity; extra_fc=.11*severity
            if scenario=="vibration": ext += .85*severity*math.sin(2*math.pi*9.0*elapsed)
            if scenario in ("encoder_drift","combined"): bias=sign*min(.36*severity,.20*severity*elapsed)
            if scenario=="encoder_dropout": dropout=True
            if scenario in ("torque_loss","combined"): eta=1.-.42*severity
        shaft=k*(qm-ql)+c*(wm-wl)
        friction=(Bl+extra_b)*wl+(Fc+extra_fc)*math.tanh(wl/.08)
        accel_l=(shaft-friction-ext)/Jl
        ne=noise[j]*noise_scale
        # Virtual sensing; backup, motor velocity, load velocity and current remain healthy by construction.
        primary=ql+bias+.0018*ne[0]
        backup=ql+.0015*ne[1]
        measured_qm=qm+.0008*ne[2]
        measured_wm=wm+.012*ne[3]
        measured_wl=wl+.012*ne[4]
        measured_i=current+.035*ne[5]
        # Independent high-pass accelerometer feature. Use independently seeded normal noise.
        acc_meas=accel_l+.30*ne[6]
        lp_acc += alpha_acc*(acc_meas-lp_acc)
        vib2 += alpha_vib*((acc_meas-lp_acc)**2-vib2)
        vib=math.sqrt(max(vib2,0.))
        shaft_est=kn*(measured_qm-backup)+cn*(measured_wm-measured_wl)
        # Momentum change plus integral of nominal applied torque balances.
        fm=Bmn*measured_wm+shaft_est-Ktn*measured_i
        fl=Bln*measured_wl+Fcn*math.tanh(measured_wl/.08)-shaft_est
        cum_m += fm*dt; cum_l += fl*dt; cum_torque += Ktn*measured_i*dt
        ix=j%(win+1)
        if j>=win:
            old=(j-win)%(win+1)
            rm=(Jmn*(measured_wm-wm_hist[old])+cum_m-bm_hist[old])/(win*dt)
            rl=(Jln*(measured_wl-wl_hist[old])+cum_l-bl_hist[old])/(win*dt)
            mean_torque=(cum_torque-torque_hist[old])/(win*dt)
        else: rm=rl=mean_torque=0.
        bm_hist[ix]=cum_m;bl_hist[ix]=cum_l;torque_hist[ix]=cum_torque
        wm_hist[ix]=measured_wm;wl_hist[ix]=measured_wl
        disagree=abs(primary-backup) if not dropout else 0.
        features=(disagree,abs(rm),abs(rl),vib)
        for z,feat in enumerate(features):
            if j*dt>=.5 and feat>th[z]: counts[z]+=1
            else: counts[z]=0
            flags[z]=counts[z] >= persist[z]
        if dropout: flags[0]=True
        if flags[0]: backup_latched=True
        if flags[1]: motor_latched=True
        if flags[2]: load_latched=True
        if not dropout: last_primary=primary
        # Bounded online disturbance estimate; no ground-truth external torque accessible to control.
        load_lp += alpha_load*(-rl-load_lp)
        xy += alpha_eta*(rm*mean_torque-xy)
        xx += alpha_eta*(mean_torque*mean_torque-xx)
        # Estimated effective torque scaling from integrated motor parity balance.
        eta_est=clamp(1.+xy/max(xx,.12),.52,1.0)
        q_feedback = backup if (redundant and backup_latched) else last_primary
        err=float(ref[j])-q_feedback
        # Same nominal feedforward, PID gain and actuator limits for both.
        ff=(Jmn+Jln)*float(ra[j])+(Bmn+Bln)*float(rd[j])+Fcn*math.tanh(float(rd[j])/.08)
        load_comp=clamp(.70*load_lp,-1.2,1.2) if (aware and load_latched) else 0.
        # Low frequency estimate, compensation engaged only by motor alarm; smooth blend on confidence.
        target_eta=eta_est if (aware and motor_latched and xx>.12) else loss_comp if (aware and motor_latched) else 1.
        loss_comp += alpha_load*(target_eta-loss_comp)
        unbounded=(Kp*err+Ki*integ+Kd*(float(rd[j])-measured_wl)+ff+load_comp)/loss_comp
        i_cmd=clamp(unbounded/Ktn,-imax,imax)
        saturated=abs(unbounded/Ktn)>imax+1e-12
        if dropout and not redundant:
            # Position command suspended, use healthy velocity feedback to brake to stationary.
            # Not a certified stop: no physical brakes, end-stops or safety hardware in this model.
            unbounded=-Kd*measured_wl
            i_cmd=clamp(unbounded/Ktn,-imax,imax)
            saturated=abs(unbounded/Ktn)>imax+1e-12
            integ=0.
        # Conditional anti-windup. Identical rule in both arms, including loss compensation.
        if (not dropout or redundant) and (not saturated or err*unbounded<0): integ=clamp(integ+err*dt,-.6,.6)
        a[j] = (tt,ref[j],ql,qm,primary if not dropout else np.nan,backup,wl,measured_i,i_cmd,
                rm,rl,vib,disagree,*map(int,flags),eta_est,load_comp,int(active),
                int(redundant and backup_latched),ext,eta,int(saturated),int(dropout and not redundant))
        # Semi-implicit symplectic mechanical update + exact first-order current loop.
        current += (i_cmd-current)*(1-math.exp(-dt/ti))
        accel_m=(eta*Kt*current-Bm*wm-shaft)/Jm
        wm+=dt*accel_m; wl+=dt*accel_l
        qm+=dt*wm; ql+=dt*wl
    return a,onset,p

I={k:i for i,k in enumerate(COLS)}
def thresholds_from_healthy(dt=.002):
    features=[]
    for seed in range(1100,1112):
        a,_,_=simulate(seed,"healthy","PID",dt=dt)
        a=a[a[:,0]>=.5]
        features.append(np.column_stack((a[:,I["encoder_disagreement"]],abs(a[:,I["r_motor"]]),
                                        abs(a[:,I["r_load"]]),a[:,I["vibration_rms"]])))
    # Predeclared calibration: pooled 99.9th percentile times 1.25 with noise/physics floors.
    q=np.quantile(np.vstack(features),.999,axis=0)
    return np.maximum(FLOORS,1.25*q),q

def metrics(a,onset,scenario,dt):
    start=onset if scenario!="healthy" else .5
    post=a[:,0]>=start
    pre=(a[:,0]>=.5)&(a[:,0]<onset)
    err=a[:,I["reference"]]-a[:,I["load_pos"]]
    flags=a[:,I["flag_encoder"]:I["flag_vibration"]+1].astype(bool)
    expected=SCENARIOS[scenario]
    rst={"rmse_rad":float(np.sqrt(np.mean(err[post]**2))),
         "mae_rad":float(np.mean(abs(err[post]))),
         "peak_rad":float(np.max(abs(err[post]))),
         "current_rms_A":float(np.sqrt(np.mean(a[post,I["measured_current"]]**2))),
         "copper_loss_proxy_J":float(PARAM["R"]*np.sum(a[post,I["measured_current"]]**2)*dt),
         "saturation_pct":float(100*np.mean(a[post,I["torque_saturated"]])),
         "pre_alarm":int(np.any(flags[pre])),
         "any_nominal_alarm":int(np.any(flags[a[:,0]>=.5])) if scenario=="healthy" else "",
         "unexpected_channel_post":int(any(np.any(flags[post,k]) for k,n in enumerate(NAMES) if n not in expected))
             if scenario!="healthy" else "",
         "backup_fraction":float(np.mean(a[post,I["backup_used"]])),
         "suspended_fraction":float(np.mean(a[post,I["position_command_suspended"]]))}
    for k,n in enumerate(NAMES):
        hits=np.flatnonzero(post&flags[:,k])
        rst[f"{n}_detected"]=int(len(hits)>0)
        rst[f"{n}_latency_s"]=float(a[hits[0],0]-onset) if len(hits) and scenario!="healthy" else ""
    if scenario!="healthy":
        hits=[rst[f"{n}_detected"] for n in expected]
        rst["all_expected_detected"]=int(all(hits))
        rst["any_expected_detected"]=int(any(hits))
    else: rst["all_expected_detected"]=rst["any_expected_detected"]=""
    return rst

def writecsv(path,rows):
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=ROOT/"results")
    parser.add_argument("--n",type=int,default=20,help="Number of paired test seeds per scenario")
    parser.add_argument("--test-start",type=int,default=3200,help="First untouched evaluation seed")
    args=parser.parse_args()
    out=args.out; out.mkdir(parents=True,exist_ok=True); (out/"traces").mkdir(exist_ok=True)
    dt=.002; thresholds,q=thresholds_from_healthy(dt)
    print("Calibrated:",dict(zip(NAMES,thresholds)),flush=True)
    rows=[]; reps={}
    for scenario in SCENARIOS:
        for seed in range(args.test_start,args.test_start+args.n):
            for controller in ("PID","redundant","aware"):
                a,onset,p=simulate(seed,scenario,controller,thresholds,dt)
                assert np.all(np.isfinite(a[:,[I["load_pos"],I["motor_pos"],I["command_current"],I["load_vel"]]]))
                assert np.max(abs(a[:,I["command_current"]]))<=PARAM["imax"]+1e-10
                row={"scenario":scenario,"seed":seed,"controller":controller,
                     "onset_s":onset,**metrics(a,onset,scenario,dt)}
                rows.append(row)
                if seed==args.test_start:
                    reps[scenario,controller]=(a,onset)
                    np.savetxt(out/"traces"/f"{scenario}_{row['controller']}.csv",a[::5],delimiter=",",header=",".join(COLS),comments="",fmt="%.8g")
        print("Completed",scenario,flush=True)
    writecsv(out/"per_trial_metrics.csv",rows)
    aggregates=[]
    rng=np.random.default_rng(991)
    for sc,expected in SCENARIOS.items():
        b=[r for r in rows if r["scenario"]==sc and r["controller"]=="PID"]
        a=[r for r in rows if r["scenario"]==sc and r["controller"]=="aware"]
        red=[r for r in rows if r["scenario"]==sc and r["controller"]=="redundant"]
        rv=np.array([r["rmse_rad"] for r in red]); bv=np.array([r["rmse_rad"] for r in b]); av=np.array([r["rmse_rad"] for r in a])
        dif=bv-av
        # paired percentile bootstrap of mean paired absolute RMSE reduction, rather than ratio of ratios.
        bs=np.mean(dif[rng.integers(0,len(dif),(4000,len(dif)))],axis=1)
        ar={"scenario":sc,"n":len(a),"pid_rmse_rad":float(bv.mean()),"redundant_rmse_rad":float(rv.mean()),"aware_rmse_rad":float(av.mean()),
             "aware_vs_redundant_rmse_reduction_pct":float(100*(1-av.mean()/rv.mean())),
             "rmse_reduction_pct":float(100*(1-av.mean()/bv.mean())),
             "paired_delta_rad":float(dif.mean()),"delta_ci95_low_rad":float(np.quantile(bs,.025)),
             "delta_ci95_high_rad":float(np.quantile(bs,.975)),
             "aware_improved_trials":int(np.sum(dif>1e-12)),
             "pid_peak_mean_rad":float(np.mean([r["peak_rad"] for r in b])),
             "aware_peak_mean_rad":float(np.mean([r["peak_rad"] for r in a])),
             "pid_copper_proxy_J":float(np.mean([r["copper_loss_proxy_J"] for r in b])),
             "aware_copper_proxy_J":float(np.mean([r["copper_loss_proxy_J"] for r in a])),
             "pid_saturation_pct":float(np.mean([r["saturation_pct"] for r in b])),
             "aware_saturation_pct":float(np.mean([r["saturation_pct"] for r in a])),
             "aware_pre_alarm_trials":int(sum(r["pre_alarm"] for r in a)),
             "aware_healthy_alarm_trials":int(sum(r["any_nominal_alarm"] for r in a)) if sc=="healthy" else "",
             "all_expected_detected_trials":int(sum(r["all_expected_detected"] for r in a)) if expected else "",
             "any_expected_detected_trials":int(sum(r["any_expected_detected"] for r in a)) if expected else "",
             "unexpected_channel_trials":int(sum(r["unexpected_channel_post"] for r in a)) if expected else ""}
        for n in NAMES:
            l=[r[f"{n}_latency_s"] for r in a if r[f"{n}_latency_s"]!=""]
            ar[f"{n}_detected_trials"]=int(sum(r[f"{n}_detected"] for r in a))
            ar[f"{n}_median_latency_s"]=float(np.median(l)) if l else ""
        aggregates.append(ar)
    writecsv(out/"summary.csv",aggregates)
    # Noise-free repeat at half integration step with identical physical parameters and reference.
    # Discrete alarms and time-dependent control may change at finer sampling; this is a sensitivity check.
    checks=[]
    for sc in ("healthy","combined"):
        for controller in ("PID","redundant","aware"):
            a,o,_=simulate(args.test_start,sc,controller,thresholds,dt=.001,noise_scale=0.)
            base,_,_=simulate(args.test_start,sc,controller,thresholds,dt=.002,noise_scale=0.)
            m0=metrics(base,o,sc,.002);m1=metrics(a,o,sc,.001)
            checks.append({"scenario":sc,"controller":controller,
                           "dt_2ms_rmse_rad":m0["rmse_rad"],"dt_1ms_rmse_rad":m1["rmse_rad"],
                           "relative_difference_pct":100*(m1["rmse_rad"]/m0["rmse_rad"]-1)})
    writecsv(out/"timestep_sensitivity.csv",checks)
    meta={"model":"two-inertia current-controlled rotary servo; illustrative nominal parameters",
          "nominal_parameters":PARAM,"dt_s":dt,"duration_s":10,"calibration_seeds":list(range(1100,1112)),
          "initial_development_seeds":list(range(2200,2220)), "test_seeds":list(range(args.test_start,args.test_start+args.n)),"bootstrap_seed":991,"thresholds":dict(zip(NAMES,map(float,thresholds))),
          "calibration_quantile_99_9":dict(zip(NAMES,map(float,q))),
          "alarm_persistence_s":dict(zip(NAMES,[.024,.06,.06,.07])),
          "fault_scenarios":SCENARIOS,"test_runs":len(rows),"representative_trace_seed":args.test_start,
          "runtime":{"python":sys.version.split()[0],"numpy":np.__version__,"matplotlib":matplotlib.__version__}}
    (out/"configuration.json").write_text(json.dumps(meta,indent=2))
    make_plots(out,aggregates,reps,thresholds,args.test_start)
    print("Finished",len(rows),"paired controller runs",flush=True)
    print(json.dumps(aggregates,indent=2),flush=True)

def make_plots(out,summary,reps,thresholds,representative_seed):
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.spines.top":False,"axes.spines.right":False,"axes.grid":True,"grid.alpha":.2,"figure.facecolor":"white","axes.axisbelow":True})
    fig,axes=plt.subplots(1,2,figsize=(11,4.5),gridspec_kw={"width_ratios":[1.04,1]},layout="constrained")
    groups=([v for v in summary if v["scenario"] in ("healthy","load_step","friction","vibration","torque_loss")],
            [v for v in summary if v["scenario"] in ("encoder_drift","encoder_dropout","combined")])
    for ax,group,title in zip(axes,groups,("Mechanical conditions","Encoder and combined faults")):
        y=np.arange(len(group))
        for shift,key,label,color in ((-.24,"pid_rmse_rad","PID with dropout stop","#65758B"),
            (0.,"redundant_rmse_rad","Redundancy-only PID","#D39745"),(.24,"aware_rmse_rad","Fault-aware PID","#008A8A")):
            values=[180/math.pi*v[key] for v in group]
            ax.barh(y+shift,values,.21,label=label,color=color)
            for yy,value in zip(y+shift,values):
                ax.text(value+max(values+[.1])*.022,yy,f"{value:.2f}",fontsize=7.3,va="center",color="#23323B")
        ax.set_yticks(y,[PRETTY[v["scenario"]] for v in group]);ax.invert_yaxis()
        ax.set_xlabel("Tracking RMSE (deg)")
        ax.set_xlim(0,max(180/math.pi*v["pid_rmse_rad"] for v in group)*1.25)
        ax.set_title(title,loc="left",weight="bold")
    axes[1].legend(loc="lower right",frameon=False,fontsize=8)
    fig.suptitle("Mean post-onset tracking error across 20 paired trials",weight="bold")
    fig.savefig(out/"tracking_comparison.png",dpi=190);plt.close(fig)
    fig,axes=plt.subplots(2,2,figsize=(10.5,6.5),sharex=True,layout="constrained")
    for ax,sc in zip(axes.ravel(),("load_step","encoder_drift","torque_loss","combined")):
        b,on=reps[sc,"PID"]; a,_=reps[sc,"aware"]; red,_=reps[sc,"redundant"]
        ax.plot(b[:,0],np.degrees(b[:,I["reference"]]),color="#182A39",lw=1.05,ls="--",label="Reference")
        ax.plot(b[:,0],np.degrees(b[:,I["load_pos"]]),color="#65758B",lw=1.1,label="PID")
        ax.plot(red[:,0],np.degrees(red[:,I["load_pos"]]),color="#D39745",lw=1.05,ls=":",label="Redundant PID")
        ax.plot(a[:,0],np.degrees(a[:,I["load_pos"]]),color="#008A8A",lw=1.25,label="Fault-aware PID")
        ax.axvline(on,color="#C27129",ls=":",lw=1.2,label="Fault onset")
        ax.set_title(PRETTY[sc],loc="left",weight="bold");ax.set_ylabel("Position (deg)")
        ax.set_xlim(3,10)
    axes[1,0].set_xlabel("Time (s)");axes[1,1].set_xlabel("Time (s)")
    axes[0,0].legend(frameon=False,fontsize=8,ncol=2)
    fig.savefig(out/"representative_tracking.png",dpi=190);plt.close(fig)
    fig,axes=plt.subplots(2,2,figsize=(10.5,6.1),sharex=True,layout="constrained")
    for ax,sc in zip(axes.ravel(),("load_step","friction","torque_loss","combined")):
        for ctrl,col,ls,label in (("PID","#65758B","-","PID"),("redundant","#D39745",":","Redundancy-only"),("aware","#008A8A","-","Fault-aware")):
            trace,on=reps[sc,ctrl];err=np.degrees(trace[:,I["reference"]]-trace[:,I["load_pos"]])
            ax.plot(trace[:,0],err,color=col,ls=ls,lw=1.15,label=label)
        ax.axvline(on,color="#C27129",ls=":",lw=1.2);ax.axhline(0,color="#999999",lw=.6)
        ax.set_title(PRETTY[sc],loc="left",weight="bold");ax.set_ylabel("Tracking error (deg)");ax.set_xlim(3,10)
    axes[0,0].legend(frameon=False,ncol=3,fontsize=8)
    axes[1,0].set_xlabel("Time (s)");axes[1,1].set_xlabel("Time (s)")
    fig.savefig(out/"representative_error.png",dpi=190);plt.close(fig)

    a,on=reps["combined","aware"]
    fig,axes=plt.subplots(4,1,figsize=(10.1,7.1),sharex=True,layout="constrained")
    vals=(a[:,I["encoder_disagreement"]],abs(a[:,I["r_motor"]]),abs(a[:,I["r_load"]]),a[:,I["vibration_rms"]])
    units=("Encoder difference (rad)","Motor residual (Nm)","Load residual (Nm)","Vibration (rad/s²)")
    for k,(ax,v,u) in enumerate(zip(axes,vals,units)):
        ax.plot(a[:,0],v,color="#008A8A",lw=.9,label="Measured feature")
        ax.axhline(thresholds[k],color="#B4463F",ls="--",lw=1.1,label="Calibrated threshold")
        ax.axvline(on,color="#C27129",ls=":",lw=1.1,label="Fault onset")
        ax.fill_between(a[:,0],0.,max(float(np.max(v)),thresholds[k])*1.05,where=a[:,I[f"flag_{NAMES[k]}"]].astype(bool),color="#E6A54A",alpha=.13)
        ax.set_ylabel(u,fontsize=8.5);ax.set_xlim(3,10)
    axes[0].legend(frameon=False,ncol=3,fontsize=8,loc="upper left")
    axes[-1].set_xlabel("Time (s)");fig.suptitle(f"Combined scenario: diagnostic features (seed {representative_seed})",weight="bold")
    fig.savefig(out/"combined_diagnostics.png",dpi=190);plt.close(fig)
    cases=[s for s in summary if s["scenario"]!="healthy"]
    fig,ax=plt.subplots(figsize=(10.1,4.5),layout="constrained")
    yy=np.arange(len(cases)); total=np.array([r["n"] for r in cases]); detected=np.array([r["all_expected_detected_trials"] for r in cases])
    ax.barh(yy,total,color="#E1E6EB",label="Test trials")
    ax.barh(yy,detected,color="#008A8A",label="All expected channels alerted")
    for i,(d,n) in enumerate(zip(detected,total)):ax.text(d+.15,i,f"{d}/{n}",va="center",fontsize=10)
    ax.set_yticks(yy,[PRETTY[x["scenario"]] for x in cases]);ax.invert_yaxis();ax.set_xlim(0,max(total)*1.22)
    ax.set_xlabel("Trials");ax.set_title("Diagnostic coverage, not unique fault classification",loc="left",weight="bold")
    ax.legend(frameon=False,loc="lower right");fig.savefig(out/"diagnostic_coverage.png",dpi=190);plt.close(fig)
if __name__=="__main__": main()
