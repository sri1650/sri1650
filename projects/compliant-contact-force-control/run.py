#!/usr/bin/env python3
"""Reproducible 1D robotic catheter contact model. Simulation only; no clinical limits."""
from __future__ import annotations
import argparse
import csv
import json
import math
import platform
from dataclasses import asdict, dataclass, replace
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DT = 0.01             # s
DURATION = 12.0       # s
WARMUP = 2.0          # s (exclude approach transient from primary metric)
F_REF = 0.50          # N, illustrative bench reference, NOT a clinical threshold
F_LIMIT = 1.10        # N, illustrative bench guard
V_LIMIT = 0.055       # m/s
K_NOM = 140.0         # N/m, model prior
C_NOM = 1.4           # N s/m, model prior
T = np.arange(0, DURATION, DT)
KEEP = T >= WARMUP
PRIMARY = "force_rmse_N"
DROPOUT_GUARD_AGE = 0.12
SEED_DEV = 1103
SEED_TEST = 2941
SEED_SENS = 4317

@dataclass(frozen=True)
class Scenario:
    case_id: str
    seed: int
    k_initial_Npm: float
    k_final_Npm: float
    damping_Nspm: float
    motor_tau_s: float
    amplitude_m: float
    frequency_Hz: float
    force_noise_N: float
    position_noise_m: float
    dropout_duration_s: float
    dropout_count: int

@dataclass(frozen=True)
class Gains:
    kp_mps_per_N: float
    ki_mps_per_Ns: float

def clip(x, lo, hi):
    return min(hi, max(lo, x))

def contact_force(k, c, d, rel_velocity):
    return max(0.0, k*d + c*rel_velocity) if d > 0.0 else 0.0

def make_scenarios(n, seed, prefix, held_out):
    """Different random seeds, ranges and motion profiles for development vs test."""
    rng = np.random.default_rng(seed)
    arr = []
    for i in range(n):
        k0 = float(rng.uniform(70, 230) if not held_out else rng.uniform(45, 320))
        k1 = float(clip(k0*rng.uniform(0.65,1.6), 65,245) if not held_out else clip(k0*rng.uniform(0.45,2.15), 38,360))
        arr.append(Scenario(
            f"{prefix}{i:03}", int(rng.integers(seed*10000, seed*10000+100000)),
            k0, k1,
            float(rng.uniform(0.8,2.0) if not held_out else rng.uniform(0.55,3.0)),
            float(rng.uniform(0.022,0.05) if not held_out else rng.uniform(0.018,0.075)),
            float(rng.uniform(0.001,0.0035) if not held_out else rng.uniform(0.0007,0.0045)),
            float(rng.uniform(0.4,0.9) if not held_out else rng.uniform(0.35,1.25)),
            float(rng.uniform(0.007,0.025) if not held_out else rng.uniform(0.006,0.052)),
            float(rng.uniform(0.00002,0.00012) if not held_out else rng.uniform(0.00002,0.0002)),
            float(rng.uniform(0.03,0.12) if not held_out else rng.uniform(0.035,0.22)),
            int(rng.integers(1,3) if not held_out else rng.integers(0,5))))
    return arr

def disturbances(s: Scenario):
    """Plant truth plus prerecorded sensor corruption; each controller uses identical arrays."""
    rng = np.random.default_rng(s.seed)
    phase = float(rng.uniform(0, 2*math.pi))
    phase2 = float(rng.uniform(0, 2*math.pi))
    w = 2*math.pi*s.frequency_Hz
    # Fundamental and second component make the target predictably changing but non-sinusoidal.
    y = s.amplitude_m*(np.sin(w*T+phase)+0.22*np.sin(2.3*w*T+phase2))
    yv = s.amplitude_m*w*(np.cos(w*T+phase)+0.22*2.3*np.cos(2.3*w*T+phase2))
    # Smooth tissue stiffness transition at 5.6s rather than an instantaneous impulse.
    k = s.k_initial_Npm + (s.k_final_Npm-s.k_initial_Npm)*0.5*(1.0+np.tanh((T-5.6)*5))
    fe = rng.normal(0,s.force_noise_N,len(T))
    xe = rng.normal(0,s.position_noise_m,len(T))
    ye = rng.normal(0,s.position_noise_m,len(T))
    valid = np.ones(len(T),dtype=bool)
    for start in rng.uniform(2.2,10.8,s.dropout_count):
        valid[(T>=start) & (T<start+s.dropout_duration_s)] = False
    return y, yv, k, fe, xe, ye, valid

def simulate(s: Scenario, g: Gains, adaptive: bool, trace=False):
    """Simulate matched actuator and contact plant; controller never receives true k or yv."""
    y, yv, k, fe, xe, ye, valid = disturbances(s)
    n=len(T)
    force=np.zeros(n); vel=np.zeros(n); cmd=np.zeros(n); xhist=np.zeros(n)
    khist=np.zeros(n); confhist=np.zeros(n); guarded=np.zeros(n,dtype=bool)
    # Both controllers have identical initial state, feedforward sensor/observer, PI structure,
    # antiwindup, actuator limit, filtered force measurement and dropout/over-force guard.
    x=float(y[0]-0.0015); v=0.0
    yhat=float(y[0]+ye[0]); vyhat=0.0
    xhat=float(x+xe[0]); vxhat=0.0
    fhat=0.0; raw=0.0; integral=0.0
    khat=K_NOM; conf=0.0; age=0.0
    kp,ki=g.kp_mps_per_N,g.ki_mps_per_Ns
    # Discrete alpha-beta position tracking: target and catheter observations only.
    alpha=0.26; beta=0.035
    exp_v=math.exp(-DT/s.motor_tau_s)
    alpha_f=1.0-math.exp(-DT/0.025)
    for i in range(n):
        # The following is plant evaluation; simulated truth never enters controller logic.
        f=contact_force(float(k[i]), s.damping_Nspm, x-float(y[i]), v-float(yv[i]))
        xp=x+float(xe[i]); yp=float(y[i]+ye[i])
        yp_pred=yhat+DT*vyhat; yr=yp-yp_pred
        yhat=yp_pred+alpha*yr; vyhat=vyhat+(beta/DT)*yr
        xp_pred=xhat+DT*vxhat; xr=xp-xp_pred
        xhat=xp_pred+alpha*xr; vxhat=vxhat+(beta/DT)*xr
        if valid[i]:
            age=0.0
            raw=max(0.0,f+float(fe[i]))
            fhat+=(raw-fhat)*alpha_f
        else:
            age+=DT
        # Online effective stiffness estimate based ONLY on observed force and displacement.
        # Ratio update is conditioned on clearly compressed estimates and a bounded innovation.
        # It is not a full parameter identification; damping remains a nominal prior.
        d_hat=xhat-yhat; dv_hat=vxhat-vyhat
        identifiable=bool(valid[i] and d_hat>0.0013 and fhat>0.12 and abs(dv_hat)<0.035)
        if identifiable:
            candidate=clip((fhat-C_NOM*dv_hat)/d_hat,35.0,380.0)
            innovation=clip(candidate-khat,-100.,100.)
            khat=clip(khat+min(DT/0.19,1.0)*innovation,35.,380.)
        conf=clip(conf+(DT/0.30)*((1.0 if identifiable else 0.0)-conf),0.,1.)
        # The confidence is a deterministic heuristic, not a calibrated probability.
        mult=1.0+conf*(clip(K_NOM/khat,0.42,2.9)-1.0) if adaptive else 1.0
        e=F_REF-fhat
        hold=False
        if (valid[i] and max(raw,fhat)>F_LIMIT) or age>DROPOUT_GUARD_AGE:
            u=clip(vyhat-0.015,-V_LIMIT,V_LIMIT)
            integral=0.0
            hold=True
        elif not valid[i]:
            # same conservative policy for both methods: motion feedforward only while briefly blind
            u=clip(vyhat,-V_LIMIT,V_LIMIT)
            hold=True
        else:
            u0=vyhat+mult*(kp*e+ki*integral)
            u=clip(u0,-V_LIMIT,V_LIMIT)
            # Conditional integration; reset when saturated in the error direction.
            if abs(u-u0)<1e-12 or (u0>V_LIMIT and e<0) or (u0<-V_LIMIT and e>0):
                integral=clip(integral+e*DT,-0.45,0.45)
        force[i]=f; vel[i]=v; cmd[i]=u; xhist[i]=x
        khist[i]=khat; confhist[i]=conf; guarded[i]=hold
        # First-order actuator dynamics; exact ZOH velocity step; trapezoidal position step.
        v_new=exp_v*v+(1-exp_v)*u
        x+=0.5*(v+v_new)*DT
        v=v_new
    f=force[KEEP]; w=vel[KEEP]; cm=cmd[KEEP]
    metrics={
        "force_rmse_N": float(np.sqrt(np.mean((f-F_REF)**2))),
        "force_mae_N":float(np.mean(np.abs(f-F_REF))),
        "peak_force_N":float(np.max(f)),
        "max_overshoot_N":float(np.max(np.maximum(f-F_REF,0))),
        "within_20pct":float(np.mean(np.abs(f-F_REF)<=0.2*F_REF)),
        "contact_loss_fraction":float(np.mean(f<=0.01)),
        "above_bench_guard_fraction":float(np.mean(f>F_LIMIT)),
        "velocity_rms_mps":float(np.sqrt(np.mean(w*w))),
        "command_rms_mps":float(np.sqrt(np.mean(cm*cm))),
        "control_effort_m2ps":float(np.sum(cm*cm)*DT),
        "guard_fraction":float(np.mean(guarded[KEEP])),
        "k_est_MAE_Npm":float(np.mean(np.abs(khist[KEEP]-k[KEEP]))),
        "mean_confidence":float(np.mean(confhist[KEEP])),
    }
    assert np.all(np.isfinite(force)) and np.min(force)>=0
    assert np.max(np.abs(cmd))<=V_LIMIT+1e-12 and np.max(np.abs(vel))<=V_LIMIT+1e-12
    assert np.all((confhist>=0)&(confhist<=1))
    if trace:
        return metrics, dict(time_s=T,force_N=force,command_mps=cmd,tip_position_m=xhist,
            target_position_m=y,actual_k_Npm=k,estimated_k_Npm=khist,confidence=confhist,
            force_sensor_valid=valid.astype(int),guard_active=guarded.astype(int))
    return metrics

def save_csv(path, rows):
    if not rows: raise ValueError(f"No rows for {path}")
    with path.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0].keys()))
        writer.writeheader(); writer.writerows(rows)

def tune(dev):
    """Independent same-size grid search using only development scenarios.
    Loss = mean paired-case force RMSE + guard & contact-loss penalties + command effort weight.
    """
    grid=[Gains(kp,ki) for kp in (0.025,0.05,0.075,0.10) for ki in (0.0,0.05,0.10)]
    rows=[]; chosen={}
    for name,adap in (("Fixed gain",False),("Scheduled gain",True)):
        for g in grid:
            vals=[simulate(s,g,adap) for s in dev]
            avg={k:float(np.mean([m[k] for m in vals])) for k in vals[0]}
            score=avg["force_rmse_N"]+0.25*avg["contact_loss_fraction"]+0.25*avg["above_bench_guard_fraction"]+0.12*avg["command_rms_mps"]
            rows.append({"controller":name,**asdict(g),"development_score":score,**avg})
        best=min([r for r in rows if r["controller"]==name],key=lambda r:r["development_score"])
        chosen[name]=Gains(best["kp_mps_per_N"],best["ki_mps_per_Ns"])
    return chosen,rows

def evaluate(cases,gains):
    out=[]
    for s in cases:
        for name,adap in (("Fixed gain",False),("Scheduled gain",True)):
            out.append({"controller":name,**asdict(s),**asdict(gains[name]),**simulate(s,gains[name],adap)})
    return out

def paired_summary(rows):
    a=[r for r in rows if r["controller"]=="Fixed gain"]
    b=[r for r in rows if r["controller"]=="Scheduled gain"]
    assert len(a)==len(b) and [r["case_id"] for r in a]==[r["case_id"] for r in b]
    info={}
    for prop in ("force_rmse_N","force_mae_N","peak_force_N","max_overshoot_N","within_20pct","contact_loss_fraction","above_bench_guard_fraction","command_rms_mps","control_effort_m2ps","guard_fraction"):
        av=np.array([r[prop] for r in a]);bv=np.array([r[prop] for r in b])
        info[prop]={"fixed_mean":float(av.mean()),"scheduled_mean":float(bv.mean()),
                    "fixed_median":float(np.median(av)),"scheduled_median":float(np.median(bv))}
    ra=np.array([r[PRIMARY] for r in a]); rb=np.array([r[PRIMARY] for r in b]); diff=ra-rb
    rng=np.random.default_rng(7047)
    boot=np.mean(diff[rng.integers(0,len(diff),(5000,len(diff)))],axis=1)
    info["paired_primary"]={"cases":len(ra),"mean_difference_fixed_minus_scheduled_N":float(diff.mean()),
         "bootstrap_95pct_ci_N":[float(x) for x in np.quantile(boot,[.025,.975])],
         "relative_reduction_in_mean_rmse_pct":float(100*(ra.mean()-rb.mean())/ra.mean()),
         "scheduled_wins":int(np.sum(diff>1e-9)),"fixed_wins":int(np.sum(diff< -1e-9)),
         "ties":int(np.sum(np.abs(diff)<=1e-9))}
    return info

def sensitivity(gains):
    common=make_scenarios(8,SEED_SENS,"S",True)
    rows=[]
    # One-factor-at-a-time sweeps with matched other disturbances, not a clinical validation.
    for factor,values in (("constant_stiffness_Npm",[45,75,120,180,250,340]),
                           ("force_noise_N",[.005,.015,.03,.055,.08]),
                           ("dropout_duration_s",[0,.05,.12,.20,.35])):
        for val in values:
            cases=[]
            for s in common:
                kwargs={}
                if factor=="constant_stiffness_Npm":
                    kwargs.update(k_initial_Npm=val,k_final_Npm=val)
                elif factor=="force_noise_N":
                    kwargs.update(force_noise_N=val)
                else:
                    kwargs.update(dropout_duration_s=val,dropout_count=3)
                cases.append(replace(s,**kwargs))
            for r in evaluate(cases,gains):
                rows.append({"factor":factor,"factor_value":val,**r})
    return rows

def plot_results(path,testrows,sens,example,traces,summary):
    names=("Fixed gain","Scheduled gain")
    colors={"Fixed gain":"#3b6e9d","Scheduled gain":"#d66b43"}
    fig,axs=plt.subplots(2,3,figsize=(16,9))
    fig.suptitle("Contact force regulation against a moving compliant target (simulation)",fontsize=16,fontweight="bold")
    ax=axs[0,0]
    for name in names: ax.plot(T,traces[name]["force_N"],color=colors[name],label=name,lw=1.65)
    ax.axhline(F_REF,color="#202020",linestyle="--",lw=1,label="Bench reference")
    ax.axhline(F_LIMIT,color="#b92c38",linestyle=":",lw=1,label="Bench guard")
    ax.axvline(5.6,color="#888",linestyle="--",lw=1)
    ax.axvspan(0,WARMUP,color="#dfdfdf",alpha=.5)
    valid=traces[names[0]]["force_sensor_valid"]
    ax.fill_between(T,0,1,where=valid==0,transform=ax.get_xaxis_transform(),color="#8f7eac",alpha=.22)
    ax.set(title=f"Example held-out case {example.case_id} (first test case)",xlabel="Time (s)",ylabel="True simulated force (N)")
    ax.legend(fontsize=8,ncol=2,loc="upper right")
    ax=axs[0,1]
    tr=traces[names[1]]
    ax.plot(T,tr["actual_k_Npm"],color="#202020",linestyle="--",lw=1.5,label="Plant stiffness (truth)")
    ax.plot(T,tr["estimated_k_Npm"],color=colors[names[1]],lw=1.5,label="Online estimate")
    ax.axvline(5.6,color="#888",linestyle="--",lw=1)
    ax.axvspan(0,WARMUP,color="#dfdfdf",alpha=.5)
    ax.set(title="Estimator diagnostic (example)",xlabel="Time (s)",ylabel="Stiffness (N/m)")
    ax.legend(fontsize=8)
    ax=axs[0,2]
    first=[r[PRIMARY] for r in testrows if r["controller"]==names[0]]
    second=[r[PRIMARY] for r in testrows if r["controller"]==names[1]]
    pad=max(max(first),max(second))*1.07
    ax.scatter(first,second,s=27,alpha=.72,color="#4d8068",edgecolors="none")
    ax.plot([0,pad],[0,pad],color="#888",linestyle="--")
    ax.set(xlabel="Fixed gain RMSE (N)",ylabel="Scheduled gain RMSE (N)",xlim=(0,pad),ylim=(0,pad),title="Paired held-out force tracking")
    p=summary["paired_primary"]
    ax.text(.04,.96,f'{p["scheduled_wins"]}/{p["cases"]} scheduled wins\nRMSE change: {-p["relative_reduction_in_mean_rmse_pct"]:+.1f}%',transform=ax.transAxes,va="top",fontsize=9)
    for ax,factor,xlab in ((axs[1,0],"constant_stiffness_Npm","Constant stiffness (N/m)"),
                           (axs[1,1],"force_noise_N","Force sensor noise SD (N)"),
                           (axs[1,2],"dropout_duration_s","Sensor dropout duration (s)")):
        values=sorted({r["factor_value"] for r in sens if r["factor"]==factor})
        for name in names:
            ys=[];lo=[];hi=[]
            for v in values:
                vals=np.array([r[PRIMARY] for r in sens if r["factor"]==factor and r["factor_value"]==v and r["controller"]==name])
                ys.append(vals.mean());lo.append(np.quantile(vals,.25));hi.append(np.quantile(vals,.75))
            ax.plot(values,ys,marker="o",markersize=4,label=name,color=colors[name])
            ax.fill_between(values,lo,hi,alpha=.11,color=colors[name])
        ax.set(xlabel=xlab,ylabel="Force RMSE (N)",title="Sensitivity (mean with interquartile band)")
        ax.legend(fontsize=8)
    for ax in axs.ravel():
        ax.grid(alpha=.2)
        ax.spines[["right","top"]].set_visible(False)
    fig.tight_layout(rect=[0,0,1,.94])
    fig.savefig(path,dpi=170,bbox_inches="tight")
    plt.close(fig)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args()
    out=args.output;out.mkdir(parents=True,exist_ok=True)
    dev=make_scenarios(12,SEED_DEV,"D",False)
    # No held-out test generation until development tuning has concluded.
    gains,devrows=tune(dev)
    tests=make_scenarios(60,SEED_TEST,"T",True)
    assert set(s.seed for s in dev).isdisjoint(s.seed for s in tests)
    assert len({s.seed for s in dev})==len(dev) and len({s.seed for s in tests})==len(tests)
    testrows=evaluate(tests,gains)
    sensrows=sensitivity(gains)
    assert len(testrows)==2*len(tests)==120
    assert len(devrows)==24
    assert len(sensrows)==2*8*(6+5+5)
    summary=paired_summary(testrows)
    # Independent first case (not selected by favourable result).
    example=tests[0]
    traces={}
    for name,adap in (("Fixed gain",False),("Scheduled gain",True)):
        m,tr=simulate(example,gains[name],adap,trace=True); traces[name]=tr
        expected=next(r[PRIMARY] for r in testrows if r["case_id"]==example.case_id and r["controller"]==name)
        assert abs(m[PRIMARY]-expected)<1e-12
        assert abs(np.sqrt(np.mean((tr["force_N"][KEEP]-F_REF)**2))-expected)<1e-12
        save_csv(out/f"trace_{'fixed' if not adap else 'scheduled'}.csv",
            [{k:float(a[i]) for k,a in tr.items()} for i in range(len(T))])
    assert contact_force(140,1,0,1)==0
    assert contact_force(100,1,.005,0)==.5
    assert contact_force(200,1,.005,0)==1
    assert contact_force(100,1,.005,-1)==0
    # Check identical corruption streams for paired simulations and deterministic replay.
    assert all(np.array_equal(a,b) for a,b in zip(disturbances(example),disturbances(example)))
    assert np.array_equal(traces["Fixed gain"]["force_sensor_valid"],traces["Scheduled gain"]["force_sensor_valid"])
    assert np.array_equal(traces["Fixed gain"]["target_position_m"],traces["Scheduled gain"]["target_position_m"])
    assert np.array_equal(traces["Fixed gain"]["actual_k_Npm"],traces["Scheduled gain"]["actual_k_Npm"])
    allmetric=list(simulate(example,gains["Fixed gain"],False))
    assert all(np.isfinite(r[k]) for r in testrows+sensrows for k in allmetric)
    save_csv(out/"development_scenarios.csv",[asdict(s) for s in dev])
    save_csv(out/"development_grid.csv",devrows)
    save_csv(out/"heldout_trials.csv",testrows)
    save_csv(out/"sensitivity_trials.csv",sensrows)
    save_csv(out/"example_scenario.csv",[asdict(example)])
    sensitivity_summary=[]
    for fac in sorted({r["factor"] for r in sensrows}):
        for val in sorted({r["factor_value"] for r in sensrows if r["factor"]==fac}):
            rows=[r for r in sensrows if r["factor"]==fac and r["factor_value"]==val]
            m=paired_summary(rows)
            sensitivity_summary.append({"factor":fac,"factor_value":val,
                  "fixed_mean_RMSE_N":m[PRIMARY]["fixed_mean"],
                  "scheduled_mean_RMSE_N":m[PRIMARY]["scheduled_mean"],
                  "relative_reduction_pct":m["paired_primary"]["relative_reduction_in_mean_rmse_pct"],
                  "scheduled_wins":m["paired_primary"]["scheduled_wins"],"n_pairs":8})
    save_csv(out/"sensitivity_summary.csv",sensitivity_summary)
    results={
        "study":"Simulation-only robotic catheter contact force benchmark",
        "model":{
            "time_step_s":DT,"duration_s":DURATION,"evaluation_start_s":WARMUP,
            "force_reference_N":F_REF,"illustrative_guard_N":F_LIMIT,"velocity_limit_mps":V_LIMIT,
            "nominal_stiffness_Npm":K_NOM,"nominal_damping_Nspm":C_NOM,
            "equations":"d=x-y; F=max(0,k*d+c*(v-y_dot)) when d>0, else 0; motor velocity first-order lag; x_dot=v"
        },
        "software":{"python":platform.python_version(),"numpy":np.__version__,"matplotlib":matplotlib.__version__},
        "development":{"seed":SEED_DEV,"cases":len(dev),"candidate_gains_per_controller":12,
                       "selected_gains":{name:asdict(g) for name,g in gains.items()},
                       "score":"mean force RMSE + 0.25*contact_loss_fraction + 0.25*above_bench_guard_fraction + 0.12*command_rms_mps"},
        "test":{"seed":SEED_TEST,"cases":len(tests),"summary":summary,"example_case":asdict(example)},
        "sensitivity":{"seed":SEED_SENS,"summary":sensitivity_summary},
        "qa":{"assertions":"PASS","checks":["contact law","actuator limits","finite/nonnegative output","confidence bounds","disjoint development/test seeds","paired identical disturbance streams","exact primary metric replay","correct row counts","deterministic traces"]},
        "limitations":["Scalar linear viscoelastic contact with synthetic stiffness transition; no catheter geometry, nonlinear material calibration, anatomy, fluid forces, RF energy, or hardware.",
                       "Hypothetical position and force sensors; noise/dropout and engineering setpoints are synthetic, not patient-specific or clinical criteria.",
                       "Gain scheduling uses approximate stiffness estimation and heuristic confidence, not certified safety or true physical parameter identification.",
                       "Held-out simulations and bootstrap within this synthetic distribution do not establish clinical or experimental generalisation."]
    }
    (out/"results.json").write_text(json.dumps(results,indent=2)+"\n")
    plot_results(out/"contact_control.png",testrows,sensrows,example,traces,summary)
    print(json.dumps({"gains":results["development"]["selected_gains"],"primary":summary["paired_primary"],"rmse":summary[PRIMARY],"contact_loss":summary["contact_loss_fraction"],"guard_exceedance":summary["above_bench_guard_fraction"],"qa":results["qa"]},indent=2))

if __name__=="__main__":
    main()
