"""Frozen v0.4 wake-energy/startup sensitivity using the unchanged v0.3 core."""
from __future__ import annotations
import os
for _key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[_key]='1'
import argparse
import ast
import csv
import gzip
import hashlib
import importlib.metadata
import json
import math
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parent

def clean(value):
    if isinstance(value,dict):return {str(k):clean(v) for k,v in value.items()}
    if isinstance(value,(list,tuple,np.ndarray)):return [clean(v) for v in value]
    if isinstance(value,(bool,np.bool_)):return bool(value)
    if isinstance(value,(int,np.integer)):return int(value)
    if isinstance(value,(float,np.floating)):return float(value) if math.isfinite(value) else None
    return value

def write_json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(clean(obj),indent=2,allow_nan=False)+'\n');temporary.replace(path)

def verify_core():
    provenance=json.loads((ROOT/'CORE_PROVENANCE.json').read_text())
    checked=[]
    for entry in provenance['files']:
        path=ROOT/entry['file']
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:
            raise RuntimeError('The preserved v0.3 input changed: '+entry['file'])
        checked.append(entry['file'])
    return checked

def source_hashes():
    if not (ROOT/'predictions.py').is_file():raise RuntimeError('Write the declared analytical predictions before freezing outcomes')
    pending=[ROOT/'scheduling_core.py',ROOT/'predictions.py',ROOT/'run_experiments.py'];found=set()
    while pending:
        path=pending.pop()
        if not path.is_file() or path in found:continue
        found.add(path)
        for node in ast.walk(ast.parse(path.read_text())):
            names=[]
            if isinstance(node,ast.Import):names=[x.name.split('.')[0] for x in node.names]
            elif isinstance(node,ast.ImportFrom) and node.module:names=[node.module.split('.')[0]]
            pending.extend(ROOT/(name+'.py') for name in names if (ROOT/(name+'.py')).is_file())
    found.update(ROOT/name for name in ('protocol.json','config.json','CORE_PROVENANCE.json','requirements.txt'))
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(found)}

def configuration():
    from scheduling_core import default_config
    p=default_config();p.update(json.loads((ROOT/'config.json').read_text()));return p

def nuisance_parameters(base,protocol,family_index,draw):
    rng=np.random.default_rng(np.random.SeedSequence([protocol['nuisance_parameter_seed'],family_index,draw]))
    p=dict(base);actual={}
    for key,spec in protocol['uncertain_parameters'].items():
        if key in ('wake_energy_scale','wake_duration_scale'):raise ValueError('Swept factors cannot also be randomised')
        value=base[key]*rng.uniform(*spec['relative_range']) if 'relative_range' in spec else rng.uniform(*spec['absolute_range'])
        p[key]=actual[key]=float(value)
    return p,actual

def apply_condition(base,condition,protocol):
    p=dict(base)
    p['duration_s']=float(protocol['duration_s']);p['final_window_start_s']=float(protocol['final_window_start_s'])
    p['dt_s']=float(protocol['integration_dt_s']);p['target_band_m']=float(protocol['target_band_m'])
    p['wake_energy_scale']=float(condition['wake_mJ'])*.001/p['boot_energy_J']
    p['wake_duration_scale']=float(condition['startup_ms'])*.001/p['boot_duration_s']
    return p

def make_jobs(stage,base,protocol,draws):
    if stage not in ('reference','sensitivity'):raise ValueError('Unknown stage')
    jobs=[];conditions=protocol['conditions'];baseline=next(c for c in conditions if c['id']=='baseline')
    if len({c['id'] for c in conditions})!=len(conditions):raise ValueError('Duplicate condition ID')
    if 'wake_energy_scale' in protocol['uncertain_parameters'] or 'wake_duration_scale' in protocol['uncertain_parameters']:
        raise ValueError('Swept factors cannot be nuisance parameters')
    families=[protocol['reference_stage']['family']] if stage=='reference' else protocol['families']
    for fi,scenario in enumerate(families):
        for draw in range(1 if stage=='reference' else draws):
            if stage=='reference':nuisance_base=dict(base);nuisance={};seed=protocol['reference_seed']
            else:nuisance_base,nuisance=nuisance_parameters(base,protocol,fi,draw);seed=protocol['world_seed']+fi*100000+draw
            combinations=[]
            for condition in conditions:
                combinations.extend((protocol['primary_controller'],policy,condition) for policy in protocol['policies'])
                if stage=='sensitivity' and condition['id'] in protocol['mpc_replication_conditions']:
                    combinations.extend((protocol['replication_controller'],policy,condition) for policy in protocol['policies'])
            controllers=[protocol['primary_controller']] if stage=='reference' else [protocol['primary_controller'],protocol['replication_controller']]
            combinations.extend((c,protocol['reference_policy'],baseline) for c in controllers)
            for controller,policy,condition in combinations:
                p=apply_condition(nuisance_base,condition,protocol);method=controller+'__'+policy
                actual={**nuisance,'wake_energy_scale':p['wake_energy_scale'],'wake_duration_scale':p['wake_duration_scale']}
                jobs.append({'case_id':f'{stage}:{scenario}:{draw:03d}:{condition["id"]}:{method}',
                    'stage':stage,'scenario':scenario,'draw':draw,'seed':int(seed),'controller':controller,
                    'policy':policy,'method':method,'condition':condition['id'],'arm':condition['arm'],
                    'wake_mJ':float(condition['wake_mJ']),'startup_ms':float(condition['startup_ms']),
                    'params':p,'nuisance_parameters':dict(nuisance),'actual_parameters':actual,
                    'trace':stage=='sensitivity' and draw==0 and controller==protocol['primary_controller']
                        and policy in protocol['policies'] and condition['id'] in protocol['trace_conditions']})
    return jobs

def evaluate(job):
    from scheduling_core import simulate
    start=time.perf_counter()
    metrics,trace=simulate(job['method'],job['scenario'],params=job['params'],seed=job['seed'],store_trace=job['trace'])
    keys=('case_id','stage','scenario','draw','seed','controller','policy','method','condition','arm','wake_mJ','startup_ms','nuisance_parameters','actual_parameters')
    record={**metrics,**{k:job[k] for k in keys},'wall_seconds':time.perf_counter()-start,
        'sent_rate_Hz':metrics['packets_sent']/job['params']['duration_s']}
    if not isinstance(record.get('rmse_mm'),(int,float,np.floating)) or not math.isfinite(record['rmse_mm']):
        raise RuntimeError('Nonfinite tracking outcome in '+job['case_id'])
    return clean(record),trace if job['trace'] else None

def save_trace(directory,record,trace):
    if not trace:return
    n=len(trace['time_s']);keys=list(trace)
    if any(len(trace[k])!=n for k in keys):raise ValueError('Unequal trace column lengths')
    dt=float(trace['time_s'][1]-trace['time_s'][0]);stride=max(1,int(round(.01/dt)))
    selected=set(range(0,n,stride));selected.add(n-1)
    for key in ('mode','target_m'):
        if key in trace:
            changes=np.flatnonzero(np.diff(trace[key])!=0)+1;selected.update(map(int,changes));selected.update(map(int,changes-1))
    for key in ('packet_sent','packet_received','wake_attempt','boot_event'):
        if key in trace:selected.update(map(int,np.flatnonzero(np.asarray(trace[key])!=0)))
    index=np.array(sorted(selected),int);directory.mkdir(parents=True,exist_ok=True)
    name='__'.join(record[k] for k in ('scenario','condition','controller','policy'))+'.csv.gz'
    with gzip.open(directory/name,'wt',newline='',compresslevel=6) as f:
        writer=csv.writer(f);writer.writerow(keys)
        for i in index:writer.writerow([float(trace[k][i]) for k in keys])
    return len(index)

def records_from_file(path):
    if not path.exists():return []
    records=[]
    for i,line in enumerate(path.read_text().splitlines(),1):
        if not line.strip():continue
        try:records.append(json.loads(line))
        except json.JSONDecodeError as exc:raise RuntimeError(f'Incomplete checkpoint line {i}; preserve before repair') from exc
    return records

def bootstrap_median(values,protocol):
    a=np.asarray(values,float)
    if not len(a):return [None,None]
    rng=np.random.default_rng(protocol['analysis']['bootstrap_seed'])
    statistic=np.median(a[rng.integers(0,len(a),size=(protocol['analysis']['bootstrap_repeats'],len(a)))],axis=1)
    return [float(np.quantile(statistic,.025)),float(np.quantile(statistic,.975))]

def finite_delta(a,b,key,shared):
    return np.array([a[k][key]-b[k][key] for k in shared if isinstance(a[k].get(key),(int,float)) and isinstance(b[k].get(key),(int,float)) and math.isfinite(a[k][key]) and math.isfinite(b[k][key])],float)

def summarise(records,protocol):
    ignored={'seed','draw','wall_seconds','wake_mJ','startup_ms'}
    numeric=list(dict.fromkeys(k for r in records for k,v in r.items() if isinstance(v,(int,float)) and not isinstance(v,bool) and k not in ignored))
    order={c['id']:i for i,c in enumerate(protocol['conditions'])};families=list(dict.fromkeys(r['scenario'] for r in records))
    groups=[];effects=[];baseline_effects=[]
    group_keys=sorted({(r['scenario'],r['controller'],r['policy'],r['condition']) for r in records},key=lambda x:(families.index(x[0]),x[1],order[x[3]],x[2]))
    indexed={}
    for scenario,controller,policy,condition in group_keys:
        rows=[r for r in records if (r['scenario'],r['controller'],r['policy'],r['condition'])==(scenario,controller,policy,condition)]
        g={'scenario':scenario,'controller':controller,'policy':policy,'method':controller+'__'+policy,
            'condition':condition,'arm':rows[0]['arm'],'wake_mJ':rows[0]['wake_mJ'],'startup_ms':rows[0]['startup_ms'],'n':len(rows)}
        for key in numeric:
            a=np.array([r[key] for r in rows if isinstance(r.get(key),(int,float)) and math.isfinite(r[key])],float)
            if len(a):g[key]={'n':len(a),'median':float(np.median(a)),'mean':float(np.mean(a)),'p05':float(np.quantile(a,.05)),'p95':float(np.quantile(a,.95)),'min':float(np.min(a)),'max':float(np.max(a))}
        g['final_hold_successes']=sum(r['final_band_success'] for r in rows);g['final_hold_rate']=g['final_hold_successes']/len(rows)
        groups.append(g);indexed[(scenario,controller,policy,condition)]={r['draw']:r for r in rows}
    for scenario in families:
        for controller in (protocol['primary_controller'],protocol['replication_controller']):
            for condition in protocol['conditions']:
                cid=condition['id'];aa=indexed.get((scenario,controller,'periodic_sleep',cid),{});bb=indexed.get((scenario,controller,'periodic2',cid),{})
                shared=sorted(set(aa)&set(bb))
                if shared:
                    if len(shared)!=len(aa) or len(shared)!=len(bb):raise RuntimeError('Unpaired sleep comparison')
                    delta=finite_delta(aa,bb,'rmse_mm',shared);saving=np.array([1.-aa[k]['electronics_energy_J']/bb[k]['electronics_energy_J'] for k in shared])
                    holds_a=sum(aa[k]['final_band_success'] for k in shared);holds_b=sum(bb[k]['final_band_success'] for k in shared);rate=(holds_a-holds_b)/len(shared)
                    e={'scenario':scenario,'controller':controller,'condition':cid,'arm':condition['arm'],'wake_mJ':condition['wake_mJ'],'startup_ms':condition['startup_ms'],
                        'candidate':'periodic_sleep','comparator':'periodic2','draws':len(shared),
                        'median_delta_rmse_mm':float(np.median(delta)),'p05_delta_rmse_mm':float(np.quantile(delta,.05)),'p95_delta_rmse_mm':float(np.quantile(delta,.95)),
                        'bootstrap_95_median_delta_rmse_mm':bootstrap_median(delta,protocol),'candidate_lower_rmse_draws':int(np.sum(delta<0)),
                        'median_paired_energy_saving_fraction':float(np.median(saving)),
                        'bootstrap_95_median_energy_saving_fraction':bootstrap_median(saving,protocol),
                        'p05_paired_energy_saving_fraction':float(np.quantile(saving,.05)),'p95_paired_energy_saving_fraction':float(np.quantile(saving,.95)),
                        'candidate_lower_energy_draws':int(np.sum(saving>0)),
                        'candidate_final_holds':holds_a,'comparator_final_holds':holds_b,'final_hold_rate_difference':rate}
                    for key in ('electronics_energy_J','max_abs_error_mm','sent_rate_Hz','delivered_rate_Hz','local_sent_gap_p95_s','local_deadline_exceedance_s','max_sensor_age_s'):
                        a=finite_delta(aa,bb,key,shared);e['median_delta_'+key]=float(np.median(a)) if len(a) else None
                    screen=protocol['analysis']['descriptive_energy_screen']
                    e['energy_screen_met']=bool(e['median_paired_energy_saving_fraction']>=screen['median_paired_energy_saving_min'] and e['median_delta_rmse_mm']<=screen['median_paired_rmse_penalty_mm_max'] and rate>=-screen['final_hold_rate_drop_max']-1.e-12)
                    effects.append(e)
                if cid=='baseline':continue
                for policy in protocol['policies']:
                    aa=indexed.get((scenario,controller,policy,cid),{});bb=indexed.get((scenario,controller,policy,'baseline'),{});shared=sorted(set(aa)&set(bb))
                    if not shared:continue
                    if len(shared)!=len(aa) or len(shared)!=len(bb):raise RuntimeError('Unpaired baseline comparison')
                    e={'scenario':scenario,'controller':controller,'policy':policy,'candidate_condition':cid,'baseline_condition':'baseline',
                        'arm':condition['arm'],'wake_mJ':condition['wake_mJ'],'startup_ms':condition['startup_ms'],'draws':len(shared)}
                    for key in ('electronics_energy_J','rmse_mm','sent_rate_Hz','delivered_rate_Hz','local_sent_gap_p95_s','max_sensor_age_s','boot_count','wake_failures_energy','boot_aborts','brownout_time_s'):
                        a=finite_delta(aa,bb,key,shared);name='energy_J' if key=='electronics_energy_J' else key
                        e['median_delta_'+name]=float(np.median(a)) if len(a) else None
                        if key in ('electronics_energy_J','rmse_mm'):e['bootstrap_95_median_delta_'+name]=bootstrap_median(a,protocol)
                    e['candidate_final_holds']=sum(aa[k]['final_band_success'] for k in shared);e['baseline_final_holds']=sum(bb[k]['final_band_success'] for k in shared)
                    e['final_hold_rate_difference']=(e['candidate_final_holds']-e['baseline_final_holds'])/len(shared);baseline_effects.append(e)
    across=[]
    if set(families)==set(protocol['families']):
        for controller in (protocol['primary_controller'],protocol['replication_controller']):
            for condition in protocol['conditions']:
                ee=[e for e in effects if e['controller']==controller and e['condition']==condition['id']]
                if len(ee)==len(families):across.append({'controller':controller,'condition':condition['id'],'families':len(ee),'energy_screen_met_in_all':all(e['energy_screen_met'] for e in ee),'energy_screen_families':[e['scenario'] for e in ee if e['energy_screen_met']]})
    return {'runs':len(records),'groups':groups,'paired_effects':effects,'baseline_effects':baseline_effects,'across_family_screens':across,
        'interpretation':protocol['study_classification'],'interval_scope':protocol['analysis']['interval_scope'],
        'decision_rule':protocol['analysis']['decision_rule']}

def write_csv(path,records):
    rows=[]
    for r in records:
        flat={k:v for k,v in r.items() if not isinstance(v,(dict,list))}
        flat.update({'actual_'+k:v for k,v in r.get('actual_parameters',{}).items()});rows.append(flat)
    columns=list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns);w.writeheader();w.writerows(rows)

def runtime_versions():
    versions={name:importlib.metadata.version(name) for name in ('numpy','scipy','osqp','matplotlib','reportlab')}
    return {'python':sys.version,'platform':platform.platform(),**versions}

def run_stage(stage,out,base,protocol,draws,workers):
    verify_core();directory=out/stage;directory.mkdir(parents=True,exist_ok=True);jobs=make_jobs(stage,base,protocol,draws)
    frozen={'status':'Frozen before this evaluation','design_date':protocol['design_date'],
        'execution_host_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'stage':stage,
        'planned_cases':len(jobs),'draws_per_family':draws if stage=='sensitivity' else 1,
        'source_sha256':source_hashes(),'configuration':base,'protocol':protocol,'runtime':runtime_versions()}
    path=directory/'freeze.json'
    if path.exists():
        old=json.loads(path.read_text())
        if any(old[k]!=frozen[k] for k in ('source_sha256','configuration','planned_cases')):
            raise RuntimeError('Frozen inputs changed. Choose a NEW output directory; existing cohort is preserved.')
    else:write_json(path,frozen)
    raw=directory/'runs.jsonl';records=records_from_file(raw);by_id={r['case_id']:r for r in records}
    if len(by_id)!=len(records):raise RuntimeError('Duplicate checkpoint case ID')
    expected={j['case_id']:j for j in jobs}
    if not set(by_id)<=set(expected):raise RuntimeError('Checkpoint contains unexpected cases')
    pending=[j for j in jobs if j['case_id'] not in by_id];start=time.perf_counter()
    print(f'{stage}: {len(jobs)} planned, {len(records)} checkpointed, {workers} workers',flush=True)
    def accept(result):
        record,trace=result;save_trace(directory/'traces',record,trace)
        with raw.open('a') as f:f.write(json.dumps(clean(record),allow_nan=False)+'\n')
        records.append(record)
        if len(records)%28==0 or len(records)==len(jobs):print(f'{stage}: {len(records)}/{len(jobs)} complete; {time.perf_counter()-start:.1f}s',flush=True)
    if workers==1:
        for job in pending:accept(evaluate(job))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures={pool.submit(evaluate,j):j for j in pending}
            for future in as_completed(futures):
                try:accept(future.result())
                except Exception:
                    for other in futures:other.cancel()
                    raise
    if len(records)!=len(jobs):raise RuntimeError('Incomplete cohort')
    job_order={j['case_id']:i for i,j in enumerate(jobs)};records.sort(key=lambda r:job_order[r['case_id']])
    families=[protocol['reference_stage']['family']] if stage=='reference' else protocol['families'];pairing=[]
    for scenario in families:
        for draw in sorted({r['draw'] for r in records if r['scenario']==scenario}):
            rr=[r for r in records if r['scenario']==scenario and r['draw']==draw]
            jj=[j for j in jobs if j['scenario']==scenario and j['draw']==draw]
            if {r['case_id'] for r in rr}!={j['case_id'] for j in jj}:raise RuntimeError('Incomplete paired world')
            signatures={r['world_signature'] for r in rr}
            if len(signatures)!=1:raise RuntimeError('Conditions did not share the same exogenous world')
            if len({json.dumps(r['nuisance_parameters'],sort_keys=True) for r in rr})!=1:raise RuntimeError('Nuisance parameters changed within a paired world')
            for r in rr:
                if r['actual_parameters']!=expected[r['case_id']]['actual_parameters']:raise RuntimeError('Actual parameter record mismatch')
            pairing.append({'scenario':scenario,'draw':draw,'world_signature':next(iter(signatures)),
                'cases':len(rr),'conditions':len({r['condition'] for r in rr}),
                'nuisance_sha256':hashlib.sha256(json.dumps(rr[0]['nuisance_parameters'],sort_keys=True).encode()).hexdigest()})
    result=summarise(records,protocol);result.update({'complete':True,'stage':stage,'draws_per_family':frozen['draws_per_family'],
        'paired_worlds':len(pairing),'configuration':base,'source_sha256':frozen['source_sha256'],
        'elapsed_this_invocation_s':time.perf_counter()-start,'representative_trace_selection':protocol['trace_selection']})
    write_json(directory/'summary.json',result);write_csv(directory/'metrics.csv',records);write_json(directory/'pairing.json',pairing)
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--stage',choices=['reference','sensitivity','all'],default='all');ap.add_argument('--out',type=Path,default=ROOT/'results')
    ap.add_argument('--draws',type=int);ap.add_argument('--quick',action='store_true');ap.add_argument('--workers',type=int,default=2)
    args=ap.parse_args();protocol=json.loads((ROOT/'protocol.json').read_text());base=configuration()
    draws=args.draws if args.draws is not None else protocol['quick_draws_per_family' if args.quick else 'draws_per_family']
    if draws<1 or args.workers<1:ap.error('Positive draws and worker count required')
    out=args.out.resolve()
    if args.quick and out==ROOT/'results':out=ROOT/'reproductions'/'quick'/'results'
    stages=['reference','sensitivity'] if args.stage=='all' else [args.stage]
    total=sum(run_stage(stage,out,base,protocol,draws,args.workers)['runs'] for stage in stages)
    print(f'Completed {total} navigation cases in {out}',flush=True)

if __name__=='__main__':main()
