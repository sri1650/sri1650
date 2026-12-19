"""Independent 2-D map-relative AMR replay benchmark. No robot control commands."""
from __future__ import annotations
import argparse, csv, json, time, hashlib
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree

ROOT=Path(__file__).resolve().parent
DT=.5
FAMILIES=('clean','map_change','wheel_slip','dropout','delayed_scan','mixed','aisle_alias')
DEV_SEEDS=(10,11,12)
EVAL_SEEDS=tuple(range(100,110))
# Fixed for evaluation; thresholds are study choices, not safety limits.
CFG=dict(max_age_s=.20,min_points=35,dist_gate_m=.40,min_overlap=.48,
         max_median_m=.19,min_observability=.025,max_correction_m=.75,
         max_correction_rad=.28,robust_trim=.65,iterations=13,
         persistence=2,recovery=3)

def wrap(a): return (a+np.pi)%(2*np.pi)-np.pi

def rot(a):
    c,s=np.cos(a),np.sin(a); return np.array([[c,-s],[s,c]])

def compose(a,b):
    return np.r_[a[:2]+rot(a[2])@b[:2],wrap(a[2]+b[2])]

def between(a,b): return np.r_[rot(-a[2])@(b[:2]-a[:2]),wrap(b[2]-a[2])]

def transform(p,pose): return p@rot(pose[2]).T+pose[:2]

def rect(x0,y0,x1,y1):
    p=np.array([[x0,y0],[x1,y0],[x1,y1],[x0,y1]])
    return np.stack([p,np.roll(p,-1,axis=0)],axis=1)

def layout(seed,changed=False):
    rng=np.random.default_rng(seed)
    # Warehouse perimeter and parallel rack rows. Small variations represent sites.
    seg=[rect(0,0,20,28)]
    for j,x in enumerate((4.,8.,12.,16.)):
        for y0,y1 in ((4,12.4),(13.6,24)):
            seg.append(rect(x-.58,y0,x+.58,y1))
    # Distinct fixed features at aisle ends; unequal across sites.
    seg += [rect(.6,1,1.25,2.5),rect(18.6,25,19.3,27),rect(8.8,1.1,10.2,1.55)]
    fixed=np.concatenate(seg)
    # Baseline movable pallets near the racks, outside centreline routes.
    boxes=[]
    for x in (5.,9.,13.,17.):
        for y in (6.5,10.2,16.1,21.7):
            if changed and rng.random()<.36: continue
            xx=x+(rng.uniform(-.25,.36) if changed else 0)
            yy=y+(rng.uniform(-2.,2.) if changed else 0)
            boxes.append(rect(xx,yy,xx+.66,yy+.92))
    if changed:
        boxes.extend([rect(6.85,8.5,7.48,11.3),rect(10.8,17.,11.42,19.9),rect(14.9,6.1,15.45,8.8)])
    return np.concatenate([fixed]+boxes)

def sample_segments(seg,step=.065):
    points=[]
    for a,b in seg:
        n=max(2,int(np.ceil(np.linalg.norm(b-a)/step))+1)
        points.append(np.linspace(a,b,n))
    return np.unique(np.round(np.concatenate(points),6),axis=0)

def raycast(pose,segments,angles,max_range=8.0):
    u=np.stack([np.cos(angles+pose[2]),np.sin(angles+pose[2])],axis=1)
    a=segments[:,0]-pose[:2]; v=segments[:,1]-segments[:,0]
    cross=lambda a,b:a[...,0]*b[...,1]-a[...,1]*b[...,0]
    denom=cross(u[:,None,:],v[None,:,:]); ok=np.abs(denom)>1e-10
    safe=np.where(ok,denom,1.)
    t=cross(a,v)[None,:]/safe; w=cross(a[None,:,:],u[:,None,:])/safe
    hit=ok&(t>.04)&(w>=0)&(w<=1)&(t<=max_range)
    d=np.min(np.where(hit,t,np.inf),axis=1)
    return d

def path(seed,n=132):
    # Distinct aisle pair and direction chosen by seed, never inferred from test results.
    aisles=np.array([2.,6.,10.,14.,18.]); rng=np.random.default_rng(seed+777)
    j=int(rng.integers(0,4)); a,b=aisles[j:j+2]; reverse=bool(seed%2)
    pts=np.array([[a,2.7],[a,25.4],[b,25.4],[b,2.7]])
    if reverse: pts=pts[::-1]
    lengths=np.linalg.norm(np.diff(pts,axis=0),axis=1); cum=np.r_[0,np.cumsum(lengths)]
    # Slow path, rotate on approach via smoothed tangent; replay is not collision control.
    q=np.linspace(0,cum[-1],n); xy=np.column_stack([np.interp(q,cum,pts[:,d]) for d in (0,1)])
    tangent=np.gradient(xy,axis=0); theta=np.arctan2(tangent[:,1],tangent[:,0]); return np.c_[xy,theta]

def generate(seed,family,n=132):
    assert family in FAMILIES
    rng=np.random.default_rng(seed+10000)
    gt=path(seed,n); nominal=layout(seed,False); changed=layout(seed,True)
    angle=np.linspace(-np.pi,np.pi,180,endpoint=False); scan=np.full((n,len(angle),2),np.nan)
    t=np.arange(n)*DT; stamp=t.copy(); odom=np.zeros_like(gt); odom[0]=gt[0]
    events=np.full(n,'normal',dtype='U24'); active=(t>=16)&(t<36)
    if family=='map_change': events[active]='map_change'
    if family=='wheel_slip': events[active]='wheel_slip'
    if family=='dropout': events[active]='dropout'
    if family=='delayed_scan': events[active]='stale_scan'
    if family=='mixed':
        events[(t>=12)&(t<24)]='map_change'; events[(t>=24)&(t<36)]='stale_scan'; events[(t>=36)&(t<48)]='wheel_slip'
    if family=='aisle_alias': events[active]='aisle_alias'
    for k in range(n):
        event=events[k]
        if k:
            delta=between(gt[k-1],gt[k]); delta[:2]+=rng.normal(0,.018,2); delta[2]+=rng.normal(0,.009)
            if event=='wheel_slip': delta[0]*=1.24; delta[2]+=.018
            odom[k]=compose(odom[k-1],delta)
        if event=='dropout': stamp[k]=np.nan; continue
        src=gt[k].copy()
        if event=='stale_scan':
            lag=3; src=gt[max(0,k-lag)]; stamp[k]=t[max(0,k-lag)]
        # Local alias stress: remove side features, limited visibility, and shifted odometry.
        scene=changed if event=='map_change' else nominal
        d=raycast(src,scene,angle)
        finite=np.isfinite(d); d[finite]+=rng.normal(0,.026,np.count_nonzero(finite))
        drop=rng.random(len(angle))<.025; d[drop]=np.inf
        if event=='map_change':
            # Spurious/near occluding returns to approximate moving stock. Synthetic, not captured.
            mask=rng.random(len(angle))<.16; d[mask]=rng.uniform(.5,4.5,mask.sum())
        if event=='aisle_alias':
            # Restrict view to narrow parallel-side sectors; longitudinal geometry weak.
            keep=(np.abs(np.cos(angle))<.23); d[~keep]=np.inf
        valid=np.isfinite(d)&(d>.06)&(d<=8)
        scan[k,valid]=np.c_[d[valid]*np.cos(angle[valid]),d[valid]*np.sin(angle[valid])]
    return dict(map_xy=sample_segments(nominal),scan_xy=scan,t=t,stamp=stamp,odom=odom,reference=gt,event=events,source=np.array('synthetic_warehouse'),initial=gt[0].copy())

def save_npz(path,d): np.savez_compressed(path,**d)

def load_npz(path):
    with np.load(path,allow_pickle=False) as z: d={k:z[k] for k in z.files}
    validate(d); return d

def validate(d):
    required={'map_xy','scan_xy','t','stamp','odom','reference','event','source','initial'}
    if not required.issubset(d): raise ValueError(f'Missing fields {required-set(d)}')
    n=len(d['t']); assert n>1
    if d['scan_xy'].ndim!=3 or d['scan_xy'].shape[0]!=n or d['scan_xy'].shape[2]!=2: raise ValueError('scan_xy must be N x M x 2')
    for key in ('odom','reference'):
        if d[key].shape!=(n,3): raise ValueError(f'{key} must be N x 3')
    if d['initial'].shape!=(3,) or not np.all(np.isfinite(d['initial'])): raise ValueError('finite initial pose required')
    if d['map_xy'].ndim!=2 or d['map_xy'].shape[1]!=2 or len(d['map_xy'])<30 or not np.all(np.isfinite(d['map_xy'])): raise ValueError('finite map points required')
    if not np.all(np.isfinite(d['t'])) or not np.all(np.diff(d['t'])>0): raise ValueError('Replay times must strictly increase')
    if len(d['stamp'])!=n or len(d['event'])!=n or not np.all(np.isfinite(d['odom'])): raise ValueError('invalid time/odom fields')
    return True

class Matcher:
    def __init__(self,points):
        self.points=points; self.tree=cKDTree(points)
        _,ind=self.tree.query(points,k=7); local=points[ind]; centered=local-local.mean(axis=1,keepdims=True)
        cov=np.einsum('nki,nkj->nij',centered,centered); _,vec=np.linalg.eigh(cov); self.normals=vec[:,:,0]
    def metrics(self,src,pose):
        if len(src)<3: return 0.,np.inf,0.
        world=transform(src,pose); dist,idx=self.tree.query(world)
        near=dist<CFG['dist_gate_m']; med=float(np.median(dist)); ov=float(np.mean(near))
        if near.sum()<6: return ov,med,0.
        n=self.normals[idx[near]]; p=world[near]-pose[:2]
        J=np.c_[n,(-n[:,0]*p[:,1]+n[:,1]*p[:,0])/3.]
        ev=np.linalg.eigvalsh(J.T@J/len(J)); obs=float(ev[0]/max(ev[-1],1e-9))
        return ov,med,obs
    def match(self,src,prior,robust):
        pose=prior.copy()
        if len(src)<6: return pose
        for _ in range(CFG['iterations']):
            w=transform(src,pose); dist,idx=self.tree.query(w); target=self.points[idx]
            if robust:
                # Trim correspondences then Huber weighting of point-to-line residual.
                cutoff=min(.45,max(.12,float(np.quantile(dist,CFG['robust_trim']))))
                keep=dist<=cutoff
                if keep.sum()<12: break
                p=w[keep]-pose[:2]; n=self.normals[idx[keep]]; r=np.sum(n*(w[keep]-target[keep]),axis=1)
                J=np.c_[n,-n[:,0]*p[:,1]+n[:,1]*p[:,0]]
                weights=np.minimum(1.,.10/np.maximum(np.abs(r),1e-9)); sw=np.sqrt(weights)
                # Small prior regularisation to avoid unobservable updates.
                A=J*sw[:,None]; b=-r*sw
                pen=np.diag([3.,3.,8.]); drift=np.r_[pose[:2]-prior[:2],wrap(pose[2]-prior[2])]
                dx=np.linalg.solve(A.T@A+pen,A.T@b-pen@drift)
            else:
                keep=dist<1.5
                if keep.sum()<6: break
                p=w[keep]-pose[:2]; e=(w[keep]-target[keep]).reshape(-1)
                J=np.zeros((len(e),3)); J[::2,0]=1; J[1::2,1]=1; J[::2,2]=-p[:,1]; J[1::2,2]=p[:,0]
                dx=np.linalg.lstsq(J,-e,rcond=None)[0]
            dx[:2]=np.clip(dx[:2],-.22,.22); dx[2]=np.clip(dx[2],-.12,.12)
            pose+=dx; pose[2]=wrap(pose[2])
            if np.linalg.norm(dx)<1e-4: break
        return pose

def run(d):
    validate(d); n=len(d['t']); m=Matcher(d['map_xy'])
    outputs={name:np.empty((n,3)) for name in ('odom_only','baseline','robust')}
    for a in outputs.values(): a[0]=d['initial']
    records=[]; bad_count=0; good_count=0; degraded=False; last_stamp=-np.inf
    for k in range(n):
        delta=between(d['odom'][k-1],d['odom'][k]) if k else np.zeros(3)
        src=d['scan_xy'][k]; src=src[np.all(np.isfinite(src),axis=1)]
        age=float(d['t'][k]-d['stamp'][k]); stamp=d['stamp'][k]
        for name in outputs:
            prior=compose(outputs[name][k-1],delta) if k else d['initial'].copy()
            if name=='odom_only': outputs[name][k]=prior; continue
            if name=='baseline':
                outputs[name][k]=m.match(src,prior,False) if len(src)>=6 else prior; continue
            reason='accepted'; proposal=prior.copy(); ov=0.; med=np.inf; obs=0.; correction=0.
            if not np.isfinite(stamp) or len(src)<CFG['min_points']: reason='missing_or_sparse'
            elif age>CFG['max_age_s'] or age<-.01 or stamp<=last_stamp: reason='timestamp_invalid'
            else:
                proposal=m.match(src,prior,True); ov,med,obs=m.metrics(src,proposal)
                correction=float(np.linalg.norm(proposal[:2]-prior[:2])); da=abs(wrap(proposal[2]-prior[2]))
                if ov<CFG['min_overlap'] or med>CFG['max_median_m']: reason='map_mismatch'
                elif obs<CFG['min_observability']: reason='weak_geometry'
                elif correction>CFG['max_correction_m'] or da>CFG['max_correction_rad']: reason='large_innovation'
            if np.isfinite(stamp): last_stamp=max(last_stamp,stamp)
            accepted=reason=='accepted'
            outputs[name][k]=proposal if accepted else prior
            if accepted: good_count+=1; bad_count=0
            else: bad_count+=1; good_count=0
            if bad_count>=CFG['persistence']: degraded=True
            if good_count>=CFG['recovery']: degraded=False
            advisory='continue' if accepted and not degraded else ('escalate' if bad_count>=10 else 'review_relocalise')
            # A pose is still predicted when rejected; do not equate it with confident localisation.
            records.append(dict(t=float(d['t'][k]),stamp=float(stamp),age_s=age,points=len(src),overlap=ov,median_residual_m=med,observability=obs,innovation_m=correction,accepted=accepted,reason=reason,advisory=advisory))
    return outputs,records

def metrics(d,out,rec):
    gt=d['reference']; valid=np.all(np.isfinite(gt),axis=1); result={}
    for name,poses in out.items():
        error=np.linalg.norm(poses[valid,:2]-gt[valid,:2],axis=1)
        yaw=abs(wrap(poses[valid,2]-gt[valid,2]))
        result[name]=dict(rmse_m=float(np.sqrt(np.mean(error**2))) if len(error) else None,p95_m=float(np.quantile(error,.95)) if len(error) else None,max_m=float(np.max(error)) if len(error) else None,yaw_rmse_deg=float(np.degrees(np.sqrt(np.mean(yaw**2)))) if len(yaw) else None)
    accepted=np.array([r['accepted'] for r in rec]); alerted=np.array([r['advisory']!='continue' for r in rec]); event=d['event']; known=event!='unlabelled'; normal=(event=='normal')&known
    faults=np.isin(event,['dropout','stale_scan','aisle_alias'])
    result['diagnostics']=dict(coverage=float(accepted.mean()),normal_advisory_fraction=float(alerted[normal].mean()) if normal.any() else None,observable_fault_advisory_fraction=float(alerted[faults].mean()) if faults.any() else None)
    # Measure onset delay only for observable, injected faults; no claims about all failure classes.
    starts=np.flatnonzero(faults & ~np.r_[False,faults[:-1]])
    delays=[]
    for s in starts:
        end=s+1
        while end<len(faults) and faults[end]: end+=1
        hits=np.flatnonzero(alerted[s:end]); delays.append(float(d['t'][s+hits[0]]-d['t'][s]) if len(hits) else None)
    result['diagnostics']['event_delays_s']=delays
    if valid.any():
        error=np.linalg.norm(out['robust'][:,:2]-gt[:,:2],axis=1)
        result['diagnostics']['confident_error_gt_0_5m']=int(np.sum(accepted&valid&(error>.5)))
    return result

def write_csv(path,rows):
    if not rows: return
    with open(path,'w',newline='') as f: w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def evidence(d,outputs,records,prefix):
    rows=[]
    for k,r in enumerate(records):
        row=dict(r,event=str(d['event'][k]))
        for name,poses in [('reference',d['reference']),*outputs.items()]:
            row.update({f'{name}_{key}':float(poses[k,i]) for i,key in enumerate(('x_m','y_m','yaw_rad'))})
        rows.append(row)
    write_csv(str(prefix)+'_trace.csv',rows)
    save_npz(str(prefix)+'_input.npz',d)


def benchmark(split='evaluation'):
    seeds=EVAL_SEEDS if split=='evaluation' else DEV_SEEDS; root=ROOT/'results'/split; root.mkdir(parents=True,exist_ok=True)
    rows=[]; timing=[]; start=time.perf_counter()
    for family in FAMILIES:
        for seed in seeds:
            d=generate(seed,family); tic=time.perf_counter(); out,rec=run(d); elapsed=time.perf_counter()-tic; timing.append(elapsed/len(d['t']))
            met=metrics(d,out,rec); diag=met['diagnostics']; row=dict(family=family,seed=seed,frames=len(d['t']))
            for method in ('odom_only','baseline','robust'):
                row.update({f'{method}_{k}':v for k,v in met[method].items()})
            row.update({k:v for k,v in diag.items() if k!='event_delays_s'}); row['fault_events']=len(diag['event_delays_s']); row['detected_events']=sum(x is not None for x in diag['event_delays_s']); row['max_delay_s']=max((x for x in diag['event_delays_s'] if x is not None),default=None); row['runtime_ms_frame']=1000*elapsed/len(d['t'])
            rows.append(row)
            if seed==seeds[0]: evidence(d,out,rec,root/family)
        print(split,family,'done',flush=True)
    write_csv(root/'trials.csv',rows)
    summary=[]
    for family in FAMILIES:
        rs=[r for r in rows if r['family']==family]; med=lambda key:float(np.median([r[key] for r in rs if r[key] is not None])) if any(r[key] is not None for r in rs) else None
        b=med('baseline_rmse_m'); a=med('robust_rmse_m')
        summary.append(dict(family=family,runs=len(rs),odom_rmse_m=med('odom_only_rmse_m'),baseline_rmse_m=b,robust_rmse_m=a,improvement_pct=100*(b-a)/b if b else None,coverage=med('coverage'),normal_advisory_fraction=med('normal_advisory_fraction'),observable_fault_advisory_fraction=med('observable_fault_advisory_fraction'),events=sum(r['fault_events'] for r in rs),detected=sum(r['detected_events'] for r in rs),confident_error_gt_0_5m=sum(r['confident_error_gt_0_5m'] for r in rs),runtime_ms_frame=med('runtime_ms_frame')))
    write_csv(root/'summary.csv',summary)
    meta=dict(source='synthetic_warehouse',split=split,seeds=list(seeds),families=list(FAMILIES),runs=len(rows),frames=sum(r['frames'] for r in rows),configuration=CFG,elapsed_s=time.perf_counter()-start,median_ms_per_frame=1000*float(np.median(timing)),code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (root/'manifest.json').write_text(json.dumps(meta,indent=2))
    print(json.dumps(summary,indent=2)); return summary

def main():
    p=argparse.ArgumentParser(); p.add_argument('--split',choices=['development','evaluation'],default='evaluation'); p.add_argument('--input',type=Path); p.add_argument('--output',type=Path,default=ROOT/'results'/'recorded_replay'); a=p.parse_args()
    if not a.input: benchmark(a.split); return
    d=load_npz(a.input); out,rec=run(d); a.output.mkdir(parents=True,exist_ok=True); evidence(d,out,rec,a.output/'replay'); (a.output/'metrics.json').write_text(json.dumps(metrics(d,out,rec),indent=2)); print((a.output/'metrics.json').read_text())
if __name__=='__main__': main()
