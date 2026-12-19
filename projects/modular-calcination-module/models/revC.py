"""Revision C: deterministic process, support allowance, should-cost and virtual diagnostics.
All rates, conversion, sensor scenarios and acceptance thresholds are illustrative, not supplier quotes or operating specifications.
"""
from pathlib import Path
import csv,json,math
import numpy as np
from .screen import thermal,mechanics,strain
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'results'/'revC'
CAD=json.loads((ROOT/'cad/revC/cad_check.json').read_text())
# CaCO3 = CaO + CO2; nominal molar masses in kg/kmol; 178 kJ/mol standard reaction enthalpy.
M_CACO3=100.086; M_CAO=56.077; M_CO2=M_CACO3-M_CAO
DH=178000 # kJ/kmol at 298 K; approximate constant, no temperature correction.

def process(feed_kg_h=1,conversion=.9,purity=.98,recovery=0.,thickness_mm=75,cp_kJ_kgK=1.,hot_C=900,feed_C=20):
    if feed_kg_h<0 or not (0<=conversion<=1 and 0<=purity<=1 and 0<=recovery<=1) or cp_kJ_kgK<=0 or hot_C<feed_C: raise ValueError('invalid input')
    reacted=feed_kg_h*purity*conversion
    co2=reacted*M_CO2/M_CACO3; cao=reacted*M_CAO/M_CACO3
    residual=feed_kg_h-reacted
    reaction_W=reacted/M_CACO3*DH/3.6
    sensible_W=feed_kg_h*cp_kJ_kgK*(hot_C-feed_C)/3.6
    radial_W=thermal(thickness_mm,hot_C=hot_C,ambient_C=feed_C)['radial_loss_W']
    recovered_W=recovery*sensible_W # bounded hypothetical fraction of sensible term, not heat exchanger design
    total_W=reaction_W+sensible_W-recovered_W+radial_W
    return {'feed_kg_h':feed_kg_h,'purity':purity,'conversion':conversion,'sensible_recovery_fraction':recovery,'insulation_mm':thickness_mm,'co2_kg_h':co2,'cao_kg_h':cao,'residual_feed_kg_h':residual,'mass_balance_kg_h':feed_kg_h-co2-cao-residual,'reaction_W':reaction_W,'sensible_W':sensible_W,'recovered_W':recovered_W,'radial_W':radial_W,'modelled_total_W':total_W,'modelled_kWh_kg_CO2':total_W/1000/co2 if co2>0 else None,'reaction_fraction':reaction_W/total_W if total_W>0 else None}

def travel(hot=900,tolerance=2,assembly=2):
    # Same conservative full 800 mm uniform free growth as Rev B; actual support spacing 600 mm.
    growth=800*strain(hot); available=20; hot_radial_growth=50*strain(hot)
    # 2 mm radial keeper clearance; tube rises by its radial growth when supported from below.
    return {'hot_C':hot,'uniform_growth_mm':growth,'concept_axial_budget_mm':available,'tolerance_reserve_mm':tolerance,'assembly_reserve_mm':assembly,'net_axial_margin_mm':available-growth-tolerance-assembly,'radial_growth_mm':hot_radial_growth,'keeper_cold_clearance_mm':2,'vertical_top_growth_mm':2*hot_radial_growth,'keeper_top_margin_before_tolerance_mm':2-2*hot_radial_growth}

def support_cost(qty,design,material_GBP_kg=3.5,shop_GBP_h=55,assembly_GBP_h=35,overhead=.15):
    """Compare support set only, equivalent 4 locations. Common retention/thermal parts excluded.
    All rates and times assumed. No learning curve or real supplier quote. Not total rig cost.
    """
    if qty<=0 or design not in ('thick','fabricated'): raise ValueError('invalid')
    if design=='thick':
        mass=CAD['old_support_mass_kg'];yield_frac=.65; setup_h=3.5;cut_machine_h=2.5;weld_h=0;assembly_h=.50
    else:
        mass=CAD['new_support_mass_kg'];yield_frac=.85;setup_h=5.5;cut_machine_h=.65;weld_h=.85;assembly_h=.50
    material=mass/yield_frac*material_GBP_kg; setup=setup_h*shop_GBP_h/qty; processing=(cut_machine_h+weld_h)*shop_GBP_h; assembly=assembly_h*assembly_GBP_h
    direct=material+setup+processing+assembly; total=direct*(1+overhead)
    return {'design':design,'quantity':qty,'net_steel_kg':mass,'stock_yield':yield_frac,'material_GBP':material,'setup_per_unit_GBP':setup,'processing_GBP':processing,'assembly_GBP':assembly,'overhead_fraction':overhead,'support_set_GBP':total,'batch_GBP':total*qty}

SCENARIOS=['nominal','insulation_degradation','cooling_reduction','probe_bias','probe_dropout','support_binding']
# Monitoring is a virtual signal exercise, not a calibrated thermal transient or safety controller.
def synthetic(scenario,seed):
    if scenario not in SCENARIOS: raise ValueError('unknown scenario')
    rng=np.random.default_rng(seed); t=np.arange(241); start=80
    ambient=20+rng.uniform(-2,2); hot=900+rng.uniform(-15,15); h=rng.uniform(7.5,8.5); k=rng.uniform(.115,.125)
    expected=thermal(75,k,hot,ambient,h,.8)['shell_C']; growth=600*strain(hot) # uniform illustrative support span
    fault_target=expected
    if scenario=='insulation_degradation': fault_target=thermal(75,k*1.75,hot,ambient,h,.8)['shell_C']
    if scenario=='cooling_reduction': fault_target=thermal(75,k,hot,ambient,h*.2,.8)['shell_C']
    response=np.where(t>=start,1-np.exp(-np.maximum(t-start,0)/18),0.)
    wall=expected+(fault_target-expected)*response
    a=wall+rng.normal(0,.65,len(t)); b=wall+rng.normal(0,.65,len(t))
    pos=growth+rng.normal(0,.12,len(t))
    if scenario=='probe_bias': a+=np.where(t>=start,15.,0.)
    if scenario=='probe_dropout': a[t>=start]=np.nan
    if scenario=='support_binding': pos-=np.where(t>=start,3.5*response,0.)
    # Expected reference is fixed to scenario initial model: real system needs calibrated reference and uncertainty.
    flags={'data_loss':~np.isfinite(a)|~np.isfinite(b),'probe_disagreement':np.abs(a-b)>6,
           'wall_residual':np.minimum(a,b)-expected>12,'travel_residual':growth-pos>1.5}
    # five consecutive samples, first sustained detection.
    detections={}
    for name,flag in flags.items():
        ix=np.where(np.convolve(flag.astype(int),np.ones(5,dtype=int),'valid')==5)[0]
        detections[name]=int(ix[0]+4) if len(ix) else None
    return t,a,b,pos,expected,growth,detections

def virtual_campaign():
    mapping={'nominal':None,'insulation_degradation':'wall_residual','cooling_reduction':'wall_residual','probe_bias':'probe_disagreement','probe_dropout':'data_loss','support_binding':'travel_residual'}
    rows=[]
    for sc in SCENARIOS:
        for seed in range(1000,1030):
            *_,det=synthetic(sc,seed); target=mapping[sc]; detected=det[target] if target else None
            pre=any(x is not None and x<80 for x in det.values()); wrong=any(x is not None for key,x in det.items() if key!=target)
            rows.append({'scenario':sc,'seed':seed,'expected_alarm':target or 'none','detected_at_s':detected,'latency_s':detected-80 if detected is not None else None,'premature_alarm':pre,'unexpected_alarm':wrong,'pass':not pre and not wrong and (detected is not None and detected>=80 if target else True)})
    return rows

def save_csv(name,rows):
    with (OUT/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def main():
    OUT.mkdir(exist_ok=True,parents=True)
    prows=[process(feed,conv,.98,rec,t) for feed in [.25,.5,1,2,4] for conv in [.6,.9,1] for rec in [0,.5] for t in [25,75,100]]
    costs=[support_cost(n,d) for n in [1,100,1000] for d in ['thick','fabricated']]
    csens=[{'shop_rate_GBP_h':r,'stock_GBP_kg':m,**support_cost(n,d,m,r)} for r in [35,55,85] for m in [2,3.5,6] for n in [1,100,1000] for d in ['thick','fabricated']]
    travels=[travel(T) for T in [200,750,900,1000]]
    campaign=virtual_campaign(); summary=[]
    for sc in SCENARIOS:
        rr=[r for r in campaign if r['scenario']==sc]; lat=[r['latency_s'] for r in rr if r['latency_s'] is not None];summary.append({'scenario':sc,'trials':len(rr),'passes':sum(r['pass'] for r in rr),'median_latency_s':float(np.median(lat)) if lat else None,'max_latency_s':max(lat) if lat else None})
    save_csv('process_sweep.csv',prows);save_csv('support_costs.csv',costs);save_csv('cost_sensitivity.csv',csens);save_csv('travel_sweep.csv',travels);save_csv('virtual_trials.csv',campaign);save_csv('virtual_summary.csv',summary)
    nominal=process(); baseline=process(thickness_mm=25); recovery=process(recovery=.5)
    result={'process_nominal':nominal,'process_baseline_25mm':baseline,'process_hypothetical_recovery':recovery,'process_total_reduction_pct':100*(1-nominal['modelled_total_W']/baseline['modelled_total_W']),'travel_900':travel(),'travel_1000':travel(1000),'support_mass_reduction_pct':100*(1-CAD['new_support_mass_kg']/CAD['old_support_mass_kg']),'support_costs':costs,'virtual_campaign':summary,'virtual_passes':sum(r['pass'] for r in campaign),'virtual_trials':len(campaign)}
    (OUT/'summary.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
    import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(7.5,3.7));x=np.array([.25,.5,1,2,4]);
    for t in [25,75,100]:ax.plot(x,[process(i,thickness_mm=t)['modelled_kWh_kg_CO2'] for i in x],marker='o',label=f'{t} mm')
    ax.set(xlabel='Illustrative feed rate (kg/h)',ylabel='Modelled energy (kWh/kg CO₂)',title='Fixed radial losses dilute at higher assumed throughput');ax.legend();ax.grid(alpha=.25);fig.tight_layout();fig.savefig(OUT/'process_energy.png',dpi=170);plt.close(fig)
    fig,ax=plt.subplots(figsize=(7.5,3.7));x=np.arange(3);n=[1,100,1000];ax.bar(x-.18,[support_cost(i,'thick')['support_set_GBP'] for i in n],.36,label='Thick cradle route');ax.bar(x+.18,[support_cost(i,'fabricated')['support_set_GBP'] for i in n],.36,label='Plate + gusset route');ax.set_xticks(x,n);ax.set(xlabel='Batch quantity',ylabel='Assumed £ / four supports',title='Support-set should-cost (not supplier quotes)');ax.legend();ax.grid(axis='y',alpha=.25);fig.tight_layout();fig.savefig(OUT/'support_cost.png',dpi=170);plt.close(fig)
    fig,axes=plt.subplots(3,2,figsize=(9,6.5),sharex=True)
    for ax,sc in zip(axes.flat,SCENARIOS):
        t,a,b,pos,E,G,det=synthetic(sc,1000)
        if sc=='support_binding': ax.plot(t,pos,label='Simulated travel');ax.axhline(G,ls='--',label='Reference');ax.set_ylabel('mm')
        else: ax.plot(t,a,label='Probe A',lw=1);ax.plot(t,b,label='Probe B',lw=1);ax.axhline(E,ls='--',label='Reference');ax.set_ylabel('°C')
        ax.axvline(80,ls=':',color='grey');ax.set_title(sc.replace('_',' '),fontsize=10);ax.grid(alpha=.2);ax.legend(fontsize=7,loc='best')
    axes[-1,0].set_xlabel('Synthetic seconds');axes[-1,1].set_xlabel('Synthetic seconds');fig.suptitle('Synthetic fault injection (no measured signals)');fig.tight_layout();fig.savefig(OUT/'virtual_signals.png',dpi=160);plt.close(fig)
if __name__=='__main__':main()
