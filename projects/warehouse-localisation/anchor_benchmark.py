"""Structural map ablation on the same warehouse template; labels supplied by the simulator."""
from pathlib import Path
import argparse, json, time
import numpy as np
from localisation import ROOT, FAMILIES, generate, layout, sample_segments, run, metrics, write_csv, evidence

# 4 perimeter segments, 8 racks x 4 edges and 3 fixed landmarks x 4 edges.
FIXED_SEGMENTS=48
DEV=(10,11,12)
EVAL=tuple(range(200,210))

def study(split):
    root=ROOT/'results'/('anchors_'+split);root.mkdir(exist_ok=True,parents=True)
    rows=[];start=time.perf_counter(); seeds=DEV if split=='development' else EVAL
    for family in FAMILIES:
        for seed in seeds:
            d=generate(seed,family); out,rec=run(d); old=metrics(d,out,rec)
            # Fixed structural subset is known from reference layout; no ground-truth robot pose in matcher.
            a=dict(d,map_xy=sample_segments(layout(seed,False)[:FIXED_SEGMENTS])); ao,ar=run(a); new=metrics(a,ao,ar)
            row=dict(family=family,seed=seed,frames=len(d['t']),baseline_rmse_m=old['baseline']['rmse_m'],fullmap_robust_rmse_m=old['robust']['rmse_m'],anchor_rmse_m=new['robust']['rmse_m'],fullmap_coverage=old['diagnostics']['coverage'],anchor_coverage=new['diagnostics']['coverage'],fullmap_false_accept=old['diagnostics']['confident_error_gt_0_5m'],anchor_false_accept=new['diagnostics']['confident_error_gt_0_5m'],anchor_normal_advisory=new['diagnostics']['normal_advisory_fraction'],anchor_fault_events=len(new['diagnostics']['event_delays_s']),anchor_detected_events=sum(x is not None for x in new['diagnostics']['event_delays_s']))
            rows.append(row)
            if seed==seeds[0]: evidence(a,{'odom_only':out['odom_only'],'baseline':out['baseline'],'robust':out['robust'],'anchor':ao['robust']},ar,root/family)
        print(split,family,flush=True)
    write_csv(root/'trials.csv',rows)
    summary=[]
    for family in FAMILIES:
        rs=[r for r in rows if r['family']==family]; med=lambda k:float(np.median([r[k] for r in rs])); b=med('baseline_rmse_m'); a=med('anchor_rmse_m')
        summary.append(dict(family=family,runs=len(rs),baseline_rmse_m=b,fullmap_robust_rmse_m=med('fullmap_robust_rmse_m'),anchor_rmse_m=a,anchor_improvement_pct=100*(b-a)/b,fullmap_false_accept=sum(r['fullmap_false_accept'] for r in rs),anchor_false_accept=sum(r['anchor_false_accept'] for r in rs),anchor_coverage=med('anchor_coverage'),anchor_normal_advisory=med('anchor_normal_advisory'),anchor_detected_events=sum(r['anchor_detected_events'] for r in rs),anchor_fault_events=sum(r['anchor_fault_events'] for r in rs)))
    write_csv(root/'summary.csv',summary)
    (root/'manifest.json').write_text(json.dumps(dict(source='synthetic_warehouse',fixed_segments=FIXED_SEGMENTS,seeds=list(seeds),runs=len(rows),frames=sum(r['frames'] for r in rows),elapsed_s=time.perf_counter()-start),indent=2))
    print(json.dumps(summary,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--split',choices=['development','evaluation'],default='evaluation');study(p.parse_args().split)
