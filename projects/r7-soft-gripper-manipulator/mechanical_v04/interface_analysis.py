"""Conditional load and dimensional screening of the proposed J7 flange joint.

Core calculations use Python's standard library; the optional whole-arm
increment reuses the existing NumPy engineering model. Writes
interface_analysis.json beside this file. This is an
external-load allocation and nominal envelope check, not a fastener strength,
preload, fatigue, housing/bearing, material or manufacturing qualification.
"""

from pathlib import Path
import json
import math


HERE = Path(__file__).resolve().parent
G = 9.81
INTERFACE_X_MM = 561.0
TOOL_COM_X_MM = 625.0
PAYLOAD_X_MM = 670.0
PAYLOAD_KG = 0.50
MOTOR_MASS_KG = 0.165
MOTOR_ASSUMED_COM_HOME_MM = [590.5, 0.0, 59.5]
BOLT_RADIUS_M = 0.018
BOLT_ANGLES_DEG = (45.0, 135.0, 225.0, 315.0)
BOLT_POSITIONS_M = [(0.0, BOLT_RADIUS_M*math.cos(math.radians(a)),
                     BOLT_RADIUS_M*math.sin(math.radians(a))) for a in BOLT_ANGLES_DEG]
SOURCES = {
    "screw_envelope": "https://www.ettinger.de/en/product-datasheet/bfd8036d2fb43ff1eda299c5ded0c745/create",
    "DIN_ISO_head_comparison": "https://www.wurthindustry.uk/web/media/downloads/brochures/en_wis/connect-volume-I.pdf",
    "nut_envelope": "https://www.pgb-europe.com/en-gb/246313/hexagon-nut-cl8-en-iso-4032-m4-zp",
    "fastener_design_background": "https://ntrs.nasa.gov/citations/19900009424",
}


def cross(a, b):
    return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]


def norm(values):
    return math.sqrt(sum(value*value for value in values))


def load_wrench(tool_mass_kg, payload_y_mm, gravity_direction=(0, 0, -1), multiplier=1.0,
                tool_com_home_mm=None):
    """External wrench at X561, with the assumed mass applied palm-side.

    The reference case places the Tool budget at [625,0,140]; the optional COM
    supplies the separate weighted motor-placement case. Neither is an exact
    partition of the previous whole-C7 mass budget.
    """
    if abs(norm(gravity_direction)-1.0) > 1e-10:
        raise ValueError("gravity_direction must be a unit vector")
    tool_com = tool_com_home_mm if tool_com_home_mm is not None else [TOOL_COM_X_MM, 0.0, 140.0]
    tool_offset = [(tool_com[0]-INTERFACE_X_MM)/1000, tool_com[1]/1000,
                   (tool_com[2]-140.0)/1000]
    payload_offset = [(PAYLOAD_X_MM-INTERFACE_X_MM)/1000, payload_y_mm/1000, 0.0]
    tool_force = [tool_mass_kg*G*multiplier*value for value in gravity_direction]
    payload_force = [PAYLOAD_KG*G*multiplier*value for value in gravity_direction]
    tool_moment, payload_moment = cross(tool_offset, tool_force), cross(payload_offset, payload_force)
    return {"force_N": [a+b for a, b in zip(tool_force, payload_force)],
            "moment_Nm": [a+b for a, b in zip(tool_moment, payload_moment)]}


def bolt_station_actions(wrench):
    """Equal-stiffness rigid bolt-group allocation with no friction credit.

    Positive X action is an external separating load at that station. Negative
    X action represents compression allocation; it is not a negative bolt
    tension. These are not total preloaded screw forces.
    """
    fx, fy, fz = wrench["force_N"]
    mx, my, mz = wrench["moment_Nm"]
    count = len(BOLT_POSITIONS_M)
    sum_y2 = sum(p[1]**2 for p in BOLT_POSITIONS_M)
    sum_z2 = sum(p[2]**2 for p in BOLT_POSITIONS_M)
    polar = sum_y2+sum_z2
    result = []
    for angle, (_, y, z) in zip(BOLT_ANGLES_DEG, BOLT_POSITIONS_M):
        axial = fx/count + my*z/sum_z2 - mz*y/sum_y2
        shear_y = fy/count - mx*z/polar
        shear_z = fz/count + mx*y/polar
        result.append({"angle_deg": angle, "position_relative_to_interface_mm": [0, y*1000, z*1000],
                       "external_station_force_N": [axial, shear_y, shear_z],
                       "positive_separating_allocation_N": max(0.0, axial),
                       "shear_magnitude_N": math.hypot(shear_y, shear_z)})
    return result


def orientation_envelope(tool_mass_kg, payload_y_mm, multiplier, tool_com_home_mm=None):
    """Exact maxima over unit gravity direction within the linear group model.

    A linear functional's maximum is its coefficient norm. The maximum shear
    norm is the largest singular value of its 2x3 coefficient matrix, evaluated
    from the 2x2 Gram matrix. Individual maxima need not occur simultaneously.
    """
    basis = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    basis_actions = [bolt_station_actions(load_wrench(tool_mass_kg, payload_y_mm, direction, multiplier,
                                                     tool_com_home_mm))
                     for direction in basis]
    per_station = []
    for index, angle in enumerate(BOLT_ANGLES_DEG):
        axial = [items[index]["external_station_force_N"][0] for items in basis_actions]
        shear_y = [items[index]["external_station_force_N"][1] for items in basis_actions]
        shear_z = [items[index]["external_station_force_N"][2] for items in basis_actions]
        a, c = sum(v*v for v in shear_y), sum(v*v for v in shear_z)
        b = sum(y*z for y, z in zip(shear_y, shear_z))
        eigen_max = 0.5*(a+c+math.sqrt((a-c)**2+4*b*b))
        per_station.append({"angle_deg": angle,
                            "maximum_positive_separating_allocation_N": norm(axial),
                            "maximum_shear_allocation_N": math.sqrt(max(0.0, eigen_max))})
    return {"method": "Closed-form maxima over all gravity directions, within the stated rigid linear allocation",
            "maxima_simultaneous": False, "station_maxima": per_station,
            "maximum_station_separating_allocation_N": max(p["maximum_positive_separating_allocation_N"] for p in per_station),
            "maximum_station_shear_allocation_N": max(p["maximum_shear_allocation_N"] for p in per_station)}


def case_result(tool_mass_kg, payload_y_mm, multiplier, tool_com_home_mm=None):
    tool_com = tool_com_home_mm if tool_com_home_mm is not None else [TOOL_COM_X_MM, 0.0, 140.0]
    wrench = load_wrench(tool_mass_kg, payload_y_mm, multiplier=multiplier,
                         tool_com_home_mm=tool_com)
    actions = bolt_station_actions(wrench)
    roll_first_moment_y = tool_mass_kg*tool_com[1]/1000 + PAYLOAD_KG*payload_y_mm/1000
    roll_first_moment_z = tool_mass_kg*(tool_com[2]-140.0)/1000
    return {"assumed_palm_side_tool_mass_kg": tool_mass_kg,
            "assumed_tool_group_weighted_COM_home_mm": list(tool_com),
            "payload_kg": PAYLOAD_KG, "payload_eccentricity_y_mm": payload_y_mm,
            "gravity_load_multiplier": multiplier,
            "home_external_wrench_at_X561": wrench,
            "home_external_roll_torque_magnitude_Nm": abs(wrench["moment_Nm"][0]),
            "home_external_bending_moment_magnitude_Nm": math.hypot(*wrench["moment_Nm"][1:]),
            "maximum_roll_torque_all_gravity_directions_Nm": G*multiplier*math.hypot(roll_first_moment_y, roll_first_moment_z),
            "home_station_actions": actions,
            "home_maximum_station_separating_allocation_N": max(p["positive_separating_allocation_N"] for p in actions),
            "home_maximum_station_shear_allocation_N": max(p["shear_magnitude_N"] for p in actions),
            "all_gravity_directions": orientation_envelope(tool_mass_kg, payload_y_mm, multiplier, tool_com)}


def motor_mass_distribution(tool_mass_kg):
    if tool_mass_kg < MOTOR_MASS_KG:
        raise ValueError("The stated total must include the 0.165 kg motor reference")
    remainder = tool_mass_kg-MOTOR_MASS_KG
    rest_com = [TOOL_COM_X_MM, 0.0, 140.0]
    weighted = [(MOTOR_MASS_KG*m+remainder*r)/tool_mass_kg
                for m, r in zip(MOTOR_ASSUMED_COM_HOME_MM, rest_com)]
    return {"total_assumed_palm_side_tool_mass_kg": tool_mass_kg,
            "motor_reference_mass_kg_included_in_total": MOTOR_MASS_KG,
            "remaining_assumed_mass_kg": remainder,
            "motor_assumed_COM_home_mm": MOTOR_ASSUMED_COM_HOME_MM,
            "remaining_mass_assumed_COM_home_mm": rest_com,
            "weighted_COM_home_mm": weighted,
            "status": "Conditional distribution; motor COM uses case centre, not measured mass properties"}


def whole_arm_motor_increment():
    """Only the torque change from relocating 165 g; no whole-arm redesign."""
    import types
    source = HERE.parent / "engineering" / "calculations.py"
    if not source.is_file():
        return {"available": False, "reason": "Original arm engineering source not present"}
    reference = types.ModuleType("r7_interface_arm_reference")
    reference.__file__ = str(source)
    try:
        exec(compile(source.read_text(encoding="utf-8"), str(source), "exec"), reference.__dict__)
    except ImportError as exc:
        return {"available": False, "reason": str(exc)}
    np = reference.np
    delta_tool_m = (np.array(MOTOR_ASSUMED_COM_HOME_MM)-np.array([625.0, 0.0, 140.0]))/1000
    force = np.array([0.0, 0.0, -G*MOTOR_MASS_KG])
    poses = {"home": np.zeros(7), "existing_bent": np.radians(reference.BENT_POSE_DEG)}
    output = {}
    for label, q in poses.items():
        state = reference.forward(q)
        delta_world = state["orientation"] @ delta_tool_m
        moment_change = np.cross(delta_world, force)
        delta_tau = -state["axes"] @ moment_change
        output[label] = {"angles_deg": np.degrees(q).tolist(),
                         "motor_COM_shift_world_mm": (delta_world*1000).tolist(),
                         "delta_holding_torque_signed_Nm_1x_gravity": delta_tau.tolist(),
                         "delta_holding_torque_signed_Nm_2x_gravity": (2*delta_tau).tolist()}
    return {"available": True, "method": "Existing arm axes/orientation; incremental moment of the relocated 0.165 kg only",
            "motor_COM_displacement_in_tool_home_frame_mm": (delta_tool_m*1000).tolist(),
            "independent_of_total_tool_mass_case": True,
            "scope": "No absolute whole-arm torque, mass partition, new sampling or motor rating is recomputed",
            "poses": output}


def nominal_dimensions():
    half = 18/math.sqrt(2)
    head_top, length = 557.02, 16.0
    washer_start, washer_t, nut_h = 565.0, 0.8, 3.2
    nut_end = washer_start+washer_t+nut_h
    countersink_depth = (9.0-4.5)/2
    lower_z = 140-half
    return {
        "rotor_flange_x_mm": [557, 561], "palm_flange_x_mm": [561, 565],
        "mating_plane_x_mm": INTERFACE_X_MM,
        "pilot_diameter_length_mm": [20, 2], "pilot_recess_diameter_depth_mm": [20.2, 2.2],
        "pilot_nominal_radial_clearance_mm": (20.2-20)/2,
        "pilot_nominal_bottom_clearance_mm": 2.2-2.0,
        "pilot_recess_remaining_central_flange_thickness_mm": 4.0-2.2,
        "pilot_function": "Radial location with clearance; circular pilot alone does not provide torsional indexing or axial retention",
        "bolt_pitch_circle_diameter_mm": 36, "through_hole_diameter_mm": 4.5,
        "counterseat_diameter_mm": 9.0, "counterseat_included_angle_deg": 90,
        "counterseat_to_through_hole_depth_mm": countersink_depth,
        "remaining_rotor_flange_land_mm": 4.0-countersink_depth,
        "counterseat_outer_radial_ligament_mm": 24-(18+9/2),
        "nominal_screw": {"callout": "M4 x 16, 0.7 mm pitch, 90-degree countersunk head, schematic thread geometry",
                           "head_envelope_diameter_height_mm": [8.96, 2.48],
                           "head_top_x_mm": head_top, "overall_length_mm_including_head": length,
                           "tip_x_mm": head_top+length,
                           "rear_socket_face_x_mm": 556,
                           "head_to_socket_axial_clearance_mm": head_top-556},
        "nominal_washer": {"ID_OD_thickness_mm": [4.3, 9, washer_t],
                            "x_bounds_mm": [washer_start, washer_start+washer_t]},
        "nominal_nut": {"across_flats_mm": 7, "ideal_hex_across_corners_mm": 7/math.cos(math.pi/6),
                         "height_mm": nut_h, "x_bounds_mm": [washer_start+washer_t, nut_end]},
        "screw_projection_beyond_nut_mm": head_top+length-nut_end,
        "screw_projection_in_nominal_thread_pitches": (head_top+length-nut_end)/0.7,
        "tail_clearance_bore_end_x_mm": 574,
        "screw_tip_to_relief_end_clearance_mm": 574-(head_top+length),
        "lower_bolt_centres_z_mm": lower_z,
        "unrelieved_deck_top_z_mm": 124,
        "unrelieved_lower_nut_bottom_z_mm": lower_z-7/math.sqrt(3),
        "washer_relief_diameter_mm": 9.2,
        "remaining_deck_floor_under_lower_washer_relief_mm": lower_z-9.2/2-120,
        "remaining_deck_floor_under_lower_nut_relief_mm": lower_z-4.15-120,
        "upper_cover_pocket_roof_thickness_mm": 159-157.5,
        "straight_rear_driver_access_with_rotor_installed": False,
        "assembly_sequence_requirement": "Fit and tighten rotor/gripper interface before inserting the rotor into the wrist; lower nut/washer insertion and carrier/cover access require the CAD agent's stated sequence",
        "scope": "Nominal geometry arithmetic; no manufacturing tolerances or dimensional-fit certification",
    }


def equilibrium_checks():
    """Reconstruct force and moment from bolt stations to check signs/units."""
    worst_force, worst_moment = 0.0, 0.0
    directions = [(1, 0, 0), (0, 1, 0), (0, 0, -1),
                  tuple(v/math.sqrt(14) for v in (1, 2, -3))]
    for mass in (0.55, 0.75, 1.0):
        for direction, tool_com in ((d, c) for d in directions
                                     for c in (None, motor_mass_distribution(mass)["weighted_COM_home_mm"])):
            wrench = load_wrench(mass, 25, direction, 2.0, tool_com)
            actions = bolt_station_actions(wrench)
            total_force, total_moment = [0.0]*3, [0.0]*3
            for position, action in zip(BOLT_POSITIONS_M, actions):
                force = action["external_station_force_N"]
                moment = cross(position, force)
                total_force = [a+b for a, b in zip(total_force, force)]
                total_moment = [a+b for a, b in zip(total_moment, moment)]
            worst_force = max(worst_force, max(abs(a-b) for a, b in zip(total_force, wrench["force_N"])))
            worst_moment = max(worst_moment, max(abs(a-b) for a, b in zip(total_moment, wrench["moment_Nm"])))
    if worst_force > 1e-10 or worst_moment > 1e-10:
        raise RuntimeError("Bolt-group force/moment reconstruction failed")
    return {"passed": True, "maximum_force_residual_N": worst_force,
            "maximum_moment_residual_Nm": worst_moment,
            "meaning": "Checks arithmetic equilibrium of the simplified allocation, not physical joint strength"}


def run():
    cases = [case_result(mass, eccentricity, multiplier) for mass in (0.55, 0.75, 1.0)
             for eccentricity in (0.0, 25.0) for multiplier in (1.0, 2.0)]
    motor_distributions = [motor_mass_distribution(mass) for mass in (0.55, 0.75, 1.0)]
    motor_cases = [case_result(item["total_assumed_palm_side_tool_mass_kg"], eccentricity,
                              multiplier, item["weighted_COM_home_mm"])
                   for item in motor_distributions for eccentricity in (0.0, 25.0)
                   for multiplier in (1.0, 2.0)]
    result = {
        "revision": "0.4", "date": "2026-11-01",
        "status": "Conditional dimensional and external-load screening; no certified load capacity",
        "interface": "J7 rotor-integral flange to gripper palm; original arm/TCP retained",
        "nominal_geometry": nominal_dimensions(),
        "load_assumptions": {
            "gravity_m_per_s2": G, "mating_plane_x_mm": INTERFACE_X_MM,
            "payload_kg": PAYLOAD_KG, "payload_x_mm": PAYLOAD_X_MM,
            "tool_mass_cases_kg": [0.55, 0.75, 1.0], "assumed_tool_com_x_mm": TOOL_COM_X_MM,
            "mass_convention": "For this interface-only screen, each named Tool budget is applied in full as an assumed palm-side carried mass at [625,0,140] mm. It is not an extracted mass or exact partition of the previous whole-C7 budgets.",
            "mass_partition_followup": "With known total C7 mass m7 and COM x7, upstream rotor mass mu and COM xu, use downstream mass m7-mu and moment m7*(x7-561)-mu*(xu-561), before adding payload. Do not assume the current unpartitioned budgets are a proven upper bound on bending.",
            "load_multiplier": "1x static gravity and an independently stated provisional 2x gravity multiplier; not a validated dynamic factor or factor of safety",
            "bolt_allocation": "Four identical stations on PCD36, rigid flange, equal stiffness; all shear/torsion allocated to bolts with no friction or pilot-load-sharing credit",
            "normal_allocation": "Linear normal reaction by bolt station; separating increments are reported, compression is a face-contact allocation; screw preload and contact separation are not solved",
        },
        "load_cases": cases,
        "motor_placement_sensitivity": {
            "status": "Separate conditional placement case; original reference load cases retained",
            "motor_vendor_CAD_placement": {"rotation_about_global_Z_deg": 90,
                                            "translation_mm": [575, 0, 59.5],
                                            "homogeneous_transform_mm": [[0, -1, 0, 575], [1, 0, 0, 0],
                                                                         [0, 0, 1, 59.5], [0, 0, 0, 1]]},
            "mass_basis": "Project-supplied catalog motor mass 0.165 kg, included within each palm-side total; case-centre COM is assumed, not measured or density-extracted",
            "reference_case_for_comparison": "Same total mass previously placed at [625,0,140] mm",
            "mass_distributions": motor_distributions,
            "load_cases": motor_cases,
            "whole_arm_increment_from_motor_placement": whole_arm_motor_increment(),
            "distinction_from_old_C7": "These palm-side totals are not the former whole-C7 total. Actual upstream rotor mass partition remains unresolved; the arm result is only a mass-relocation delta and does not add another motor mass.",
        },
        "verification": equilibrium_checks(),
        "open_items": [
            "Actual materials, printing/machining process, fastener strength class and compatible nut are not selected.",
            "No tightening torque, preload, locking method or sustained clamp force has been qualified.",
            "Head reduced loadability, thread stripping, countersink pull-through, washer bearing and local flange/deck strength are not checked.",
            "Prying, bolt/flange flexibility, fatigue, creep, impact and arbitrary cable/actuator loads are excluded.",
            "The circular pilot centres with clearance; preload friction and eventual bolt/hole bearing, not the pilot shape alone, transmit roll torque.",
            "Actual Tool mass partition and three-dimensional COM remain unresolved; the separate 165 g motor placement case uses an assumed case-centre COM and remainder COM.",
            "The J7 housing, bearing arrangement, motor coupling and rotor-to-housing axial retention remain unselected.",
            "Geometric clearance, assembly sequence and analytical equilibrium do not establish a demonstrated payload rating.",
        ],
        "sources": SOURCES,
    }
    path = HERE / "interface_analysis.json"
    path.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    summary = [{"assumed_palm_side_tool_mass_kg": item["assumed_palm_side_tool_mass_kg"],
                "gravity_multiplier": 2,
                "home_force_N": norm(item["home_external_wrench_at_X561"]["force_N"]),
                "home_roll_Nm": item["home_external_roll_torque_magnitude_Nm"],
                "home_bending_Nm": item["home_external_bending_moment_magnitude_Nm"],
                "maximum_linear_separating_allocation_per_station_N": item["all_gravity_directions"]["maximum_station_separating_allocation_N"],
                "maximum_linear_shear_allocation_per_station_N": item["all_gravity_directions"]["maximum_station_shear_allocation_N"]}
               for item in cases if item["payload_eccentricity_y_mm"] == 25 and item["gravity_load_multiplier"] == 2]
    motor_summary = [{"assumed_palm_side_tool_mass_kg": item["assumed_palm_side_tool_mass_kg"],
                      "weighted_COM_home_mm": item["assumed_tool_group_weighted_COM_home_mm"],
                      "home_bending_Nm_2x": item["home_external_bending_moment_magnitude_Nm"],
                      "maximum_roll_Nm_2x": item["maximum_roll_torque_all_gravity_directions_Nm"],
                      "maximum_separating_allocation_N_2x": item["all_gravity_directions"]["maximum_station_separating_allocation_N"],
                      "maximum_shear_allocation_N_2x": item["all_gravity_directions"]["maximum_station_shear_allocation_N"]}
                     for item in motor_cases if item["payload_eccentricity_y_mm"] == 25
                     and item["gravity_load_multiplier"] == 2]
    print(json.dumps({"output": path.name, "conditional_2x_cases": summary,
                      "motor_placement_2x_cases": motor_summary,
                      "whole_arm_motor_increment": result["motor_placement_sensitivity"]["whole_arm_increment_from_motor_placement"],
                      "equilibrium": result["verification"]}, indent=2, allow_nan=False))


if __name__ == "__main__":
    run()
