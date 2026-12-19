# Source register — mechanical v0.4

Retrieved 1 November 2026. Dimensions from the manufacturer drawing and CAD take precedence over rounded storefront dimensions for this fit study.

## ROBOTIS manufacturer references

- XM540-W270 model manual: https://docs.robotis.com/docs/dxl/model_reference/x_series/xm_series/xm540-w270/
- Official STEP download: https://www.robotis.com/service/download.php?no=2084
- Official dimensioned PDF: https://www.robotis.com/service/download.php?no=2083
- US product specifications and estimated torque disclosure: https://robotis.us/products/dynamixel-xm540-w270-t

The STEP and PDF are the XM/XH/XD-540 N101/I101 reference. The drawing is marked **FOR REFERENCE ONLY** and dated 2019/03/18. The source CAD is one simplified solid; its volume is used only for geometric identity/placement, not to infer motor mass. Catalog mass is 165 g. The case is 33.5 × 58.5 × 44 mm in the drawing; the US page lists a rounded/different 45 mm depth.

The horn uses eight M2.5 holes on Ø22 PCD, maximum 2.5 mm insertion. The used side patterns have 32 × 16 mm spacing, maximum 4 mm insertion. The v0.4 screw engagements are 2 and 3 mm respectively. The native vendor frame and the applied transform are recorded in `mechanical_parameters.json`.

The 10.6 N·m/4.4 A figures at 12 V are stall values. The US page calls 2.12 N·m an estimated continuous value calculated as 20% of stall torque. No continuous thermal performance or selected operating current is inferred from it.

## Fusion API references

- https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_ExportManager_createFusionArchiveExportOptions.htm
- https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_ImportManager_importToNewDocument.htm
- https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/core_ImportManager_importToTarget2.htm
- https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_RemoveFeatures_add.htm
- https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_Occurrence_isGroundToParent.htm
- https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_BRepBody_getPhysicalProperties.htm

Autodesk documents RemoveFeatures.add as accepting one body or component occurrence. The updater uses the nested occurrence from Tool's own occurrence collection and adds the Remove feature in that same Tool component. Runtime confirmation in the user's Fusion installation remains necessary.

## Engineering evidence

Custom design dimensions are defined in `build_mechanical.py` and `mechanical_parameters.json`; they are not catalog claims. Geometry outcomes are recorded in `geometry_validation.json` and `prototype_mesh_validation.json`. Conditional equations, assumptions and equilibrium checks are in `interface_analysis.py`, `.json` and `engineering_notes.md`.

The ISO10642 head envelope source is separately recorded in `engineering_notes.md`. Threads in the delivered models are simplified envelopes, with no thread helix, preload or fit qualification.
