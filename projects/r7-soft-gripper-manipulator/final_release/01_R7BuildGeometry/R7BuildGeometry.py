"""Create the final clean R7 geometry with the selected 7 mm soft gripper.

This script intentionally creates no native Fusion joints.  It builds the eight
component groups using the geometry path that succeeded in Fusion, converts the
design to parametric/hybrid mode, validates the two 7 mm finger bodies, and then
leaves the document ready for the separately proven R7KinematicProof script.
"""

from __future__ import annotations
import json
import math
import traceback
from datetime import datetime, timezone
from pathlib import Path
import adsk.core
import adsk.fusion

MM = 0.1

def _p_mm(x, y, z):
    return adsk.core.Point3D.create(float(x)*MM, float(y)*MM, float(z)*MM)

def _v(x, y, z):
    return adsk.core.Vector3D.create(float(x), float(y), float(z))

def _m_translate_mm(x, y, z):
    m = adsk.core.Matrix3D.create()
    m.translation = _v(float(x)*MM, float(y)*MM, float(z)*MM)
    return m

def _iter(collection):
    """Iterate Fusion collections and API vector returns safely.

    Fusion's Python wrappers expose true collections and returned API vectors
    differently. Both support normal Python iteration, while vectors do not
    necessarily provide the Fusion collection ``count``/``item`` members.
    """
    if collection is None:
        return
    try:
        for obj in collection:
            yield obj
        return
    except TypeError:
        pass
    except Exception:
        # Fall through to indexed access for older/atypical wrappers.
        pass

    try:
        n = len(collection)
        for i in range(n):
            yield collection[i]
        return
    except Exception:
        pass

    count = getattr(collection, 'count', None)
    if callable(count):
        count = count()
    if count is None:
        raise TypeError(f"Unsupported Fusion collection/vector: {type(collection).__name__}")
    item = getattr(collection, 'item', None)
    if item is None:
        raise TypeError(f"Fusion collection has count but no item(): {type(collection).__name__}")
    for i in range(int(count)):
        yield item(i)


def _temp_box(center_mm, size_mm, length_dir=(1,0,0), width_dir=(0,1,0)):
    mgr = adsk.fusion.TemporaryBRepManager.get()
    obb = adsk.core.OrientedBoundingBox3D.create(
        _p_mm(*center_mm), _v(*length_dir), _v(*width_dir),
        float(size_mm[0])*MM, float(size_mm[1])*MM, float(size_mm[2])*MM)
    body = mgr.createBox(obb)
    if body is None: raise RuntimeError(f"Failed to create box at {center_mm} size {size_mm}")
    return body

def _temp_cylinder(p1_mm, p2_mm, radius_mm):
    mgr = adsk.fusion.TemporaryBRepManager.get()
    body = mgr.createCylinderOrCone(_p_mm(*p1_mm), float(radius_mm)*MM,
                                    _p_mm(*p2_mm), float(radius_mm)*MM)
    if body is None: raise RuntimeError(f"Failed to create cylinder {p1_mm}->{p2_mm}")
    return body

def _boolean(target, tool, op):
    if not adsk.fusion.TemporaryBRepManager.get().booleanOperation(target, tool, op):
        raise RuntimeError(f"Temporary B-Rep Boolean failed: {op}")
    return target

def _cut(target, tool):
    return _boolean(target, tool, adsk.fusion.BooleanTypes.DifferenceBooleanType)

def _union(target, tool):
    return _boolean(target, tool, adsk.fusion.BooleanTypes.UnionBooleanType)

def _transform_temp(body, matrix):
    if not adsk.fusion.TemporaryBRepManager.get().transform(body, matrix):
        raise RuntimeError("Temporary body transform failed")
    return body

def _persist_direct(component, temp_body, name, material=None, appearance=None):
    body = component.bRepBodies.add(temp_body)
    if body is None: raise RuntimeError(f"Fusion failed to persist direct body '{name}'")
    body.name = name
    if material is not None:
        try: body.material = material
        except Exception: pass
    if appearance is not None:
        try: body.appearance = appearance
        except Exception: pass
    return body

def _appearance_by_keywords(app, keywords):
    keys = tuple(k.lower() for k in keywords)
    try:
        libs = app.materialLibraries
        for li in range(libs.count):
            apps = libs.item(li).appearances
            for ai in range(apps.count):
                ap = apps.item(ai)
                if all(k in (ap.name or '').lower() for k in keys): return ap
    except Exception: pass
    return None

def _design_material(app, design, cfg, report):
    name = cfg['provisional_material']['name']
    mat = design.materials.itemByName(name)
    if mat: return mat
    fav = app.favoriteMaterials.itemByName(name)
    if fav is None: fav = app.favoriteMaterials.itemByName(cfg['provisional_material']['favorite_fallback_name'])
    if fav is None:
        report['warnings'].append('Favourite material not found; finger bodies have no copied physical material.')
        return None
    try:
        mat = design.materials.addByCopy(fav, name)
        report['finger_material_source'] = f"copied favourite '{fav.name}'"
        return mat
    except Exception as exc:
        report['warnings'].append(f'Could not copy favourite material: {exc}')
        return None

def _make_component(root, name, origin_mm):
    occ = root.occurrences.addNewComponent(_m_translate_mm(*origin_mm))
    if occ is None: raise RuntimeError(f"Failed to create component '{name}'")
    occ.component.name = name
    return occ, occ.component

def _build_finger_temp(f):
    L,T,W = float(f['length_mm']), float(f['thickness_mm']), float(f['width_mm'])
    web, sw, r = float(f['web_mm']), float(f['slot_width_mm']), float(f['slot_radius_mm'])
    straight = T-web-r
    if straight <= 0: raise RuntimeError('Finger slot depth invalid')
    body = _temp_box((L/2,T/2,W/2),(L,T,W))
    for x0 in f['slot_starts_mm']:
        rect = _temp_box((x0+sw/2,straight/2,W/2),(sw,straight+0.2,W+0.4))
        roof = _temp_cylinder((x0+sw/2,straight,-0.2),(x0+sw/2,straight,W+0.2),r)
        _union(rect,roof); _cut(body,rect)
    for x in f['clamp_hole_x_mm']:
        _cut(body,_temp_cylinder((x,T/2,-0.5),(x,T/2,W+0.5),f['clamp_hole_diameter_mm']/2))
    _cut(body,_temp_cylinder((-0.5,f['tendon_bore_y_mm'],f['tendon_bore_z_mm']),
                             (L+0.5,f['tendon_bore_y_mm'],f['tendon_bore_z_mm']),
                             f['tendon_bore_diameter_mm']/2))
    _cut(body,_temp_cylinder((f['anchor_x_mm'],f['anchor_y_mm'],-0.5),
                             (f['anchor_x_mm'],f['anchor_y_mm'],W+0.5),
                             f['anchor_hole_diameter_mm']/2))
    return body

def _create_base(c,s):
    p=_temp_box((0,0,6),(180,180,12))
    for x in (-75,75):
        for y in (-75,75): _cut(p,_temp_cylinder((x,y,-1),(x,y,13),4.2))
    _persist_direct(c,p,'BasePlate',appearance=s)
    _persist_direct(c,_temp_cylinder((0,0,12),(0,0,72),45),'BasePedestal',appearance=s)
    _persist_direct(c,_temp_cylinder((0,0,62),(0,0,75),52),'BaseBearingHousing',appearance=s)

def _create_shoulder_yaw(c,s,h):
    _persist_direct(c,_temp_cylinder((0,0,-8),(0,0,12),42),'YawTurntable',appearance=h)
    _persist_direct(c,_temp_box((0,0,54),(52,52,108)),'YawColumn',appearance=s)
    _persist_direct(c,_temp_box((0,0,108),(62,88,36)),'ShoulderClevis',appearance=s)
    _persist_direct(c,_temp_cylinder((0,-48,108),(0,48,108),32),'J2ShoulderHub',appearance=h)

def _create_shoulder_pitch(c,s,h):
    _persist_direct(c,_temp_cylinder((0,-34,0),(0,34,0),31),'J2PitchHub',appearance=h)
    _persist_direct(c,_temp_box((30,0,0),(60,52,48)),'PitchCarrier',appearance=s)
    _persist_direct(c,_temp_cylinder((48,0,0),(72,0,0),27),'J3RollHub',appearance=h)

def _create_upper_arm(c,s,h):
    _persist_direct(c,_temp_cylinder((-12,0,0),(14,0,0),27),'J3UpperArmRollHub',appearance=h)
    _persist_direct(c,_temp_box((95,0,0),(190,48,54)),'UpperArmLink',appearance=s)
    _persist_direct(c,_temp_cylinder((190,-32,0),(190,32,0),30),'J4ElbowPitchHub',appearance=h)

def _create_elbow(c,s,h):
    _persist_direct(c,_temp_cylinder((0,-34,0),(0,34,0),30),'J4ElbowHub',appearance=h)
    _persist_direct(c,_temp_box((25,0,0),(50,50,48)),'ElbowCarrier',appearance=s)
    _persist_direct(c,_temp_cylinder((38,0,0),(62,0,0),25),'J5ForearmRollHub',appearance=h)

def _create_forearm(c,s,h):
    _persist_direct(c,_temp_cylinder((-12,0,0),(14,0,0),25),'J5ForearmHub',appearance=h)
    _persist_direct(c,_temp_box((75,0,0),(150,44,48)),'ForearmLink',appearance=s)
    _persist_direct(c,_temp_cylinder((150,-29,0),(150,29,0),27),'J6WristPitchHub',appearance=h)

def _create_wrist_pitch(c,s,h):
    _persist_direct(c,_temp_cylinder((0,-31,0),(0,31,0),27),'J6WristHub',appearance=h)
    _persist_direct(c,_temp_box((40,0,0),(80,44,44)),'WristCarrier',appearance=s)
    _persist_direct(c,_temp_cylinder((67,0,0),(92,0,0),24),'J7ToolRollHub',appearance=h)

def _create_tool(c,cfg,s,h,fs,fm):
    f=cfg['finger']
    _persist_direct(c,_temp_cylinder((-10,0,0),(12,0,0),29),'WristOutputFlange',appearance=h)
    _persist_direct(c,_temp_cylinder((8,0,0),(32,0,0),9),'SplitClampCoupling',appearance=h)
    _persist_direct(c,_temp_box((25,0,0),(30,58,46)),'ToolAdapter',appearance=s)
    _persist_direct(c,_temp_box((40,0,0),(24,82,44)),'GripperPalm',appearance=s)
    _persist_direct(c,_temp_box((31,0,-37),(38,42,28)),'GripperMotorBracket',appearance=s)
    _persist_direct(c,_temp_box((30,0,-37),(34,34,34)),'GripperMotorEnvelope',appearance=h)
    _persist_direct(c,_temp_cylinder((39,0,-19),(39,0,19),10),'TendonSpool',appearance=h)
    gap,start,t,w=float(f['gap_mm']),float(f['start_x_mm']),float(f['thickness_mm']),float(f['width_mm'])
    _persist_direct(c,_temp_box((start+10,gap/2+t/2,0),(24,t+5,w+6)),'UpperFingerClamp',appearance=s)
    _persist_direct(c,_temp_box((start+10,-(gap/2+t/2),0),(24,t+5,w+6)),'LowerFingerClamp',appearance=s)
    upper=_build_finger_temp(f); mu=adsk.core.Matrix3D.create(); mu.translation=_v(start*MM,(gap/2)*MM,(-w/2)*MM); _transform_temp(upper,mu)
    ub=_persist_direct(c,upper,'R7_Finger_7mm_Final_Upper',material=fm,appearance=fs)
    lower=_build_finger_temp(f); ml=adsk.core.Matrix3D.create(); ml.setToRotation(math.pi,_v(1,0,0),_p_mm(0,0,0)); ml.translation=_v(start*MM,(-gap/2)*MM,(w/2)*MM); _transform_temp(lower,ml)
    lb=_persist_direct(c,lower,'R7_Finger_7mm_Final_Lower',material=fm,appearance=fs)
    for b in (ub,lb):
        b.attributes.add('R7CleanArm','web_mm',str(f['web_mm']))
        b.attributes.add('R7CleanArm','material_status',cfg['provisional_material']['status'])


VERSION = "1.0.0-final"
CONFIG_PATH = Path(__file__).resolve().parent / "r7_config.json"
REPORT_PATH = Path(__file__).resolve().parent / "r7_geometry_build_report.json"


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


def _body_dimensions_mm(body):
    bb = body.boundingBox
    return sorted([
        abs(float(bb.maxPoint.x - bb.minPoint.x)) / MM,
        abs(float(bb.maxPoint.y - bb.minPoint.y)) / MM,
        abs(float(bb.maxPoint.z - bb.minPoint.z)) / MM,
    ])


def _validate_geometry(root, cfg):
    occs = {}
    duplicates = []
    for occ in _iter(root.occurrences):
        name = occ.component.name
        if name in occs:
            duplicates.append(name)
        occs[name] = occ
    if duplicates:
        raise RuntimeError("Duplicate top-level component names: " + ", ".join(sorted(set(duplicates))))
    missing = [name for name in cfg["components"] if name not in occs]
    if missing:
        raise RuntimeError("Missing required components: " + ", ".join(missing))
    if len([name for name in cfg["components"] if name in occs]) != 8:
        raise RuntimeError("Expected eight required R7 components")

    tool = occs["Tool"].component
    finger_names = ["R7_Finger_7mm_Final_Upper", "R7_Finger_7mm_Final_Lower"]
    finger_info = []
    for name in finger_names:
        body = tool.bRepBodies.itemByName(name)
        if body is None:
            raise RuntimeError(f"Missing final finger body: {name}")
        dims = _body_dimensions_mm(body)
        expected = sorted([
            float(cfg["finger"]["thickness_mm"]),
            float(cfg["finger"]["width_mm"]),
            float(cfg["finger"]["length_mm"]),
        ])
        if max(abs(a-b) for a,b in zip(dims, expected)) > 0.05:
            raise RuntimeError(f"Finger {name} bounding dimensions {dims} do not match {expected}")
        web_attr = body.attributes.itemByName("R7CleanArm", "web_mm")
        if web_attr is None or abs(float(web_attr.value) - 7.0) > 1e-6:
            raise RuntimeError(f"Finger {name} is missing the 7.0 mm web marker")
        finger_info.append({"name": name, "dimensions_mm_sorted": dims, "web_mm": 7.0})
    return occs, finger_info


def _set_grounding(occs, cfg, report):
    report["grounding"] = {}
    for name in cfg["components"]:
        target = name == "Base"
        entry = {"target": target, "errors": []}
        for prop in ("isGroundToParent", "isGrounded"):
            try:
                setattr(occs[name], prop, target)
                entry[prop] = bool(getattr(occs[name], prop))
            except Exception as exc:
                entry["errors"].append(f"{prop}: {exc}")
        report["grounding"][name] = entry


def run(context):
    app = adsk.core.Application.get()
    ui = app.userInterface
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    doc = None
    report = {
        "script": "R7BuildGeometry",
        "version": VERSION,
        "status": "started",
        "stage": "start",
        "warnings": [],
        "components": [],
        "finger": cfg["finger"],
        "fea_evidence": cfg["fea_evidence"],
    }
    try:
        report["stage"] = "create_document"
        doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        if design is None:
            raise RuntimeError("Fusion did not create an active design")
        design.designType = adsk.fusion.DesignTypes.DirectDesignType
        if design.designType != adsk.fusion.DesignTypes.DirectDesignType:
            raise RuntimeError("Fusion did not enter direct design mode")

        root = design.rootComponent
        mechanical = _appearance_by_keywords(app, ("aluminum", "satin")) or _appearance_by_keywords(app, ("steel",))
        hub = _appearance_by_keywords(app, ("orange",))
        finger_style = _appearance_by_keywords(app, ("green",)) or _appearance_by_keywords(app, ("rubber", "black"))
        finger_mat = _design_material(app, design, cfg, report)

        origins = {
            "Base": (0, 0, 0),
            "ShoulderYaw": tuple(cfg["joint_positions_mm"]["J1_Base_yaw"]),
            "ShoulderPitch": tuple(cfg["joint_positions_mm"]["J2_Shoulder_pitch"]),
            "UpperArm": tuple(cfg["joint_positions_mm"]["J3_Upperarm_roll"]),
            "Elbow": tuple(cfg["joint_positions_mm"]["J4_Elbow_pitch"]),
            "Forearm": tuple(cfg["joint_positions_mm"]["J5_Forearm_roll"]),
            "WristPitch": tuple(cfg["joint_positions_mm"]["J6_Wrist_pitch"]),
            "Tool": tuple(cfg["joint_positions_mm"]["J7_Tool_roll"]),
        }
        comps = {}
        for name in cfg["components"]:
            report["stage"] = f"create_component:{name}"
            occ, comp = _make_component(root, name, origins[name])
            comps[name] = comp
            report["components"].append({"name": name, "origin_mm": origins[name]})

        creators = [
            ("Base", lambda: _create_base(comps["Base"], mechanical)),
            ("ShoulderYaw", lambda: _create_shoulder_yaw(comps["ShoulderYaw"], mechanical, hub)),
            ("ShoulderPitch", lambda: _create_shoulder_pitch(comps["ShoulderPitch"], mechanical, hub)),
            ("UpperArm", lambda: _create_upper_arm(comps["UpperArm"], mechanical, hub)),
            ("Elbow", lambda: _create_elbow(comps["Elbow"], mechanical, hub)),
            ("Forearm", lambda: _create_forearm(comps["Forearm"], mechanical, hub)),
            ("WristPitch", lambda: _create_wrist_pitch(comps["WristPitch"], mechanical, hub)),
            ("Tool", lambda: _create_tool(comps["Tool"], cfg, mechanical, hub, finger_style, finger_mat)),
        ]
        for name, fn in creators:
            report["stage"] = f"create_geometry:{name}"
            fn()

        report["stage"] = "validate_direct_geometry"
        occs, finger_info = _validate_geometry(root, cfg)
        report["finger_bodies"] = finger_info

        report["stage"] = "convert_to_parametric"
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        adsk.doEvents()
        if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
            raise RuntimeError("Fusion did not convert the completed geometry to parametric/hybrid mode")

        report["stage"] = "validate_parametric_geometry"
        occs, finger_info = _validate_geometry(root, cfg)
        _set_grounding(occs, cfg, report)

        _set_attr(root, "R7BuildGeometry", "status", "completed")
        _set_attr(root, "R7BuildGeometry", "version", VERSION)
        _set_attr(root, "R7BuildGeometry", "finger_web_mm", "7.0")
        _set_attr(root, "R7BuildGeometry", "motion_mode", "use_R7KinematicProof")
        _set_attr(root, "R7KinematicProof", "pose_state", "home")

        report["status"] = "completed"
        report["stage"] = "completed"
        report["component_count"] = 8
        report["finger_bodies"] = finger_info
        REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
        _fit_view(app)
        ui.messageBox(
            "R7 final geometry creation completed.\n\n"
            "Native component groups: 8\n"
            "Final 7 mm finger bodies: 2\n"
            "Native Fusion joint creation: intentionally skipped\n\n"
            "Next: run R7KinematicProof.  It must report seven independent "
            "0.5-degree transform checks: 7/7 and apply BENT.\n\n"
            f"Save this new document as:\n{cfg['document_save_name']}\n\n"
            f"Report:\n{REPORT_PATH}",
            "R7 Final Geometry",
        )
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error_message"] = str(exc)
        report["traceback"] = traceback.format_exc()
        try:
            REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
        except Exception:
            pass
        cleanup = ""
        try:
            if doc is not None:
                name = doc.name
                doc.close(False)
                cleanup = f"\nThe incomplete document '{name}' was closed without saving."
        except Exception as close_exc:
            cleanup = f"\nFusion could not close the incomplete document: {close_exc}"
        tail = "\n".join(traceback.format_exc().strip().splitlines()[-8:])
        ui.messageBox(
            "R7 final geometry creation stopped safely.  No existing document was edited."
            f"{cleanup}\n\n"
            f"Stage: {report.get('stage')}\n"
            f"{type(exc).__name__}: {exc}\n\n{tail}\n\n"
            f"Report:\n{REPORT_PATH}",
            "R7 Final Geometry",
        )
