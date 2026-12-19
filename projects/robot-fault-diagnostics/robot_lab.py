"""Offline warehouse robot telemetry simulator and evidence-based triage. No robot I/O."""
import argparse,csv,json,math,random,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CASES=('normal','network','can_bus','localisation','tower','configuration','mission','drive','mixed','unknown')
KNOWN=CASES[1:8]
ONSET=25
END=85
DURATION=110
TRAIN=range(12)
HOLDOUT=range(1000,1030)
FIELDS=['t','x_m','y_m','cmd_mps','wheel_mps','motor_a','wifi_dbm','rtt_ms','link_age_s','can_age_s','can_errors','scan_age_s','pose_residual_m','map_version','expected_map','tower_cmd_m','tower_encoder_m','tower_current_a','release','approved_release','speed_limit','approved_speed','mission_age_s','mission_ack','mission_state']

def simulate(case,seed):
    rng=random.Random(seed); x=y=theta=0.; tower=0.5; log=[]; can_errors=0
    severity=rng.uniform(.85,1.25); onset=ONSET+rng.randint(-3,3)
    for t in range(DURATION):
        active=onset<=t<END; faults=({'network','can_bus'} if case=='mixed' else {case}) if active else set()
        cmd=.55 if t%30<24 else .25; turn=.16 if t%30>=24 else 0.
        target=1.8 if t%20<10 else .5; tower+=max(-.22,min(.22,target-tower)) if 'tower' not in faults else .01*(target-tower)
        wheel=cmd+rng.gauss(0,.018); motor=2.4+cmd*2+rng.gauss(0,.15)
        if 'drive' in faults: wheel*=.3; motor+=5*severity
        if 'can_bus' in faults: wheel*=.2; can_errors+=rng.randint(2,5)
        wifi=-56+rng.gauss(0,4); rtt=max(5,25+rng.gauss(0,7)); link_age=.15; can_age=.08; scan_age=.1; residual=abs(rng.gauss(.07,.028)); map_version='m17'; tower_current=1.5+abs(target-tower)+rng.gauss(0,.1); release='2.4.1'; speed=.75; mission_ack=1; mission_state='RUNNING'; mission_age=.2
        if 'network' in faults: wifi-=28*severity; rtt+=250*severity; link_age=4*severity; mission_ack=0; mission_age=8*severity
        if 'can_bus' in faults: can_age=3*severity
        if 'localisation' in faults: residual+=.75*severity; map_version='m16' if seed%3==0 else 'm17'; scan_age=2.5 if seed%3==1 else .1
        if 'tower' in faults: tower_current+=4*severity
        if 'configuration' in faults: release='2.5.0'; speed=.20; wheel=min(wheel,speed); mission_age=6; mission_ack=0
        if 'mission' in faults: mission_ack=0; mission_age=10*severity; mission_state='WAITING_ACK'
        if 'unknown' in faults: mission_state='ABORTED'; mission_ack=0; mission_age=.2
        theta+=turn; x+=wheel*math.cos(theta); y+=wheel*math.sin(theta)
        vals=[t,x,y,cmd,wheel,motor,wifi,rtt,link_age,can_age,can_errors,scan_age,residual,map_version,'m17',target,tower,tower_current,release,'2.4.1',speed,.75,mission_age,mission_ack,mission_state]
        log.append(dict(zip(FIELDS,vals)))
    return log,onset

# Thresholds fixed before the held-out campaign. Rules deliberately permit multiple hypotheses.
def evidence(row,prev):
    e={}
    if row['link_age_s']>2 and (row['rtt_ms']>150 or row['wifi_dbm']<-76): e['network']='stale link + RTT/RSSI degradation'
    if row['can_age_s']>1 and row['can_errors']>prev['can_errors']: e['can_bus']='stale CAN heartbeat + rising error counter'
    if row['pose_residual_m']>.45 or row['map_version']!=row['expected_map'] or row['scan_age_s']>1: e['localisation']='pose residual, map ID or scan freshness'
    if row['tower_current_a']>4 and abs(row['tower_cmd_m']-row['tower_encoder_m'])>.35: e['tower']='tower tracking error + elevated current'
    if row['release']!=row['approved_release'] and abs(row['speed_limit']-row['approved_speed'])>.1: e['configuration']='release and parameter differ from approved baseline'
    if row['mission_ack']==0 and row['mission_age_s']>3 and not any(k in e for k in ('network','configuration','can_bus')): e['mission']='missing mission acknowledgement with healthy upstream checks'
    if abs(row['cmd_mps']-row['wheel_mps'])>.15 and row['motor_a']>6 and 'can_bus' not in e and 'configuration' not in e: e['drive']='velocity tracking error + elevated motor current'
    if row['mission_state']=='ABORTED' and not e: e['unknown']='aborted mission without sufficient root-cause evidence'
    return e

def triage(log):
    streak={c:0 for c in (*KNOWN,'unknown')}; quiet=0; active=set(); events=[]
    for i,row in enumerate(log):
        e=evidence(row,log[max(0,i-1)])
        for k in streak:
            streak[k]=streak[k]+1 if k in e else 0
            if streak[k]>=3 and k not in active:
                active.add(k); events.append({'t':row['t'],'event':'raise','hypothesis':k,'evidence':e[k]})
        # A stalled actuator may temporarily have zero tracking error.
        # Require current to return to normal before clearing a tower incident.
        healthy=not e and not ('tower' in active and row['tower_current_a']>4)
        quiet=quiet+1 if healthy else 0
        if active and quiet>=5:
            events.append({'t':row['t'],'event':'clear','hypothesis':'+'.join(sorted(active)),'evidence':'five consecutive clean samples; virtual recovery only'}); active.clear()
    return events

def evaluate(case,seed):
    log,onset=simulate(case,seed); events=triage(log); raised=[e for e in events if e['event']=='raise']; during=[e for e in raised if onset<=e['t']<END]; predicted={e['hypothesis'] for e in during}; expected=set() if case=='normal' else {'network','can_bus'} if case=='mixed' else {case}
    false=[e for e in raised if not onset<=e['t']<END]; clear=[e for e in events if e['event']=='clear' and e['t']>=END]; delay=max((next((e['t']-onset for e in during if e['hypothesis']==k),999) for k in expected),default=0)
    passed=predicted==expected and not false and not any(e['event']=='clear' and e['t']<END for e in events) and (not expected or (delay<=15 and bool(clear) and clear[-1]['t']-END<=15))
    return {'case':case,'seed':seed,'onset_s':onset,'predicted':'+'.join(sorted(predicted)) or 'normal','delay_s':delay if expected else '', 'recovery_s':clear[-1]['t']-END if clear else '', 'pass':passed},log,events

def csv_write(path,rows):
    with open(path,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def read_telemetry(path):
    strings={'map_version','expected_map','release','approved_release','mission_state'}
    with open(path,newline='') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or set(reader.fieldnames)!=set(FIELDS): raise ValueError('Telemetry schema mismatch')
        log=[{k:(v if k in strings else float(v)) for k,v in row.items()} for row in reader]
    if not log or any(not math.isfinite(v) for row in log for v in row.values() if isinstance(v,float)): raise ValueError('Empty or non-finite telemetry')
    if any(b['t']-a['t']!=1 for a,b in zip(log,log[1:])): raise ValueError('Expected ordered 1-second samples; escalate gaps')
    return log

def run():
    out=ROOT/'results';out.mkdir(exist_ok=True); rows=[]
    for case in CASES:
        for seed in HOLDOUT:
            r,log,events=evaluate(case,seed); rows.append(r)
            if seed==1000:
                csv_write(out/f'{case}_telemetry.csv',log); (out/f'{case}_events.json').write_text(json.dumps(events,indent=2))
    csv_write(out/'heldout_trials.csv',rows)
    summary=[]
    for case in CASES:
        sub=[r for r in rows if r['case']==case]; delays=[r['delay_s'] for r in sub if r['pass'] and r['delay_s']!='']; recovery=[r['recovery_s'] for r in sub if r['recovery_s']!='']
        summary.append({'case':case,'passed':sum(r['pass'] for r in sub),'trials':len(sub),'median_detection_s':statistics.median(delays) if delays else '', 'max_detection_s':max(delays) if delays else '', 'median_recovery_s':statistics.median(recovery) if recovery else ''})
    csv_write(out/'summary.csv',summary); print(json.dumps({'passed':sum(r['pass'] for r in rows),'total':len(rows),'by_case':summary},indent=2))
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--case',choices=CASES); p.add_argument('--seed',type=int,default=1000); p.add_argument('--replay',type=Path); args=p.parse_args()
    if args.replay:
        print(json.dumps(triage(read_telemetry(args.replay)),indent=2))
    elif args.case:
        r,_,events=evaluate(args.case,args.seed); print(json.dumps({'result':r,'events':events},indent=2))
    else: run()
