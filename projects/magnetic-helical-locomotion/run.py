#!/usr/bin/env python3
"""Illustrative, deterministic axial microrobot screening surrogate; no fluid CFD or hardware data."""
from __future__ import annotations
import argparse, csv, itertools, json, math
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
# All numerical parameters are illustrative, not derived from a particular UTS device.
R_HELIX = 0.15e-3
R_WIRE = 0.015e-3
R_OUT = R_HELIX + R_WIRE
R_HEAD = 0.09e-3
PITCH = 0.60e-3
TURNS = 3
L = TURNS * math.hypot(PITCH, 2*math.pi*R_HELIX)
THETA = math.atan2(2*math.pi*R_HELIX, PITCH)
M = 2.0e-7 # A m^2
B_FIELD = 1.5e-3 # T
G_MAX = 0.80 # T/m
FREQ_MAX = 20.0 # Hz
TORQUE_MAX = M * B_FIELD
TARGET = 0.65e-3 # m/s, upstream ground speed
TOL = 0.075e-3
DIST = 10e-3
RHO = 1060 # kg/m^3
MU0 = 0.012 # Pa s; synthetic shear-thinning analogue
MUINF = 0.003
LAMBDA = 0.5 # s
N = 0.65
PROBE = 0.20
MODES = ("rotation", "gradient")
POLICIES = ("fixed_nominal", "probe_calibrated")
NOMINAL = (0.75e-3, 0.35e-3, 1.0)
TEST_CASES = [(r*1e-3, u*1e-3, v) for r,u,v in itertools.product(
    (0.45,0.65,0.90), (0.20,0.50,0.85), (0.8,1.2,1.6))]
assert NOMINAL not in TEST_CASES


def mu_apparent(radius, downstream_flow, multiplier):
    # Background shear-rate scale ONLY, not a local Carreau solver.
    shear = 4 * downstream_flow / radius
    return multiplier * (MUINF + (MU0-MUINF)*(1+(LAMBDA*shear)**2)**((N-1)/2))


def matrix(case, exponent):
    radius, u, multiplier = case
    mu = mu_apparent(radius, u, multiplier)
    log = math.log(2*L/R_WIRE)  # simple slender-filament drag approximation
    cpar = 2*math.pi*mu/(log-.5)
    cperp = 4*math.pi*mu/(log+.5)
    s, c = math.sin(THETA), math.cos(THETA)
    confinement = (1-R_OUT/radius)**(-exponent) # invented monotone sensitivity, not wall theory
    A = confinement*(L*(cpar*c*c+cperp*s*s)+6*math.pi*mu*R_HEAD)
    B = L*R_HELIX*(cperp-cpar)*s*c # positive for chosen handedness
    D = confinement*(L*R_HELIX**2*(cpar*s*s+cperp*c*c)+8*math.pi*mu*R_HEAD**3)
    assert A > 0 and D > 0 and A*D > B*B
    return A, B, D, mu


def response(mode, command, case, exponent=2.0):
    radius, flow, vm = case
    A,B,D,mu = matrix(case, exponent)
    cmd = float(np.clip(command,0,1))
    # Positive U means upstream relative-to-fluid motion and positive rotation yields propulsion.
    # [F,T] = [[A,-B],[-B,D]] @ [U,w].
    if mode == "rotation":
        w_requested = 2*math.pi*FREQ_MAX*cmd
        w_limit = TORQUE_MAX/(D-B*B/A)
        w = min(w_requested,w_limit)  # synchronous feasibility cap; NOT asynchronous step-out dynamics
        U = B/A*w
        F = 0.
        T = (D-B*B/A)*w
        cap = w_requested > w_limit + 1e-12
    else:
        w = 0. # assumes separate orientation-holding field can balance coupling torque
        F_req = M*G_MAX*cmd
        U = min(F_req/A,TORQUE_MAX/B)
        F = A*U
        T = -B*U
        cap = F_req > F + 1e-18
    assert abs(T) <= TORQUE_MAX*(1+1e-12)
    assert F <= M*G_MAX*(1+1e-12)
    dissipation = A*U*U - 2*B*U*w + D*w*w
    workrate = F*U+T*w
    assert math.isclose(dissipation,workrate,rel_tol=1e-10,abs_tol=1e-22)
    v = U-flow
    # Clearance-based velocity-gradient proxy, conservative algebraic sum; not maximum physical shear.
    shear = 4*flow/radius + (abs(U)+abs(w)*R_HELIX)/(radius-R_OUT)
    stress_proxy = mu*shear
    # Local Reynolds scale using wire diameter and tip speed; not a guarantee of Stokes everywhere.
    re_tip = RHO*math.hypot(U,w*R_HELIX)*(2*R_WIRE)/mu
    # Body diameter and length scales are also reported.
    re_body = RHO*abs(U)*(2*R_OUT)/mu
    re_length = RHO*abs(U)*(TURNS*PITCH)/mu
    duration = DIST/v if v>0 else None
    return dict(command=cmd, relative_speed_mm_s=1e3*U, ground_speed_mm_s=1e3*v,
                abs_error_mm_s=1e3*abs(v-TARGET), target_met=bool(abs(v-TARGET)<=TOL),
                input_at_bound=bool(cmd>=1-1e-12 or cmd<=1e-12), limited_by_torque=bool(cap),
                angular_speed_hz=w/(2*math.pi), axial_force_n=F, torque_nm=T,
                mu_pa_s=mu, hydrodynamic_power_w=workrate, time_s=duration,
                hydrodynamic_work_uj=(workrate*duration*1e6 if duration is not None else None),
                clearance_stress_proxy_pa=stress_proxy, exposure_proxy_pa_s=(stress_proxy*duration if duration is not None else None),
                re_tip=re_tip,re_body=re_body,re_length=re_length)


def infer_command(mode, case, exponent, rng=None, sigma=0.0):
    # Probe outputs are independently measured noisy samples, not target response leakage.
    y0=response(mode,0,case,exponent)["ground_speed_mm_s"]
    y1=response(mode,PROBE,case,exponent)["ground_speed_mm_s"]
    if rng is not None:
        y0+=float(rng.normal(0,sigma)); y1+=float(rng.normal(0,sigma))
    gain=(y1-y0)/PROBE
    if gain<=1e-9:
        return 1.0,float(gain)
    return float(np.clip((TARGET*1e3-y0)/gain,0,1)),float(gain)


def run_test(exponent=2.0,sigma=0.008,seed=41):
    rng=np.random.default_rng(seed)
    # Fixed nominal controller is frozen at exp=2, unaffected by held-out environment.
    fixed={m:infer_command(m,NOMINAL,2)[0] for m in MODES}
    rows=[]
    for i,case in enumerate(TEST_CASES,1):
        for mode in MODES:
            adapted,gain=infer_command(mode,case,exponent,rng,sigma)
            for policy,command in zip(POLICIES,(fixed[mode],adapted)):
                o=response(mode,command,case,exponent)
                rows.append(dict(case_id=f"H{i:02}",tube_radius_mm=case[0]*1e3,downstream_flow_mm_s=case[1]*1e3,
                                 viscosity_multiplier=case[2],wall_exponent=exponent,probe_noise_sd_mm_s=sigma,
                                 mode=mode,policy=policy,probe_gain_mm_s_fraction=(gain if policy==POLICIES[1] else None),**o))
    assert len(rows)==len(TEST_CASES)*len(MODES)*len(POLICIES)
    assert len({(x["case_id"],x["mode"],x["policy"]) for x in rows})==len(rows)
    return rows,fixed


def summarise(rows):
    out={}
    for m,p in itertools.product(MODES,POLICIES):
        a=[r for r in rows if r["mode"]==m and r["policy"]==p]
        hit=[r for r in a if r["target_met"]]
        out[f"{m}/{p}"]={"n_cases":len(a),"target_met":len(hit),
                        "target_success_pct":100*len(hit)/len(a),
                        "mae_mm_s":float(np.mean([r["abs_error_mm_s"] for r in a])),
                        "command_at_bound_n":sum(r["input_at_bound"] for r in a),
                        "torque_limited_n":sum(r["limited_by_torque"] for r in a),
                        "no_upstream_progress_n":sum(r["time_s"] is None for r in a),
                        "max_re_tip":float(max(r["re_tip"] for r in a)),
                        "max_re_body":float(max(r["re_body"] for r in a)),
                        "max_re_length":float(max(r["re_length"] for r in a))}
    # Pairwise physics comparison ONLY successful matching cases for both probe-calibrated modes.
    pairs=[]
    for i in sorted(set(r["case_id"] for r in rows)):
        a={r["mode"]:r for r in rows if r["case_id"]==i and r["policy"]==POLICIES[1]}
        if all(a[m]["target_met"] for m in MODES):
            pairs.append(a)
    paired={"n_pairs":len(pairs)}
    for m in MODES:
        for field in ("hydrodynamic_work_uj","clearance_stress_proxy_pa","exposure_proxy_pa_s"):
            paired[f"{m}_median_{field}"]=float(np.median([pair[m][field] for pair in pairs])) if pairs else None
    return out,paired


def checks(rows):
    tested=0
    for case in [NOMINAL]+TEST_CASES:
        for m in MODES:
            arr=[response(m,c,case) for c in np.linspace(0,1,30)]
            assert all(np.diff([t["ground_speed_mm_s"] for t in arr])>=-1e-10)
            assert math.isclose(arr[0]["ground_speed_mm_s"],-case[1]*1e3,abs_tol=1e-12)
            assert all(x["hydrodynamic_power_w"]>=-1e-20 for x in arr)
            assert all(x["clearance_stress_proxy_pa"]>=0 for x in arr)
            tested+=len(arr)
    assert all(math.isfinite(r["ground_speed_mm_s"]) for r in rows)
    assert all(r["time_s"] is not None or r["ground_speed_mm_s"]<=0 for r in rows)
    assert all(abs(r["command"]-rows[0]["command"])<1e-12 for r in rows if r["mode"]==rows[0]["mode"] and r["policy"]==rows[0]["policy"])
    return {"status":"PASS","response_grid_evaluations":tested,
            "assertions":["positive definite drag matrix","force and torque caps",
                          "nonnegative dissipative power and power balance",
                          "monotone command response","zero actuation drift",
                          "fixed nominal command constant across held-out cases",
                          "unique complete paired case-policy rows","finite speed and no-progress duration handling"]}


def writecsv(path,rows):
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)


def figures(rows,summ,paired,path):
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False})
    fig,axs=plt.subplots(1,3,figsize=(12.8,4.2),layout="constrained")
    colors={"rotation":"#174F7A","gradient":"#D07A27"}
    for j,m in enumerate(MODES):
        ax=axs[0]
        for k,p in enumerate(POLICIES):
            a=summ[f"{m}/{p}"]
            ax.bar(j*2.8+k,a["target_success_pct"],color=colors[m],alpha=(.50 if k==0 else 1))
            ax.text(j*2.8+k,a["target_success_pct"]+2,f'{a["target_met"]}/{a["n_cases"]}',ha="center",fontsize=9)
    axs[0].set_xticks([.5,3.3],["Rotation","Gradient"])
    axs[0].set_ylim(0,112);axs[0].set_ylabel("Cases meeting target (%)")
    axs[0].set_title("A. Held-out target speed")
    axs[0].text(.05,.98,"Light: fixed\nDark: two-probe",transform=axs[0].transAxes,va="top",fontsize=9)
    for m in MODES:
        fixed=[x for x in rows if x["mode"]==m and x["policy"]==POLICIES[0]]
        adap=[x for x in rows if x["mode"]==m and x["policy"]==POLICIES[1]]
        axs[1].scatter([x["abs_error_mm_s"] for x in fixed],[x["abs_error_mm_s"] for x in adap],label=m.title(),alpha=.7,color=colors[m],s=28)
    maxerr=max(x["abs_error_mm_s"] for x in rows)
    axs[1].plot([0,maxerr],[0,maxerr],"--",color="gray",linewidth=1)
    axs[1].set(xlabel="Fixed nominal absolute error (mm/s)",ylabel="Two-probe absolute error (mm/s)",title="B. Paired speed error")
    axs[1].legend(frameon=False)
    ids=sorted(set(x["case_id"] for x in rows))
    pairs=[]
    for id_ in ids:
        x={r["mode"]:r for r in rows if r["case_id"]==id_ and r["policy"]==POLICIES[1]}
        if all(x[m]["target_met"] for m in MODES):pairs.append(x)
    for m in MODES:
        axs[2].scatter([x[m]["hydrodynamic_work_uj"] for x in pairs],[x[m]["clearance_stress_proxy_pa"] for x in pairs],label=m.title(),color=colors[m],alpha=.75,s=32)
    axs[2].set(xlabel="Hydrodynamic work over 10 mm (µJ)",ylabel="Clearance stress proxy (Pa)",title=f"C. Matched successful cases (n={len(pairs)})")
    axs[2].legend(frameon=False)
    fig.suptitle("Synthetic vascular analogue screening — not CFD or experimental validation",fontweight="bold",fontsize=13)
    fig.savefig(path,dpi=190)
    plt.close(fig)


def main():
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,default=HERE);args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    rows,fixed=run_test();summ,paired=summarise(rows)
    testqa=checks(rows)
    sensitivity=[]
    for exp,sig in itertools.product((1.,2.,3.),(0.,0.008,0.020)):
        rr,_=run_test(exp,sig)
        ss,pp=summarise(rr)
        for key,val in ss.items():
            m,p=key.split("/")
            sensitivity.append(dict(wall_exponent=exp,probe_noise_sd_mm_s=sig,mode=m,policy=p,**val,matched_successful_pair_n=pp["n_pairs"]))
    out={"model":"illustrative 1D axial resistance surrogate","seed":41,"target_speed_mm_s":TARGET*1000,
         "target_tolerance_mm_s":TOL*1000,"trip_distance_mm":DIST*1000,"held_out_cases":len(TEST_CASES),
         "fixed_nominal_commands":fixed,"metrics":summ,"paired_success_physics":paired,"qa":testqa}
    writecsv(args.out/"results.csv",rows);writecsv(args.out/"sensitivity.csv",sensitivity)
    (args.out/"results.json").write_text(json.dumps(out,indent=2)+"\n")
    figures(rows,summ,paired,args.out/"comparison.png")
    print(json.dumps(out,indent=2))

if __name__=="__main__":main()
