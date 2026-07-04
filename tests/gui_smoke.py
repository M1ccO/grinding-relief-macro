"""Automated FreeCAD GUI smoke test.

Run with FreeCAD.exe, not FreeCADCmd.exe. The result path is supplied through
GRINDING_RELIEF_GUI_SMOKE_RESULT so a wrapper can inspect success/failure.
"""

import os
import sys
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

RESULT_PATH = os.environ.get("GRINDING_RELIEF_GUI_SMOKE_RESULT")
CUE_IMAGE_PATH = os.environ.get("GRINDING_RELIEF_GUI_SMOKE_IMAGE")


def record(text):
    if RESULT_PATH:
        with open(RESULT_PATH, "w", encoding="utf-8") as result_file:
            result_file.write(text)


document = None
try:
    from grinding_relief.ui import run

    document = App.newDocument("GrindingReliefGuiSmoke")
    document.UndoMode = 1
    body = document.addObject("PartDesign::Body", "Body")
    target = body.newObject("PartDesign::Feature", "Revolution")
    target.Shape = Part.makeCylinder(10.0, 30.0).fuse(
        Part.makeCylinder(15.0, 10.0, App.Vector(0.0, 0.0, -10.0))
    )
    document.recompute()

    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(target, "Edge3")
    panel = run()
    if panel is None:
        raise AssertionError("Task panel did not open.")

    preset_index = panel.preset_combo.findData("E_R0_8x0_3")
    if preset_index < 0:
        raise AssertionError("Expected preset was not found.")
    panel.preset_combo.setCurrentIndex(preset_index)
    transition_radius = panel.x_radius_spin.value()
    panel.radius_spin.setValue(panel.radius_spin.value() + 0.2)
    if abs(panel.x_radius_spin.value() - transition_radius) > 1.0e-9:
        raise AssertionError("Corner radius incorrectly changed the X-transition radius.")
    if not panel._refresh_preview():
        raise AssertionError("Live preview did not validate.")
    cue = panel.profile_diagram.grab()
    if cue.isNull() or cue.width() < 10 or cue.height() < 10:
        raise AssertionError("Profile cue did not render.")
    if CUE_IMAGE_PATH and not cue.save(CUE_IMAGE_PATH):
        raise AssertionError("Profile cue image could not be saved.")
    if panel.preview is None or panel.preview.Shape.isNull():
        raise AssertionError("Preview object was not populated.")
    if panel.preview.ViewObject.Transparency != 0:
        raise AssertionError("Preview must be opaque (chamfer-style wireframe overlay).")
    if not body.ViewObject.Visibility:
        raise AssertionError("Body must remain visible during wireframe preview.")

    panel.reject()
    Gui.Control.closeDialog()
    if document.getObject("_GrindingReliefPreview") is not None:
        raise AssertionError("Cancel left an orphan preview object.")
    if not body.ViewObject.Visibility:
        raise AssertionError("Cancel did not restore Body visibility.")
    if document.HasPendingTransaction:
        raise AssertionError("Cancel left a pending transaction.")

    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(target, "Edge3")
    panel = run()
    if panel is None:
        raise AssertionError("Task panel did not reopen after Cancel.")
    preset_index = panel.preset_combo.findData("F_R0_8x0_3")
    panel.preset_combo.setCurrentIndex(preset_index)
    panel.reverse_check.setChecked(True)
    if not panel._refresh_preview():
        raise AssertionError("Reversed live preview did not validate.")
    panel.reverse_check.setChecked(False)
    if not panel._refresh_preview():
        raise AssertionError("Restored live preview did not validate.")
    if not panel.accept():
        raise AssertionError("OK did not create the relief.")
    Gui.Control.closeDialog()

    result = document.getObject("GrindingRelief")
    if result is None:
        raise AssertionError("OK did not create the editable relief feature.")
    if result.TypeId != "PartDesign::FeaturePython":
        raise AssertionError("Relief was not created as an in-Body editable feature.")
    if body.Tip is not result:
        raise AssertionError("Editable relief did not become the Body Tip.")
    if result.TargetEdge[0] is not target:
        raise AssertionError("Editable relief does not reference the source feature.")
    if not result.Shape.isValid() or len(result.Shape.Solids) != 1:
        raise AssertionError("OK created an invalid editable result.")
    old_volume = result.Shape.Volume
    result.XDepthAngle = 11.0
    result.ZDepthAngle = 19.0
    document.recompute()
    if result.ExecutionStatus != "Valid":
        raise AssertionError("Angle editing left the relief feature invalid.")
    if abs(result.Shape.Volume - old_volume) < 1.0e-7:
        raise AssertionError("Editing the X/Z angles did not recompute the feature.")
    if not result.ViewObject.Proxy.onDelete(result.ViewObject, []):
        raise AssertionError("Editable relief refused GUI deletion.")
    if body.Tip is not target or not target.ViewObject.Visibility:
        raise AssertionError("GUI deletion did not restore the previous Body feature.")
    body.Tip = result
    target.ViewObject.Visibility = False
    result.ViewObject.Visibility = True
    if document.getObject("_GrindingReliefPreview") is not None:
        raise AssertionError("OK left an orphan preview object.")
    if document.HasPendingTransaction:
        raise AssertionError("OK left a pending transaction.")

    document.undo()
    document.recompute()
    if document.getObject("GrindingRelief") is not None:
        raise AssertionError("A single Undo did not remove the relief result.")
    if document.getObject(target.Name) is None:
        raise AssertionError("Undo removed the source object.")

    record("PASS")
except Exception:
    record("FAIL\n" + traceback.format_exc())
finally:
    try:
        Gui.Control.closeDialog()
    except Exception:
        pass
    if document is not None and App.getDocument(document.Name) is not None:
        App.closeDocument(document.Name)
    App.quit()
