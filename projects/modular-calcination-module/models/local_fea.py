"""Credit-free reduced-order FE verification. SI units, steady state; no physical qualification."""
import math, json
import numpy as np
from pathlib import Path
from models.screen import P, SB, mechanics, strain, write_csv
ROOT=Path(__file__).resolve().parents[1]

def radial(n, h=8., eps=.8, k=.12):
    """Linear radial axisymmetric FE, exact element stiffness, insulated axial ends.
    Solve nonlinear boundary flux via scalar bisection and interior FE equilibrium.
    Inner and outer geometry match the insulation-only model, no shell.
    """
    a=P['tube_od_mm']/2000; b=a+P['selected_insulation_mm']/1000
    L=P['hot_length_mm']/1000; Ti=P['hot_C']+273.15; Ta=P['ambient_C']+273.15
    r=np.linspace(a,b,n+1); K=np.zeros((n+1,n+1))
    for i in range(n):
        ke=2*math.pi*L*k*(r[i]+r[i+1])/2/(r[i+1]-r[i]); K[i:i+2,i:i+2]+=ke*np.array([[1,-1],[-1,1]])
    # Condense interior nodes into a unit temperature response.
    u=np.zeros(n+1); u[0]=1
    if n>1: u[1:-1]=np.linalg.solve(K[1:-1,1:-1],-K[1:-1,0])
    C=float((K@u)[0]); A=2*math.pi*b*L
    def loss(T): return A*(h*(T-Ta)+eps*SB*(T**4-Ta**4))
    lo,hi=Ta,Ti
    for _ in range(80):
        mid=(lo+hi)/2
        if C*(Ti-mid)>loss(mid): lo=mid
        else: hi=mid
    To=(lo+hi)/2; T=To+(Ti-To)*u; Q=float((K@T)[0]); exactC=2*math.pi*L*k/math.log(b/a)
    lo,hi=Ta,Ti
    for _ in range(80):
        mid=(lo+hi)/2
        if exactC*(Ti-mid)>loss(mid): lo=mid
        else: hi=mid
    exact=(lo+hi)/2
    return dict(elements=n,element_mm=1000*(b-a)/n,h=h,eps=eps,k=k,outer_K=To,outer_C=To-273.15,heat_W=Q,balance_W=Q-loss(To),exact_outer_K=exact,exact_heat_W=loss(exact),error_K=To-exact),r,T

def beam(n, overhang=False, payload=2.):
    """Euler-Bernoulli 2-DOF beam elements, vertical bending only.
    Uniform 900 C E; pinned vertical supports, rotations free. No contact or creep.
    Baseline replicates original span model; overhang case includes full tube length.
    """
    m=mechanics(payload_kg=payload); E=m['E_GPa']*1e9
    D=P['tube_od_mm']/1000; d=P['tube_id_mm']/1000; I=math.pi*(D**4-d**4)/64
    S=P['support_span_mm']/1000; L=P['tube_length_mm']/1000 if overhang else S
    if overhang:
        if n%8: raise ValueError('Use multiples of 8 for exact support locations')
        supports=[n//8,7*n//8]; w=(m['tube_mass_kg']+payload)*9.80665/L
    else: supports=[0,n]; w=(m['tube_mass_kg']+payload)*9.80665/S
    x=np.linspace(0,L,n+1); le=L/n; K=np.zeros((2*n+2,2*n+2)); F=np.zeros(2*n+2)
    ke=E*I/le**3*np.array([[12,6*le,-12,6*le],[6*le,4*le**2,-6*le,2*le**2],[-12,-6*le,12,-6*le],[6*le,2*le**2,-6*le,4*le**2]])
    fe=-w*le/2*np.array([1,le/6,1,-le/6])
    for i in range(n):
        sl=slice(2*i,2*i+4); K[sl,sl]+=ke; F[sl]+=fe
    fixed=np.array([2*i for i in supports]); free=np.setdiff1d(np.arange(len(F)),fixed); u=np.zeros_like(F)
    u[free]=np.linalg.solve(K[np.ix_(free,free)],F[free]); R=K@u-F
    # Internal end moments from element equilibrium (including consistent loads).
    moments=[]
    for i in range(n):
        e=ke@u[2*i:2*i+4]-fe; moments.extend([e[1],e[3]])
    return dict(elements=n,case='full_tube_overhang' if overhang else 'equivalent_span',payload_kg=payload,peak_nodal_deflection_mm=float(max(abs(u[::2]))*1000),peak_end_bending_MPa=float(max(abs(np.array(moments)))*D/2/I/1e6),reaction_left_N=float(R[fixed[0]]),reaction_right_N=float(R[fixed[1]]),force_balance_N=float(sum(R[fixed])+sum(F[::2]))),x,u[::2]

def main():
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    rows=[radial(n)[0] for n in (8,15,30,60,120)]
    cases=[dict(case=name,**radial(120,h,e)[0]) for name,h,e in [('both',8,.8),('convection_only',8,0),('radiation_only',0,.8)]]
    beams=[beam(n,oh)[0] for oh in (False,True) for n in (8,16,32,64)]
    write_csv('local_thermal_convergence.csv',rows); write_csv('local_thermal_cases.csv',cases); write_csv('local_beam_convergence.csv',beams)
    report=dict(thermal=rows[-1],cooling_cases=cases,beam_span=beams[3],beam_overhang=beams[-1],fusion_reported_min_K=398.266,unresolved_fusion_delta_K=398.266-rows[-1]['outer_K'],note='Fusion discrepancy unresolved; independent FE verifies the defined reduced-order model, not Fusion settings or physical hardware.')
    (ROOT/'results'/'local_fea_summary.json').write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2))
    fig,ax=plt.subplots(figsize=(7,4));
    for name,h,e in [('Combined',8,.8),('Convection only',8,0),('Radiation only',0,.8)]:
        _,r,T=radial(120,h,e); ax.plot(r*1000,T-273.15,label=name)
    ax.scatter([125],[398.266-273.15],marker='x',s=65,label='Fusion minimum (reported)'); ax.set(xlabel='Radius (mm)',ylabel='Temperature (°C)'); ax.legend(); ax.grid(alpha=.25); fig.tight_layout(); fig.savefig(ROOT/'results'/'local_thermal_profiles.png',dpi=160); plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4));
    for oh in (False,True):
        _,x,v=beam(64,oh); ax.plot(x*1000,v*1000,label='Full tube with overhang' if oh else 'Equivalent span')
    ax.set(xlabel='Position along model (mm)',ylabel='Vertical displacement (mm)'); ax.legend(); ax.grid(alpha=.25); fig.tight_layout(); fig.savefig(ROOT/'results'/'local_beam_deflection.png',dpi=160); plt.close(fig)
if __name__=='__main__': main()
