#!/usr/bin/env python3
"""R7 concept calculations: kinematics, assumed gravity loads, and gripper screening.

Run: python calculations.py
Requires NumPy. Generates calculations.json and validation_results.txt beside itself.
All geometry is in metres/radians internally. No CAD kernel, physical simulation,
collision model, measured material data, or actuator catalogue is used.
"""
from pathlib import Path
import json
import math
import numpy as np

ROOT = Path(__file__).resolve().parent
GRAVITY = 9.81
CENTRES = np.array([[0,0,55],[0,0,140],[60,0,140],[280,0,140],
                    [330,0,140],[490,0,140],[540,0,140]],dtype=float)/1000
AXES = np.array([[0,0,1],[0,1,0],[1,0,0],[0,1,0],[1,0,0],[0,1,0],[1,0,0]],float)
TCP = np.array([650,0,140],float)/1000
# These are design exploration bounds, NOT collision-verified operating limits.
LIMITS_DEG = np.array([[-170,170],[-85,85],[-170,170],[-135,135],
                       [-170,170],[-100,100],[-170,170]],float)
MASS_KG = np.array([.70,.60,1.15,.65,.70,.45,.55],float)
COM_HOME = np.array([[0,0,100],[35,0,140],[170,0,140],[305,0,140],
                    [415,0,140],[515,0,140],[605,0,140]],float)/1000
MASS_LABELS = [
    'Yaw carrier + shoulder drive stator',
    'Shoulder output + upper-roll drive stator',
    'Upper arm + elbow drive stator',
    'Elbow output + forearm-roll drive stator',
    'Forearm + wrist-pitch drive stator',
    'Wrist-pitch output + tool-roll drive stator',
    'Tool-roll output + full gripper including assumed 0.20 kg servo',
]
PAYLOAD_KG=.50
FIXED_BASE_KG=2.50
SIZING_FACTOR=2.0
BENT_POSE_DEG=np.array([20,-35,25,55,-20,-30,10],float)


def rotation(axis, angle):
    """Right-handed Rodrigues rotation about a unit axis."""
    a=np.asarray(axis,float)
    k=np.array([[0,-a[2],a[1]],[a[2],0,-a[0]],[-a[1],a[0],0]])
    return np.eye(3)+math.sin(angle)*k+(1-math.cos(angle))*(k@k)


def forward(q, payload_offset_tool=(0,0,0)):
    """Return axes/centres in world, after-joint rotations, COMs and TCP.

    Link i frame is at joint i after that joint's rotation. Home origins are
    specified in the all-zero world frame. TCP and payload offsets are fixed
    to link 7. Revolute-positive follows the right-hand rule.
    """
    q=np.asarray(q,float)
    if q.shape!=(7,):
        raise ValueError('Expected seven joint angles in radians')
    p=np.zeros(3); R=np.eye(3); previous=np.zeros(3)
    centres=[]; axes=[]; rotations=[]; coms=[]
    for i in range(7):
        p=p+R@(CENTRES[i]-previous)
        centres.append(p.copy()); axes.append(R@AXES[i])
        R=R@rotation(AXES[i],q[i])
        rotations.append(R.copy())
        coms.append(p+R@(COM_HOME[i]-CENTRES[i]))
        previous=CENTRES[i]
    tcp=p+R@(TCP-CENTRES[-1])
    payload=tcp+R@np.array(payload_offset_tool,float)
    return {'centres':np.array(centres),'axes':np.array(axes),'rotations':np.array(rotations),
            'coms':np.array(coms),'tcp':tcp,'orientation':R,'payload_com':payload}


def jacobian(q):
    state=forward(q)
    J=np.empty((6,7))
    for i in range(7):
        J[:3,i]=np.cross(state['axes'][i],state['tcp']-state['centres'][i])
        J[3:,i]=state['axes'][i]
    return J


def gravity_holding(q, payload_kg=PAYLOAD_KG, payload_offset_tool=(0,0,0)):
    s=forward(q,payload_offset_tool)
    tau=np.zeros(7)
    for i in range(7):
        # Only rigid groups after and including joint i act on that joint.
        for k in range(i,7):
            force=np.array([0,0,-GRAVITY*MASS_KG[k]])
            tau[i]-=np.dot(s['axes'][i], np.cross(s['coms'][k]-s['centres'][i],force))
        force=np.array([0,0,-GRAVITY*payload_kg])
        tau[i]-=np.dot(s['axes'][i],np.cross(s['payload_com']-s['centres'][i],force))
    return tau


def potential_energy(q):
    s=forward(q)
    return GRAVITY*(np.dot(MASS_KG,s['coms'][:,2])+PAYLOAD_KG*s['payload_com'][2])


def run():
    checks=[]
    zero=np.zeros(7)
    bent=np.radians(BENT_POSE_DEG)
    s0=forward(zero); sb=forward(bent)
    home_tcp_error=float(np.max(np.abs(s0['tcp']-TCP)))
    assert home_tcp_error < 1e-12
    checks.append(('Home TCP equals [650, 0, 140] mm',home_tcp_error < 1e-12,home_tcp_error))
    assert np.allclose(s0['centres'],CENTRES)
    checks.append(('Home joint centres match specification',True,float(np.max(abs(s0['centres']-CENTRES)))))
    J=jacobian(bent)
    eps=1e-6
    fd=np.zeros((3,7)); dU=np.zeros(7)
    for i in range(7):
        dq=np.zeros(7); dq[i]=eps
        fd[:,i]=(forward(bent+dq)['tcp']-forward(bent-dq)['tcp'])/(2*eps)
        dU[i]=(potential_energy(bent+dq)-potential_energy(bent-dq))/(2*eps)
    jac_error=float(np.max(np.abs(J[:3]-fd)))
    assert jac_error<1e-8
    checks.append(('Analytic positional Jacobian matches finite difference',jac_error<1e-8,jac_error))
    grav_error=float(np.max(abs(gravity_holding(bent)-dU)))
    assert grav_error<1e-7
    checks.append(('Gravity holding torques match potential-energy gradient',grav_error<1e-7,grav_error))
    rank_home=int(np.linalg.matrix_rank(jacobian(zero),tol=1e-9))
    rank_bent=int(np.linalg.matrix_rank(J,tol=1e-9))
    assert rank_bent==6
    checks.append(('Bent pose has full 6D task-space rank',rank_bent==6,rank_bent))
    assert rank_home<6
    checks.append(('Straight home is correctly identified as singular',rank_home<6,rank_home))
    home_torque=gravity_holding(zero)
    assert np.allclose(abs(home_torque[[1,3,5]]),[15.6444975,5.6922525,1.515645],atol=1e-9)
    checks.append(('Horizontal gravity pitch torques match hand calculation',True,abs(home_torque[[1,3,5]]).tolist()))
    # Reproducible unfiltered joint-box sample. It includes geometrically infeasible
    # poses, is not a proof of global maximum, and is not a motion plan.
    rng=np.random.default_rng(20261031)
    samples=np.radians(rng.uniform(LIMITS_DEG[:,0],LIMITS_DEG[:,1],size=(4096,7)))
    max_abs=np.abs(home_torque).copy(); max_q=np.zeros((7,7))
    for q in samples:
        tau=abs(gravity_holding(q))
        for i in range(7):
            if tau[i]>max_abs[i]: max_abs[i]=tau[i]; max_q[i]=np.degrees(q)
    roll_cases_deg=np.array([[0,0,90,90,0,0,0],[0,0,0,0,90,90,0]],float)
    roll_case_tau=[gravity_holding(np.radians(q)) for q in roll_cases_deg]
    assert abs(abs(roll_case_tau[0][2])-5.6922525)<1e-9
    assert abs(abs(roll_case_tau[1][4])-1.515645)<1e-9
    checks.append(('Constructed bent configurations load J3 and J5',True,[float(abs(roll_case_tau[0][2])),float(abs(roll_case_tau[1][4]))]))
    # Axial wrist torque with a deliberate 25 mm payload COM eccentricity.
    eccentric_tau=gravity_holding(zero,payload_offset_tool=(0,.025,0))
    checks.append(('25 mm payload eccentricity produces wrist-roll load',abs(eccentric_tau[6])>.12,float(abs(eccentric_tau[6]))))
    assert abs(eccentric_tau[6])>.12
    mass_table=[dict(group=f'C{i+1}',description=MASS_LABELS[i],mass_kg=float(MASS_KG[i]),
                     home_com_mm=(COM_HOME[i]*1000).tolist()) for i in range(7)]
    mass_table.append(dict(group='payload',description='Nominal object at TCP',mass_kg=PAYLOAD_KG,home_com_mm=(TCP*1000).tolist()))
    total_moving=float(sum(MASS_KG))
    home_base_axis_moment=float(abs(home_torque[1]))
    gross=float(total_moving+PAYLOAD_KG+FIXED_BASE_KG)
    support_half_width=.100
    net_tip_moment=home_base_axis_moment-gross*GRAVITY*support_half_width
    system_com_x=home_base_axis_moment/(gross*GRAVITY)
    friction=.5; grip_factor=2.; spool_radius=.008; tendon_offset=.014; contact_lever=.050; tendon_eta=.70
    grip_normal_per_finger=grip_factor*PAYLOAD_KG*GRAVITY/(2*friction)
    tendon_per_finger=grip_normal_per_finger*contact_lever/tendon_offset
    spool_estimate=2*tendon_per_finger*spool_radius/tendon_eta
    # A differential/equalizer must split the combined tendon pull; a rigid spool
    # pulling independent fixed-length lines is not itself a force equalizer.
    data={
      'project':'R7 Soft Arm - engineering concept V0.1',
      'status':'Analytical design estimates; not measured hardware or validated load rating',
      'gravity_m_per_s2':GRAVITY,
      'coordinate_convention':'X forward, Y left, Z up; right-handed positive angles',
      'joint_centres_home_mm':(CENTRES*1000).tolist(),'joint_axes_home':AXES.tolist(),
      'exploration_limits_deg':LIMITS_DEG.tolist(),'tcp_home_mm':(TCP*1000).tolist(),
      'mass_budget':mass_table,'moving_structure_and_actuators_kg':total_moving,
      'payload_kg':PAYLOAD_KG,'fixed_base_mass_assumption_kg':FIXED_BASE_KG,
      'home_holding_torque_signed_Nm':home_torque.tolist(),
      'home_holding_torque_magnitude_Nm':abs(home_torque).tolist(),
      'provisional_pitch_gravity_allowance_factor':SIZING_FACTOR,
      'provisional_pitch_output_allowance_Nm':dict(J2=float(SIZING_FACTOR*abs(home_torque[1])),J4=float(SIZING_FACTOR*abs(home_torque[3])),J6=float(SIZING_FACTOR*abs(home_torque[5]))),
      'bent_pose_deg':BENT_POSE_DEG.tolist(),'bent_tcp_mm':(sb['tcp']*1000).tolist(),
      'bent_holding_torque_Nm':gravity_holding(bent).tolist(),
      'home_jacobian_rank':rank_home,'bent_jacobian_rank':rank_bent,
      'gravity_sample':{'count':4096,'seed':20261031,'collision_filtered':False,'guaranteed_global_maximum':False,
                        'max_abs_Nm':max_abs.tolist(),'argmax_pose_deg':max_q.tolist()},
      'roll_load_cases':{'poses_deg':roll_cases_deg.tolist(),'holding_torques_Nm':[x.tolist() for x in roll_case_tau],'collision_checked':False,'description':'Constructed analytical poses demonstrating roll-axis gravity loads; not physical motion commands'},
      'wrist_roll_example':{'payload_eccentricity_tool_y_mm':25,'home_holding_torque_Nm':float(eccentric_tau[6])},
      'unanchored_base':{'plate_width_mm':200,'gross_mass_kg':gross,
                        'home_overturning_moment_about_base_axis_Nm':home_base_axis_moment,
                        'assumed_ground_support_half_width_m':support_half_width,
                        'system_com_x_m':system_com_x,'net_overturning_about_front_edge_Nm':net_tip_moment,
                        'stable_at_home':net_tip_moment<=0},
      'gripper_simplified_pinch_screen':{'payload_kg':PAYLOAD_KG,'assumed_friction_coefficient':friction,
          'load_factor':grip_factor,'normal_force_required_each_finger_N':grip_normal_per_finger,
          'assumed_contact_lever_mm':contact_lever*1000,'assumed_tendon_offset_mm':tendon_offset*1000,
          'ideal_tendon_tension_each_N':tendon_per_finger,'spool_radius_mm':spool_radius*1000,
          'assumed_transmission_efficiency':tendon_eta,'minimum_motor_torque_from_load_only_Nm':spool_estimate,
          'excludes':['elastic return moment','guide friction variation','contact geometry changes','acceleration','creep'],
          'is_gripper_prediction':False},
      'checks':[{'check':name,'passed':bool(passed),'value':value} for name,passed,value in checks],
      'limitations':['Masses and COMs are assumptions, not CAD/material extraction.',
                     'No gearbox dynamics, friction, thermal model, impacts, cable drag, or external contact wrench.',
                     'Joint limits and test poses have not been verified against solid CAD collision.',
                     'Sampling is for gravity screening only and cannot establish global joint torque ratings.',
                     'No elastic deformation or grasp simulation has been run.']
    }
    (ROOT/'calculations.json').write_text(json.dumps(data,indent=2)+'\n')
    lines=['R7 SOFT ARM - ANALYTICAL CHECK RESULTS','All checks concern the mathematical concept model only.','']
    lines += [('PASS' if passed else 'FAIL')+' | '+name+' | '+str(value) for name,passed,value in checks]
    lines += ['','No Fusion runtime, collision, FEA, hardware, or soft-material simulation tests are represented here.']
    (ROOT/'validation_results.txt').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'home_torque_Nm':home_torque.tolist(),'bent_tcp_mm':(sb['tcp']*1000).tolist(),
                      'rank_home':rank_home,'rank_bent':rank_bent,'sample_max_abs_Nm':max_abs.tolist(),
                      'gripper_load_only_torque_Nm':spool_estimate,'checks_passed':all(x[1] for x in checks)},indent=2))

if __name__=='__main__': run()
