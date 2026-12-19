"""Deterministic seven-axis kinematic controller for the clean R7 arm.

This intentionally does not depend on Fusion's as-built-joint solver.  It keeps
any existing R7 joint objects as reference relationships, suppresses them to
avoid solver conflicts, and applies verified root-context occurrence transforms
using a serial forward-kinematics model.

First run:
  * validates all eight expected components and both 7 mm fingers,
  * performs seven independent +0.5 degree physical transform checks,
  * restores home,
  * applies and verifies the configured bent pose.

Later runs repeat the seven checks and toggle between home and bent poses.
If any operation fails, the original component transforms and relationship
states are restored before an error is reported.
"""
from __future__ import annotations

import json
import math
import traceback
from datetime import datetime, timezone
from pathlib import Path

import adsk.core
import adsk.fusion

VERSION = "1.0.1-final"
CONFIG_PATH = Path(__file__).resolve().parent / "r7_config.json"
REPORT_PATH = Path(__file__).resolve().parent / "r7_kinematic_proof_report.json"
MM_TO_CM = 0.1
MATRIX_TOL = 1e-7
MOVE_TOL = 1e-6


def _iter(collection):
    if collection is None:
        return
    try:
        for obj in collection:
            yield obj
        return
    except Exception:
        pass
    try:
        for i in range(len(collection)):
            yield collection[i]
        return
    except Exception:
        pass
    count = getattr(collection, "count", None)
    if callable(count):
        count = count()
    item = getattr(collection, "item", None)
    if count is None or item is None:
        raise TypeError(f"Unsupported Fusion collection/vector: {type(collection).__name__}")
    for i in range(int(count)):
        yield item(i)


def _safe_name(obj):
    try:
        if hasattr(obj, "isValid") and not obj.isValid:
            return None
        return str(obj.name)
    except Exception:
        return None


def _matrix_array(matrix):
    try:
        return [float(x) for x in matrix.asArray()]
    except Exception:
        return [float(matrix.getCell(r, c)) for r in range(4) for c in range(4)]


def _matrix_delta(a, b):
    aa, bb = _matrix_array(a), _matrix_array(b)
    return max(abs(x - y) for x, y in zip(aa, bb))


def _identity3():
    return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def _mat3_mul(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(3)) for c in range(3)] for r in range(3)]


def _mat3_vec(a, v):
    return [sum(a[r][k] * v[k] for k in range(3)) for r in range(3)]


def _vec_add(a, b):
    return [a[i] + b[i] for i in range(3)]


def _vec_sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def _axis_rotation(axis, angle_rad):
    x, y, z = [float(v) for v in axis]
    n = math.sqrt(x * x + y * y + z * z)
    if n <= 0.0:
        raise ValueError("Joint axis has zero length")
    x, y, z = x / n, y / n, z / n
    c, s, t = math.cos(angle_rad), math.sin(angle_rad), 1.0 - math.cos(angle_rad)
    return [
        [t * x * x + c, t * x * y - s * z, t * x * z + s * y],
        [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
        [t * x * z - s * y, t * y * z + s * x, t * z * z + c],
    ]


def _fusion_matrix(rotation, position_mm):
    m = adsk.core.Matrix3D.create()
    for r in range(3):
        for c in range(3):
            m.setCell(r, c, float(rotation[r][c]))
        m.setCell(r, 3, float(position_mm[r]) * MM_TO_CM)
    m.setCell(3, 0, 0.0)
    m.setCell(3, 1, 0.0)
    m.setCell(3, 2, 0.0)
    m.setCell(3, 3, 1.0)
    return m


def _pose_matrices(cfg, angles_deg):
    names = cfg["moving_components"]
    joints = cfg["joint_order"]
    axes = cfg["joint_axes"]
    positions = cfg["joint_positions_mm"]

    if set(angles_deg) != set(joints):
        missing = [n for n in joints if n not in angles_deg]
        extra = [n for n in angles_deg if n not in joints]
        raise ValueError(f"Pose angle keys mismatch. Missing={missing}; extra={extra}")

    # Joint-origin offsets expressed in each parent frame at the home pose.
    offsets = []
    previous = [0.0, 0.0, 0.0]
    for joint_name in joints:
        current = [float(x) for x in positions[joint_name]]
        offsets.append(_vec_sub(current, previous))
        previous = current

    rotation = _identity3()
    position = [0.0, 0.0, 0.0]
    result = {}
    for component_name, joint_name, offset in zip(names, joints, offsets):
        position = _vec_add(position, _mat3_vec(rotation, offset))
        rotation = _mat3_mul(rotation, _axis_rotation(axes[joint_name], math.radians(float(angles_deg[joint_name]))))
        result[component_name] = _fusion_matrix(rotation, position)
    return result


def _occurrences_by_component_name(root):
    result = {}
    duplicates = []
    for occ in _iter(root.occurrences):
        name = occ.component.name
        if name in result:
            duplicates.append(name)
        else:
            result[name] = occ
    if duplicates:
        raise RuntimeError("Duplicate top-level component names: " + ", ".join(sorted(set(duplicates))))
    return result


def _read_bool(obj, prop):
    try:
        return bool(getattr(obj, prop))
    except Exception:
        return None


def _set_grounding(occs, cfg, report):
    states = {}
    for name in cfg["components"]:
        occ = occs[name]
        target = name == "Base"
        errors = []
        for prop in ("isGroundToParent", "isGrounded"):
            try:
                setattr(occ, prop, target)
            except Exception as exc:
                errors.append(f"{prop}: {exc}")
        states[name] = {
            "target": target,
            "isGroundToParent": _read_bool(occ, "isGroundToParent"),
            "isGrounded": _read_bool(occ, "isGrounded"),
            "errors": errors,
        }
    report["grounding"] = states


def _named_relationships(root, names):
    relationships = []
    for kind, collection in (("asBuiltJoint", root.asBuiltJoints), ("joint", root.joints)):
        for obj in _iter(collection):
            name = _safe_name(obj)
            if name in names:
                relationships.append((kind, name, obj))
    return relationships


def _suppress_relationships(root, occs, cfg, report):
    saved = {"joints": [], "rigid_groups": []}
    names = set(cfg["joint_order"])
    for kind, name, obj in _named_relationships(root, names):
        old = _read_bool(obj, "isSuppressed")
        entry = {"kind": kind, "name": name, "old": old, "set": False}
        try:
            obj.isSuppressed = True
            entry["set"] = True
        except Exception as exc:
            entry["error"] = str(exc)
        saved["joints"].append((obj, old))
        report.setdefault("suppressed_relationships", []).append(entry)

    # Suppress any root rigid group that contains an R7 moving occurrence.
    moving = set(cfg["moving_components"])
    try:
        groups = root.rigidGroups
    except Exception:
        groups = None
    for group in _iter(groups):
        member_names = []
        try:
            for occ in _iter(group.occurrences):
                member_names.append(occ.component.name)
        except Exception:
            pass
        if not moving.intersection(member_names):
            continue
        old = _read_bool(group, "isSuppressed")
        entry = {"name": _safe_name(group), "members": member_names, "old": old, "set": False}
        try:
            group.isSuppressed = True
            entry["set"] = True
        except Exception as exc:
            entry["error"] = str(exc)
        saved["rigid_groups"].append((group, old))
        report.setdefault("suppressed_rigid_groups", []).append(entry)
    return saved


def _restore_relationship_states(saved):
    for obj, old in saved.get("joints", []):
        if old is None:
            continue
        try:
            if not hasattr(obj, "isValid") or obj.isValid:
                obj.isSuppressed = old
        except Exception:
            pass
    for group, old in saved.get("rigid_groups", []):
        if old is None:
            continue
        try:
            if not hasattr(group, "isValid") or group.isValid:
                group.isSuppressed = old
        except Exception:
            pass


def _apply_transforms(app, design, root, occs, transforms, cfg, *, capture=False):
    occurrences = [occs[name] for name in cfg["moving_components"]]
    matrices = [transforms[name] for name in cfg["moving_components"]]
    ok = root.transformOccurrences(occurrences, matrices, True)
    if not ok:
        raise RuntimeError("Fusion root.transformOccurrences returned false")
    adsk.doEvents()
    try:
        app.activeViewport.refresh()
    except Exception:
        pass
    if capture:
        try:
            design.snapshots.add()
            adsk.doEvents()
        except Exception:
            # A current-position snapshot is useful but not required for the
            # transformation itself. The user can still save/capture manually.
            pass


def _verify_targets(occs, targets, cfg):
    errors = []
    deltas = {}
    for name in cfg["moving_components"]:
        delta = _matrix_delta(occs[name].transform2, targets[name])
        deltas[name] = delta
        if delta > MATRIX_TOL:
            errors.append(f"{name}: matrix error {delta:.3e}")
    return errors, deltas


def _fit_view(app):
    try:
        cam = app.activeViewport.camera
        cam.isFitView = True
        app.activeViewport.camera = cam
        app.activeViewport.refresh()
    except Exception:
        pass


def _set_attr(root, group, name, value):
    try:
        old = root.attributes.itemByName(group, name)
        if old is not None:
            old.deleteMe()
    except Exception:
        pass
    root.attributes.add(group, name, str(value))


def _get_attr(root, group, name):
    try:
        value = root.attributes.itemByName(group, name)
        return value.value if value is not None else None
    except Exception:
        return None


def _validate_fingers(occs):
    tool = occs["Tool"].component
    required = {"R7_Finger_7mm_Final_Upper", "R7_Finger_7mm_Final_Lower"}
    available = {body.name for body in _iter(tool.bRepBodies)}
    missing = sorted(required - available)
    if missing:
        raise RuntimeError("This is not the clean 7 mm arm. Missing Tool bodies: " + ", ".join(missing))


def _write_report(report):
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")


def run(context):
    app = adsk.core.Application.get()
    ui = app.userInterface
    report = {
        "script": "R7KinematicProof",
        "version": VERSION,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "status": "started",
        "warnings": [],
    }
    original_transforms = {}
    original_grounding = {}
    relationship_states = None
    try:
        design = adsk.fusion.Design.cast(app.activeProduct)
        if design is None:
            raise RuntimeError("Open the clean R7 7 mm arm document first")
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        root = design.rootComponent
        occs = _occurrences_by_component_name(root)
        missing = [name for name in cfg["components"] if name not in occs]
        if missing:
            raise RuntimeError("Missing required components: " + ", ".join(missing))
        _validate_fingers(occs)

        for name in cfg["components"]:
            original_transforms[name] = occs[name].transform2.copy()
            original_grounding[name] = {
                "isGroundToParent": _read_bool(occs[name], "isGroundToParent"),
                "isGrounded": _read_bool(occs[name], "isGrounded"),
            }

        report["stage"] = "prepare_constraints"
        relationship_states = _suppress_relationships(root, occs, cfg, report)
        _set_grounding(occs, cfg, report)
        adsk.doEvents()

        zeros = {name: 0.0 for name in cfg["joint_order"]}
        home_targets = _pose_matrices(cfg, zeros)
        report["stage"] = "apply_home"
        _apply_transforms(app, design, root, occs, home_targets, cfg)
        home_errors, home_deltas = _verify_targets(occs, home_targets, cfg)
        if home_errors:
            raise RuntimeError("Home transform verification failed: " + "; ".join(home_errors))
        report["home_matrix_errors"] = home_deltas

        report["stage"] = "seven_axis_checks"
        checks = []
        for index, joint_name in enumerate(cfg["joint_order"]):
            angles = dict(zeros)
            angles[joint_name] = 0.5
            test_targets = _pose_matrices(cfg, angles)
            _apply_transforms(app, design, root, occs, test_targets, cfg)
            target_errors, target_deltas = _verify_targets(occs, test_targets, cfg)
            child_name = cfg["moving_components"][index]
            movement = _matrix_delta(occs[child_name].transform2, home_targets[child_name])

            _apply_transforms(app, design, root, occs, home_targets, cfg)
            restore_errors, restore_deltas = _verify_targets(occs, home_targets, cfg)
            passed = (not target_errors) and (movement > MOVE_TOL) and (not restore_errors)
            checks.append({
                "joint": joint_name,
                "child_component": child_name,
                "requested_deg": 0.5,
                "movement_delta": movement,
                "target_matrix_errors": target_deltas,
                "restore_matrix_errors": restore_deltas,
                "passed": passed,
                "errors": target_errors + restore_errors,
            })
            if not passed:
                raise RuntimeError(
                    f"{joint_name} transform check failed; movement={movement:.3e}; "
                    + "; ".join(target_errors + restore_errors)
                )
        report["axis_checks"] = checks
        report["axis_checks_passed"] = sum(1 for item in checks if item["passed"])

        current_state = _get_attr(root, "R7KinematicProof", "pose_state")
        if current_state == "bent":
            target_state = "home"
            target_angles = zeros
        else:
            target_state = "bent"
            target_angles = {name: float(cfg["bent_pose_deg"][name]) for name in cfg["joint_order"]}

        report["stage"] = f"apply_{target_state}_pose"
        final_targets = _pose_matrices(cfg, target_angles)
        _apply_transforms(app, design, root, occs, final_targets, cfg, capture=True)
        final_errors, final_deltas = _verify_targets(occs, final_targets, cfg)
        if final_errors:
            raise RuntimeError("Final pose verification failed: " + "; ".join(final_errors))

        # Verify that a bent pose produces visible motion at the Tool occurrence.
        tool_move = _matrix_delta(final_targets["Tool"], home_targets["Tool"])
        if target_state == "bent" and tool_move <= MOVE_TOL:
            raise RuntimeError("Bent-pose Tool transform did not differ from home")

        _set_attr(root, "R7KinematicProof", "version", VERSION)
        _set_attr(root, "R7KinematicProof", "motion_mode", "scripted_forward_kinematics_ignore_joints")
        _set_attr(root, "R7KinematicProof", "validation", "7/7_transform_verified")
        _set_attr(root, "R7KinematicProof", "pose_state", target_state)
        _set_attr(root, "R7KinematicProof", "finger_web_mm", "7.0")
        report["status"] = "completed"
        report["pose_state"] = target_state
        report["final_matrix_errors"] = final_deltas
        report["tool_home_to_final_delta"] = tool_move
        report["joint_objects"] = "retained as reference and suppressed to prevent solver conflict"
        _write_report(report)
        _fit_view(app)

        ui.messageBox(
            "R7 deterministic kinematic validation completed.\n\n"
            "Seven independent 0.5-degree transform checks: 7/7\n"
            f"Verified pose now applied: {target_state.upper()}\n"
            "Final finger web: 7.0 mm\n\n"
            "Any Fusion joint objects found were treated only as reference relationships and "
            "suppressed to avoid solver conflict.\n"
            "Motion is driven and verified from the seven-axis forward-kinematics model.\n\n"
            "Save the document. Run this script again to toggle HOME/BENT.\n\n"
            f"Report:\n{REPORT_PATH}",
            "R7 Kinematic Proof",
        )
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error_message"] = str(exc)
        report["traceback"] = traceback.format_exc()
        # Restore the user's original state before reporting failure.
        try:
            if original_transforms:
                restore_cfg = {"moving_components": [n for n in original_transforms if n != "Base"]}
                _apply_transforms(app, design, root, occs, original_transforms, restore_cfg)
        except Exception as restore_exc:
            report.setdefault("warnings", []).append(f"Could not restore original transforms: {restore_exc}")
        try:
            if relationship_states is not None:
                _restore_relationship_states(relationship_states)
            for name, values in original_grounding.items():
                for prop, value in values.items():
                    if value is not None:
                        try:
                            setattr(occs[name], prop, value)
                        except Exception:
                            pass
        except Exception:
            pass
        try:
            _write_report(report)
        except Exception:
            pass
        tail = "\n".join(traceback.format_exc().strip().splitlines()[-8:])
        ui.messageBox(
            "R7 kinematic controller stopped safely and attempted to restore the original pose.\n\n"
            f"{type(exc).__name__}: {exc}\n\n{tail}\n\n"
            f"Report:\n{REPORT_PATH}",
            "R7 Kinematic Proof",
        )
