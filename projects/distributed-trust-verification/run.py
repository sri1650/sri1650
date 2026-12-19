#!/usr/bin/env python3
"""Reproducible simulated information-fusion and verification experiment.

Synthetic binary target localisation only; no hardware, network, or live data.
All policy choices are fixed before hold-out evaluation. The policy never reads
ground truth. It is supplied reports, a disturbance context flag, and a noisy
independent verifier only on paid queries.
"""
from __future__ import annotations
import argparse, csv, json, platform
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
T = 360
N = 8
E = 48
MODEL_R = .96
Q_MODEL = (.04, .24)
FORGETTING = .985
PRIMARY_COST = .06
INITIAL_ALPHA, INITIAL_BETA = 3.0, 1.0
BASE_P = np.array([.92, .87, .83, .78, .71, .66, .60, .48])
EPS = 1e-9
# context probability, q clear/disturbed, dropout clear/disturbed,
# verifier accuracy, reliability drift, subgroup error probability.
SCENARIOS = {
    "development": (0.25, (.04,.24), (.05,.12), .96, False, 0.0),
    "nominal": (0.25, (.04,.24), (.05,.12), .96, False, 0.0),
    "shared_noise_shift": (0.50, (.10,.36), (.08,.20), .96, False, 0.0),
    "source_drift": (0.32, (.05,.27), (.06,.18), .96, True, 0.0),
    "weak_anchor_dropout": (0.38, (.06,.29), (.24,.40), .87, False, 0.0),
    "subgroup_correlation": (0.35, (.05,.25), (.06,.15), .96, False, .19),
}
POLICY = {
    "Equal / no check": (False,False,"none"),
    "Equal / periodic": (False,False,"periodic"),
    "Independent trust / periodic": (True,False,"periodic"),
    "Independent trust / VOI": (True,False,"voi"),
    "Context trust / periodic": (True,True,"periodic"),
    "Context trust / VOI": (True,True,"voi"),
    "Context trust / always": (True,True,"always"),
}
COLORS = {
    "Equal / no check":"#858585", "Equal / periodic":"#b87727",
    "Independent trust / periodic":"#99924c", "Independent trust / VOI":"#ad5b8b",
    "Context trust / periodic":"#266c99", "Context trust / VOI":"#168782",
    "Context trust / always":"#303c62"
}

def sigmoid(x):
    return 1/(1+np.exp(-np.clip(x,-60,60)))

def logit(p):
    p = np.clip(p, EPS, 1-EPS)
    return np.log(p)-np.log1p(-p)

def generated(name, base_seed, e=E, t=T):
    """Paired synthetic stream for all methods; truth labels used only in scorer."""
    ctxprob, qs, drop, r, drift, sub = SCENARIOS[name]
    rng = np.random.default_rng(base_seed)
    state = rng.integers(0,2,size=(e,t),dtype=np.int8)
    context = rng.random((e,t)) < ctxprob
    common = rng.random((e,t)) < np.where(context,qs[1],qs[0])
    perm = np.argsort(rng.random((e,N)),axis=1)
    base = BASE_P[perm]
    p = np.broadcast_to(base[:,None,:],(e,t,N)).copy()
    if drift:
        # A change in sensor quality at midpoint; not observable by policy.
        p[:,t//2:,:] = np.broadcast_to(np.where(base>.80,.56,np.where(base<.65,.86,base))[:,None,:],(e,t-t//2,N))
    individual = rng.random((e,t,N)) > p
    report = state[:,:,None] ^ common[:,:,None].astype(np.int8) ^ individual.astype(np.int8)
    if sub:
        corr = rng.random((e,t))<sub
        report[:,:,:3] ^= corr[:,:,None].astype(np.int8)
        # marginal intrinsic reliability to compare agent estimate, group correlations are NOT represented in estimator.
        p[:,:,:3] = (1-sub)*p[:,:,:3]+sub*(1-p[:,:,:3])
    observed = rng.random((e,t,N)) >= np.where(context,drop[1],drop[0])[:,:,None]
    anchor = state ^ (rng.random((e,t)) > r).astype(np.int8)
    # Randomised periodic phase per episode, fixed before the episode.
    phases = rng.integers(0,5,size=e)
    return dict(state=state, context=context, reports=report, observed=observed,
                anchor=anchor, phases=phases, p_true=p, common=common, verifier_accuracy=r)

def run_policy(reports, observed, context, anchor, phases, name, cost):
    """No state, intrinsic p, or common error truth accepted by this function."""
    adaptive, shared, check_mode = POLICY[name]
    e,t,n=reports.shape
    assert observed.shape==(e,t,n) and anchor.shape==(e,t)
    alpha=np.full((e,n),INITIAL_ALPHA); beta=np.full((e,n),INITIAL_BETA)
    pre=np.empty((e,t)); post=np.empty_like(pre)
    queried=np.zeros((e,t),bool); estimates=np.empty((e,t,n))
    for k in range(t):
        trust=np.clip(alpha/(alpha+beta),.05,.95) if adaptive else np.full((e,n),.75)
        estimates[:,k]=trust
        # True target S; shared environmental corruption B; common reading C=S xor B.
        # Marginalise B (not directly observed), using a context-specific prior q.
        q=np.where(context[:,k],Q_MODEL[1],Q_MODEL[0]) if shared else np.zeros(e)
        y=reports[:,k,:]; avail=observed[:,k,:]
        ll=(2*y.astype(float)-1)*logit(trust)*avail
        log_odds_c=ll.sum(axis=1)
        p_c=sigmoid(log_odds_c)
        s=q+(1-2*q)*p_c
        pre[:,k]=s
        risk=np.minimum(s,1-s)
        # Expected posterior classification loss after an independent noisy check.
        after=(np.minimum(s*MODEL_R,(1-s)*(1-MODEL_R))+
               np.minimum(s*(1-MODEL_R),(1-s)*MODEL_R))
        gain=np.maximum(0,risk-after)
        if check_mode=="voi": query=gain>cost
        elif check_mode=="periodic": query=(k+phases)%5==0
        elif check_mode=="always": query=np.ones(e,dtype=bool)
        else: query=np.zeros(e,dtype=bool)
        queried[:,k]=query
        # Read the independent verification result only on queried steps.
        reference=np.where(query,anchor[:,k],0)
        ref_log_odds=(2*reference.astype(float)-1)*logit(MODEL_R)
        post[:,k]=np.where(query,sigmoid(logit(s)+ref_log_odds),s)
        if adaptive:
            # Leaky evidence (toward the common initial prior) supports adaptation.
            alpha=INITIAL_ALPHA+FORGETTING*(alpha-INITIAL_ALPHA)
            beta=INITIAL_BETA+FORGETTING*(beta-INITIAL_BETA)
            # Leave agent j's report out of the posterior C used to assess j.
            # Conditioning on reference is noisy; in a disturbed context a
            # reference for S need not agree with C.
            r_eff=(1-q)*MODEL_R+q*(1-MODEL_R)
            ref_c=(2*reference.astype(float)-1)*logit(r_eff)
            p_leave=sigmoid((log_odds_c+ref_c)[:,None]-ll)
            expected_match=np.where(y==1,p_leave,1-p_leave)
            update=query[:,None]&avail
            alpha+=expected_match*update
            beta+=(1-expected_match)*update
    assert np.all(np.isfinite(post)) and np.all((post>=0)&(post<=1))
    assert np.all((estimates>=0)&(estimates<=1))
    assert np.allclose(post[~queried],pre[~queried])
    return dict(pre=pre,post=post,query=queried,trust=estimates)

def calbins(prob, truth):
    # Confidence reliability diagram for the predicted class, ten bins.
    p=np.ravel(prob); z=np.ravel(truth)
    conf=np.maximum(p,1-p)
    acc=((p>=.5)==z)
    out=[]
    edges=np.linspace(.5,1,11)
    for i in range(10):
        mask=(conf>=edges[i]) & (conf<edges[i+1] if i<9 else conf<=edges[i+1])
        if np.any(mask): out.append((float(np.mean(conf[mask])),float(np.mean(acc[mask])),int(mask.sum())))
    return out

def ece(prob,truth):
    bins=calbins(prob,truth)
    return sum(abs(c-a)*n for c,a,n in bins)/sum(n for _,_,n in bins)

def evaluate(result, data, cost):
    truth=data["state"]
    pre=result["pre"]; post=result["post"]; query=result["query"]
    errors=(post>=.5)!=truth
    preregret=(pre>=.5)!=truth
    brier=(post-truth)**2
    brier0=(pre-truth)**2
    loss=errors.astype(float)+cost*query
    er=errors.mean(axis=1); lr=loss.mean(axis=1)
    # All primary inferential units are episodes, not correlated timesteps.
    ret=dict(
      error=float(errors.mean()), pre_error=float(preregret.mean()), verification_rate=float(query.mean()),
      loss=float(loss.mean()), error_se=float(er.std(ddof=1)/np.sqrt(len(er))),
      loss_se=float(lr.std(ddof=1)/np.sqrt(len(lr))),
      brier=float(brier.mean()), pre_brier=float(brier0.mean()),
      ece=float(ece(post,truth)), pre_ece=float(ece(pre,truth)),
      trust_rmse=float(np.sqrt(np.mean((result["trust"]-data["p_true"])**2))),
      samples=int(truth.size), episodes=int(len(truth))
    )
    return ret, er, lr

def write_csv(path,rows):
    fields=list(rows[0])
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)

def qa_tests():
    # Analytic symmetry/no reports and a known Bayesian posterior.
    report=np.array([[[1,1,1,1,1,1,1,1]]],dtype=np.int8)
    absent=np.zeros_like(report,bool); obs=np.ones_like(report,bool)
    ctx=np.array([[True]]); anchor=np.array([[1]],dtype=np.int8); phase=np.array([1])
    zero=run_policy(report,absent,ctx,anchor,phase,"Equal / no check",PRIMARY_COST)
    assert np.isclose(zero["pre"][0,0],.5)
    arr=run_policy(report,obs,ctx,anchor,phase,"Equal / no check",PRIMARY_COST)
    assert np.isclose(arr["pre"][0,0],.75**8/(.75**8+.25**8))
    v=run_policy(report,absent,ctx,anchor,phase,"Context trust / always",PRIMARY_COST)
    assert np.isclose(v["post"][0,0],MODEL_R)
    # Causal isolation: unused reference values must not affect no-check outputs.
    a=run_policy(report,obs,ctx,1-anchor,phase,"Equal / no check",PRIMARY_COST)
    assert np.array_equal(arr["post"],a["post"])
    # Expensive verification is disabled for all VOI methods.
    dd=generated("development",13,e=4,t=24)
    h=run_policy(dd["reports"],dd["observed"],dd["context"],dd["anchor"],dd["phases"],"Context trust / VOI",.5)
    assert h["query"].sum()==0
    assert np.allclose(h["trust"],.75)
    # Generator determinism and split isolation.
    d1=generated("nominal",17,e=4,t=20);d2=generated("nominal",17,e=4,t=20)
    assert np.array_equal(d1["reports"],d2["reports"]) and np.array_equal(d1["state"],d2["state"])
    dd2=generated("nominal",18,e=4,t=20)
    assert not np.array_equal(d1["state"],dd2["state"])

def evaluate_scenarios(out):
    allrows=[]; eps=[]; costrows=[]; paired=[]; cache={}; calib={}
    seeds={"development":202601,"nominal":202701,"shared_noise_shift":202702,
           "source_drift":202703,"weak_anchor_dropout":202704,"subgroup_correlation":202705}
    assert len(set(seeds.values()))==len(seeds)
    for scenario in SCENARIOS:
        data=generated(scenario,seeds[scenario])
        split="development" if scenario=="development" else "holdout"
        vals={}
        for pol in POLICY:
            result=run_policy(data["reports"],data["observed"],data["context"],data["anchor"],data["phases"],pol,PRIMARY_COST)
            m, er, lr=evaluate(result,data,PRIMARY_COST)
            row=dict(split=split,scenario=scenario,method=pol,cost=PRIMARY_COST,**m)
            allrows.append(row)
            vals[pol]=(result,er,lr,row)
            for i,(er_i,lr_i) in enumerate(zip(er,lr)): eps.append(dict(split=split,scenario=scenario,episode=i,seed=seeds[scenario],method=pol,error=float(er_i),loss=float(lr_i),verification_rate=float(result["query"][i].mean())))
        if split=="holdout":
            for pol,(result,er,lr,row) in vals.items():
                cache.setdefault(pol,[]).append((result,data["state"]))
                if pol=="Context trust / VOI": continue
                d=vals["Context trust / VOI"][2]-lr
                paired.append(dict(scenario=scenario,comparator=pol,mean_paired_loss_difference=float(d.mean()),se_episode_paired=float(d.std(ddof=1)/np.sqrt(len(d))),n_episodes=len(d)))
            for cost in [.01,.03,.06,.10,.15,.25,.40]:
                for pol in ["Independent trust / VOI","Context trust / VOI","Equal / no check","Equal / periodic"]:
                    result=run_policy(data["reports"],data["observed"],data["context"],data["anchor"],data["phases"],pol,cost)
                    m,_,_=evaluate(result,data,cost)
                    costrows.append(dict(scenario=scenario,method=pol,cost=cost,**m))
    aggregate=[]
    for pol, rs in cache.items():
        truth=np.concatenate([z for _,z in rs],axis=0)
        merged={k:np.concatenate([r[k] for r,_ in rs],axis=0) for k in ["pre","post","query"]}
        rows=[a for a in allrows if a["split"]=="holdout" and a["method"]==pol]
        model=dict(method=pol,**{k:float(np.mean([r[k] for r in rows])) for k in ["error","pre_error","verification_rate","loss","brier","pre_brier"]})
        model["ece"]=float(ece(merged["post"],truth))
        model["pre_ece"]=float(ece(merged["pre"],truth))
        model["trust_rmse"]=float(np.sqrt(np.mean([r["trust_rmse"]**2 for r in rows])))
        er=((merged["post"]>=.5)!=truth).mean(axis=1)
        model["error_se"]=float(er.std(ddof=1)/np.sqrt(len(er)))
        losses=(((merged["post"]>=.5)!=truth).astype(float)+PRIMARY_COST*merged["query"]).mean(axis=1)
        model["loss_se"]=float(losses.std(ddof=1)/np.sqrt(len(losses)))
        model["episodes"]=int(len(truth)); model["samples"]=int(truth.size)
        aggregate.append(model)
        calib[pol]=calbins(merged["pre"],truth)
    out.mkdir(parents=True,exist_ok=True)
    write_csv(out/"results.csv",allrows)
    write_csv(out/"episodes.csv",eps)
    write_csv(out/"aggregate.csv",aggregate)
    write_csv(out/"cost_sensitivity.csv",costrows)
    write_csv(out/"paired_differences.csv",paired)
    write_csv(out/"calibration.csv",[dict(method=pol,mean_confidence=c,observed_accuracy=a,n=n) for pol,cs in calib.items() for c,a,n in cs])
    return aggregate, allrows, costrows, paired, calib, seeds

def figure(out,agg,allrows,costrows,calib):
    fig,ax=plt.subplots(2,2,figsize=(12,8),layout="constrained")
    # A. Tradeoff at primary cost; labels are keyed by legend, no point overlap text.
    for r in agg:
        pol=r["method"]; ax[0,0].scatter(100*r["verification_rate"],100*r["error"],s=65,c=COLORS[pol],label=pol,edgecolor="white",linewidth=.6)
    ax[0,0].set(xlabel="Independent checks (%)",ylabel="Target classification error (%)",title="A  Held-out error vs verification effort")
    ax[0,0].legend(fontsize=7,loc="upper right",ncol=1,frameon=True)
    # B. Calibration before verification, not artificially inflated by verifier.
    ax[0,1].plot([.5,1],[.5,1],"--",c="#aaaaaa")
    for pol in ["Equal / no check","Independent trust / VOI","Context trust / VOI"]:
        cs=calib[pol]
        ax[0,1].plot([r[0] for r in cs],[r[1] for r in cs],"o-",ms=4,c=COLORS[pol],label=pol)
    ax[0,1].legend(fontsize=8,loc="upper left")
    ax[0,1].set(xlim=(.49,1.01),ylim=(.49,1.01),xlabel="Predicted confidence",ylabel="Observed accuracy",title="B  Pre-verification calibration")
    # C. Cost sweep, unconditional held-out states and matched streams.
    for pol in ["Equal / no check","Equal / periodic","Independent trust / VOI","Context trust / VOI"]:
        costs=sorted({r["cost"] for r in costrows if r["method"]==pol})
        losses=[np.mean([r["loss"] for r in costrows if r["method"]==pol and r["cost"]==c]) for c in costs]
        ax[1,0].plot(costs,losses,"o-",ms=4,c=COLORS[pol],label=pol)
    ax[1,0].axvline(PRIMARY_COST,c="#aaa",ls="--",lw=1)
    ax[1,0].legend(fontsize=7,loc="upper left")
    ax[1,0].set(xlabel="Check cost (equivalent error loss)",ylabel="Error + cost × check rate",title="C  Realised decision loss under cost sweep")
    # D. Per-scenario post and pre classification effect and paired SE.
    methods=["Equal / no check","Independent trust / VOI","Context trust / VOI"]
    scs=[s for s in SCENARIOS if s!="development"]
    xx=np.arange(len(scs)); width=.25
    for i,pol in enumerate(methods):
        yy=[next(r for r in allrows if r["scenario"]==s and r["method"]==pol) for s in scs]
        ax[1,1].bar(xx+(i-1)*width,[100*r["error"] for r in yy],width=width,color=COLORS[pol],label=pol)
        ax[1,1].errorbar(xx+(i-1)*width,[100*r["error"] for r in yy],yerr=[100*r["error_se"] for r in yy],fmt="none",ecolor="#333333",capsize=2,lw=.7)
    ax[1,1].set_xticks(xx,["Nominal","Shared\nnoise","Source\ndrift","Weak anchor\n+ dropout","Subgroup\ncorrelation"],fontsize=8)
    ax[1,1].set(ylabel="Target error (%)",title="D  Performance under distinct held-out conditions")
    ax[1,1].legend(fontsize=7,loc="upper right")
    for a in ax.flat:
        a.spines[["top","right"]].set_visible(False); a.grid(axis="y",color="#e7e7e7",lw=.7)
        a.set_axisbelow(True)
    fig.suptitle("Trust estimation for collaborative sensing | simulation only",fontsize=16,fontweight="bold")
    fig.savefig(out/"results.png",dpi=200,facecolor="white");plt.close(fig)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=ROOT/"results")
    args=parser.parse_args()
    qa_tests()
    agg, rows, costs, paired, calib, seeds=evaluate_scenarios(args.out)
    figure(args.out,agg,rows,costs,calib)
    expected_rows=(len(SCENARIOS)*len(POLICY))
    assert len(rows)==expected_rows and all(r["samples"]==E*T for r in rows)
    assert all(r["samples"]==(len(SCENARIOS)-1)*E*T for r in agg)
    assert all(np.isfinite(float(r["loss"])) for r in rows)
    assert all(0<=r["verification_rate"]<=1 for r in rows)
    assert all(np.isclose(r["loss"],r["error"]+r["cost"]*r["verification_rate"]) for r in rows)
    assert any(r["method"]=="Context trust / VOI" for r in agg)
    summary={"synthetic_only":True,"primary_cost":PRIMARY_COST,"agents":N,"steps_per_episode":T,"episodes_per_scenario":E,"scenario_seeds":seeds,"model":{"q_clear_disturbed":Q_MODEL,"reference_assumed_accuracy":MODEL_R,"forgetting":FORGETTING,"prior_alpha":INITIAL_ALPHA,"prior_beta":INITIAL_BETA},"runtime":{"python":platform.python_version(),"numpy":np.__version__,"matplotlib":matplotlib.__version__},"aggregate_holdout":agg,"scenarios":rows,"qa":"PASS: analytic posterior, no-evidence prior, check isolation, cost disable, seed determinism, finite and bounded outputs, metric identity and row counts"}
    (args.out/"results.json").write_text(json.dumps(summary,indent=2)+"\n")
    print("QA PASS | holdout observations",agg[0]["samples"])
    for r in agg: print(f"{r['method']:30s} error={r['error']:.4f} check={r['verification_rate']:.4f} loss={r['loss']:.4f} pre-ECE={r['pre_ece']:.4f} pre-Brier={r['pre_brier']:.4f}")
if __name__=="__main__": main()
