"""Independent concept screening, SI units internally. No hardware operation guidance."""
import csv, json, math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
P=json.loads((ROOT/'design.json').read_text())
SB=5.670374419e-8; G=9.80665

def interp(x, xs, ys):
    if not xs[0]<=x<=xs[-1]: raise ValueError('Out of property range')
    for i in range(len(xs)-1):
        if x<=xs[i+1]: return ys[i]+(ys[i+1]-ys[i])*(x-xs[i])/(xs[i+1]-xs[i])
    return ys[-1]

def thermal(t_mm, k=.12, hot_C=900, ambient_C=20, h=8, eps=.8):
    if t_mm<=0 or k<=0 or h<=0 or not 0<=eps<=1 or hot_C<ambient_C: raise ValueError('Invalid thermal inputs')
    r=P['tube_od_mm']/2000; r2=r+t_mm/1000; r3=r2+P['shell_thickness_mm']/1000
    L=P['hot_length_mm']/1000; A=2*math.pi*r3*L
    R=math.log(r2/r)/(2*math.pi*k*L)+math.log(r3/r2)/(2*math.pi*15*L) # illustrative metal shell k
    def losses(T): return A*(h*(T-ambient_C)+eps*SB*((T+273.15)**4-(ambient_C+273.15)**4))
    lo,hi=ambient_C,hot_C
    for _ in range(80):
        mid=(lo+hi)/2
        if (hot_C-mid)/R>losses(mid): lo=mid
        else: hi=mid
    T=(lo+hi)/2; Q=(hot_C-T)/R
    return dict(insulation_mm=t_mm,k_W_mK=k,hot_C=hot_C,ambient_C=ambient_C,h_W_m2K=h,emissivity=eps,shell_C=T,radial_loss_W=Q,convection_W=A*h*(T-ambient_C),radiation_W=A*eps*SB*((T+273.15)**4-(ambient_C+273.15)**4),balance_error_W=Q-losses(T))

def strain(T):
    # Kanthal APM tube datasheet: mean CTE from 20 C to endpoint.
    a=interp(T,[20,250,500,750,1000,1200],[11,11,12,14,15,16])*1e-6
    return a*(T-20)

def mechanics(hot_C=900,end_C=200,payload_kg=2,travel_mm=15):
    L=P['tube_length_mm']/1000; Lh=P['hot_length_mm']/1000; S=P['support_span_mm']/1000
    D=P['tube_od_mm']/1000; d=P['tube_id_mm']/1000
    A=math.pi*(D**2-d**2)/4; I=math.pi*(D**4-d**4)/64
    mass=A*L*7100; E=interp(hot_C,[20,100,200,400,600,800,1000],[220,210,205,190,170,150,130])*1e9
    # Simple screening: all tube+payload weight as a UDL across the support span.
    w=(mass+payload_kg)*G/S; M=w*S*S/8
    return dict(hot_C=hot_C,end_zone_mean_C=end_C,tube_mass_kg=mass,payload_kg=payload_kg,E_GPa=E/1e9,free_growth_mm=1000*(Lh*strain(hot_C)+(L-Lh)*strain(end_C)),uniform_hot_growth_mm=1000*L*strain(hot_C),travel_allowance_mm=travel_mm,uniform_travel_margin_mm=travel_mm-1000*L*strain(hot_C),fully_restrained_elastic_indicator_MPa=E*strain(hot_C)/1e6,udl_bending_MPa=M*(D/2)/I/1e6,udl_deflection_mm=1000*5*w*S**4/(384*E*I),creep_benchmark_MPa=5.9 if hot_C==900 else None)

def flow(ref_L_min, hot_C=900, K=2):
    # Dry air proxy, no reacting solids, pressure near atmospheric. Reference L/min at 20 C, 101325 Pa.
    if ref_L_min<0 or K<0: raise ValueError('Invalid flow input')
    d=P['tube_id_mm']/1000; L=P['tube_length_mm']/1000; T=hot_C+273.15; T0=293.15; p=101325; Rair=287.05
    rho=p/(Rair*T); q=ref_L_min/60000*T/T0; v=q/(math.pi*d*d/4)
    mu=1.716e-5*(T/273.15)**1.5*(273.15+110.4)/(T+110.4)
    re=rho*v*d/mu
    if not re: f=0
    elif re<2300: f=64/re
    elif re>=4000: f=.3164*re**-.25
    else: raise ValueError('Transitional regime: model not supported')
    major=f*L/d*rho*v*v/2; minor=K*rho*v*v/2
    return dict(reference_L_min=ref_L_min,hot_C=hot_C,hot_actual_L_min=q*60000,density_kg_m3=rho,viscosity_Pa_s=mu,velocity_m_s=v,Re=re,friction_factor_Darcy=f,minor_K=K,major_Pa=major,minor_Pa=minor,total_Pa=major+minor)

def write_csv(name,rows):
    with (ROOT/'results'/name).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)

def main():
    (ROOT/'results').mkdir(exist_ok=True)
    kwargs=dict(k=P['insulation_k_W_mK'],hot_C=P['hot_C'],ambient_C=P['ambient_C'],h=P['outside_h_W_m2K'],eps=P['shell_emissivity'])
    baseline=thermal(P['baseline_insulation_mm'],**kwargs); selected=thermal(P['selected_insulation_mm'],**kwargs)
    thermal_rows=[thermal(t,k,P['hot_C'],P['ambient_C'],P['outside_h_W_m2K'],P['shell_emissivity']) for k in [.08,.12,.16,.20] for t in range(25,101,5)]
    mech_rows=[mechanics(t,P['end_zone_mean_C'],P['payload_kg'],P['travel_allowance_mm']) for t in [750,800,850,900,950,1000]]
    flow_rows=[flow(q,P['hot_C'],P['minor_K']) for q in [0,10,20,30,40,50,60,70,80,90,100]]
    write_csv('thermal_sweep.csv',thermal_rows); write_csv('mechanics_sweep.csv',mech_rows); write_csv('flow_sweep.csv',flow_rows)
    write_csv('thermal_boundary_sweep.csv',[thermal(P['selected_insulation_mm'],k,T,P['ambient_C'],h,eps) for k in [.08,.12,.20] for T in [800,900,1000] for h in [4,8,12] for eps in [.3,.8]])
    summary={'baseline':baseline,'selected':selected,'radial_loss_reduction_pct':100*(1-selected['radial_loss_W']/baseline['radial_loss_W']),'mechanics':mechanics(P['hot_C'],P['end_zone_mean_C'],P['payload_kg'],P['travel_allowance_mm']),'flow':flow(P['flow_reference_L_min'],P['hot_C'],P['minor_K'])}
    (ROOT/'results'/'summary.json').write_text(json.dumps(summary,indent=2)+'\n'); print(json.dumps(summary,indent=2))
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    for metric,label,name in [('radial_loss_W','Radial heat loss (W)','heat_loss'),('shell_C','Predicted shell temperature (°C)','shell_temperature')]:
        fig,ax=plt.subplots(figsize=(7,4.2));
        for k in [.08,.12,.16,.20]:
            rows=[r for r in thermal_rows if r['k_W_mK']==k]; ax.plot([r['insulation_mm'] for r in rows],[r[metric] for r in rows],label=f'k = {k:.2f} W/m·K')
        ax.axvline(75,ls='--',color='grey',label='Selected concept'); ax.set(xlabel='Insulation thickness (mm)',ylabel=label); ax.grid(alpha=.25); ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(ROOT/'results'/f'{name}.png',dpi=160); plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4.2)); ax.plot([r['hot_C'] for r in mech_rows],[r['free_growth_mm'] for r in mech_rows],label='Two-zone temperature assumption'); ax.plot([r['hot_C'] for r in mech_rows],[r['uniform_hot_growth_mm'] for r in mech_rows],label='Uniform-temperature sensitivity'); ax.axhline(P['travel_allowance_mm'],ls='--',color='grey',label='Concept travel allowance'); ax.set(xlabel='Hot-zone temperature (°C)',ylabel='Free growth (mm)'); ax.grid(alpha=.25); ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(ROOT/'results'/'expansion.png',dpi=160); plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4.2)); ax.plot([r['reference_L_min'] for r in flow_rows],[r['total_Pa'] for r in flow_rows],label='Total'); ax.plot([r['reference_L_min'] for r in flow_rows],[r['major_Pa'] for r in flow_rows],label='Straight tube'); ax.set(xlabel='Reference air flow (L/min at 20°C, 1 atm)',ylabel='Empty-tube pressure loss (Pa)'); ax.grid(alpha=.25); ax.legend(); fig.tight_layout(); fig.savefig(ROOT/'results'/'pressure_loss.png',dpi=160); plt.close(fig)
if __name__=='__main__': main()
