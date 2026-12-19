"""Reproducible synthetic demonstration: online asynchronous vector-field fusion.
No physical robot, proprietary data, or QUT equipment was used.
"""
import os
# Small dense updates; avoid BLAS oversubscription and nondeterministic timing.
for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "1"
import argparse, csv, hashlib, json, time
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

T=100.0; WARMUP=20.0; FAULT=(36.0,62.0)
DEV_SEEDS=(11,29,53)
TEST_SEEDS=(101,107,113,127,131,137)
GRID=np.array([(x,y) for y in np.linspace(0,1,16) for x in np.linspace(0,1,16)])
CENTRES=np.array([(x,y) for y in np.linspace(0,1,5) for x in np.linspace(0,1,5)])
N=len(CENTRES); D=2*N
NOISE={"A":0.070, "B":0.105}
I=np.eye(D)
SCENARIOS={"nominal":0.0,"mixed":1.0,"severe":2.0}

def phi(xy):
    xy=np.atleast_2d(xy)
    w=np.exp(-0.5*np.sum((xy[:,None,:]-CENTRES[None,:,:])**2,axis=-1)/0.24**2)
    return w/w.sum(axis=1,keepdims=True)

PG=phi(GRID)
G=np.zeros((2*len(GRID),D));G[0::2,:N]=PG;G[1::2,N:]=PG

def vector_field(xy,t,param):
    """Independent analytic moving swirls and travelling waves, not the estimator's RBF basis."""
    xy=np.atleast_2d(xy); x,y=xy.T
    c1x=0.46+0.18*np.sin(0.043*t+param[0]); c1y=0.53+0.15*np.cos(0.037*t+param[1])
    dx=x-c1x;dy=y-c1y; envelope=np.exp(-(dx*dx+dy*dy)/0.13)
    speed=1.05+0.21*np.sin(0.044*t+param[2])
    u=-speed*dy*envelope+0.24*np.sin(0.052*t+param[3])+0.13*np.sin(2*np.pi*y+0.036*t+param[4])
    v= speed*dx*envelope+0.22*np.cos(0.046*t+param[4])+0.11*np.cos(2*np.pi*x-0.039*t+param[5])
    return np.column_stack([u,v])

def generate(seed,severity,age_multiplier=1.0):
    # Separate RNG streams for truth, sensor paths, acquisition, noise. Same seed gives
    # matched latent environments across scenarios. Missing deliveries differ by scenario.
    rng=np.random.default_rng(seed); param=rng.uniform(-np.pi,np.pi,size=6)
    p=rng.uniform(-np.pi,np.pi,size=4)
    events=[]
    for s,step in (("A",0.32),("B",0.49)):
        rr=np.random.default_rng(seed*10+(1 if s=="A" else 2))
        for i,t0 in enumerate(np.arange(0.15,T,step)):
            t=float(np.clip(t0+rr.uniform(-0.055,0.055),0,T))
            xy=np.array([0.5+0.43*np.sin((0.137 if s=="A" else 0.181)*t+p[0 if s=="A" else 2]),
                         0.5+0.42*np.cos((0.197 if s=="A" else 0.119)*t+p[1 if s=="A" else 3])])
            ang=0.23*t+p[2]
            M=np.eye(2) if s=="A" else np.array([[np.cos(ang),np.sin(ang)]])
            ztruth=M@vector_field(xy,t,param)[0]
            # Draw all random values even if dropped; common random numbers across scenarios.
            noise=rr.normal(0,NOISE[s],len(ztruth));drop=rr.random();lat=rr.random();burst=rr.random()
            fault=float(FAULT[0]<=t<=FAULT[1])*severity
            drop_prob=0.035+(0.12*fault if s=="A" else 0.23*fault)
            delay=age_multiplier*((0.025 if s=="A" else 0.07)+(0.13 if s=="A" else 0.30)*lat
                                  +fault*(0.45 if s=="A" else 0.95)*lat)
            if drop<min(drop_prob,0.8): continue
            z=ztruth+noise*(1+(1.85 if s=="A" else 0.75)*fault)
            if s=="A" and fault:
                z=z+fault*np.array([0.34,-0.23])+(fault*np.array([0.5,-0.45]) if burst<0.11 else 0)
            elif s=="B" and fault and burst<0.09:
                z=z+fault*0.45
            arrival=t+delay
            if arrival>T: continue
            f=phi(xy)[0]
            H=np.hstack([M[:,0,None]*f[None,:],M[:,1,None]*f[None,:]])
            events.append(dict(s=s,t=t,arrival=arrival,xy=xy,z=z,H=H,fault=bool(fault),i=i))
    events.sort(key=lambda a:(a["arrival"],a["s"],a["i"]))
    assert all(e["arrival"]>=e["t"] for e in events)
    h=hashlib.sha256()
    for e in events:
        h.update(np.asarray([e["t"],e["arrival"],*e["xy"],*e["z"]],dtype=np.float64).tobytes());h.update(e["s"].encode())
    return events,param,h.hexdigest()

def run_filter(events,param,q,method="baseline",tau=1.0,c=2.0,variance_floor=0.0,collect=False):
    t0=time.perf_counter()
    a=np.zeros(D);P=0.8**2*I.copy();tlast=0.;j=0; nis=[];scales=[]
    rms=[];covers=[];nll=[];errall=[];varall=[];records=[]; mins=[]; snapshots={}
    for tt in np.arange(0,T+1,1.0):
        while j<len(events) and events[j]["arrival"]<=tt+1e-12:
            e=events[j]; now=e["arrival"]; assert now>=tlast-1e-12 and e["t"]<=now+1e-12 and now<=tt+1e-12
            P=P+max(now-tlast,0)*q*I;tlast=now
            H=e["H"];z=e["z"];R=np.eye(len(z))*NOISE[e["s"]]**2
            age=now-e["t"]
            if method in ("robust","age_only"):
                R=R*(1+(age/tau)**2)  # heuristic stale-data uncertainty, not exact OOSM filtering
            E=z-H@a;PH=P@H.T;S=H@PH+R
            ni=float(E@np.linalg.solve(S,E)/len(z))
            factor=1.
            if method in ("robust","innovation_only"):
                factor=float(np.clip(ni/c,1.0,30.0))
                R=R*factor;S=H@PH+R
            K=np.linalg.solve(S,PH.T).T
            a=a+K@E
            P=P-K@PH.T
            P=(P+P.T)*0.5
            nis.append(ni);scales.append(factor)
            j+=1
        P=P+max(tt-tlast,0)*q*I;tlast=tt
        truth=vector_field(GRID,tt,param)
        est=(G@a).reshape(-1,2)
        variances=(np.einsum("ij,jk,ik->i",G,P,G,optimize=True)).reshape(-1,2)
        variances=np.maximum(variances,1e-10)+variance_floor**2
        err=est-truth
        rr=float(np.sqrt(np.mean(np.sum(err**2,axis=1))))
        cov=float(np.mean(np.abs(err)<=1.95996398454*np.sqrt(variances)))
        nl=float(np.mean(0.5*(np.log(2*np.pi*variances)+err**2/variances)))
        records.append([float(tt),rr,cov,nl,j,float(np.mean(scales)) if scales else 1.0])
        if tt>=WARMUP:
            rms.append(rr);covers.append(cov);nll.append(nl)
            errall.append(err);varall.append(variances-variance_floor**2)
        if tt%10==0:
            mineig=float(np.linalg.eigvalsh(P).min());mins.append(mineig)
            assert mineig>=-1e-9 and np.isfinite(a).all() and np.isfinite(P).all()
        if collect and tt in (50,85):
            snapshots[int(tt)]=(truth.copy(),est.copy(),np.sqrt(variances.copy()))
    assert j==len(events)
    assert np.isfinite(rms).all() and min(mins)>=-1e-9 and np.isfinite(nll).all()
    rec=np.array(records)
    def rmse_period(l,h):
        rows=rec[(rec[:,0]>=l)&(rec[:,0]<=h),1]
        return float(np.sqrt(np.mean(rows**2)))
    # Report vector RMSE over all point×time, not arithmetic mean of the timewise roots.
    metrics=dict(rmse=float(np.sqrt(np.mean(np.square(rms)))),coverage95=float(np.mean(covers)),
                 marginal_nll=float(np.mean(nll)),fault_rmse=rmse_period(*FAULT),
                 post_fault_rmse=rmse_period(FAULT[1]+1,FAULT[1]+10),events=j,
                 mean_nis_per_dim=float(np.mean(nis)),mean_robust_multiplier=float(np.mean(scales)),
                 min_cov_eigenvalue=float(min(mins)),wall_seconds=time.perf_counter()-t0)
    return metrics,np.array(errall),np.array(varall),rec,snapshots

def write_csv(path,rows,header=None):
    if not rows and header is None: raise ValueError("empty csv")
    with open(path,"w",newline="") as f:
        if isinstance(rows[0],dict):
            fields=header or list(rows[0]);w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
        else:
            w=csv.writer(f);w.writerow(header);w.writerows(rows)

def fit_floor(trials):
    # Calibration (not training on held-out): choose added isotropic marginal scale
    # by closest nominal 95% componentwise coverage across dev scenarios.
    options=(0.,0.015,0.03,0.045,0.06,0.08,0.10,0.14,0.18,0.24,0.32)
    rows=[]
    for f in options:
        cover=np.mean([np.mean(np.abs(e)<=1.95996398454*np.sqrt(v+f*f)) for e,v in trials])
        rows.append((f,float(cover)))
    choice=min(rows,key=lambda x:abs(x[1]-0.95))
    return choice[0],rows

def aggregate(rows):
    keys=["rmse","coverage95","marginal_nll","fault_rmse","post_fault_rmse","wall_seconds"]
    out={}
    for sc in SCENARIOS:
        out[sc]={}
        for method in ("baseline","robust"):
            group=[r for r in rows if r["scenario"]==sc and r["method"]==method]
            d={k:float(np.mean([r[k] for r in group])) for k in keys}
            d["rmse_sd_across_seeds"]=float(np.std([r["rmse"] for r in group],ddof=1))
            out[sc][method]=d
        b=out[sc]["baseline"]["rmse"];a=out[sc]["robust"]["rmse"]
        out[sc]["rmse_improvement_pct"]=100*(b-a)/b
        paired=[next(r["rmse"] for r in rows if r["scenario"]==sc and r["method"]=="baseline" and r["seed"]==s)-
                next(r["rmse"] for r in rows if r["scenario"]==sc and r["method"]=="robust" and r["seed"]==s) for s in TEST_SEEDS]
        out[sc]["robust_wins"]=int(sum(x>0 for x in paired));out[sc]["seeds"]=len(paired)
        out[sc]["paired_rmse_difference_mean"]=float(np.mean(paired))
    return out

def main():
    pa=argparse.ArgumentParser();pa.add_argument("--output",default="results");args=pa.parse_args()
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    # Development set only: shared process noise selected on baseline, averaging two
    # conditions; then adaptive parameters fit on same development cases. Test untouched.
    assert not set(DEV_SEEDS)&set(TEST_SEEDS)
    devdata={(s,sc):generate(s,SCENARIOS[sc]) for s in DEV_SEEDS for sc in ("nominal","mixed")}
    dev=[]
    for q in (0.0002,0.0008,0.002,0.006,0.015):
        vals=[]
        for (s,sc),(events,p,_) in devdata.items():
            m,*_=run_filter(events,p,q);vals.append(m["rmse"])
        dev.append(dict(stage="shared_q",q=q,tau="",c="",mean_rmse=float(np.mean(vals))))
    q=min(dev,key=lambda a:a["mean_rmse"])["q"]
    for tau in (0.35,0.8,1.6,3.2):
        for c in (1.1,2.0,4.0,8.0):
            vals=[]
            for (s,sc),(e,p,_) in devdata.items():
                m,*_=run_filter(e,p,q,"robust",tau,c);vals.append(m["rmse"])
            dev.append(dict(stage="robust",q=q,tau=tau,c=c,mean_rmse=float(np.mean(vals))))
    choice=min([x for x in dev if x["stage"]=="robust"],key=lambda a:a["mean_rmse"])
    tau=choice["tau"];c=choice["c"]
    floor={};floor_search=[]
    for method in ("baseline","robust"):
        trials=[]
        for (events,p,_) in devdata.values():
            _,e,v,*_=run_filter(events,p,q,method,tau,c);trials.append((e,v))
        floor[method],candidate_rows=fit_floor(trials)
        for f,coverage in candidate_rows: floor_search.append(dict(method=method,floor=f,coverage95=coverage))
    write_csv(out/"development.csv",dev);write_csv(out/"development_calibration.csv",floor_search)
    held=[];example={}
    for s in TEST_SEEDS:
        for sc,severity in SCENARIOS.items():
            events,p,digest=generate(s,severity)
            for method in ("baseline","robust"):
                metrics,_,_,rec,snap=run_filter(events,p,q,method,tau,c,floor[method],collect=(s==101 and sc=="mixed"))
                held.append(dict(scenario=sc,seed=s,method=method,event_sha256=digest,**metrics))
                if s==101 and sc=="mixed":
                    example[method]=(rec,snap)
                    if method=="baseline":
                        write_csv(out/"example_events.csv",[[z["s"],z["t"],z["arrival"],*z["xy"],z["z"][0],z["z"][1] if len(z["z"])==2 else "",int(z["fault"])] for z in events],
                                  ["modality","acquisition_s","delivery_s","x","y","measurement0","measurement1","fault_interval"])
    for s in TEST_SEEDS:
        for sc in SCENARIOS:
            pair=[r for r in held if r["seed"]==s and r["scenario"]==sc]
            assert len(pair)==2 and pair[0]["event_sha256"]==pair[1]["event_sha256"] and pair[0]["events"]==pair[1]["events"]
    write_csv(out/"heldout_metrics.csv",held)
    ag=aggregate(held)
    # Sensitivity, held-out subset, frozen settings; no re-selection. Ablations on
    # mixed faults distinguish the effect of the heuristic age and innovation components.
    sens=[]
    for s in (101,107,113):
        for severity,age_multiplier,label in ((0.5,1.0,"half_fault"),(1.0,0.5,"half_age"),(1.0,2.0,"double_age"),(1.0,1.0,"mixed"),(2.0,1.0,"double_fault")):
            e,p,h=generate(s,severity,age_multiplier)
            for meth in ("baseline","robust","age_only","innovation_only") if label=="mixed" else ("baseline","robust"):
                m,*_=run_filter(e,p,q,meth,tau,c,floor.get(meth,0.0))
                sens.append(dict(case=label,seed=s,method=meth,severity=severity,age_multiplier=age_multiplier,event_sha256=h,**m))
    write_csv(out/"sensitivity.csv",sens)
    sensitivity_summary={}
    for label in sorted({r["case"] for r in sens}):
        sensitivity_summary[label]={}
        for meth in sorted({r["method"] for r in sens if r["case"]==label}):
            rows=[r for r in sens if r["case"]==label and r["method"]==meth]
            sensitivity_summary[label][meth]={"mean_rmse":float(np.mean([r["rmse"] for r in rows])),"mean_coverage95":float(np.mean([r["coverage95"] for r in rows]))}
    recb,snapb=example["baseline"];recr,snapr=example["robust"]
    write_csv(out/"example_timeseries.csv",[[*b[:2],a[1],b[2],a[2],int(b[4])] for b,a in zip(recb,recr)],
              ["time_s","baseline_vector_rmse","robust_vector_rmse","baseline_coverage95","robust_coverage95","delivered_events"])
    snapshots=[]
    for t in (50,85):
        g=GRID;tr,eb,stdb=snapb[t];_,er,stdr=snapr[t]
        snapshots.extend([[t,*v,*tt,*bb,*rr,*sb,*sr] for v,tt,bb,rr,sb,sr in zip(g,tr,eb,er,stdb,stdr)])
    write_csv(out/"example_field.csv",snapshots,["time_s","x","y","truth_u","truth_v","baseline_u","baseline_v","robust_u","robust_v","baseline_sd_u","baseline_sd_v","robust_sd_u","robust_sd_v"])
    fig,ax=plt.subplots(2,3,figsize=(14.2,8.2),layout="constrained")
    colors={"baseline":"#b95735","robust":"#007d82"}
    names=list(SCENARIOS);idx=np.arange(3)
    for i,meth in enumerate(("baseline","robust")):
        vals=[ag[sc][meth]["rmse"] for sc in names];sd=[ag[sc][meth]["rmse_sd_across_seeds"] for sc in names]
        ax[0,0].bar(idx+(-.18 if i==0 else .18),vals,.34,yerr=sd,color=colors[meth],alpha=.9,label=meth,capsize=3)
        cov=[ag[sc][meth]["coverage95"]*100 for sc in names]
        ax[0,1].bar(idx+(-.18 if i==0 else .18),cov,.34,color=colors[meth],alpha=.9,label=meth)
    ax[0,0].set_xticks(idx,names);ax[0,0].set_ylabel("Vector RMSE (m/s)");ax[0,0].set_title("Held-out mean ± SD (6 seeds)");ax[0,0].legend(frameon=False)
    ax[0,1].set_xticks(idx,names);ax[0,1].set_ylim(0,105);ax[0,1].axhline(95,color="#333333",ls="--",lw=1,label="95% nominal");ax[0,1].set_ylabel("Marginal coverage (%)");ax[0,1].set_title("Uncertainty calibration");ax[0,1].legend(frameon=False)
    for rec,meth in ((recb,"baseline"),(recr,"robust")):ax[0,2].plot(rec[:,0],rec[:,1],color=colors[meth],label=meth,lw=1.8)
    ax[0,2].axvspan(*FAULT,color="#b99a55",alpha=.18,label="fault interval");ax[0,2].axvline(WARMUP,ls=":",color="#666")
    ax[0,2].set(xlabel="Time (s)",ylabel="Vector RMSE (m/s)",title="Example trajectory, held-out seed 101");ax[0,2].legend(frameon=False,ncols=2,fontsize=8)
    truth,eb,_=snapb[50];_,er,_=snapr[50]
    vmax=max(np.hypot(truth[:,0],truth[:,1]).max(),np.hypot(eb[:,0],eb[:,1]).max(),np.hypot(er[:,0],er[:,1]).max())
    sub=np.arange(len(GRID)).reshape(16,16)[::2,::2].ravel()
    for a,vec,label in zip(ax[1],(truth,eb,er),("Ground truth","Baseline estimate","Robust estimate")):
        vmag=np.hypot(vec[:,0],vec[:,1])
        im=a.imshow(vmag.reshape(16,16),origin="lower",extent=[0,1,0,1],vmin=0,vmax=vmax,cmap="viridis",alpha=.85)
        a.quiver(GRID[sub,0],GRID[sub,1],vec[sub,0],vec[sub,1],color="white",scale=5.0,width=.006)
        a.set(xlabel="x (m)",ylabel="y (m)",title=label+" at 50 s",aspect="equal",xlim=(0,1),ylim=(0,1))
    fig.colorbar(im,ax=ax[1,:],label="Field speed (m/s)",shrink=.8)
    fig.suptitle("Online multisensor field fusion — synthetic benchmark",fontsize=16,fontweight="bold")
    fig.savefig(out/"overview.png",dpi=170);plt.close(fig)
    qa={"disjoint_seeds":True,"matched_event_hashes":True,"strict_causal_arrival_order":True,"all_events_consumed":True,
        "finite_and_psd_checkpoints":True,"min_cov_eigenvalue":min(r["min_cov_eigenvalue"] for r in held+sens),
        "test_rows":len(held),"sensitivity_rows":len(sens),"evaluation_points":len(GRID),"warmup_end_s":WARMUP,
        "model_note":"Analytic truth uses no estimator RBF coefficients; all data synthetic."}
    (out/"qa.json").write_text(json.dumps(qa,indent=2)+"\n")
    summary={"dev_seeds":DEV_SEEDS,"heldout_seeds":TEST_SEEDS,"locked_hyperparameters":{"q":q,"tau":tau,"c":c,"variance_floor":floor},
             "heldout":ag,"sensitivity":sensitivity_summary,"qa":qa}
    (out/"metrics.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary["heldout"],indent=2))
    print("QA",qa)
if __name__=="__main__":main()
