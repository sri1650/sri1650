"""Build the v0.4 controlled sensitivity report from frozen completed results."""
from __future__ import annotations
import argparse,base64,csv,gzip,hashlib,json,math
from pathlib import Path
from xml.sax.saxutils import escape
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle,getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak

ROOT=Path(__file__).resolve().parent
LABELS={'nominal':'Aligned reference conditions','marginal_long':'Prolonged marginal power','power_radio':'Power and radio loss'}
SHORT={'nominal':'Aligned','marginal_long':'Marginal power','power_radio':'Power + radio'}
POLICIES=('periodic2','periodic_sleep');NAMES={'periodic2':'Awake periodic','periodic_sleep':'Periodic sleep','fixed20':'Fixed 20 Hz'}
COLORS={'periodic2':'#587e9a','periodic_sleep':'#00877c','fixed20':'#9c7ba7'}

def read(p):return json.loads(p.read_text())
def rows(p):return [json.loads(s) for s in p.read_text().splitlines() if s.strip()]
def clean(v):
    if isinstance(v,dict):return {str(k):clean(x) for k,x in v.items()}
    if isinstance(v,(tuple,list,np.ndarray)):return [clean(x) for x in v]
    if isinstance(v,(bool,np.bool_)):return bool(v)
    if isinstance(v,(int,np.integer)):return int(v)
    if isinstance(v,(float,np.floating)):return float(v) if math.isfinite(v) else None
    return v
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(clean(v),indent=2,allow_nan=False)+'\n')
def fmt(v,n=2):return f'{v:.{n}f}' if isinstance(v,(int,float)) and math.isfinite(v) else 'n/a'
def condition_name(c):return '1 mJ / 50 ms baseline' if c['id']=='baseline' else (f'{c["wake_mJ"]:g} mJ wake' if c['arm']=='wake' else f'{c["startup_ms"]:g} ms startup')
def group(d,s,c,p,controller='pid'):return next(g for g in d['sensitivity']['groups'] if (g['scenario'],g['condition'],g['policy'],g['controller'])==(s,c,p,controller))
def effect(d,s,c,controller='pid'):return next(e for e in d['sensitivity']['paired_effects'] if (e['scenario'],e['condition'],e['controller'])==(s,c,controller))
def ref(d,c,p='periodic_sleep'):return next(r for r in d['reference_rows'] if r['condition']==c and r['policy']==p)
def arm_conditions(d,arm):return sorted([c for c in d['protocol']['conditions'] if c['arm']==arm or c['id']=='baseline'],key=lambda c:c['wake_mJ'] if arm=='wake' else c['startup_ms'])

def load(folder):
    result=folder/'results';reference=read(result/'reference/summary.json');sensitivity=read(result/'sensitivity/summary.json')
    if not reference.get('complete') or not sensitivity.get('complete'):raise RuntimeError('Both stages must be complete')
    rr=rows(result/'reference/runs.jsonl');ss=rows(result/'sensitivity/runs.jsonl')
    if len(rr)!=reference['runs'] or len(ss)!=sensitivity['runs']:raise RuntimeError('Record count mismatch')
    freeze=read(result/'sensitivity/freeze.json');traces={}
    for path in sorted((result/'sensitivity/traces').glob('*.csv.gz')):
        scenario,condition,controller,policy=path.name.removesuffix('.csv.gz').split('__')
        if controller!='pid':raise RuntimeError('Unexpected trace controller')
        with gzip.open(path,'rt') as f:a=np.genfromtxt(f,delimiter=',',names=True)
        traces.setdefault(scenario,{}).setdefault(condition,{})[policy]={key:a[key] for key in a.dtype.names}
    if sum(len(policies) for sc in traces.values() for policies in sc.values())!=30:raise RuntimeError('Missing preselected traces')
    return {'reference':reference,'sensitivity':sensitivity,'reference_rows':rr,'sensitivity_rows':ss,'all_rows':rr+ss,'traces':traces,
        'protocol':freeze['protocol'],'config':freeze['configuration'],'predictions':read(result/'predictions.json'),'verification':read(result/'verification.json')}

def figures(d,folder):
    folder.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'text.color':'#17394e','axes.labelcolor':'#254b62','axes.edgecolor':'#bed0da','axes.spines.top':False,'axes.spines.right':False,'grid.color':'#dce7ee','figure.facecolor':'white','savefig.facecolor':'white'})
    def save(fig,name):fig.savefig(folder/(name+'.png'),dpi=180,bbox_inches='tight');fig.savefig(folder/(name+'.svg'),bbox_inches='tight');plt.close(fig)
    pred=d['predictions'];inputs=pred['nominal_inputs'];awake=inputs['awake_power_mW']+inputs['nominal_rate_Hz']*inputs['packet_energy_mJ'];limit=pred['admission_domain']['wake_mJ_must_be_strictly_less_than'];cross=pred['break_even']['ideal_equal_demand_wake_mJ'];margin=pred['break_even']['ideal_ten_percent_saving_wake_mJ']
    fig,ax=plt.subplots(figsize=(10.5,4.8));x=np.linspace(0,12,241);y=inputs['sleep_power_mW']+inputs['nominal_rate_Hz']*(x+inputs['packet_energy_mJ']+(inputs['awake_power_mW']-inputs['sleep_power_mW'])*inputs['nominal_startup_ms']/1000)
    ax.plot(x[x<limit],y[x<limit],color='#00877c',lw=2,label='Ideal 2 Hz sleeping cycle');ax.plot(x[x>=limit],y[x>=limit],color='#00877c',lw=2,ls=':',label='Analytical extrapolation only');ax.axvspan(limit,12,color='#f5e3d6',alpha=.7,label='Outside dynamic wake domain');ax.axhline(awake,color='#587e9a',lw=1.4,label='Awake 2 Hz cycle');ax.axhline(.9*awake,color='#b58b42',lw=1,ls='--',label='10% energy-saving threshold');cc=arm_conditions(d,'wake');ax.scatter([c['wake_mJ'] for c in cc],[1000*ref(d,c['id'])['electronics_energy_J']/40 for c in cc],color='#17394e',s=30,zorder=4,label='Healthy simulation: episode energy / 40 s')
    ax.axvline(margin,color='#b58b42',ls='--',lw=1);ax.annotate(f'10% boundary\n{margin:.3f} mJ',xy=(margin,.9*awake),xytext=(6,12),arrowprops={'arrowstyle':'-','color':'#8b754d'},fontsize=9);ax.annotate(f'Equal power {cross:.3f} mJ\noutside the engine domain',xy=(cross,awake),xytext=(6.1,32),arrowprops={'arrowstyle':'-','color':'#8b754d'},fontsize=9)
    ax.set(xlabel='Actual wake energy (mJ); startup fixed at 50 ms',ylabel='Electronics demand (mW)',xlim=(0,12),ylim=(0,38));ax.grid();ax.legend(fontsize=8,frameon=False,loc='upper left',ncol=2);fig.suptitle('A useful saving can disappear before equal power',x=.08,ha='left',fontsize=15,fontweight='bold');fig.text(.08,.005,'Nominal illustrative costs. Finite 40 s episodes include 81 packets and 80 wakes; they differ slightly from asymptotic cycles.',fontsize=8);fig.tight_layout(rect=[0,.04,1,.94]);save(fig,'wake_budget')

    cc=arm_conditions(d,'startup');pr=pred['startup_sweep'];xx=[c['startup_ms'] for c in cc]
    fig,axes=plt.subplots(1,2,figsize=(11.3,4.5));axes[0].plot(xx,[r['average_power_mW'] for r in pr],'--',color='#b58b42',label='Ideal planner maintaining 2 Hz');axes[0].plot(xx,[r['frozen_lead_asymptotic_power_mW'] for r in pr],'-',color='#00877c',label='Frozen 50 ms wake lead');axes[0].scatter(xx,[1000*ref(d,c['id'])['electronics_energy_J']/40 for c in cc],color='#17394e',s=26,label='Healthy finite-episode simulation');axes[0].set_ylabel('Electronics demand (mW)');axes[0].legend(fontsize=8,frameon=False)
    axes[1].plot(xx,[r['frozen_lead_send_gap_s'] for r in pr],'-',color='#00877c',label='Predicted complete send gap');axes[1].scatter(xx,[ref(d,c['id'])['local_sent_gap_p95_s'] for c in cc],color='#17394e',s=26,label='Simulation complete-gap 95th percentile');axes[1].axhline(.5,color='#b58b42',ls='--',lw=1,label='Nominal 2 Hz interval');axes[1].set_ylabel('Paid-send interval (s)');axes[1].legend(fontsize=8,frameon=False)
    for ax in axes:ax.set_xlabel('Actual startup time (ms)');ax.set_xticks(xx);ax.grid()
    fig.suptitle('Slow startup changes the amount of useful sensing',x=.07,ha='left',fontsize=15,fontweight='bold');fig.text(.07,.005,'At 25 ms the early completion is followed by awake waiting. Longer startup stretches the actual send interval.',fontsize=8);fig.tight_layout(rect=[0,.04,1,.94]);save(fig,'startup_budget')

    for arm in ('wake','startup'):
        cc=arm_conditions(d,arm);xx=np.array([c['wake_mJ'] if arm=='wake' else c['startup_ms'] for c in cc]);fig,axes=plt.subplots(2,3,figsize=(11.7,6.4))
        for col,scenario in enumerate(d['protocol']['families']):
            ee=[effect(d,scenario,c['id']) for c in cc]
            for row,key,cikey,scale,threshold in [(0,'median_paired_energy_saving_fraction','bootstrap_95_median_energy_saving_fraction',100,10),(1,'median_delta_rmse_mm','bootstrap_95_median_delta_rmse_mm',1,.5)]:
                ax=axes[row,col]
                for x,e in zip(xx,ee):
                    val=e[key]*scale;ci=np.array(e[cikey])*scale;color='#00877c' if e['energy_screen_met'] else '#8a6470';ax.errorbar(x,val,yerr=np.maximum(0,np.array([[val-ci[0]],[ci[1]-val]])),fmt='o',capsize=3,ms=5,color=color)
                ax.plot(xx,[e[key]*scale for e in ee],lw=.8,color='#b2c4cc',zorder=0);ax.axhline(threshold,color='#b58b42',ls='--',lw=1);ax.axhline(0,color='#bccbd4',lw=.7);ax.grid(axis='y');ax.set_xticks(xx);ax.tick_params(axis='x',labelsize=8)
                if row==0:ax.set_title(SHORT[scenario],fontsize=12);ax.tick_params(labelbottom=False)
                else:ax.set_xlabel('Wake energy (mJ)' if arm=='wake' else 'Startup (ms)')
        axes[0,0].set_ylabel('Paired median energy saving (%)');axes[1,0].set_ylabel('Paired median RMSE change (mm)')
        fig.suptitle(('Wake energy' if arm=='wake' else 'Startup time')+' sensitivity: observer PID, matched hardware',x=.07,ha='left',fontsize=15,fontweight='bold');fig.text(.07,.005,'Bootstrap 95% intervals across synthetic draws. Green points meet all three energy-screen criteria; muted points do not. No threshold is interpolated.',fontsize=8);fig.tight_layout(rect=[0,.045,1,.93]);save(fig,arm+'_tradeoffs')

    cc=arm_conditions(d,'startup');xx=[c['startup_ms'] for c in cc];fig,axes=plt.subplots(2,3,figsize=(11.7,6))
    for col,s in enumerate(d['protocol']['families']):
        for p in POLICIES:
            gg=[group(d,s,c['id'],p) for c in cc];axes[0,col].plot(xx,[g['delivered_rate_Hz']['median'] for g in gg],'-o',color=COLORS[p],label=NAMES[p],ms=4);axes[1,col].plot(xx,[100*g['final_hold_rate'] for g in gg],'-o',color=COLORS[p],ms=4)
        axes[0,col].set_title(SHORT[s]);axes[1,col].set_ylim(-5,105)
        for row in (0,1):axes[row,col].set_xticks(xx);axes[row,col].tick_params(axis='x',labelsize=8);axes[row,col].grid()
        axes[0,col].tick_params(labelbottom=False);axes[1,col].set_xlabel('Actual startup (ms)')
    axes[0,0].legend(fontsize=8,frameon=False);axes[0,0].set_ylabel('Median received count / 40 s');axes[1,0].set_ylabel('Final holding (%)');fig.suptitle('Pair the energy result with information and task completion',x=.07,ha='left',fontsize=15,fontweight='bold');fig.text(.07,.005,'Received packets count only if they arrive by 40 s. Terminal paid sends may arrive later; local cadence does not guarantee delivery.',fontsize=8);fig.tight_layout(rect=[0,.04,1,.93]);save(fig,'cadence_and_holding')

    tt=d['traces']['power_radio']['startup_400'];sl=tt['periodic_sleep'];fig,axes=plt.subplots(4,1,figsize=(11.3,7.6),sharex=True,gridspec_kw={'height_ratios':[1.3,1,1,.7]})
    axes[0].plot(sl['time_s'],sl['target_m']*1000,'--',color='#17394e',label='Original target',lw=1)
    for p in POLICIES:
        tr=tt[p];axes[0].plot(tr['time_s'],tr['position_m']*1000,color=COLORS[p],lw=1.4,label=NAMES[p]);axes[1].plot(tr['time_s'],tr['sensor_age_s'],color=COLORS[p],lw=1.1);axes[2].plot(tr['time_s'],tr['energy_J']*1000,color=COLORS[p],lw=1.1)
    axes[1].plot(sl['time_s'],sl['local_sent_age_s'],color='#bb6156',ls='--',lw=1,label='Local age, sleeping');axes[1].legend(fontsize=8,frameon=False);axes[3].step(sl['time_s'],sl['mode'],where='post',color='#00877c',lw=1);axes[0].set_ylabel('Position (mm)');axes[1].set_ylabel('Feedback age (s)');axes[2].set_ylabel('Stored energy (mJ)');axes[3].set_yticks([0,1,2,3],['Awake','Startup','Sleep','Unavailable']);axes[3].tick_params(axis='y',labelsize=8);axes[3].set_xlabel('Time (s)');axes[0].legend(ncol=3,fontsize=8,frameon=False)
    for ax in axes:ax.grid();ax.set_xlim(0,40)
    fig.suptitle('Power + radio loss, 400 ms startup: preselected draw zero',x=.08,ha='left',fontsize=14,fontweight='bold');fig.text(.08,.005,'Matched hardware and world. Age curves: accepted age, plus the sleeping policy\'s local sent age. Mode: sleeping policy only.',fontsize=8);fig.tight_layout(rect=[0,.04,1,.94]);save(fig,'trace_power_radio_startup400')

    pp=[r for r in pred['phase_reserve_examples'] if r['condition'] in ('baseline','wake_10','startup_400')];fig,ax=plt.subplots(figsize=(9.8,3.5));values=[r['required_wake_to_send_mJ_at_zero_harvest'] for r in pp];bars=ax.bar(np.arange(3),values,color=['#00877c','#bb6156','#c19039'],width=.58);ax.axhline(limit,color='#587e9a',lw=1.5,ls='--',label='Restart-to-floor reserve: 11 mJ');ax.set_xticks(range(3),['1 mJ / 50 ms','10 mJ / 50 ms','1 mJ / 400 ms']);ax.set_ylabel('Wake-to-send requirement (mJ)');ax.set_ylim(0,max(values)*1.23);ax.grid(axis='y');ax.set_axisbelow(True);ax.legend(frameon=False,fontsize=9)
    for bar,v in zip(bars,values):ax.text(bar.get_x()+bar.get_width()/2,v+.2,f'{v:.2f}',ha='center',fontsize=10)
    fig.suptitle('Being admitted to wake is not enough to complete a packet',x=.08,ha='left',fontsize=14,fontweight='bold');fig.text(.08,.005,'Analytical phase example: begin exactly at restart voltage, with zero harvest until the candidate send. The reference episode instead starts full at 3.3 V.',fontsize=8);fig.tight_layout(rect=[0,.05,1,.9]);save(fig,'phase_reserve')

def release_findings(d):
    r=d['all_rows'];reference_by={(x['condition'],x['policy']):x for x in d['reference_rows']};predicted=d['predictions']['healthy_reference'];cost_fields=['electronics_energy_J','wake_energy_J','packet_energy_J','awake_energy_J','boot_idle_energy_J','sleep_energy_J'];errors=[]
    for p in predicted:
        actual=reference_by[(p['condition'],p['policy'])]
        for k in cost_fields:errors.append(abs(actual[k]-p[k]))
    return {'experiment_version':'0.4','engine_version':'0.3 unchanged','navigation_runs':len(r),'reference_runs':len(d['reference_rows']),'sensitivity_runs':len(d['sensitivity_rows']),'shared_sensitivity_worlds':d['sensitivity']['paired_worlds'],'selected_traces':30,
        'draws_per_family':len({x['draw'] for x in d['sensitivity_rows'] if x['scenario']==d['protocol']['families'][0]}),
        'primary_pid_runs':sum(x['controller']=='pid' and x['policy'] in POLICIES for x in d['sensitivity_rows']),
        'selected_mpc_runs':sum(x['controller']=='mpc' and x['policy'] in POLICIES for x in d['sensitivity_rows']),
        'fixed20_context_runs':sum(x['policy']=='fixed20' for x in d['sensitivity_rows']),
        'healthy_max_component_energy_prediction_error_J':max(errors),'baseline_sleep_energy_J':ref(d,'baseline')['electronics_energy_J'],'double_wake_sleep_energy_J':ref(d,'wake_2')['electronics_energy_J'],'double_wake_finite_increment_J':ref(d,'wake_2')['electronics_energy_J']-ref(d,'baseline')['electronics_energy_J'],
        'healthy_10mJ_energy_saving_fraction':1-ref(d,'wake_10')['electronics_energy_J']/ref(d,'wake_10','periodic2')['electronics_energy_J'],
        'all_family_screens':d['sensitivity']['across_family_screens'],'max_energy_balance_residual_J':max(x['max_energy_balance_residual_J'] for x in r),
        'solver_calls':sum(x['solver_calls'] for x in r),'solver_failures':sum(x['solver_failures'] for x in r),'solver_deadline_misses':sum(x['solver_deadline_misses'] for x in r),
        'force_limit_violations':sum(x['force_limit_violations'] for x in r),'force_slew_violations':sum(x['force_slew_violations'] for x in r),'automated_checks':d['verification']['tests_run'],
        'scope':'Exploratory one-factor sensitivity in reused illustrative world generators; new draws, no retuned controller or new hardware evidence'}

def summary(d,out,f):
    lines=['# Capsule v0.4: wake cost, startup and useful feedback','',f'9 December 2026. {f["navigation_runs"]:,} completed simulations: {f["reference_runs"]} healthy reference runs and {f["sensitivity_runs"]:,} sensitivity/context runs over {f["shared_sensitivity_worlds"]} matched worlds. The numerical v0.3 engine and default configuration remain byte-identical.','',
        '## Findings with direct reference checks','',f'- Doubling wake energy from 1 to 2 mJ increased healthy 40 s sleeping consumption from {f["baseline_sleep_energy_J"]:.4f} J to {f["double_wake_sleep_energy_J"]:.4f} J: {f["double_wake_finite_increment_J"]:.4f} J, as predicted for 80 wakes.',
        f'- At 10 mJ wake energy, the healthy finite episode saved {100*f["healthy_10mJ_energy_saving_fraction"]:.2f}% versus awake periodic sensing. This loses the 10% energy margin while still potentially using less energy than awake operation.',
        '- The nominal ideal 10% energy-saving boundary is 9.655 mJ (9.6535 mJ for the finite 40 s reference). Equal demand occurs at 11.025 mJ, outside the unchanged strict 11 mJ wake domain. That equal-demand point and 12 mJ are analytical-only.',
        '- Actual startup 25 ms and 50 ms have equal healthy total consumption and send cadence: the earlier completion waits awake for the 50 ms clock. Slower startup changes actual measurement frequency.',
        '', '## Healthy startup comparison','', '| Actual startup | Finite electronics energy | Paid packets | 95th complete send gap | Asymptotic predicted rate |','|---:|---:|---:|---:|---:|']
    for c in arm_conditions(d,'startup'):
        r=ref(d,c['id']);pred=next(x for x in d['predictions']['startup_sweep'] if x['condition']==c['id']);lines.append(f'| {c["startup_ms"]:g} ms | {r["electronics_energy_J"]:.4f} J | {r["packets_sent"]} | {r["local_sent_gap_p95_s"]:.2f} s | {pred["frozen_lead_asymptotic_sent_rate_Hz"]:.3f} Hz |')
    borderline=effect(d,'power_radio','wake_10');slow=effect(d,'power_radio','startup_400')
    lines+=['','## Two limits exposed by the uncertain-condition study','',
        f'At 10 mJ wake energy, the power/radio group had a {100*borderline["median_paired_energy_saving_fraction"]:.2f}% median paired saving, with a 95% bootstrap interval of {100*borderline["bootstrap_95_median_energy_saving_fraction"][0]:.2f}–{100*borderline["bootstrap_95_median_energy_saving_fraction"][1]:.2f}%. The screen uses a point estimate; an interval spanning 10% does not establish saving confidently above that margin.',
        f'At 400 ms startup in the same generator, periodic sleep saved {100*slow["median_paired_energy_saving_fraction"]:.2f}% energy but changed median paired RMSE by {slow["median_delta_rmse_mm"]:+.3f} mm. Final holding was {slow["candidate_final_holds"]}/{slow["draws"]} sleeping versus {slow["comparator_final_holds"]}/{slow["draws"]} awake. Resource saving and feedback quality must remain separate conclusions.',
        '','Finite counts include the initial and terminal events; divide by 40 s only for an episode count rate. Reciprocal complete gaps describe the steady cadence. The analytical timing-aware fixed 2 Hz formula is a different reference from the experiment\'s frozen 50 ms wake lead.','',
        '## Observer PID: all tested conditions','', '| Family | Actual condition | Median paired energy saving | Median paired RMSE change | Final holds sleep / awake | Combined screen |','|---|---|---:|---:|---|---|']
    by={c['id']:c for c in d['protocol']['conditions']}
    for e in d['sensitivity']['paired_effects']:
        if e['controller']!='pid':continue
        lines.append(f'| {LABELS[e["scenario"]]} | {condition_name(by[e["condition"]])} | {100*e["median_paired_energy_saving_fraction"]:.1f}% | {e["median_delta_rmse_mm"]:+.3f} mm | {e["candidate_final_holds"]}/{e["draws"]} ; {e["comparator_final_holds"]}/{e["draws"]} | {"Met" if e["energy_screen_met"] else "Not met"} |')
    lines+=['','The combined screen requires median paired saving ≥10%, median paired RMSE penalty ≤0.5 mm, and a final-holding-rate drop ≤5 percentage points. It is a descriptive engineering choice. The passing grid points do not define a universal or interpolated threshold. A relative screen can pass when both methods fail the task; holding counts remain essential.','',
        '## Selected MPC replication','', '| Family | Condition | Energy saving | RMSE change | Sleep / awake holds | Screen |','|---|---|---:|---:|---|---|']
    for e in d['sensitivity']['paired_effects']:
        if e['controller']!='mpc':continue
        lines.append(f'| {LABELS[e["scenario"]]} | {condition_name(by[e["condition"]])} | {100*e["median_paired_energy_saving_fraction"]:.1f}% | {e["median_delta_rmse_mm"]:+.3f} mm | {e["candidate_final_holds"]}/{e["draws"]} ; {e["comparator_final_holds"]}/{e["draws"]} | {"Met" if e["energy_screen_met"] else "Not met"} |')
    lines+=['','MPC was evaluated at the shared baseline, 10 mJ wake and 400 ms startup only. Fixed20 appears as baseline context only. Neither is a full sensitivity sweep.','',
        '## Scientific interpretation','',
        'The wake-energy arm changes the additional transition debit while keeping 50 ms actual startup. The startup arm changes actual startup at 1 mJ wake while nominal planner lead remains 50 ms. Nuisance parameters and world arrays are fixed within a draw across every condition. The comparator has the same actual hardware costs, including any cost of automatic brownout recovery.',
        '', 'The experiment explores previously seen scenario generators with new draws. It does not establish a new controller, a general hardware operating limit or clinical validity. Nominal awake/sleep/packet costs, force model, storage and coupling remain illustrative. There is no receiver acknowledgement link.',
        '', 'At exactly restart voltage with zero harvest, a 10 mJ wake plus nominal boot and packet needs 12.45 mJ while the restart-to-floor reserve is 11 mJ. Admission alone therefore does not guarantee useful work. The healthy reference starts full at 3.3 V, a different state.',
        '', '## Verification','',f'- {f["automated_checks"]} targeted checks passed; core/configuration provenance checked.',f'- Maximum healthy component-energy prediction error: {f["healthy_max_component_energy_prediction_error_J"]:.3e} J.',f'- Maximum event energy-balance residual: {f["max_energy_balance_residual_J"]:.3e} J.',f'- Force/command-increment violations: {f["force_limit_violations"]}/{f["force_slew_violations"]}.',f'- Optimizer calls: {f["solver_calls"]:,}; numerical failures: {f["solver_failures"]}; recorded 50 ms deadline overruns: {f["solver_deadline_misses"]}. Offline host timings are not an embedded real-time guarantee.',
        '', '## Next step','', 'Run `python run_study.py` to reproduce in `reproductions/full`. Predictions and code were AI-assisted. The user reports completing v0.3; those Mac outputs have not been independently inspected here. The next personal evidence is a local v0.4 reproduction and an explanation of why lower energy can accompany slower feedback or failed holding. See USER_GUIDE.md and HARDWARE_REQUIREMENTS.md.','']
    (out/'RESULTS_SUMMARY.md').write_text('\n'.join(lines))

def viewer(d,out,f):
    keys=['time_s','target_m','position_m','energy_J','local_sent_age_s','sensor_age_s','mode','voltage_V'];traces={}
    for scenario,conditions in d['traces'].items():
        traces[scenario]={}
        for condition,policies in conditions.items():
            traces[scenario][condition]={}
            for policy,tr in policies.items():
                t=tr['time_s'];keep=set(map(int,np.searchsorted(t,np.arange(0,t[-1]+1e-8,.04))));keep.add(len(t)-1)
                for key in ('mode','target_m'):
                    change=np.flatnonzero(np.diff(tr[key])!=0)+1;keep.update(map(int,change));keep.update(map(int,change-1))
                index=np.array(sorted(i for i in keep if i<len(t)),int);traces[scenario][condition][policy]={k:clean(np.round(tr[k][index],8)) for k in keys}
    data={'protocol':d['protocol'],'counts':{'runs':f['navigation_runs'],'worlds':f['shared_sensitivity_worlds']},'groups':d['sensitivity']['groups'],'effects':d['sensitivity']['paired_effects'],'traces':traces,'budgetImage':'data:image/png;base64,'+base64.b64encode((out/'figures/wake_budget.png').read_bytes()).decode()}
    encoded=json.dumps(clean(data),separators=(',',':'),allow_nan=False).replace('</','<\\/')
    (out/'Capsule_Explorer_v04.html').write_text((ROOT/'viewer_template.html').read_text().replace('__DATA__',encoded))

def manifest(out):
    files=[]
    for p in sorted(out.rglob('*')):
        if not p.is_file() or p.name=='MANIFEST.json' or any(s in ('__pycache__','.venv','reproductions','.git') for s in p.relative_to(out).parts):continue
        files.append({'path':p.relative_to(out).as_posix(),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    write(out/'MANIFEST.json',{'experiment_version':'0.4','files':files,'note':'Self excluded; numerical inputs are separately frozen before outcomes.'})

def pdf(d,out,f):
    ss=getSampleStyleSheet();ink=colors.HexColor('#17394e');teal=colors.HexColor('#00877c');width=A4[0]-92;story=[]
    ss.add(ParagraphStyle('Body4',fontName='Helvetica',fontSize=9.8,leading=14,textColor=ink,spaceAfter=7))
    ss.add(ParagraphStyle('Title4',fontName='Helvetica-Bold',fontSize=28,leading=32,textColor=ink,spaceAfter=16))
    ss.add(ParagraphStyle('Section4',fontName='Helvetica-Bold',fontSize=21,leading=25,textColor=ink,spaceAfter=13))
    ss.add(ParagraphStyle('Sub4',fontName='Helvetica-Bold',fontSize=12,leading=16,textColor=teal,spaceBefore=9,spaceAfter=7))
    ss.add(ParagraphStyle('Small4',fontName='Helvetica',fontSize=8.3,leading=11,textColor=colors.HexColor('#597486'),spaceAfter=8))
    ss.add(ParagraphStyle('Cell4',fontName='Helvetica',fontSize=8,leading=10.5,textColor=ink))
    ss.add(ParagraphStyle('Head4',parent=ss['Cell4'],fontName='Helvetica-Bold',textColor=colors.white))
    def p(text,style='Body4'):story.append(Paragraph(text,ss[style]))
    def h(text):p(text,'Section4')
    def sub(text):p(text,'Sub4')
    def page():story.append(PageBreak())
    def pic(name,scale=1):
        im=Image(str(out/'figures'/(name+'.png')));ratio=im.imageHeight/im.imageWidth;im.drawWidth=width*scale;im.drawHeight=im.drawWidth*ratio;story.append(im);story.append(Spacer(1,8))
    def table(data,widths=None):
        cells=[[Paragraph(escape(str(x)).replace('\n','<br/>'),ss['Head4'] if i==0 else ss['Cell4']) for x in row] for i,row in enumerate(data)]
        t=Table(cells,colWidths=widths or [width/len(data[0])]*len(data[0]),hAlign='LEFT',repeatRows=1);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),ink),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#edf5f8')]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),('LINEBELOW',(0,-1),(-1,-1),.5,colors.HexColor('#cbdce5'))]));story.append(t);story.append(Spacer(1,9))
    def passfamilies(condition):return [s for s in d['protocol']['families'] if effect(d,s,condition)['energy_screen_met']]
    p('CONTROLLED SENSITIVITY / VERSION 0.4','Small4');p('Wake cost, startup<br/>and useful feedback','Title4')
    p('An exploratory capsule sensing study using the unchanged v0.3 numerical engine','Sub4');p('Prepared for Sri Charan Kumba | 9 December 2026<br/>AI-assisted hypotheses, implementation, simulation and analysis.')
    table([['Completed simulations','Matched sensitivity worlds','Hardware conditions','Targeted checks'],[f'{f["navigation_runs"]:,}',f['shared_sensitivity_worlds'],10,f['automated_checks']]])
    sub('Three results to carry forward')
    p(f'<b>Wake energy has a measurable price.</b> Doubling 1 to 2 mJ raised healthy 40 s sleeping consumption by {f["double_wake_finite_increment_J"]:.4f} J, matching the prediction for 80 wakes.')
    p(f'<b>A worthwhile margin can disappear before equal power.</b> At 10 mJ, the healthy finite-episode saving was {100*f["healthy_10mJ_energy_saving_fraction"]:.2f}%, below the declared 10% margin. The uncertain-condition screen passed in {len(passfamilies("wake_10"))}/3 scenario generators at this tested cost.')
    slow=effect(d,'power_radio','startup_400')
    p(f'<b>Startup changes information timing.</b> The 25 ms reference finished early and waited awake. At 400 ms, the healthy gap became 0.85 s. Under power/radio loss, that condition produced a {slow["median_delta_rmse_mm"]:+.3f} mm paired RMSE change and {slow["candidate_final_holds"]}/{slow["draws"]} sleeping final holds.')
    pic('wake_budget')
    p('New random draws of previously seen scenario generators; no controller retuning. Results apply to the declared illustrative model. A low-energy result does not by itself establish successful control.','Small4')

    page();h('1. Declare the change and its boundaries')
    p('The v0.3 comparison identified periodic sleep as a useful energy baseline and exposed communication-related tracking tradeoffs. This experiment asks how much that conclusion depends on actual wake-transition energy and actual startup duration. Each arm varies one actual factor while the scheduler continues to assume 1 mJ wake energy and 50 ms startup.')
    table([['Arm','Actual levels','Kept fixed'],['Wake transition','0.5, 1, 2, 4, 8, 10 mJ','Actual startup 50 ms; nominal planner unchanged.'],['Startup duration','25, 50, 100, 200, 400 ms','Actual wake 1 mJ; nominal planner unchanged.'],['Shared baseline','1 mJ / 50 ms','Executed once and referenced by both arms.']],[110,180,width-290])
    sub('Study structure')
    table([['Cohort','Scope','Runs'],['Healthy reference','Nominal aligned world, PID, ten conditions x two periodic policies plus fixed20 baseline.',f['reference_runs']],['Primary sensitivity',f'Three known generators x {f["draws_per_family"]} new draws x ten conditions x two periodic policies, observer PID.',f['primary_pid_runs']],['Selected MPC replication','Same worlds at baseline, 10 mJ wake and 400 ms startup only.',f['selected_mpc_runs']],['Fixed20 context','Baseline actual hardware only, both controllers.',f['fixed20_context_runs']]],[110,340,width-450])
    p('The three generators are aligned reference conditions, prolonged marginal power, and combined power/radio loss. Mass, drag, coupling, sensor noise, latency and awake/sleep/packet costs vary as declared nuisance parameters. A draw shares the same world and nuisance parameters across all 28 conditions/methods. Swept wake and startup values are exact and are not additionally randomised.')
    sub('The engine has a declared domain')
    p('Its wake-transition guard requires E<sub>w</sub> &lt; C(V<sub>restart</sub><super>2</super> - V<sub>floor</sub><super>2</super>)/2, approximately 11 mJ. The nominal ideal 2 Hz equal-demand point is 11.025 mJ, outside that domain. The 12 mJ calculation is analytical only. The guard and voltage thresholds were preserved.')
    p('Tracking RMSE uses 1-40 s against the original requested target. Energy uses the full 0-40 s episode, including terminal events. Final holding requires every integration sample from 36-40 s within +/-2 mm. Source/configuration/protocol/prediction hashes were fixed before this cohort.','Small4')

    page();h('2. Test predictions before interpreting uncertainty')
    p('At 2 Hz and 50 ms actual startup, ideal sleeping demand is P = 5.35 + 2 E<sub>w</sub> mW when E<sub>w</sub> is in mJ. Healthy finite episodes contain 81 paid packets and 80 wakes. The extra initial packet explains the small difference between cycle-average power and total energy divided by 40 s.')
    data=[['Wake energy','Predicted finite energy','Observed finite energy','Paid wakes']]
    for c in arm_conditions(d,'wake'):
        expected=next(x for x in d['predictions']['healthy_reference'] if x['condition']==c['id'] and x['policy']=='periodic_sleep');actual=ref(d,c['id']);data.append([f'{c["wake_mJ"]:g} mJ',f'{expected["electronics_energy_J"]:.4f} J',f'{actual["electronics_energy_J"]:.4f} J',actual['boot_count']])
    table(data,[110,147,147,width-404])
    p(f'The largest discrepancy across the checked healthy energy components was {f["healthy_max_component_energy_prediction_error_J"]:.3e} J. This is agreement with a conditional arithmetic prediction; it is not hardware calibration.')
    pic('startup_budget')
    p('The ideal timing-aware curve fits actual startup within a fixed 0.5 s cycle. The tested scheduler retains its 50 ms lead. At 25 ms it waits awake; at 100/200/400 ms it produces 0.55/0.65/0.85 s healthy gaps. Those are different information schedules.','Small4')

    page();h('3. Wake-energy sensitivity under uncertainty');pic('wake_tradeoffs')
    data=[['Wake energy','Aligned: saving / holds','Marginal: saving / holds','Power + radio: saving / holds']]
    for c in arm_conditions(d,'wake'):
        vals=[]
        for s in d['protocol']['families']:
            e=effect(d,s,c['id']);vals.append(f'{100*e["median_paired_energy_saving_fraction"]:.1f}% ; {e["candidate_final_holds"]}/{e["draws"]}')
        data.append([f'{c["wake_mJ"]:g} mJ',*vals])
    table(data,[83]+[(width-83)/3]*3)
    p('Table cells show paired median energy savings and sleeping-policy final holds. The plot also includes the paired RMSE margin. A green point satisfies energy, error and relative holding criteria together; the number of absolute holding successes must still be inspected.','Small4')
    p('For each condition, the awake comparator has the same actual wake hardware cost. Although it does not deliberately sleep, it can pay automatic restart costs after power interruptions. The comparison therefore reflects the whole realised episode, not only nominal planned wake counts.')
    e=effect(d,'power_radio','wake_10');ci=e['bootstrap_95_median_energy_saving_fraction']
    p(f'At 10 mJ in power/radio loss, the median saving is {100*e["median_paired_energy_saving_fraction"]:.2f}% with a bootstrap interval of {100*ci[0]:.2f}-{100*ci[1]:.2f}%. The descriptive screen uses the point estimate; the interval must be read alongside it. The nominal 9.655 mJ analytical threshold is not a universal empirical boundary, and no crossing is interpolated from this grid.')

    page();h('4. Startup-time sensitivity changes the task');pic('startup_tradeoffs');pic('cadence_and_holding')
    p('Longer startup consumes power and delays the next paid measurement. A reduction in average electrical demand relative to a timing-aware 2 Hz prediction can partly reflect fewer measurements. The received-count and holding panels make that loss of function visible. Counts divided by 40 s include the initial packet and are not exactly the reciprocal of a steady send gap.','Small4')

    page();h('5. Connect the metrics to a trajectory');pic('trace_power_radio_startup400')
    p('The stored case is draw zero, selected before outcomes. It uses the 400 ms startup condition with matched actual hardware for both policies. It is not the best case, a median case or a substitute for the cohort table.','Small4')
    p('A local paid transmission can be delayed or lost before the external controller accepts it. Local send age and accepted feedback age therefore need separate traces. The scheduler has no acknowledgement link, hidden position, future power trajectory or outside covariance. During sleep and startup it receives no fresh local electrical reading.')
    p('The original target remains visible throughout. External actuation is not debited from the onboard store, and coupling geometry is prescribed. These assumptions are unchanged from v0.3.','Small4')

    page();h('6. Selected replication and verification')
    p('MPC replication was prespecified at three conditions. The full ten-condition sweep is primary observer PID. Fixed20 is baseline context only. These scopes should remain explicit when presenting the results.')
    by={c['id']:c for c in d['protocol']['conditions']};data=[['Family / condition','Saving','RMSE change','Holds sleep / awake','Screen']]
    for e in d['sensitivity']['paired_effects']:
        if e['controller']=='mpc':data.append([SHORT[e['scenario']]+' / '+condition_name(by[e['condition']]),f'{100*e["median_paired_energy_saving_fraction"]:.1f}%',f'{e["median_delta_rmse_mm"]:+.3f} mm',f'{e["candidate_final_holds"]}/{e["draws"]} ; {e["comparator_final_holds"]}/{e["draws"]}','Met' if e['energy_screen_met'] else 'Not met'])
    table(data,[190,65,82,103,width-440])
    sub('What the checks establish')
    p(f'{f["automated_checks"]} targeted checks passed. They cover preserved core identity, strict wake-domain boundaries, one-factor overrides, matched jobs and worlds, paid wake accounting, complete episode counting, healthy startup timing and a permitted wake that cannot complete useful work near the restart threshold.')
    table([['Numerical evidence','Observed'],['Maximum energy-balance residual',f'{f["max_energy_balance_residual_J"]:.3e} J'],['Force / command-increment violations',f'{f["force_limit_violations"]} / {f["force_slew_violations"]}'],['Optimizer calls / numerical failures',f'{f["solver_calls"]:,} / {f["solver_failures"]}'],['Recorded 50 ms solve-time overruns',f['solver_deadline_misses']]],[width*.7,width*.3])
    p('Host timing is retained as a diagnostic, not a real-time hardware guarantee. Pairing and descriptive bootstrap intervals concern the chosen synthetic draws. There is no multiple-comparison adjustment or formal non-inferiority conclusion. The data and thresholds were not tuned to make a condition pass.','Small4')

    page();h('7. Translate the result into measurements');pic('phase_reserve')
    p('The healthy reference begins full and awake at 3.3 V, giving 56.43 mJ above the lower floor. The separate phase example begins exactly at the 2.6 V restart threshold and assumes zero harvest until the candidate send. Its reserve is only 11 mJ. A wake can be admitted yet leave too little energy for startup and a packet.')
    table([['Future measurement','Why it changes the conclusion'],['Wake-transition energy','Determines the additional debit paid on every wake; keep it separate from startup idle demand.'],['Startup-time distribution','Changes deadline feasibility, awake waiting and actual delivered cadence.'],['Awake and retained-sleep power','Moves the potential energy-saving boundary and must include timer/state overhead.'],['Capacitor and voltage thresholds','Sets usable reserve, clipping, restart hysteresis and complete-cycle affordability.'],['Packet energy, loss and delay','Connects electrical cost to information actually received by the controller.']],[149,width-149])
    p('A useful next research question is how a measured startup distribution and pose-dependent harvested power should change the sensing plan. The present study supplies a testable question and a reproducible baseline; it does not supply those hardware measurements.')
    p('For the laptop: run python run_study.py in this package. It creates reproductions/full and opens the viewer. Then explain why 25 ms startup does not save energy here, why 400 ms changes cadence, and why a wake-domain check does not guarantee a useful packet. The code and predictions are AI-assisted; your local reproduction and explanation are separate contributions.','Small4')

    page();h('8. Scope, provenance and references')
    p('This is an exploratory sensitivity study using previously seen world generators with new draws. The unchanged engine retains a one-axis viscous plant, prescribed coupling geometry, illustrative costs and external actuation independent of the capsule store. It is not a measured capsule model, clinical validation or a new optimal-control theorem.')
    p('The user reports completing v0.3 locally. That report is recorded as user-reported completion, because no raw Mac result archive was inspected in this stage. The v0.4 predictions, code and analysis here are AI-assisted. CORE_PROVENANCE.json, protocol.json, PREDICTIONS.md and the frozen run records document the boundaries.')
    sub('Primary background sources')
    refs=[('University of Sheffield. Insigneo vacancies, C3.5-ELE-Damian: wireless control and power delivery for surgical capsules. Application context.','https://sheffield.ac.uk/insigneo/vacancies'),('Leong AS, Dey S, Quevedo DE (2018). Transmission scheduling for remote state estimation and control with an energy harvesting sensor. Automatica 91:54-60. DOI 10.1016/j.automatica.2018.01.027. Background, not calibration of this model.','https://mural.maynoothuniversity.ie/id/eprint/13289/'),('Murliky L et al. (2022). Tracking and Dynamic Tuning of a Wireless Powered Endoscopic Capsule. Sensors 22:6924. DOI 10.3390/s22186924. Context for coupling and tuning.','https://www.mdpi.com/1424-8220/22/18/6924'),('Boyd et al. (2026). A Wirelessly Powered Robotic Capsule Chain for Large Volume GI Liquid Sampling. ICRA. DOI 10.1109/ICRA57385.2026.11696917. A different physical architecture, not reproduced here.','https://eprints.whiterose.ac.uk/id/eprint/248529/'),('Sinopoli B et al. (2004). Kalman Filtering With Intermittent Observations. IEEE TAC 49(9):1453-1464. DOI 10.1109/TAC.2004.834121. Background for intermittent information.','https://web.eng.ucsd.edu/~massimo/Papers_files/Kalman.pdf'),('OSQP documentation. Model Predictive Control example. Numerical implementation background.','https://osqp.org/docs/examples/mpc.html')]
    for i,(text,url) in enumerate(refs,1):p(f'[{i}] {escape(text)} <link href="{escape(url)}" color="#00877c">Source</link>.','Small4')
    p('SOURCES.md distinguishes what each publication supports from the project\'s illustrative choices. Predicted thresholds are derived from declared inputs, and observed results come from the included raw data. No admission probability is inferred.','Small4')
    def footer(c,doc):
        c.saveState();c.setStrokeColor(colors.HexColor('#d3e1e9'));c.line(46,39,A4[0]-46,39);c.setFont('Helvetica',7.5);c.setFillColor(colors.HexColor('#5c7788'));c.drawString(46,27,'CAPSULE v0.4 | Controlled synthetic sensitivity | 9 December 2026');c.drawRightString(A4[0]-46,27,str(doc.page));c.restoreState()
    doc=SimpleDocTemplate(str(out/'Capsule_v04_Technical_Report.pdf'),pagesize=A4,leftMargin=46,rightMargin=46,topMargin=44,bottomMargin=51,title='Wake cost, startup and useful feedback - capsule v0.4',author='Sri Charan Kumba - AI-assisted research package')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--input',type=Path,default=ROOT);ap.add_argument('--output',type=Path,default=ROOT);a=ap.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
    d=load(a.input.resolve());f=release_findings(d);figures(d,out/'figures');write(out/'results/release_findings.json',f);summary(d,out,f);viewer(d,out,f);pdf(d,out,f);manifest(out)
    print(f'Built v0.4 report, offline viewer and seven figure sets from {f["navigation_runs"]:,} completed simulations.',flush=True)

if __name__=='__main__':main()

