"""Use recorded Intel/CSAIL range geometry, with known injected registration errors.
No claim of independent pose ground truth or actual warehouse trajectory validation.
Original raw data not redistributed. See docs/data_sources.md.
"""
from __future__ import annotations
import argparse, base64, csv, hashlib, json, math, time, urllib.request
from pathlib import Path
import numpy as np
from localisation import ROOT, Matcher, CFG, wrap, rot, transform, write_csv

BLOBS={'intel':'3017aff0d227860e611cff1370e3d43d3d2488be','csail':'70e4652a40b1f28e9f2f221b98655bdeafefc587'}
REPO='YoloPopo/SLAM-Scan-Matching'
FAMILIES=('clean','outliers_15','outliers_30','sector_occlusion','mixed')

def fnv(raw):
    h=2166136261
    for v in raw: h=((h^v)*16777619)&0xffffffff
    return f'{h:08x}'

def read_manifest():
    return list(csv.DictReader((ROOT/'docs'/'recorded_scan_manifest.csv').open()))

def get_blobs(cache):
    cache.mkdir(exist_ok=True,parents=True); data={}
    for name,sha in BLOBS.items():
        p=cache/f'{name}.json'
        if not p.exists():
            url=f'https://api.github.com/repos/{REPO}/git/blobs/{sha}'
            req=urllib.request.Request(url,headers={'Accept':'application/vnd.github+json','User-Agent':'warehouse-localisation-research'})
            with urllib.request.urlopen(req,timeout=60) as f: raw=base64.b64decode(json.load(f)['content'])
            check_blob(raw,sha);p.write_bytes(raw)
        raw=p.read_bytes();check_blob(raw,sha)
        data[name]=sorted(json.loads(raw)['map'].items(),key=lambda x:float(x[0]))
    return data

def check_blob(raw,sha):
    got=hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
    if got!=sha: raise ValueError(f'Git blob mismatch: expected {sha}, got {got}')

def download_inputs(cache):
    data=get_blobs(cache); rows=[]
    for m in read_manifest():
        name=m['dataset'];idx=int(m['index']); stamp,v=data[name][idx]
        if stamp!=m['timestamp']: raise ValueError('Timestamp mismatch')
        if len(v['range'])!=180: raise ValueError('Expected 180 beams')
        # Same unsigned little-endian centimetre transfer used by this executed study.
        ranges=np.floor(np.asarray(v['range'][::2])*100+.5).astype('<u2');raw=ranges.tobytes()
        if fnv(raw)!=m['fnv1a_32']: raise ValueError(f'Range checksum mismatch {name}/{idx}')
        rows.append((name,idx,stamp,ranges.astype(float)/100))
    return rows

def transferred_inputs(path):
    """Internal transfer verification; payload excluded from the deliverable."""
    rows=[];manifest={(m['dataset'],int(m['index'])):m for m in read_manifest()}
    for line in Path(path).read_text().splitlines():
        name,idx,t,h,b=line.split('\t');idx=int(idx);raw=base64.b64decode(b,validate=True)
        m=manifest[(name,idx)]
        if len(raw)!=180 or fnv(raw)!=h or h!=m['fnv1a_32'] or t!=m['timestamp']: raise ValueError('Transfer integrity failure')
        rows.append((name,idx,t,np.frombuffer(raw,'<u2').astype(float)/100))
    if len(rows)!=len(manifest) or len({(r[0],r[1]) for r in rows})!=len(manifest): raise ValueError('Incomplete or duplicate scan transfer')
    return rows

def points(ranges):
    # Original mirror's 180-degree inclusive angle convention, downsampled by 2.
    angles=np.linspace(-np.pi/2,np.pi/2,180)[::2]
    ok=np.isfinite(ranges)&(ranges>.08)&(ranges<12.)
    return np.c_[ranges[ok]*np.cos(angles[ok]),ranges[ok]*np.sin(angles[ok])],angles[ok]

def trial(pts,angles,family,seed):
    rng=np.random.default_rng(seed);gt=np.r_[rng.uniform(-.25,.25,2),rng.uniform(-.10,.10)]
    # Inject known transform on an independently corrupted subset of the measured scan.
    keep=rng.random(len(pts))>.12
    if family in ('sector_occlusion','mixed'):
        centre=rng.uniform(-.8,.8);keep &= abs(angles-centre)>.40
    src=(pts[keep]-gt[:2])@rot(gt[2]);src+=rng.normal(0,.018,src.shape)
    pct={'clean':0,'outliers_15':.15,'outliers_30':.30,'sector_occlusion':0,'mixed':.30}[family]
    nout=int(round(len(src)*pct/max(1-pct,1e-6)))
    if nout:
        a=rng.uniform(-np.pi/2,np.pi/2,nout);d=rng.uniform(.35,5.5,nout);src=np.vstack([src,np.c_[d*np.cos(a),d*np.sin(a)]])
    prior=np.zeros(3); m=Matcher(pts)
    b=m.match(src,prior,False);p=m.match(src,prior,True); ov,med,obs=m.metrics(src,p)
    accepted=len(src)>=CFG['min_points'] and ov>=CFG['min_overlap'] and med<=CFG['max_median_m'] and obs>=CFG['min_observability'] and np.linalg.norm(p[:2])<=CFG['max_correction_m'] and abs(wrap(p[2]))<=CFG['max_correction_rad']
    # Rejected measurement -> prior as in replay. Report ungated result too.
    g=p if accepted else prior
    trans=lambda v:float(np.linalg.norm(v[:2]-gt[:2])); yaw=lambda v:float(np.degrees(abs(wrap(v[2]-gt[2]))))
    return dict(points=len(pts),source_points=len(src),injected_outliers=nout,baseline_error_m=trans(b),robust_ungated_error_m=trans(p),robust_error_m=trans(g),baseline_yaw_error_deg=yaw(b),robust_yaw_error_deg=yaw(g),accepted=accepted,overlap=ov,median_residual_m=med,observability=obs,baseline_success=trans(b)<=.10 and yaw(b)<=3.,robust_success=trans(g)<=.10 and yaw(g)<=3.,accepted_bad=accepted and (trans(g)>.10 or yaw(g)>3.))

def benchmark(rows,out):
    out.mkdir(exist_ok=True,parents=True);trials=[]; excluded=[];tic=time.perf_counter()
    for name,idx,t,rr in rows:
        pts,angles=points(rr)
        if len(pts)<45:
            excluded.append(dict(dataset=name,index=idx,timestamp=t,valid_points=len(pts),reason='fewer than 45 valid returns'));continue
        for fi,family in enumerate(FAMILIES):
            for rep in range(8):
                # Frozen solver configuration; no calibration or parameter tuning on these scans.
                seed=73000+idx*100+fi*10+rep+(100000 if name=='csail' else 0)
                tr=trial(pts,angles,family,seed)
                trials.append(dict(dataset=name,index=idx,timestamp=t,family=family,seed=seed,**tr))
    write_csv(out/'trials.csv',trials);write_csv(out/'excluded.csv',excluded)
    summary=[]
    for f in FAMILIES:
        rs=[r for r in trials if r['family']==f];med=lambda k:float(np.median([r[k] for r in rs])); b=med('baseline_error_m');a=med('robust_error_m');
        summary.append(dict(family=f,trials=len(rs),baseline_median_m=b,robust_ungated_median_m=med('robust_ungated_error_m'),robust_gated_median_m=a,improvement_pct=100*(b-a)/b,baseline_success=sum(r['baseline_success'] for r in rs),robust_success=sum(r['robust_success'] for r in rs),accepted=sum(r['accepted'] for r in rs),accepted_bad=sum(r['accepted_bad'] for r in rs)))
    write_csv(out/'summary.csv',summary)
    meta=dict(data='recorded indoor scan geometry; injected rigid transforms, occlusions, outliers and noise',source_repository=REPO,blob_sha=BLOBS,selected_scans=len(rows),used_scans=len(rows)-len(excluded),excluded=excluded,trial_count=len(trials),families=list(FAMILIES),repeats_per_scan_family=8,elapsed_s=time.perf_counter()-tic,acceptance='translation <= 0.10 m AND absolute yaw <= 3 degrees',actual_trajectory_ground_truth=False)
    (out/'manifest.json').write_text(json.dumps(meta,indent=2));print(json.dumps(summary,indent=2));return summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache',type=Path,default=ROOT/'private_data');p.add_argument('--transfer',type=Path,help='Internal checksum-verified data transfer (not distributed)');p.add_argument('--output',type=Path,default=ROOT/'results'/'recorded_scan');a=p.parse_args(); rows=transferred_inputs(a.transfer) if a.transfer else download_inputs(a.cache);benchmark(rows,a.output)
