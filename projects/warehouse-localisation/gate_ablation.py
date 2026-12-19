"""Ablate timestamp checks, to avoid attributing all gains to the robust loss."""
import numpy as np
from localisation import ROOT,EVAL_SEEDS,CFG,generate,run,metrics,write_csv,Matcher,between,compose

def gated_baseline(d):
    matcher=Matcher(d['map_xy']); n=len(d['t']); out=np.empty((n,3));last=-np.inf
    for k in range(n):
        prior=compose(out[k-1],between(d['odom'][k-1],d['odom'][k])) if k else d['initial'].copy()
        stamp=d['stamp'][k];age=d['t'][k]-stamp;pts=d['scan_xy'][k];pts=pts[np.all(np.isfinite(pts),axis=1)]
        valid=np.isfinite(stamp) and len(pts)>=CFG['min_points'] and -.01<=age<=CFG['max_age_s'] and stamp>last
        out[k]=matcher.match(pts,prior,False) if valid else prior
        if np.isfinite(stamp):last=max(last,stamp)
    return out

def main():
    rows=[];root=ROOT/'results'/'gate_ablation';root.mkdir(exist_ok=True)
    for f in ('map_change','delayed_scan','mixed','aisle_alias'):
        for seed in EVAL_SEEDS:
            d=generate(seed,f);out,rec=run(d);bg=gated_baseline(d);gt=d['reference'];rmse=lambda p:float(np.sqrt(np.mean(np.sum((p[:,:2]-gt[:,:2])**2,axis=1))))
            rows.append(dict(family=f,seed=seed,baseline_rmse_m=rmse(out['baseline']),timestamp_gated_baseline_rmse_m=rmse(bg),robust_gated_rmse_m=rmse(out['robust'])))
    write_csv(root/'trials.csv',rows);summary=[]
    for f in ('map_change','delayed_scan','mixed','aisle_alias'):
        x=[r for r in rows if r['family']==f];summary.append(dict(family=f,**{k:float(np.median([r[k] for r in x])) for k in list(x[0])[2:]}))
    write_csv(root/'summary.csv',summary);print(summary)
if __name__=='__main__':main()
